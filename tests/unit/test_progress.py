"""The progress file a running job writes (core/progress.py): its records, how the runner writes
them, and how the service reads them back while the job runs."""

import json
import os
import threading
from datetime import UTC, datetime, timedelta

import pytest

from qchem_workbench.core.progress import (
    PROGRESS_FILE,
    OptimisationThresholds,
    ProgressRecord,
    ProgressTrail,
    ProgressWriter,
    gradient_norms,
    planned_stages,
    read_progress_file,
    summary,
)

AT = datetime(2026, 11, 26, 12, 0, 0, tzinfo=UTC)
THRESHOLDS = OptimisationThresholds(
    energy_hartree=1e-6, rms_gradient_hartree_per_bohr=3e-4,
    max_gradient_hartree_per_bohr=4.5e-4, rms_displacement_angstrom=1.2e-3,
    max_displacement_angstrom=1.8e-3)
OPT_CONVERGENCE = {"convergence_energy": 1e-6, "convergence_grms": 3e-4,
                   "convergence_gmax": 4.5e-4, "convergence_drms": 1.2e-3,
                   "convergence_dmax": 1.8e-3}


def step(n: int, energy: float, change: float | None = None) -> ProgressRecord:
    return ProgressRecord(at=AT, stage="optimisation", step=n, energy_hartree=energy,
                          energy_change_hartree=change, max_gradient_hartree_per_bohr=3.4e-4,
                          rms_gradient_hartree_per_bohr=2.0e-4, thresholds=THRESHOLDS)


def line(record: ProgressRecord) -> bytes:
    return (record.model_dump_json() + "\n").encode("utf-8")


# Writing -------------------------------------------------------------------------------------


def test_a_stage_change_is_written_as_one_json_line_ending_in_a_newline(tmp_path):
    writer = ProgressWriter(tmp_path / PROGRESS_FILE, clock=lambda: AT)
    writer.stage("hessian")
    text = (tmp_path / PROGRESS_FILE).read_text(encoding="utf-8")
    assert text.endswith("\n") and text.count("\n") == 1
    assert json.loads(text) == {
        "schema_version": 1, "at": "2026-11-26T12:00:00Z", "stage": "hessian", "step": None,
        "energy_hartree": None, "energy_change_hartree": None,
        "max_gradient_hartree_per_bohr": None, "rms_gradient_hartree_per_bohr": None,
        "thresholds": None}
    assert writer.written == 1


def test_optimisation_steps_record_the_energy_change_from_the_step_before(tmp_path):
    writer = ProgressWriter(tmp_path / PROGRESS_FILE, clock=lambda: AT)
    rows = [(0.0, 0.0, 3e-4), (0.0, 4e-4, 0.0), (0.0, 0.0, 0.0)]
    writer.optimisation_step(1, -76.25, rows, OPT_CONVERGENCE)
    writer.optimisation_step(2, -76.2625, rows, OPT_CONVERGENCE)
    records, _ = read_progress_file(tmp_path / PROGRESS_FILE, 0)
    assert [(r.step, r.energy_hartree, r.energy_change_hartree) for r in records] == [
        (1, -76.25, None), (2, -76.2625, pytest.approx(-0.0125, abs=1e-12))]
    assert records[1].thresholds == THRESHOLDS


def test_gradient_norms_follow_geometric_per_atom_rms_and_maximum():
    # Per-atom norms 3e-4, 4e-4 and 0: the maximum is 4e-4 and the RMS sqrt(25e-8 / 3).
    rms, largest = gradient_norms([(0.0, 0.0, 3e-4), (0.0, 4e-4, 0.0), (0.0, 0.0, 0.0)])
    assert largest == pytest.approx(4e-4, rel=1e-12)
    assert rms == pytest.approx(2.886751345948129e-4, rel=1e-12)


def test_a_writer_that_cannot_write_logs_the_first_failure_once_and_never_raises(tmp_path,
                                                                                  capsys):
    blocked = tmp_path / PROGRESS_FILE
    blocked.mkdir()  # a folder where the file should be: every open fails
    writer = ProgressWriter(blocked, clock=lambda: AT)
    writer.stage("optimisation")
    writer.optimisation_step(1, -76.25, [(0.0, 0.0, 1e-3)], OPT_CONVERGENCE)
    writer.stage("final_scf")
    err = capsys.readouterr().err
    assert err.count("progress could not be recorded") == 1
    assert (writer.written, writer.failed) == (0, True)


def test_a_writer_given_values_it_cannot_record_logs_them_and_never_raises(tmp_path, capsys):
    writer = ProgressWriter(tmp_path / PROGRESS_FILE, clock=lambda: AT)
    writer.optimisation_step(1, "not a number", [("x",)], {})
    assert "progress could not be recorded" in capsys.readouterr().err
    assert writer.written == 0


# Reading -------------------------------------------------------------------------------------


def test_reading_a_missing_file_returns_no_records_and_offset_zero(tmp_path):
    assert read_progress_file(tmp_path / PROGRESS_FILE, 0) == ([], 0)


