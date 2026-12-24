import json
from datetime import datetime

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.executors.base import ExecutionState

runner = CliRunner()


def _input(tmp_path, n=1):
    molecules = "".join(f'[[molecule]]\nname = "water-{i + 1}"\nxyz = """\n3\nwater\n'
                        'O 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\nH 0.0 -0.7572 -0.4692\n"""\n'
                        for i in range(n))
    path = tmp_path / "job.toml"
    path.write_text('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    'device = "cpu"\n' + molecules, encoding="utf-8")
    return path


def _invoke(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def _submit(tmp_path, *extra, n=1):
    code, body = _invoke("submit", str(_input(tmp_path, n)), "--project", "Test", *extra)
    assert code == 0, body
    return body


def test_submit_returns_the_queued_jobs_without_waiting(cli_client, tmp_path):
    body = _submit(tmp_path, n=2)
    assert body["schema"] == "qcw.submit.v1" and body["set_id"] is not None
    assert [j["state"] for j in body["jobs"]] == ["queued", "queued"]


def test_submit_text_names_the_one_job_of_two_that_waits_for_approval(cli_client, tmp_path):
    from helpers import small_and_large_input

    from qchem_workbench.jobs.approval import ApprovalLimits

    cli_client.ctx.settings.update(approval=ApprovalLimits(max_atoms=2))
    result = runner.invoke(cli.app, ["submit", str(small_and_large_input(tmp_path)),
                                     "--project", "Test"])
    assert result.exit_code == 0, result.output
    assert ("1 of the 2 jobs (water) waits for the researcher's approval in the workbench "
            "window (qcw open): a molecule with 3 atoms is above the limit of 2 atoms. The other "
            "1 job needs no approval and starts as usual") in result.stdout


def test_submit_text_says_these_jobs_wait_when_the_job_count_holds_both(cli_client, tmp_path):
    from qchem_workbench.jobs.approval import ApprovalLimits

    cli_client.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    result = runner.invoke(cli.app, ["submit", str(_input(tmp_path, 2)), "--project", "Test"])
    assert ("These jobs wait for the researcher's approval in the workbench window (qcw open): "
            "2 jobs in one submission is above the limit of 1") in result.stdout


def test_submit_with_a_local_start_time_stores_it_with_the_computers_time_zone(cli_client,
                                                                               tmp_path):
    body = _submit(tmp_path, "--start-at", "2026-11-24T20:00")
    expected = datetime(2026, 11, 24, 20, 0).astimezone()
    assert datetime.fromisoformat(body["jobs"][0]["not_before"]) == expected


def test_a_start_time_that_cannot_be_read_exits_2(cli_client, tmp_path):
    code, body = _invoke("submit", str(_input(tmp_path)), "--project", "Test",
                         "--start-at", "tonight")
    assert code == 2 and "--start-at" in body["error"]


def test_submit_after_a_job_records_the_dependency(cli_client, tmp_path):
    first = _submit(tmp_path)["jobs"][0]["job_id"]
    second = _submit(tmp_path, "--after", first)["jobs"][0]
    assert second["depends_on"] == [first]


def test_jobs_list_filters_by_state(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    cli_client.tick()
    code, body = _invoke("jobs", "list", "--state", "submitted")
    assert code == 0 and [j["job_id"] for j in body["jobs"]] == ids[:1]


def test_jobs_show_includes_why_a_job_waits(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    cli_client.tick()
    code, body = _invoke("jobs", "show", ids[1])
    assert body["job"]["holds"][0]["code"] == "target_full"


def test_jobs_cancel_cancels_each_named_job(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    code, body = _invoke("jobs", "cancel", *ids)
    assert code == 0 and [j["state"] for j in body["jobs"]] == ["cancelled", "cancelled"]


def test_jobs_priority_and_move_change_the_queue(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=3)["jobs"]]
    assert _invoke("jobs", "priority", ids[1], "4")[1]["job"]["priority"] == 4
    moved = _invoke("jobs", "move", ids[2], "--top")[1]["job"]
    assert moved["priority"] == 4


def test_jobs_reschedule_now_clears_the_start_time(cli_client, tmp_path):
    job_id = _submit(tmp_path, "--start-at", "2030-01-01T00:00")["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "reschedule", job_id, "--now")
    assert code == 0 and body["job"]["not_before"] is None


def test_jobs_wait_exits_0_when_every_job_completed(cli_env, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=2)["jobs"]]
    code, body = _invoke("jobs", "wait", *ids, "--timeout", "30")
    assert code == 0 and body["timed_out"] is False
    assert [j["state"] for j in body["jobs"]] == ["finished", "finished"]


def test_jobs_wait_exits_3_when_a_job_failed(cli_env, tmp_path):
    cli_env.executor.on_submit = lambda job_id: cli_env.executor.finish(
        job_id, None, ExecutionState.FAILED)
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "wait", job_id, "--timeout", "30")
    assert code == 3 and body["jobs"][0]["failure"]["reason"] == "engine_crashed"


def test_jobs_wait_times_out_with_exit_6(cli_client, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "wait", job_id, "--timeout", "0.1")
    assert code == 6 and body["timed_out"] is True


def test_jobs_result_prints_the_summary_and_the_full_result(cli_env, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    code, body = _invoke("jobs", "result", job_id)
    assert code == 0 and body["summary"]["status"] == "completed"
    assert body["result"]["phase"] == "gas"


def test_jobs_scale_factors_says_hartree_fock_has_no_fitted_factor_yet(cli_env, tmp_path,
                                                                      monkeypatch):
    from qchem_workbench.core import scale_factors

    monkeypatch.setattr(scale_factors, "SCALE_FACTORS_FILE", tmp_path / "absent.json")
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    code, body = _invoke("jobs", "scale-factors", job_id)
    assert (code, body["schema"], body["fitted"], body["fitted_note"], body["published"]) == (
        0, "qcw.scale-factors.v1", None,
        "The workbench has not fitted a factor for Hartree-Fock yet.", [])


def test_jobs_peaks_saves_peaks_with_intensity_letters_and_jobs_result_includes_them(
        cli_env, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    code, body = _invoke("jobs", "peaks", job_id, "--set", "1715 s C=O", "--set", "2970 m")
    assert (code, body["schema"], body["annotations"]["peaks"]) == (0, "qcw.ir-annotations.v1", [
        {"wavenumber": 1715.0, "label": "C=O", "intensity": "s"},
        {"wavenumber": 2970.0, "label": "", "intensity": "m"}])
    code, body = _invoke("jobs", "result", job_id)
    assert (code, [p["wavenumber"] for p in body["annotations"]["peaks"]]) == (0, [1715.0, 2970.0])


def test_jobs_peaks_with_a_line_without_a_wavenumber_exits_2(cli_client, tmp_path):
    code, body = _invoke("jobs", "peaks", "job-1", "--set", "strong")
    assert (code, body["error"]) == (
        2, '--set: item 1: "strong" does not start with a wavenumber in cm-1')


def test_jobs_peaks_lists_the_saved_peaks_as_peak_list_lines(cli_env, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")  # the pairing needs the job's frequencies
    runner.invoke(cli.app, ["jobs", "peaks", job_id, "--set", "1715 s C=O"])
    out = runner.invoke(cli.app, ["jobs", "peaks", job_id]).stdout
    assert out.splitlines()[1] == "  1715 s C=O  (no predicted mode nearby)"


def test_jobs_peaks_set_splits_peaks_on_commas(cli_client, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "peaks", job_id, "--set", "1715 s C=O, 2970 m")
    assert (code, [p["wavenumber"] for p in body["annotations"]["peaks"]]) == (0, [1715.0, 2970.0])


def test_jobs_peaks_refuses_a_scale_factor_above_2_before_reaching_the_service(cli_client):
    code, body = _invoke("jobs", "peaks", "job-1", "--factor", "9.7")
    assert (code, body["error"]) == (
        2, "--factor 9.7: a scale factor must be above 0 and at most 2")


def test_jobs_peaks_names_the_mode_each_saved_peak_pairs_with(cli_env, tmp_path, monkeypatch):
    from qchem_workbench.core import scale_factors

    monkeypatch.setattr(scale_factors, "SCALE_FACTORS_FILE", tmp_path / "absent.json")
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    runner.invoke(cli.app, ["jobs", "peaks", job_id, "--set", "1640 s, 3000 w", "--factor", "1"])
    out = runner.invoke(cli.app, ["jobs", "peaks", job_id]).stdout.splitlines()
    assert out[1:3] == ["  1640 s  (mode 1, 1636.5 cm-1)", "  3000 w  (no predicted mode nearby)"]


def test_jobs_result_reports_unreadable_saved_ir_data_as_a_warning(cli_env, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    folder = cli_env.ctx.storage.job_path(job_id) / "researcher"
    folder.mkdir()
    (folder / "ir.json").write_text("{", encoding="utf-8")
    code, body = _invoke("jobs", "result", job_id)
    assert (code, body["annotations"], body["annotations_problem"].startswith(
        "the IR data saved with the job cannot be read")) == (0, None, True)


def test_jobs_rerun_creates_a_new_job_that_names_the_original(cli_client, tmp_path):
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "rerun", job_id)
    assert code == 0 and body["jobs"][0]["rerun_of"] == job_id


def test_sets_show_and_cancel_act_on_every_job_in_the_set(cli_client, tmp_path):
    set_id = _submit(tmp_path, n=2)["set_id"]
    assert len(_invoke("sets", "show", set_id)[1]["set"]["jobs"]) == 2
    code, body = _invoke("sets", "cancel", set_id)
    assert [j["state"] for j in body["set"]["jobs"]] == ["cancelled", "cancelled"]


def test_an_unknown_job_exits_2_with_the_services_message(cli_client):
    code, body = _invoke("jobs", "show", "nope")
    assert code == 2 and body["error"] == "no job has the identifier nope"


def test_jobs_list_pages_with_limit_and_offset_and_reports_the_total(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=5)["jobs"]]
    code, body = _invoke("jobs", "list", "--limit", "2", "--offset", "1")
    assert code == 0 and (body["total"], body["offset"]) == (5, 1)
    assert [j["job_id"] for j in body["jobs"]] == ids[1:3]


def test_jobs_list_with_all_fetches_every_page(cli_client, tmp_path, monkeypatch):
    from qchem_workbench.cli import job_cmds

    monkeypatch.setattr(job_cmds, "JOB_PAGE", 2)
    ids = [j["job_id"] for j in _submit(tmp_path, n=5)["jobs"]]
    code, body = _invoke("jobs", "list", "--all", "--limit", "1")
    assert code == 0 and [j["job_id"] for j in body["jobs"]] == ids
    assert (body["total"], body["offset"]) == (5, 0)


def test_jobs_list_text_says_how_many_of_the_total_it_shows(cli_client, tmp_path):
    _submit(tmp_path, n=3)
    result = runner.invoke(cli.app, ["jobs", "list", "--limit", "2"])
    assert result.exit_code == 0 and result.stdout.endswith("2 of 3 jobs\n")


def test_jobs_list_in_queue_order_puts_the_higher_priority_job_first(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=3)["jobs"]]
    _invoke("jobs", "priority", ids[2], "9")
    code, body = _invoke("jobs", "list", "--order", "queue")
    assert [j["job_id"] for j in body["jobs"]] == [ids[2], ids[0], ids[1]]


def test_jobs_list_search_matches_the_job_name(cli_client, tmp_path):
    ids = [j["job_id"] for j in _submit(tmp_path, n=3)["jobs"]]
    code, body = _invoke("jobs", "list", "--search", "WATER-2")
    assert code == 0 and [j["job_id"] for j in body["jobs"]] == [ids[1]]
    assert body["total"] == 1


def test_sets_list_pages_and_reports_the_total(cli_client, tmp_path):
    first = _submit(tmp_path, n=2)["set_id"]
    cli_client.clock.advance(seconds=1)  # the second set is the newer one
    second = _submit(tmp_path, n=2)["set_id"]
    code, body = _invoke("sets", "list", "--project", "Test", "--limit", "1")
    assert code == 0 and [s["set_id"] for s in body["sets"]] == [second]
    assert body["total"] == 2
    code, body = _invoke("sets", "list", "--project", "Test", "--all")
    assert [s["set_id"] for s in body["sets"]] == [second, first]


def test_jobs_grouped_lists_a_set_as_one_entry_with_its_members(cli_client, tmp_path):
    pair = _submit(tmp_path, n=2)
    cli_client.clock.advance(seconds=1)
    single = _submit(tmp_path)["jobs"][0]["job_id"]
    code, body = _invoke("jobs", "grouped")
    assert code == 0 and body["schema"] == "qcw.job-entries.v1"
    assert [(e["kind"], e["set"]["job_count"] if e["set"] else e["job"]["job_id"])
            for e in body["entries"]] == [("job", single), ("set", 2)]
    assert (body["entries"][1]["set"]["set_id"], body["total"]) == (pair["set_id"], 2)


def test_jobs_grouped_prints_a_set_with_its_state_in_one_line(cli_client, tmp_path):
    _submit(tmp_path, "--set-name", "pair", n=2)
    result = runner.invoke(cli.app, ["jobs", "grouped"])
    assert result.exit_code == 0, result.stdout
    [line] = [x for x in result.stdout.splitlines() if x.startswith("set pair ")]
    assert line.endswith(": 2 queued")


def test_a_set_state_line_counts_finished_out_of_all_and_names_a_non_minimum():
    from qchem_workbench.cli.job_cmds import set_state_text
    counts = {"queued": 0, "submitted": 0, "running": 0, "finished": 2, "failed": 1,
              "cancelled": 0}
    assert set_state_text({"job_count": 3, "state_counts": counts, "not_minimum": 1}) == (
        "2 of 3 finished, 1 failed, 1 not a minimum")


def test_submit_sends_each_xyz_file_under_the_path_written_in_the_input(cli_client, tmp_path):
    (tmp_path / "geoms").mkdir()
    (tmp_path / "geoms" / "water.xyz").write_text(
        "3\nwater\nO 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\nH 0.0 -0.7572 -0.4692\n",
        encoding="utf-8")
    path = tmp_path / "job.toml"
    path.write_text('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    '[[molecule]]\nname = "water"\nxyz_file = "geoms/water.xyz"\n',
                    encoding="utf-8")
    code, body = _invoke("submit", str(path), "--project", "Test")
    assert code == 0, body
    assert [j["name"] for j in body["jobs"]] == ["water"]


def test_an_xyz_file_named_with_a_backslash_exits_2_before_reaching_the_service(tmp_path):
    (tmp_path / "geoms").mkdir()
    (tmp_path / "geoms" / "water.xyz").write_text("3\nw\nO 0 0 0\nH 0 0 1\nH 0 1 0\n",
                                                  encoding="utf-8")
    path = tmp_path / "job.toml"
    path.write_text('[calculation]\ntask = "single-point"\n[[molecule]]\nname = "water"\n'
                    "xyz_file = 'geoms\\water.xyz'\n", encoding="utf-8")  # a TOML literal string
    code, body = _invoke("submit", str(path), "--project", "Test")
    assert code == 2
    assert 'xyz_file "geoms\\water.xyz" must be a relative path' in body["error"]


def test_an_xyz_file_outside_the_input_folder_exits_2(tmp_path):
    (tmp_path / "w.xyz").write_text("3\nw\nO 0 0 0\nH 0 0 1\nH 0 1 0\n", encoding="utf-8")
    (tmp_path / "in").mkdir()
    path = tmp_path / "in" / "job.toml"
    path.write_text('[calculation]\ntask = "single-point"\n[[molecule]]\nname = "water"\n'
                    'xyz_file = "../w.xyz"\n', encoding="utf-8")
    code, body = _invoke("submit", str(path), "--project", "Test")
    assert code == 2 and 'xyz_file "../w.xyz" must be a relative path' in body["error"]


def test_submit_with_both_project_and_out_exits_2(tmp_path):
    code, body = _invoke("submit", str(_input(tmp_path)), "--project", "Test", "--out",
                         str(tmp_path / "r"))
    assert code == 2 and body["error"] == "give --project or --out, not both"


def test_submit_to_a_new_folder_whose_name_is_taken_names_the_project_after_its_parent_too(
        cli_client, tmp_path):
    (tmp_path / "elsewhere").mkdir()
    folder = tmp_path / "elsewhere" / "test"
    code, body = _invoke("submit", str(_input(tmp_path)), "--out", str(folder))
    assert code == 0, body
    code, projects = _invoke("project", "list")
    assert sorted(p["name"] for p in projects["projects"]) == ["Test", "elsewhere-test"]


def test_submit_to_a_registered_folder_reuses_its_project(cli_client, tmp_path):
    folder = cli_client.ctx.storage.project_path(cli_client.project_id)
    body = _invoke("submit", str(_input(tmp_path)), "--out", str(folder))[1]
    assert body["jobs"][0]["project_id"] == cli_client.project_id


def test_the_job_line_marks_a_finished_job_that_is_not_a_minimum():
    from qchem_workbench.cli.job_cmds import job_line

    job = {"job_id": "job-1", "state": "finished", "name": "ammonia", "task": "opt-freq",
           "method": "r2scan-3c", "target": "local", "outcome": "completed", "failure": None,
           "holds": [], "late_start": None, "confirmed_current": True,
           "is_minimum": False, "imaginary_count": 1}
    assert job_line(job) == ("job-1  finished   ammonia  (opt-freq, r2scan-3c, target local)"
                             "  NOT A MINIMUM: 1 imaginary frequency")
    assert job_line({**job, "imaginary_count": 0}) == (
        "job-1  finished   ammonia  (opt-freq, r2scan-3c, target local)  NOT A MINIMUM")
    assert job_line({**job, "is_minimum": True, "imaginary_count": 0}) == (
        "job-1  finished   ammonia  (opt-freq, r2scan-3c, target local)")


def test_the_job_line_of_a_job_whose_gpu_could_not_be_used_says_it_stopped_before_the_calculation():
    from qchem_workbench.cli.job_cmds import job_line

    job = {"job_id": "job-1", "state": "finished", "name": "P27", "task": "single-point",
           "method": "b3lyp-d3bj", "target": "local", "outcome": "failed",
           "outcome_reason": "gpu_unavailable", "failure": None, "holds": [],
           "late_start": None, "confirmed_current": True, "is_minimum": None,
           "imaginary_count": None}
    assert job_line(job) == (
        "job-1  finished   P27  (single-point, b3lyp-d3bj, target local)  the job stopped "
        "before the calculation started, because the GPU could not be used; running it again "
        "usually works")
    assert job_line({**job, "outcome_reason": "scf_not_converged"}) == (
        "job-1  finished   P27  (single-point, b3lyp-d3bj, target local)  calculation failed")


def test_the_job_line_of_a_running_job_shows_its_latest_progress_and_when_it_was_reported():
    from qchem_workbench.cli.job_cmds import job_line

    job = {"job_id": "job-1", "state": "running", "name": "water", "task": "opt",
           "method": "hf", "target": "local", "outcome": None, "failure": None,
           "holds": [], "late_start": None, "confirmed_current": True,
           "progress": {"summary": "optimisation step 3: energy -75.9613 hartree, down "
                                   "4.6e-4; max gradient 9.5e-3",
                        "at": "2026-11-26T12:02:10Z"}}
    assert job_line(job) == (
        "job-1  running    water  (opt, hf, target local)\n"
        "    progress: optimisation step 3: energy -75.9613 hartree, down 4.6e-4; max "
        "gradient 9.5e-3 (reported 2026-11-26T12:02:10Z)")


def test_the_job_line_says_whether_an_unconfirmed_state_is_being_checked_or_unreachable():
    from qchem_workbench.cli.job_cmds import job_line

    job = {"job_id": "job-1", "state": "queued", "name": "water", "task": "opt-freq",
           "method": "r2scan-3c", "target": "local", "outcome": None, "failure": None,
           "holds": [], "late_start": None, "confirmed_current": False,
           "confirmation": "checking", "last_confirmed_at": "2026-11-25T21:31:00Z"}
    assert job_line(job).splitlines()[1] == (
        "    last confirmed 2026-11-25T21:31:00Z; checking target local now")
    assert job_line({**job, "confirmation": "target_unreachable"}).splitlines()[1] == (
        "    last confirmed 2026-11-25T21:31:00Z; target local cannot be reached")


def _isomer_set(cli_client, completed_result, tmp_path):
    from helpers import finished_isomer_set

    molecules = "".join(f'[[molecule]]\nname = "{n}"\nsmiles = "{s}"\n' for n, s in (
        ("acetaldehyde", "CC=O"), ("vinyl alcohol", "C=CO"), ("oxirane", "C1CO1")))
    path = tmp_path / "isomers.toml"
    path.write_text('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
                    'device = "cpu"\n' + molecules, encoding="utf-8")
    code, body = _invoke("submit", str(path), "--project", "Test")
    assert code == 0, body
    finished_isomer_set(cli_client, completed_result, body["jobs"])
    return body["set_id"]


def test_sets_show_prints_the_ranking_with_its_gas_phase_label(cli_client, completed_result,
                                                               tmp_path):
    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    result = runner.invoke(cli.app, ["sets", "show", set_id])
    assert result.exit_code == 0, result.stdout
    assert "Acetaldehyde is lowest in G" in result.stdout
    assert "All results are gas-phase values." in result.stdout


def test_sets_show_prints_vinyl_alcohol_second_42_01_kj_per_mol_above(cli_client, completed_result,
                                                                     tmp_path):
    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    lines = runner.invoke(cli.app, ["sets", "show", set_id]).stdout.splitlines()
    [row] = [x.split() for x in lines if x.startswith("  2    vinyl alcohol")]
    assert row[:5] == ["2", "vinyl", "alcohol", "42.01", "40.70"]


def test_sets_show_in_kcal_per_mol_prints_the_sentence_and_table_in_kcal_per_mol(
        cli_client, completed_result, tmp_path):
    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    out = runner.invoke(cli.app, ["sets", "show", set_id, "--unit", "kcal/mol"]).stdout
    assert "vinyl alcohol is 10.04 kcal/mol higher" in out
    assert "Relative energies in kcal/mol." in out


def test_sets_show_json_carries_the_comparison(cli_client, completed_result, tmp_path):
    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    code, body = _invoke("sets", "show", set_id)
    assert (code, body["comparison"]["groups"][0]["lowest"]) == (0, "acetaldehyde")


def test_a_population_below_a_twentieth_of_a_percent_prints_as_below_0_1_percent():
    from qchem_workbench.cli.job_cmds import population_text
    assert [population_text(p) for p in (0.999999956, 4.37e-8, None)] == ["100.0%", "<0.1%", ""]


def test_sets_match_with_peaks_ranks_acetaldehyde_first(cli_client, completed_result, tmp_path):
    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    code, body = _invoke("sets", "match", set_id, "--peaks", "1748")
    assert (code, body["schema"], body["rows"][0]["name"]) == (
        0, "qcw.spectrum-match.v1", "acetaldehyde")


def test_sets_match_reads_a_two_column_transmittance_file(cli_client, completed_result, tmp_path):
    from qchem_workbench.core.spectrum_match import predicted_curve

    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    x = [400.0 + 4 * i for i in range(901)]
    rows = [f"{a},{100 - b}" for a, b in zip(x, predicted_curve([(870.0, 80.0)], 1.0, 10.0, x),
                                              strict=True)]
    path = tmp_path / "measured.csv"
    path.write_text("wavenumber,%T\n" + "\n".join(rows), encoding="utf-8")
    code, body = _invoke("sets", "match", set_id, "--spectrum", str(path))
    assert (code, body["rows"][0]["name"]) == (0, "oxirane")


def test_sets_match_prints_the_note_that_a_score_does_not_prove_a_structure(
        cli_client, completed_result, tmp_path):
    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    result = runner.invoke(cli.app, ["sets", "match", set_id, "--peaks", "1748"])
    assert result.exit_code == 0 and "does not prove the structure" in result.stdout


def test_sets_match_without_a_spectrum_or_peaks_exits_2(cli_client):
    code, body = _invoke("sets", "match", "set-1")
    assert (code, body["error"]) == (2, "give exactly one of --spectrum and --peaks")


def test_sets_match_reads_a_jcamp_dx_file_and_ranks_oxirane_first(cli_client, completed_result,
                                                                  tmp_path):
    from qchem_workbench.core.spectrum_match import predicted_curve

    set_id = _isomer_set(cli_client, completed_result, tmp_path)
    x = [400.0 + 4 * i for i in range(901)]
    y = predicted_curve([(870.0, 80.0)], 1.0, 10.0, x)
    table = [f"{x[i]:g} " + " ".join(f"{v:.6f}" for v in y[i:i + 10]) for i in range(0, 901, 10)]
    path = tmp_path / "measured.jdx"
    path.write_text("\n".join(["##TITLE=film", "##JCAMP-DX=4.24", "##XUNITS=1/CM",
                               "##YUNITS=ABSORBANCE", "##FIRSTX=400", "##LASTX=4000",
                               "##NPOINTS=901", "##XYDATA=(X++(Y..Y))", *table, "##END="]),
                    encoding="utf-8")
    code, body = _invoke("sets", "match", set_id, "--spectrum", str(path))
    assert (code, body["kind"], body["rows"][0]["name"]) == (0, "trace", "oxirane")


def test_sets_match_refuses_a_spectrum_of_more_than_100000_points_before_sending_it(tmp_path):
    path = tmp_path / "huge.csv"
    path.write_text("\n".join(f"{400 + i * 0.01:.2f},1" for i in range(100_001)), encoding="utf-8")
    code, body = _invoke("sets", "match", "set-1", "--spectrum", str(path))
    assert code == 2 and body["error"].endswith(
        "has 100001 points; the comparison reads at most 100000, so thin the spectrum or cut it "
        "to 400-4000 cm-1 first")


def test_jobs_export_writes_the_jobs_zip_for_a_paper(cli_env, tmp_path):
    import zipfile
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    out = tmp_path / "water.zip"
    code, body = _invoke("jobs", "export", job_id, "--out", str(out))
    assert code == 0, body
    assert (body["schema"], body["job_id"], body["files"]) == ("qcw.paper.v1", job_id, 7)
    assert sorted(zipfile.ZipFile(out).namelist()) == [
        "METHODS.md", "README.txt", "water-1-frequencies.csv", "water-1-opt-freq.py",
        "water-1-result.json", "water-1-summary.txt", "water-1.xyz"]


def test_sets_export_writes_one_methods_paragraph_for_the_set(cli_env, tmp_path):
    import zipfile
    jobs = _submit(tmp_path, "--set-name", "Waters", n=2)["jobs"]
    _invoke("jobs", "wait", *[j["job_id"] for j in jobs], "--timeout", "30")
    out = tmp_path / "waters.zip"
    code, body = _invoke("sets", "export", jobs[0]["set_id"], "--out", str(out))
    assert code == 0, body
    methods = zipfile.ZipFile(out).read("METHODS.md").decode()
    assert "Calculations on the two molecules water-1 and water-2 used" in methods


def test_a_run_entry_of_a_failed_uv_vis_step_carries_its_summary_with_the_kept_flag():
    from qchem_workbench.cli.job_cmds import run_entry

    summary = {"status": "failed", "energy_hartree": -76.0266327, "ground_state_kept": True,
               "failure": {"reason": "excited_states_not_converged", "message": "m"}}

    class Client:
        def get(self, path, **params):
            return {"summary": summary}

    job = {"job_id": "j-1", "name": "water", "bundle_dir": "/jobs/j-1", "state": "finished",
           "provisional_defaults": []}
    entry = run_entry(Client(), job)
    assert (entry["status"], entry["ground_state_kept"], entry["energy_hartree"]) == (
        "failed", True, -76.0266327)


def test_a_run_entry_of_a_job_that_never_ran_keeps_no_ground_state():
    from qchem_workbench.cli.job_cmds import run_entry

    job = {"job_id": "j-1", "name": "water", "bundle_dir": "/jobs/j-1", "state": "cancelled",
           "provisional_defaults": []}
    assert run_entry(None, job)["ground_state_kept"] is False


# UV-Vis ------------------------------------------------------------------------------------------

@pytest.fixture
def uv_cli_env(cli_env, uv_result_cam):
    """cli_env whose jobs finish with ten UV-Vis singlet states (uv_result_cam)."""
    cli_env.executor.on_submit = lambda job_id: cli_env.executor.finish(job_id, uv_result_cam)
    return cli_env


def _finished(tmp_path) -> str:
    job_id = _submit(tmp_path)["jobs"][0]["job_id"]
    _invoke("jobs", "wait", job_id, "--timeout", "30")
    return job_id


def test_jobs_spectrum_prints_the_uv_vis_csv_with_its_column_line_fourth(uv_cli_env, tmp_path):
    job_id = _finished(tmp_path)
    out = runner.invoke(cli.app, ["jobs", "spectrum", job_id, "--kind", "uv-vis",
                                  "--format", "csv"])
    assert out.exit_code == 0, out.output
    assert out.stdout.splitlines()[3] == "wavelength_nm,energy_ev,epsilon_l_per_mol_cm"


def test_jobs_spectrum_writes_the_jcamp_file_named_by_out(uv_cli_env, tmp_path):
    job_id = _finished(tmp_path)
    target = tmp_path / "water.jdx"
    code, body = _invoke("jobs", "spectrum", job_id, "--kind", "uv-vis", "--format", "jcamp",
                         "--out", str(target))
    text = target.read_text(encoding="utf-8")
    assert (code, body["schema"], body["bytes"], body["text"]) == (
        0, "qcw.spectrum.v1", len(text.encode("utf-8")), None)
    assert "##XUNITS=NANOMETERS" in text


def test_jobs_spectrum_of_a_job_without_excited_states_exits_with_the_reason(cli_env, tmp_path):
    job_id = _finished(tmp_path)
    target = tmp_path / "none.csv"
    code, body = _invoke("jobs", "spectrum", job_id, "--kind", "uv-vis", "--out", str(target))
    assert (code, body["error"]) == (
        2, "water-1 has no UV-Vis spectrum: it has no computed excited states")
    assert not target.exists() and not (tmp_path / "none.csv.part").exists()


def test_jobs_uv_vis_bands_saves_a_band_that_reads_back_through_the_api(uv_cli_env, tmp_path):
    job_id = _finished(tmp_path)
    code, body = _invoke("jobs", "uv-vis-bands", job_id, "--set", "254 12000 benzenoid",
                         "--set", "205", "--shift", "-0.1")
    assert (code, body["schema"]) == (0, "qcw.uv-vis-annotations.v1")
    saved = uv_cli_env.client.get(f"/api/v1/jobs/{job_id}/uv-vis-annotations",
                                  headers=uv_cli_env.auth()).json()
    assert (saved["bands"], saved["shift_ev"], saved["fwhm_ev"]) == (
        [{"wavelength_nm": 254.0, "epsilon": 12000.0, "label": "benzenoid"},
         {"wavelength_nm": 205.0, "epsilon": None, "label": ""}], -0.1, 0.3)


def test_jobs_uv_vis_bands_clear_removes_the_bands_and_keeps_the_width(uv_cli_env, tmp_path):
    job_id = _finished(tmp_path)
    _invoke("jobs", "uv-vis-bands", job_id, "--set", "254", "--fwhm", "0.4")
    code, body = _invoke("jobs", "uv-vis-bands", job_id, "--clear")
    assert (code, body["annotations"]["bands"], body["annotations"]["fwhm_ev"]) == (0, [], 0.4)


def test_jobs_uv_vis_bands_refuses_a_width_of_zero_before_reaching_the_service(cli_client):
    code, body = _invoke("jobs", "uv-vis-bands", "job-1", "--fwhm", "0")
    assert (code, body["error"]) == (
        2, "--fwhm 0: the broadening width must be between 0.01 and 2 eV; 0 eV was given")


def test_jobs_uv_vis_bands_lists_each_band_with_the_state_it_pairs_with(uv_cli_env, tmp_path):
    job_id = _finished(tmp_path)
    runner.invoke(cli.app, ["jobs", "uv-vis-bands", job_id, "--set", "310 benzenoid"])
    out = runner.invoke(cli.app, ["jobs", "uv-vis-bands", job_id]).stdout
    assert "  310 benzenoid  (state 1, +0.00 eV, 0 nm)" in out.splitlines()


def test_jobs_result_prints_a_uv_vis_section_with_one_line_per_state(uv_cli_env, tmp_path):
    job_id = _finished(tmp_path)
    lines = runner.invoke(cli.app, ["jobs", "result", job_id]).stdout.splitlines()
    first = next(i for i, line in enumerate(lines) if line.startswith("  UV-Vis: "))
    assert lines[first].startswith("  UV-Vis: CAM-B3LYP/def2-TZVP, gas phase, 10 states")
    assert lines[first + 1] == ("    state  1    310.0 nm    4.000 eV  f = 0.1000  "
                                "HOMO → LUMO (0.97)")
    assert len([line for line in lines if line.startswith("    state ")]) == 10


def test_jobs_uv_vis_bands_refuses_an_overflowing_epsilon_with_a_message(cli_client):
    code, body = _invoke("jobs", "uv-vis-bands", "job-1", "--set", "254 log e 400")
    assert (code, body["error"]) == (2, '--set: line 1: "254 log e 400" has a molar absorption '
                                        "coefficient too large to use")


def test_jobs_show_text_names_the_uv_vis_step_after_the_ground_state_method(cli_client, tmp_path):
    path = tmp_path / "uv.toml"
    path.write_text(_input(tmp_path).read_text(encoding="utf-8").replace(
        "\n[[molecule]]", '\n[calculation.uv_vis]\nspin = "both"\n\n[[molecule]]', 1),
        encoding="utf-8")
    code, body = _invoke("submit", str(path), "--project", "Test")
    assert code == 0, body
    job_id = body["jobs"][0]["job_id"]
    result = runner.invoke(cli.app, ["jobs", "show", job_id])
    assert ("(single-point, hf; then UV-Vis, 10 singlet and triplet states, "
            "CAM-B3LYP/def2-TZVP, target ") in result.stdout
