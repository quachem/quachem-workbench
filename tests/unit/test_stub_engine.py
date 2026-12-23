import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli.main import app
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.methods_text import citations_for, methods_paragraph
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import is_stub, read_result
from qchem_workbench.executors.base import ExecutionState, Submission
from qchem_workbench.executors.stub import STUB_IMAGE, StubExecutor, stub_result

REPO = Path(__file__).resolve().parents[2]
WATER = Molecule.from_xyz("O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692", name="water")
CO2 = Molecule.from_xyz("C 0 0 0\nO 0 0 1.16\nO 0 0 -1.16", name="carbon dioxide")


def _bundle(molecule: Molecule, task: str) -> JobBundle:
    calc = resolve(CalculationRequest(task=task, method="b3lyp-d3bj", basis="def2-svp"))
    return JobBundle(job_id="job-1", created_at=datetime.now(UTC), molecule=molecule,
                     calculation=calc, image=StubExecutor().image_reference())


def test_a_stub_water_frequency_result_has_three_modes_and_is_a_minimum():
    result = stub_result(_bundle(WATER, "opt-freq"), datetime.now(UTC))
    assert len(result.vibrations.frequencies_cm1) == 3
    assert result.vibrations.is_minimum is True
    assert result.thermochemistry is not None


def test_a_stub_linear_molecule_has_three_n_minus_five_modes():
    result = stub_result(_bundle(CO2, "freq"), datetime.now(UTC))
    assert len(result.vibrations.frequencies_cm1) == 4


def test_a_stub_single_point_has_no_vibrations():
    result = stub_result(_bundle(WATER, "single-point"), datetime.now(UTC))
    assert result.vibrations is None and result.energy_hartree is not None


def test_the_same_molecule_always_gives_the_same_stub_energy():
    first = stub_result(_bundle(WATER, "opt-freq"), datetime.now(UTC))
    second = stub_result(_bundle(WATER, "opt-freq"), datetime.now(UTC))
    assert first.energy_hartree == second.energy_hartree
    assert first.vibrations.frequencies_cm1 == second.vibrations.frequencies_cm1


def test_a_stub_result_is_labelled_and_has_no_methods_paragraph_or_citations():
    result = stub_result(_bundle(WATER, "opt-freq"), datetime.now(UTC))
    assert is_stub(result) is True
    assert result.provenance.image.reference == STUB_IMAGE
    assert "No calculation was run" in methods_paragraph(result)
    assert citations_for(result) == []


def test_the_stub_executor_writes_a_readable_result(tmp_path):
    directory = tmp_path / "job"
    _bundle(WATER, "opt-freq").write(directory)
    state = StubExecutor(run_seconds=0).run_to_completion(directory, poll_seconds=0.01)
    assert state == ExecutionState.COMPLETED
    assert is_stub(read_result(directory / OUTPUT_DIR / RESULT_FILE))


def test_a_cancelled_stub_job_is_cancelled_and_writes_no_result(tmp_path):
    directory = tmp_path / "job"
    _bundle(WATER, "opt-freq").write(directory)
    executor = StubExecutor(run_seconds=30)
    submission = executor.submit(directory)
    executor.cancel(submission)
    assert executor.status(submission) == ExecutionState.CANCELLED
    assert not (directory / OUTPUT_DIR / RESULT_FILE).exists()