def test_reading_from_an_offset_returns_only_the_records_after_it(tmp_path):
    path = tmp_path / PROGRESS_FILE
    first, second = line(step(1, -76.25)), line(step(2, -76.26, -0.01))
    path.write_bytes(first + second)
    records, offset = read_progress_file(path, len(first))
    assert [r.step for r in records] == [2] and offset == len(first) + len(second)


def test_a_truncated_last_line_is_ignored_until_its_newline_arrives(tmp_path):
    path = tmp_path / PROGRESS_FILE
    first, second = line(step(1, -76.25)), line(step(2, -76.26, -0.01))
    path.write_bytes(first + second[:40])
    records, offset = read_progress_file(path, 0)
    assert [r.step for r in records] == [1] and offset == len(first)
    path.write_bytes(first + second)
    records, offset = read_progress_file(path, offset)
    assert [r.step for r in records] == [2] and offset == len(first) + len(second)


def test_a_malformed_complete_line_is_skipped_and_the_records_around_it_are_read(tmp_path):
    path = tmp_path / PROGRESS_FILE
    path.write_bytes(line(step(1, -76.25)) + b'{"stage": "warp"}\n' + line(step(3, -76.3)))
    records, offset = read_progress_file(path, 0)
    assert [r.step for r in records] == [1, 3] and offset == path.stat().st_size


def test_a_file_shorter_than_the_offset_is_read_again_from_the_start(tmp_path):
    path = tmp_path / PROGRESS_FILE
    path.write_bytes(line(step(1, -76.25)))
    records, offset = read_progress_file(path, 10_000)
    assert [r.step for r in records] == [1] and offset == path.stat().st_size


def test_what_the_writer_writes_the_reader_reads_back_unchanged(tmp_path):
    writer = ProgressWriter(tmp_path / PROGRESS_FILE, clock=lambda: AT)
    writer.stage("scf")
    writer.stage("hessian")
    writer.stage("ir_intensities")
    records, _ = read_progress_file(tmp_path / PROGRESS_FILE, 0)
    assert [r.stage for r in records] == ["scf", "hessian", "ir_intensities"]


# What a researcher reads ---------------------------------------------------------------------


@pytest.mark.parametrize(("record", "text"), [
    (ProgressRecord(at=AT, stage="scf"), "SCF on the starting structure"),
    (ProgressRecord(at=AT, stage="optimisation"),
     "optimisation: SCF and gradient on the starting structure"),
    (ProgressRecord(at=AT, stage="final_scf"), "SCF on the optimised structure"),
    (ProgressRecord(at=AT, stage="hessian"), "frequencies (Hessian)"),
    (ProgressRecord(at=AT, stage="ir_intensities"), "IR intensities"),
    (ProgressRecord(at=AT, stage="excited_states"), "UV-Vis excited states"),
    (step(12, -154.07312, -2.1e-5),
     "optimisation step 12: energy -154.0731 hartree, down 2.1e-5; max gradient 3.4e-4"),
    (step(13, -154.07311, 4.0e-6),
     "optimisation step 13: energy -154.0731 hartree, up 4.0e-6; max gradient 3.4e-4"),
    (step(1, -154.0, None), "optimisation step 1: energy -154.0000 hartree; max gradient 3.4e-4"),
    (step(2, -154.0, 0.0),
     "optimisation step 2: energy -154.0000 hartree, unchanged; max gradient 3.4e-4"),
    (ProgressRecord(at=AT, stage="optimisation", step=4), "optimisation step 4"),
], ids=["scf", "opt-start", "final-scf", "hessian", "ir", "excited", "step-down", "step-up",
        "step-1", "step-unchanged", "step-without-values"])
def test_each_progress_record_reads_as_one_plain_line(record, text):
    assert summary(record) == text


# Stages and the trail the service keeps --------------------------------------------------------

@pytest.mark.parametrize(("task", "stages"), [
    ("single-point", ("scf",)),
    ("opt", ("optimisation", "final_scf")),
    ("freq", ("scf", "hessian", "ir_intensities")),
    ("opt-freq", ("optimisation", "final_scf", "hessian", "ir_intensities")),
    ("ts", ("ts_hessian", "ts_search", "final_scf", "hessian", "ir_intensities", "irc",
            "irc_ends")),
    ("scan", ("scan",)),
])
def test_the_planned_stages_follow_the_runners_order(task, stages):
    assert planned_stages(task) == stages


def test_a_job_with_a_uv_vis_step_plans_its_excited_states_stage_last():
    assert planned_stages("opt-freq", uv_vis=True) == (
        "optimisation", "final_scf", "hessian", "ir_intensities", "excited_states")
    assert planned_stages("single-point", uv_vis=True) == ("scf", "excited_states")


def test_a_trail_dates_its_stage_from_the_first_record_of_that_stage_on_the_service_clock():
    # The engine wrote its newest record at AT + 50 s on its clock; the service read it at
    # AT + 60 s on its own, so every record of the read moves 10 s later.
    records = [ProgressRecord(at=AT, stage="optimisation"),
               step(1, -76.0).model_copy(update={"at": AT + timedelta(seconds=10)}),
               ProgressRecord(at=AT + timedelta(seconds=40), stage="final_scf"),
               ProgressRecord(at=AT + timedelta(seconds=50), stage="final_scf")]
    trail = ProgressTrail.extend(None, records, AT + timedelta(seconds=60))
    assert (trail.first_at, trail.stage_started_at) == (
        AT + timedelta(seconds=10), AT + timedelta(seconds=50))


