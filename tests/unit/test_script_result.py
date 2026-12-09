"""The result of a script job: its model, reading either kind of result file, and settling a
script job from its result."""

import os
import threading

import pytest
from helpers import script_result

from qchem_workbench.core.result import Result, read_result, write_result
from qchem_workbench.core.script_result import (
    OutputFile,
    ReportedStructure,
    ScriptFailure,
    read_job_result,
)


def test_a_preset_result_file_is_read_as_a_result(tmp_path, completed_result):
    write_result(tmp_path / "result.json", completed_result)
    assert type(read_job_result(tmp_path / "result.json")) is Result


def test_a_script_result_file_is_read_as_a_script_result(tmp_path):
    write_result(tmp_path / "result.json", script_result())
    found = read_job_result(tmp_path / "result.json")
    assert (found.kind, found.schema_version, found.reported.energies[0].energy_hartree) == (
        "script", 1, -76.0)


def test_a_result_file_of_an_unknown_kind_is_refused(tmp_path):
    (tmp_path / "result.json").write_text('{"kind": "spreadsheet"}')
    with pytest.raises(ValueError, match="kind is not known"):
        read_job_result(tmp_path / "result.json")


def test_a_completed_script_result_has_exit_code_0():
    with pytest.raises(ValueError, match="exit code 0"):
        script_result(status="completed", exit_code=1)


def test_a_failed_script_result_needs_its_failure():
    with pytest.raises(ValueError, match="failure"):
        script_result(status="failed", exit_code=1, failure=None)


def test_a_failed_script_result_keeps_its_exit_code_and_log_tail():
    failure = ScriptFailure(reason="script_exited_with_error", message="The script exited "
                            "with code 3.", exit_code=3, log_tail=("before",))
    result = script_result(status="failed", exit_code=3, failure=failure)
    assert (result.failure.exit_code, result.failure.log_tail) == (3, ("before",))


def test_a_reported_open_shell_iron_structure_is_kept_but_cannot_start_a_preset_job():
    s = ReportedStructure(label="x", elements=("Fe",), coordinates_angstrom=((0, 0, 0),),
                          charge=0, multiplicity=5)
    with pytest.raises(ValueError, match="open-shell"):
        s.molecule()


def test_a_reported_water_structure_becomes_a_molecule_named_by_its_label():
    s = ReportedStructure(label="optimised", elements=("O", "H", "H"),
                          coordinates_angstrom=((0, 0, 0.117), (0, 0.757, -0.467),
                                                (0, -0.757, -0.467)))
    molecule = s.molecule()
    assert (molecule.name, molecule.elements, molecule.multiplicity) == (
        "optimised", ("O", "H", "H"), 1)


def test_a_reported_label_over_120_characters_is_refused():
    with pytest.raises(ValueError, match="120"):
        ReportedStructure(label="x" * 121, elements=("H",), coordinates_angstrom=((0, 0, 0),))


@pytest.mark.parametrize("path", ["../job.json", "/etc/passwd", "a//b", "a\\b", "./x", ""])
def test_an_output_file_path_outside_the_files_folder_is_refused(path):
    with pytest.raises(ValueError, match="relative path"):
        OutputFile(path=path, bytes=0, sha256="0" * 64)


def test_an_output_file_in_a_subfolder_is_kept_with_its_relative_path():
    assert OutputFile(path="plots/scan 1.png", bytes=0, sha256="0" * 64).path == \
        "plots/scan 1.png"


def _finished_script_job(env, result):
    manager = env.manager()
    job = env.submit_script("run.py", "print(1)\n", manager=manager)
    env.tick(manager)
    env.tick(manager)
    env.executor.finish(job.spec.job_id, result)
    env.tick(manager)
    return manager, job.spec.job_id


def test_a_finished_script_job_records_no_minimum_marking(manager_env):
    manager, job_id = _finished_script_job(manager_env, script_result())
    status = manager_env.storage.status(job_id)
    assert (status.state, status.outcome, status.is_minimum, status.imaginary_count,
            status.result_id) == ("finished", "completed", None, None,
                                  "55555555-5555-4555-8555-555555555555")


def test_a_script_that_failed_finishes_its_job_with_the_outcome_failed(manager_env):
    failure = ScriptFailure(reason="script_time_limit", message="The script ran past its time "
                            "limit of 1440 minutes and was stopped.", exit_code=None)
    manager, job_id = _finished_script_job(
        manager_env, script_result(status="failed", exit_code=None, failure=failure))
    status = manager_env.storage.status(job_id)
    assert (status.state, status.outcome) == ("finished", "failed")