def test_qcw_run_on_the_stub_target_completes_and_labels_the_result(tmp_path, monkeypatch,
                                                                       api_env_factory):
    from conftest import point_cli_at, ticking

    from qchem_workbench.cli import job_cmds
    from qchem_workbench.jobs.targets import DEMO_TARGET

    env = api_env_factory(targets={"stub": DEMO_TARGET},
                          executors={"stub": StubExecutor(run_seconds=0)})
    point_cli_at(env, monkeypatch)
    monkeypatch.setattr(job_cmds, "POLL_SECONDS", 0.01)
    with ticking(env):
        result = CliRunner().invoke(app, [
            "run", str(REPO / "examples" / "water-opt-freq.toml"), "--out",
            str(tmp_path / "results"), "--target", "stub", "--json"])
        text = CliRunner().invoke(app, [
            "run", str(REPO / "examples" / "water-opt-freq.toml"), "--out",
            str(tmp_path / "results"), "--target", "stub"])
    assert result.exit_code == 0, result.output
    job = json.loads(result.stdout)["jobs"][0]
    assert (job["status"], job["stand_in"], job["citations"]) == ("completed", True, [])
    assert "No calculation was run" in job["methods_paragraph"]
    assert text.exit_code == 0, text.output
    assert "STAND-IN VALUES from the stub engine" in text.stdout

def test_the_stub_image_digest_is_a_valid_sha256():
    assert EngineImage.model_validate(StubExecutor().image_reference().model_dump())


def test_a_stub_job_that_this_executor_did_not_start_reports_gone():
    executor = StubExecutor(run_seconds=0)
    assert executor.status(Submission(job_id="unknown", handle="stub-unknown")) == (
        ExecutionState.GONE)


def test_the_stub_executor_finds_a_job_it_started_and_none_it_did_not(tmp_path):
    directory = tmp_path / "job"
    _bundle(WATER, "single-point").write(directory)
    executor = StubExecutor(run_seconds=0)
    submission = executor.submit(directory)
    assert executor.find_submission("job-1") == submission
    assert StubExecutor().find_submission("job-1") is None


def test_the_stub_executor_refuses_a_delayed_start(tmp_path):
    directory = tmp_path / "job"
    _bundle(WATER, "single-point").write(directory)
    with pytest.raises(ValueError, match="does not own delayed starts"):
        StubExecutor().submit(directory, begin_at=datetime.now(UTC))


def test_a_stub_job_without_a_run_time_has_finished_when_submit_returns(tmp_path):
    directory = tmp_path / "job"
    _bundle(WATER, "single-point").write(directory)
    executor = StubExecutor(run_seconds=0)
    submission = executor.submit(directory)
    assert executor.status(submission) == ExecutionState.COMPLETED
    assert is_stub(read_result(directory / OUTPUT_DIR / RESULT_FILE))


def test_a_stub_job_reports_its_stages_and_step_numbers_as_progress_without_values(tmp_path):
    from qchem_workbench.core.progress import PROGRESS_FILE, read_progress_file

    directory = tmp_path / "job"
    _bundle(WATER, "opt-freq").write(directory)
    StubExecutor(run_seconds=0).run_to_completion(directory, poll_seconds=0.01)
    records, _ = read_progress_file(directory / OUTPUT_DIR / PROGRESS_FILE, 0)
    assert [(r.stage, r.step) for r in records] == [
        ("optimisation", None), ("optimisation", 1), ("optimisation", 2), ("optimisation", 3),
        ("final_scf", None), ("hessian", None), ("ir_intensities", None)]
    assert all(r.energy_hartree is None for r in records)  # stand-in data is never reported


def test_the_demo_target_runs_its_jobs_for_three_seconds_by_default(monkeypatch):
    from qchem_workbench.executors.stub import RUN_SECONDS_ENV, demo_run_seconds

    monkeypatch.delenv(RUN_SECONDS_ENV, raising=False)
    assert demo_run_seconds() == 3.0


def test_the_demo_target_runs_its_jobs_for_the_seconds_the_environment_sets(monkeypatch):
    from qchem_workbench.executors.stub import RUN_SECONDS_ENV
    from qchem_workbench.jobs.targets import TargetConfig, build_executor

    monkeypatch.setenv(RUN_SECONDS_ENV, "600")
    executor = build_executor(TargetConfig(name="stub", kind="stub"), "unused")
    assert executor.run_seconds == 600.0