def test_a_trail_keeps_the_energies_of_the_optimisation_steps_in_order():
    trail = ProgressTrail.extend(None, [ProgressRecord(at=AT, stage="optimisation"),
                                        step(1, -76.0), step(2, -76.1)], AT)
    trail = ProgressTrail.extend(trail, [step(3, -76.15)], AT)
    assert trail.energies_hartree == (-76.0, -76.1, -76.15)


# Script jobs ---------------------------------------------------------------------------------

def test_a_script_progress_line_carries_its_message():
    r = ProgressRecord.model_validate_json(
        '{"at":"2026-12-03T10:00:00Z","stage":"script","message":"conformer 3 of 10"}')
    assert (r.stage, r.message) == ("script", "conformer 3 of 10")


def test_a_message_on_a_preset_stage_is_refused():
    with pytest.raises(ValueError, match="script"):
        ProgressRecord(at=AT, stage="scf", message="x")


def test_a_message_over_200_characters_is_refused():
    with pytest.raises(ValueError, match="200"):
        ProgressRecord(at=AT, stage="script", message="x" * 201)


def test_a_script_job_plans_one_stage():
    assert planned_stages("script") == ("script",)


def test_a_script_progress_summary_names_the_script_and_its_latest_message():
    assert (summary(ProgressRecord(at=AT, stage="script")),
            summary(ProgressRecord(at=AT, stage="script", message="conformer 3 of 10"))) == (
        "running your script", "running your script: conformer 3 of 10")


def test_helper_progress_writes_at_most_one_line_per_five_seconds(tmp_path, monkeypatch):
    import qcw_script as qcw

    monkeypatch.setenv("QCW_SCRIPT_PROGRESS", str(tmp_path / "p.jsonl"))
    monkeypatch.setattr(qcw, "_last_progress", None)
    clock = iter([100.0, 101.0, 106.0])
    monkeypatch.setattr(qcw, "_monotonic", lambda: next(clock))
    for m in ("a", "b", "c"):
        qcw.progress(m)
    lines = (tmp_path / "p.jsonl").read_text().splitlines()
    assert [json.loads(line)["message"] for line in lines] == ["a", "c"]


def test_helper_progress_lines_are_read_back_as_script_progress_records(tmp_path, monkeypatch):
    import qcw_script as qcw

    path = tmp_path / PROGRESS_FILE
    monkeypatch.setenv("QCW_SCRIPT_PROGRESS", str(path))
    monkeypatch.setattr(qcw, "_last_progress", None)
    qcw.progress("y" * 250)
    records, _ = read_progress_file(path, 0)
    assert [(r.stage, len(r.message)) for r in records] == [("script", 200)]


def test_outside_the_workbench_helper_progress_is_printed(capsys, monkeypatch):
    import qcw_script as qcw

    monkeypatch.delenv("QCW_SCRIPT_PROGRESS", raising=False)
    monkeypatch.setattr(qcw, "_last_progress", None)
    qcw.progress("conformer 1 of 10")
    assert capsys.readouterr().out == "qcw_script: progress conformer 1 of 10\n"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFOs are POSIX only")
def test_a_progress_file_that_is_a_fifo_gives_no_records_without_blocking(tmp_path):
    os.mkfifo(tmp_path / "progress.jsonl")
    box = {}
    thread = threading.Thread(
        target=lambda: box.update(read=read_progress_file(tmp_path / "progress.jsonl", 0)),
        daemon=True)
    thread.start()
    thread.join(10)
    assert not thread.is_alive(), "the read blocked"
    assert box["read"] == ([], 0)


def test_a_progress_file_reached_through_a_link_is_not_read(tmp_path):
    (tmp_path / "elsewhere.jsonl").write_bytes(line(step(1, -76.0)))
    try:
        os.symlink(tmp_path / "elsewhere.jsonl", tmp_path / "progress.jsonl")
    except (OSError, NotImplementedError):
        pytest.skip("this account cannot create symbolic links")
    assert read_progress_file(tmp_path / "progress.jsonl", 0) == ([], 0)


def test_a_transition_state_search_step_reads_as_a_search_step():
    record = ProgressRecord(at=AT, stage="ts_search", step=3, energy_hartree=-92.7214,
                            energy_change_hartree=-2e-4, max_gradient_hartree_per_bohr=1.2e-3)
    assert summary(record) == ("transition-state search step 3: energy -92.7214 hartree, down "
                               "2.0e-4; max gradient 1.2e-3")


def test_a_job_with_both_property_steps_plans_the_nmr_stage_after_the_excited_states():
    assert planned_stages("opt", uv_vis=True, nmr=True) == (
        "optimisation", "final_scf", "excited_states", "nmr")
    assert planned_stages("single-point", nmr=True) == ("scf", "nmr")