def test_a_cancelled_script_job_whose_script_had_finished_settles_from_its_result(manager_env):
    manager = manager_env.manager()
    job = manager_env.submit_script("run.py", "print(1)\n", manager=manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.clock.advance(hours=1)  # the cancel comes after the result's finished_at
    manager_env.executor.finish(job.spec.job_id, script_result())
    manager.cancel(job.spec.job_id, route="cli")
    manager_env.tick(manager)
    status = manager_env.storage.status(job.spec.job_id)
    assert (status.state, status.outcome) == ("finished", "completed")


def test_a_failed_script_job_is_shown_with_its_scripts_failure_reason(api_env):
    from conftest import script_request

    job = api_env.ctx.manager.submit(script_request(api_env.project_id, "run.py", "print(1)\n"))
    job_id = job[0].spec.job_id
    api_env.tick()
    failure = ScriptFailure(reason="script_exited_with_error", message="The script exited with "
                            "code 3.", exit_code=3, log_tail=("before",))
    api_env.executor.finish(job_id, script_result(status="failed", exit_code=3, failure=failure))
    api_env.tick()
    out = api_env.client.get(f"/api/v1/jobs/{job_id}", headers=api_env.auth()).json()
    assert (out["state"], out["outcome"], out["outcome_reason"], out["is_minimum"]) == (
        "finished", "failed", "script_exited_with_error", None)


# Reading a result file the script could have touched: never through a link, never a FIFO or
# other special file, never past the size limit, and never echoing the file's content.

SECRET = "SECRET-CONTENT-7f3a"


def _link_or_skip(target, link):
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("this account cannot create symbolic links")


def _in_thread(call, seconds=10):
    """call() in a thread; fails the test when it has not returned after `seconds`."""
    box = {}

    def run():
        try:
            box["value"] = call()
        except BaseException as exc:  # noqa: BLE001 - handed back to the test
            box["error"] = exc

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    assert not thread.is_alive(), "the read blocked"
    return box


@pytest.mark.parametrize("read", [read_job_result, read_result])
def test_a_result_file_reached_through_a_link_is_refused(tmp_path, read):
    (tmp_path / "secret.json").write_text(script_result().model_dump_json())
    _link_or_skip(tmp_path / "secret.json", tmp_path / "result.json")
    with pytest.raises(OSError, match="link"):
        read(tmp_path / "result.json")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFOs are POSIX only")
def test_a_result_file_that_is_a_fifo_is_refused_without_blocking(tmp_path):
    os.mkfifo(tmp_path / "result.json")
    box = _in_thread(lambda: read_job_result(tmp_path / "result.json"))
    assert isinstance(box.get("error"), OSError) and "regular file" in str(box["error"])


def test_a_result_file_over_the_size_limit_is_refused(tmp_path, monkeypatch):
    from qchem_workbench.core import safe_files

    monkeypatch.setattr(safe_files, "MAX_RESULT_BYTES", 100)
    write_result(tmp_path / "result.json", script_result())
    with pytest.raises(OSError, match="larger than"):
        read_job_result(tmp_path / "result.json")


@pytest.mark.parametrize("text", [
    "{\"job_id\": \"" + SECRET + "\", broken",  # not JSON
    "{\"kind\": \"" + SECRET + "\"}",  # an unknown kind
    "{\"kind\": \"script\", \"result_id\": [\"" + SECRET + "\"]}",  # a value of the wrong type
    "{\"kind\": \"script\", \"" + SECRET + "\": 1}",  # an unknown key
    "{\"provenance\": {\"engine_versions\": {\"" + SECRET + "\": 1}}}",  # a key in a dict field
    "\"" + SECRET + "\xff\"",  # not UTF-8 once encoded below
])
def test_a_result_file_that_cannot_be_read_is_described_without_its_content(tmp_path, text):
    data = text.encode("latin-1") if "\xff" in text else text.encode("utf-8")
    (tmp_path / "result.json").write_bytes(data)
    with pytest.raises(ValueError) as caught:
        read_job_result(tmp_path / "result.json")
    assert SECRET not in str(caught.value)


def test_a_validation_error_names_where_in_the_result_it_is(tmp_path):
    (tmp_path / "result.json").write_text("{\"kind\": \"script\", \"result_id\": [1]}")
    with pytest.raises(ValueError, match="result_id"):
        read_job_result(tmp_path / "result.json")


def test_a_script_jobs_result_is_not_accepted_when_its_runner_did_not_exit_0_or_2(
        manager_env):
    from qchem_workbench.executors.base import ExecutionState

    manager = manager_env.manager()
    job = manager_env.submit_script("run.py", "print(1)\n", manager=manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job.spec.job_id, script_result(), state=ExecutionState.FAILED)
    manager_env.tick(manager)
    status = manager_env.storage.status(job.spec.job_id)
    assert (status.state, status.failure.reason) == ("failed", "engine_crashed")
    assert "not accept" in status.failure.message


def test_a_cancelled_script_job_whose_runner_failed_is_cancelled_whatever_its_result_says(
        manager_env):
    from qchem_workbench.executors.base import ExecutionState

    manager = manager_env.manager()
    job = manager_env.submit_script("run.py", "print(1)\n", manager=manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.clock.advance(hours=1)
    manager_env.executor.finish(job.spec.job_id, script_result(), state=ExecutionState.FAILED)
    manager.cancel(job.spec.job_id, route="cli")
    manager_env.tick(manager)
    assert manager_env.storage.status(job.spec.job_id).state == "cancelled"


def test_a_preset_jobs_result_is_still_read_when_its_target_reports_a_failure(
        manager_env, completed_result):
    from qchem_workbench.executors.base import ExecutionState

    manager = manager_env.manager()
    job_id = manager.submit(manager_env.request())[0].spec.job_id
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.finish(job_id, completed_result, state=ExecutionState.FAILED)
    manager_env.tick(manager)
    assert manager_env.storage.status(job_id).state == "finished"


def test_an_unreadable_script_result_fails_the_job_without_its_content_in_the_message(
        manager_env):
    from qchem_workbench.executors.base import ExecutionState

    manager = manager_env.manager()
    job = manager_env.submit_script("run.py", "print(1)\n", manager=manager)
    manager_env.tick(manager)
    manager_env.tick(manager)
    bundle = manager_env.executor.bundles[job.spec.job_id]
    (bundle / "output").mkdir(exist_ok=True)
    (bundle / "output" / "result.json").write_text(
        "{\"kind\": \"script\", \"job_id\": [\"" + SECRET + "\"]}")
    manager_env.executor.finish(job.spec.job_id, state=ExecutionState.COMPLETED)
    manager_env.tick(manager)
    status = manager_env.storage.status(job.spec.job_id)
    assert status.failure.reason == "result_unreadable"
    assert SECRET not in status.failure.message