@pytest.mark.parametrize("text", ["soon", "-1", "nan", "inf", "86401"])
def test_a_demo_run_time_that_is_not_0_to_86400_seconds_falls_back_to_three(monkeypatch, text):
    from qchem_workbench.executors.stub import RUN_SECONDS_ENV, demo_run_seconds

    monkeypatch.setenv(RUN_SECONDS_ENV, text)
    assert demo_run_seconds() == 3.0


def _uv_bundle(solvent=None) -> JobBundle:
    from qchem_workbench.core.uvvis import UvVisRequest

    calc = resolve(CalculationRequest(task="opt-freq", uv_vis=UvVisRequest(solvent=solvent)))
    return JobBundle(job_id="job-uv", created_at=datetime.now(UTC), molecule=WATER,
                     calculation=calc, image=StubExecutor().image_reference())


def test_a_stub_job_with_a_uv_vis_step_writes_stand_in_states_at_its_final_structure():
    r = stub_result(_uv_bundle(), datetime.now(UTC))
    states = r.excited_states.states
    assert is_stub(r) and [s.energy_ev for s in states][:3] == [4.0, 4.6, 5.2]
    assert [s.oscillator_strength for s in states][:6] == [0.0, 0.05, 0.3, 0.1, 0.02, 0.0]
    assert len(states) == 10 and r.excited_states.solvation is None
    assert r.excited_states.molecule_hash == r.final_molecule.content_hash
    assert (states[0].overlap_lambda, states[0].pairs[0].label, states[0].pairs[0].weight) == (
        0.6, "HOMO → LUMO", 1.0)
    assert (r.excited_states.device, states[0].pairs[0].occupied) == ("cpu", 4)


def test_a_stub_uv_vis_step_in_a_solvent_records_the_solvent_model():
    block = stub_result(_uv_bundle("ethanol"), datetime.now(UTC)).excited_states
    assert (block.solvation.solvent, block.solvation.model) == ("ethanol", "IEF-PCM")


def test_a_stub_job_without_a_uv_vis_step_has_no_excited_states():
    assert stub_result(_bundle(WATER, "opt-freq"), datetime.now(UTC)).excited_states is None


def test_a_stub_uv_vis_result_is_labelled_as_stand_in_values_with_no_citations():
    result = stub_result(_uv_bundle(), datetime.now(UTC))
    assert "No calculation was run" in methods_paragraph(result)
    assert citations_for(result) == []


def test_the_cli_uv_vis_header_marks_stand_in_states():
    from qchem_workbench.cli.job_cmds import uv_vis_lines

    result = stub_result(_uv_bundle(), datetime.now(UTC))
    raw = result.model_dump(mode="json")
    header = uv_vis_lines({"status": "completed", "stand_in": True}, raw)[0]
    real = uv_vis_lines({"status": "completed", "stand_in": False}, raw)[0]
    assert header.endswith("(stand-in values)") and "stand-in" not in real


# Script jobs on the demonstration target -----------------------------------------------------

def _script_dir(tmp_path, molecule=WATER):
    from helpers import script_bundle

    directory = tmp_path / "job"
    script_bundle(directory, "print(1)\n", molecule=molecule)
    return directory


def test_a_stub_script_job_gets_a_labelled_stand_in_result(tmp_path):
    from qchem_workbench.core.result import STUB_NOTICE
    from qchem_workbench.core.script_result import read_job_result

    directory = _script_dir(tmp_path)
    StubExecutor(run_seconds=0).submit(directory)
    result = read_job_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert (result.kind, result.status, result.exit_code, is_stub(result)) == (
        "script", "completed", 0, True)
    assert [e.label for e in result.reported.energies] == ["Stand-in energy"]
    assert [s.label for s in result.reported.structures] == ["Stand-in structure"]
    assert [f.path for f in result.files] == ["stand-in.txt"]
    assert (directory / OUTPUT_DIR / "files" / "stand-in.txt").read_text() == STUB_NOTICE


def test_a_stub_script_job_without_a_molecule_reports_no_structure(tmp_path):
    from qchem_workbench.core.script_result import read_job_result

    directory = _script_dir(tmp_path, molecule=None)
    StubExecutor(run_seconds=0).submit(directory)
    result = read_job_result(directory / OUTPUT_DIR / RESULT_FILE)
    assert (result.reported.structures, result.provenance.molecule_hash) == ((), None)
    assert result.reported.energies[0].energy_hartree < -1.17


def test_the_same_script_and_molecule_always_give_the_same_stand_in_energy(tmp_path):
    from helpers import script_bundle

    from qchem_workbench.executors.stub import stub_script_result

    bundle = script_bundle(tmp_path / "a", "print(1)\n", molecule=WATER)
    first = stub_script_result(bundle, datetime.now(UTC)).reported.energies[0]
    second = stub_script_result(bundle, datetime.now(UTC)).reported.energies[0]
    assert first.energy_hartree == second.energy_hartree


def test_a_stub_script_job_reports_the_script_stage_as_progress(tmp_path):
    from qchem_workbench.core.progress import PROGRESS_FILE, read_progress_file

    directory = _script_dir(tmp_path)
    StubExecutor(run_seconds=0).submit(directory)
    records, _ = read_progress_file(directory / OUTPUT_DIR / PROGRESS_FILE, 0)
    assert [(r.stage, r.message) for r in records] == [
        ("script", "The demonstration target runs no script.")]


def test_a_stub_script_result_is_served_and_printed_as_a_stand_in(api_env_factory, monkeypatch):
    from conftest import point_cli_at, script_request

    from qchem_workbench.jobs.targets import DEMO_TARGET

    env = api_env_factory(targets={"stub": DEMO_TARGET},
                          executors={"stub": StubExecutor(run_seconds=0)})
    [view] = env.ctx.manager.submit(script_request(env.project_id, "run.py", "print(1)\n",
                                                   target="stub"))
    for _ in range(3):
        env.tick()
    out = env.client.get(f"/api/v1/jobs/{view.spec.job_id}/result", headers=env.auth()).json()
    assert (out["kind"], out["stand_in"]) == ("script", True)
    point_cli_at(env, monkeypatch)
    text = CliRunner().invoke(app, ["jobs", "result", view.spec.job_id]).stdout
    assert "STAND-IN VALUES from the stub engine: no script was run" in text
    download = env.client.get(f"/api/v1/jobs/{view.spec.job_id}/files/stand-in.txt",
                              headers=env.auth())
    assert download.status_code == 200


def test_a_stub_job_with_an_nmr_step_writes_stand_in_shieldings_at_its_final_structure():
    from qchem_workbench.chem.smiles import molecule_from_smiles

    acetone = molecule_from_smiles("CC(C)=O", name="acetone")
    calc = resolve(CalculationRequest(task="opt", nmr={}))
    bundle = JobBundle(job_id="job-nmr", created_at=datetime.now(UTC), molecule=acetone,
                       calculation=calc, image=StubExecutor().image_reference())
    r = stub_result(bundle, datetime.now(UTC))
    assert is_stub(r) and r.nmr.molecule_hash == r.final_molecule.content_hash
    assert [a.isotropic_ppm for a in r.nmr.atoms][:2] == [180.0, 170.0]


def test_a_stub_tms_reference_gives_31_6_ppm_for_hydrogen_and_188_ppm_for_carbon():
    from qchem_workbench.chem.smiles import molecule_from_smiles

    tms = molecule_from_smiles("C[Si](C)(C)C", name="TMS")
    calc = resolve(CalculationRequest(task="opt", nmr={}))
    bundle = JobBundle(job_id="job-tms", created_at=datetime.now(UTC), molecule=tms,
                       calculation=calc, image=StubExecutor().image_reference())
    isos = {(a.element, a.isotropic_ppm) for a in stub_result(bundle, datetime.now(UTC)).nmr.atoms}
    assert isos == {("C", 188.0), ("H", 31.6), ("Si", 250.0)}
