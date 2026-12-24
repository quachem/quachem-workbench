"""The runner runs a script job as a child process (runner/script.py). The tests run small
Python scripts on Linux with the image variables set, so they need no PySCF; Windows skips
them because the runner runs only inside the engine image."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from helpers import NO_GPU_PROBE, SCRIPT_IMAGE, SCRIPT_SHA, script_bundle

from qchem_workbench.core.result import EngineMemory
from qchem_workbench.core.script_result import read_job_result
from qchem_workbench.runner import script as runner_script
from qchem_workbench.runner.script import (
    read_report,
    run_script_bundle,
    script_environment,
)

pytestmark = pytest.mark.skipif(sys.platform == "win32",
                                reason="the runner runs on Linux inside the engine image")


def run(tmp_path, text, *, minutes=1, molecule=None, clock=None, device="cpu"):
    bundle = script_bundle(tmp_path, text, minutes=minutes, molecule=molecule, device=device)
    code = run_script_bundle(bundle, SCRIPT_IMAGE, tmp_path,
                             **({"clock": clock} if clock else {}))
    return code, read_job_result(tmp_path / "output" / "result.json")


def alive(pid: int, wait: float = 5.0) -> bool:
    """Whether the process is still running (a zombie counts as ended), allowing `wait`
    seconds for a kill to take effect."""
    deadline = time.monotonic() + wait
    while True:
        try:
            state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            return False
        if state in ("Z", "X"):
            return False
        if time.monotonic() > deadline:
            return True
        time.sleep(0.05)


def when_file_exists(path: Path):
    """A clock that reads 0 until `path` exists and then 61 seconds, so a one-minute time limit
    passes only after the script has written `path`."""
    return lambda: 61.0 if path.exists() else 0.0


# A child that ignores SIGTERM, leaves the script's session and writes its process ID.
STUBBORN_CHILD = (
    "import os, signal, subprocess, sys\n"
    "child = (\"import os, signal, time\\n\"\n"
    "         \"signal.signal(signal.SIGTERM, signal.SIG_IGN)\\n\"\n"
    "         \"{setsid}\"\n"
    "         \"open('child.tmp', 'w').write(str(os.getpid()))\\n\"\n"
    "         \"os.rename('child.tmp', 'child.pid')\\n\"\n"
    "         \"time.sleep(600)\\n\")\n"
    "subprocess.Popen([sys.executable, '-c', child])\n"
)


def stubborn_child(*, leave_session: bool) -> str:
    return STUBBORN_CHILD.replace("{setsid}", "os.setsid()\\n" if leave_session else "")


def test_a_script_that_exits_0_completes_and_its_files_are_listed(tmp_path):
    code, result = run(tmp_path, "open('out.txt','w').write('abc')\n")
    assert (code, result.status, result.exit_code) == (0, "completed", 0)
    assert [(f.path, f.bytes) for f in result.files] == [("out.txt", 3)]
    assert result.files[0].sha256 == ("ba7816bf8f01cfea414140de5dae2223"
                                      "b00361a396177a9cb410ff61f20015ad")


def test_files_in_subfolders_are_listed_by_their_relative_path_in_order(tmp_path):
    code, result = run(tmp_path, ("import os\nos.makedirs('b/c')\nopen('b/c/x.txt','w')\n"
                                  "open('a.txt','w').write('1')\n"))
    assert [(f.path, f.bytes) for f in result.files] == [("a.txt", 1), ("b/c/x.txt", 0)]


def test_a_script_that_raises_fails_with_its_exit_code_and_the_end_of_its_log(tmp_path):
    code, result = run(tmp_path, "print('before')\nraise SystemExit(3)\n")
    assert (code, result.failure.reason, result.exit_code) == (2, "script_exited_with_error", 3)
    assert result.failure.exit_code == 3
    assert result.failure.log_tail[-1] == "before"


def test_the_log_tail_keeps_the_last_20_lines_each_cut_to_300_characters(tmp_path):
    code, result = run(tmp_path, ("for i in range(30):\n    print(str(i) + 'x' * 400)\n"
                                  "raise SystemExit(1)\n"))
    tail = result.failure.log_tail
    assert len(tail) == 20 and tail[0].startswith("10x") and tail[-1].startswith("29x")
    assert {len(line) for line in tail} == {300}


def test_a_script_past_its_time_limit_is_stopped_and_the_reason_recorded(tmp_path):
    ticks = iter([0.0] + [61.0] * 100)
    code, result = run(tmp_path, "import time\ntime.sleep(30)\n", minutes=1,
                       clock=lambda: next(ticks))
    assert (code, result.status, result.failure.reason) == (2, "failed", "script_time_limit")
    assert "1 minute" in result.failure.message


def test_the_time_limit_stops_a_child_that_ignores_sigterm_by_killing_the_process_group(
        tmp_path):
    files = tmp_path / "output" / "files"
    text = stubborn_child(leave_session=False) + "import time\ntime.sleep(600)\n"
    code, result = run(tmp_path, text, clock=when_file_exists(files / "child.pid"))
    assert result.failure.reason == "script_time_limit"
    assert not alive(int((files / "child.pid").read_text()))


def test_the_time_limit_stops_a_child_that_left_the_scripts_session(tmp_path):
    files = tmp_path / "output" / "files"
    text = stubborn_child(leave_session=True) + "import time\ntime.sleep(600)\n"
    code, result = run(tmp_path, text, clock=when_file_exists(files / "child.pid"))
    assert result.failure.reason == "script_time_limit"
    assert not alive(int((files / "child.pid").read_text()))


def test_a_script_that_ignores_sigterm_is_killed_after_the_grace_period(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_script, "STOP_GRACE_SECONDS", 1)
    files = tmp_path / "output" / "files"
    text = ("import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            "open('started', 'w')\ntime.sleep(600)\n")
    started = time.monotonic()
    code, result = run(tmp_path, text, clock=when_file_exists(files / "started"))
    assert result.failure.reason == "script_time_limit"
    assert time.monotonic() - started < 30


def test_processes_the_script_leaves_running_are_stopped_when_it_exits(tmp_path):
    files = tmp_path / "output" / "files"
    text = (stubborn_child(leave_session=True)
            + "import os, time\nwhile not os.path.exists('child.pid'):\n    time.sleep(0.05)\n")
    code, result = run(tmp_path, text)
    assert result.status == "completed"
    assert not alive(int((files / "child.pid").read_text()))


def test_a_cancel_stops_the_script_and_its_children_and_writes_no_result(tmp_path):
    bundle_dir = tmp_path / "job"
    files = bundle_dir / "output" / "files"
    script_bundle(bundle_dir, stubborn_child(leave_session=True)
                  + "import os, time\nopen('script.pid','w').write(str(os.getpid()))\n"
                    "time.sleep(600)\n")
    env = dict(os.environ, QCW_IMAGE_REFERENCE=SCRIPT_IMAGE.reference,
               QCW_IMAGE_DIGEST=SCRIPT_IMAGE.digest)
    runner = subprocess.Popen([sys.executable, "-m", "qchem_workbench.runner", str(bundle_dir)],
                              env=env)
    try:
        deadline = time.monotonic() + 60
        while not ((files / "child.pid").exists() and (files / "script.pid").exists()):
            assert runner.poll() is None and time.monotonic() < deadline
            time.sleep(0.05)
        runner.send_signal(signal.SIGTERM)
        assert runner.wait(timeout=60) == 1
    finally:
        runner.kill()
    assert not (bundle_dir / "output" / "result.json").exists()
    assert not alive(int((files / "script.pid").read_text()))
    assert not alive(int((files / "child.pid").read_text()))
    assert "cancel" in (bundle_dir / "output" / "engine.log").read_text()


def test_reported_values_are_read_and_a_bad_line_becomes_a_warning(tmp_path):
    code, result = run(tmp_path, (
        "import json, os\n"
        "f = open(os.environ['QCW_SCRIPT_REPORT'], 'a')\n"
        "f.write(json.dumps({'type':'energy','label':'E','energy_hartree':-1.5}) + '\\n')\n"
        "f.write('not json\\n')\n"))
    assert [e.energy_hartree for e in result.reported.energies] == [-1.5]
    assert result.warnings == ("line 2 of the script's report is not JSON; it was skipped",)


def test_values_reported_through_qcw_script_reach_the_result(tmp_path):
    code, result = run(tmp_path, (
        "import qcw_script\n"
        "qcw_script.report_energy(-76.0, label='SCF energy', method='HF/STO-3G')\n"
        "qcw_script.report_structure([('H', (0, 0, 0)), ('H', (0, 0, 0.74))], label='H2')\n"
        "qcw_script.report_value('gap', 0.5, unit='eV')\n"))
    assert [(e.label, e.energy_hartree, e.method) for e in result.reported.energies] == [
        ("SCF energy", -76.0, "HF/STO-3G")]
    assert [(s.label, s.elements) for s in result.reported.structures] == [("H2", ("H", "H"))]
    assert [(v.label, v.value, v.unit) for v in result.reported.values] == [("gap", 0.5, "eV")]
    assert result.warnings == ()


def _report(tmp_path, lines) -> Path:
    path = tmp_path / "script-report.jsonl"
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return path


def test_the_report_reader_reads_at_most_10000_lines(tmp_path):
    line = json.dumps({"type": "value", "label": "v", "value": 1})
    reported, warnings = read_report(_report(tmp_path, [line] * 10_005))
    assert len(reported.values) == 10_000
    assert warnings == ("the script's report has more than 10000 lines; the lines after "
                        "line 10000 were not read",)


def test_the_report_reader_keeps_at_most_100_structures(tmp_path):
    line = json.dumps({"type": "structure", "label": "s", "elements": ["He"],
                       "coordinates_angstrom": [[0, 0, 0]]})
    reported, warnings = read_report(_report(tmp_path, [line] * 101))
    assert len(reported.structures) == 100
    assert warnings == ("line 101 of the script's report is a structure beyond the first "
                        "100; it was skipped",)


def test_a_report_line_with_a_non_finite_number_is_skipped(tmp_path):
    reported, warnings = read_report(_report(tmp_path, [
        '{"type": "energy", "label": "E", "energy_hartree": 1e400}',
        '{"type": "energy", "label": "E", "energy_hartree": NaN}']))
    assert reported.energies == ()
    assert warnings == (
        "line 1 of the script's report holds a number that is not finite; it was skipped",
        "line 2 of the script's report is not JSON; it was skipped")


def test_a_report_line_of_an_unknown_type_or_with_bad_fields_is_skipped(tmp_path):
    reported, warnings = read_report(_report(tmp_path, [
        '{"type": "spectrum"}', '{"type": "energy", "label": ""}']))
    assert reported == type(reported)()
    assert warnings[0] == "line 1 of the script's report has no known type; it was skipped"
    assert warnings[1].startswith("line 2 of the script's report is not a valid energy:")


def test_a_report_line_longer_than_the_line_limit_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_script, "REPORT_LINE_MAX_BYTES", 100)
    ok = json.dumps({"type": "value", "label": "v", "value": 1})
    reported, warnings = read_report(_report(tmp_path, [
        json.dumps({"type": "value", "label": "v", "value": "x" * 200}), ok]))
    assert [v.value for v in reported.values] == [1]
    assert warnings == ("line 1 of the script's report is longer than 100 bytes; it was "
                        "skipped",)


def test_a_report_that_is_a_symbolic_link_is_not_read(tmp_path):
    target = _report(tmp_path, [json.dumps({"type": "value", "label": "v", "value": 1})])
    link = tmp_path / "link.jsonl"
    link.symlink_to(target)
    reported, warnings = read_report(link)
    assert reported.values == ()
    assert warnings == ("the script's report is not a regular file; it was not read",)


def test_a_script_that_writes_result_json_fails_as_a_reserved_file(tmp_path):
    code, result = run(tmp_path, "open('../result.json','w').write('{}')\n")
    assert (code, result.failure.reason) == (2, "script_wrote_reserved_file")
    assert "output/result.json" in result.failure.message


def test_a_script_that_replaces_its_progress_file_with_a_link_fails_and_the_link_is_removed(
        tmp_path):
    code, result = run(tmp_path, ("import os\nos.remove('../progress.jsonl')\n"
                                  "os.symlink('/etc/passwd', '../progress.jsonl')\n"))
    assert result.failure.reason == "script_wrote_reserved_file"
    assert not os.path.lexists(tmp_path / "output" / "progress.jsonl")


def test_a_script_that_replaces_its_files_folder_fails_as_a_reserved_file(tmp_path):
    code, result = run(tmp_path, ("import os\nos.chdir('..')\nos.rename('files', 'old')\n"
                                  "os.symlink('/etc', 'files')\n"))
    assert result.failure.reason == "script_wrote_reserved_file"
    assert result.files == ()


def test_appending_to_the_progress_file_through_qcw_script_is_allowed(tmp_path):
    code, result = run(tmp_path, "import qcw_script\nqcw_script.progress('step 1')\n")
    assert result.status == "completed"
    lines = (tmp_path / "output" / "progress.jsonl").read_text().splitlines()
    assert [json.loads(line)["stage"] for line in lines] == ["script", "script"]


def test_links_in_the_files_folder_are_never_followed_or_listed(tmp_path):
    code, result = run(tmp_path, ("import os\nopen('real.txt','w').write('x')\n"
                                  "os.symlink('/etc/passwd', 'passwd')\n"
                                  "os.symlink('/etc', 'etc')\n"))
    assert [f.path for f in result.files] == ["real.txt"]
    assert result.warnings == (
        "output/files/etc is a symbolic link; it was not listed",
        "output/files/passwd is a symbolic link; it was not listed")


def test_the_script_runs_in_output_files_with_the_documented_environment(tmp_path, monkeypatch):
    # The job's memory as the runner reads it in the engine image; a macOS host has no cgroup.
    monkeypatch.setattr(runner_script, "job_engine_memory",
                        lambda: EngineMemory(max_memory_mb=3000, limit_mb=4000, source="slurm"))
    code, result = run(tmp_path, (
        "import os\nprint(os.getcwd().endswith('output/files'), os.environ['HOME'],\n"
        "      os.environ['CUPY_CACHE_DIR'], os.environ['PYSCF_MAX_MEMORY'])\n"))
    assert (tmp_path / "output" / "script.log").read_text() == "True /tmp /tmp/qcw-cupy 3000\n"


def test_the_script_reads_its_structure_through_qcw_script(tmp_path, water):
    code, result = run(tmp_path, ("import qcw_script\ns = qcw_script.structure()\n"
                                  "print(s.elements, s.charge, s.multiplicity)\n"),
                       molecule=water)
    assert (tmp_path / "output" / "script.log").read_text() == "('O', 'H', 'H') 0 1\n"
    assert result.provenance.molecule_hash == water.content_hash


def test_the_provenance_records_the_script_hash_and_every_installed_package(tmp_path):
    code, result = run(tmp_path, "pass\n")
    assert result.provenance.script.sha256 == SCRIPT_SHA["pass\n"]
    assert (result.provenance.script.name, result.provenance.script.bytes) == ("run.py", 5)
    assert "pydantic" in result.provenance.python_packages
    assert list(result.provenance.python_packages) == sorted(result.provenance.python_packages)
    assert (result.provenance.time_limit_minutes, result.provenance.device,
            result.provenance.network) == (1, "cpu", "none")


def test_a_gpu_script_on_a_computer_without_a_gpu_is_refused_before_it_starts(tmp_path,
                                                                             monkeypatch):
    monkeypatch.setattr(runner_script, "probe_gpu_detailed", lambda: NO_GPU_PROBE)
    code, result = run(tmp_path, "open('ran','w')\n", device="gpu")
    assert (code, result.failure.reason, result.exit_code) == (2, "device_unavailable", None)
    assert result.provenance.device is None
    assert not (tmp_path / "output" / "files" / "ran").exists()


def test_a_bundle_whose_output_already_holds_a_result_is_refused(tmp_path):
    bundle = script_bundle(tmp_path, "open('ran','w')\n")
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "result.json").write_text("{}")
    assert run_script_bundle(bundle, SCRIPT_IMAGE, tmp_path) == 1
    assert not (tmp_path / "output" / "files" / "ran").exists()


def test_synchronous_mode_sets_cuda_launch_blocking_for_the_script():
    env = script_environment(Path("/bundle"), {}, memory_mb=1000, synchronous=True,
                             has_structure=False)
    assert (env["CUDA_LAUNCH_BLOCKING"], env["PYSCF_MAX_MEMORY"], env["QCW_SCRIPT_STRUCTURE"]) \
        == ("1", "1000", "")


def test_the_environment_names_the_report_progress_inputs_and_structure_paths():
    env = script_environment(Path("/bundle"), {"OMP_NUM_THREADS": "4"}, memory_mb=None,
                             synchronous=False, has_structure=True)
    assert env == {
        "OMP_NUM_THREADS": "4", "HOME": "/tmp", "CUPY_CACHE_DIR": "/tmp/qcw-cupy",
        "MPLBACKEND": "Agg", "QCW_SCRIPT_REPORT": "/bundle/output/script-report.jsonl",
        "QCW_SCRIPT_PROGRESS": "/bundle/output/progress.jsonl",
        "QCW_SCRIPT_INPUTS": "/bundle/inputs",
        "QCW_SCRIPT_STRUCTURE": "/bundle/structure/structure.xyz",
    }


# A script that writes result.json and then stops the runner: the runner removes any result it
# did not write itself, on every way out.

KILL_RUNNER = "import os, signal, time\nos.kill(os.getppid(), signal.SIGTERM)\ntime.sleep(600)\n"


def test_a_result_the_script_wrote_before_signalling_the_runner_is_removed(tmp_path):
    bundle = script_bundle(tmp_path, "open('../result.json','w').write('{}')\n" + KILL_RUNNER)
    assert run_script_bundle(bundle, SCRIPT_IMAGE, tmp_path) == 1
    assert not os.path.lexists(tmp_path / "output" / "result.json")


def test_a_result_link_the_script_made_before_signalling_the_runner_is_removed(tmp_path):
    bundle = script_bundle(tmp_path, "import os\nos.symlink('/etc/passwd', '../result.json')\n"
                           + KILL_RUNNER)
    assert run_script_bundle(bundle, SCRIPT_IMAGE, tmp_path) == 1
    assert not os.path.lexists(tmp_path / "output" / "result.json")


def test_a_result_the_script_wrote_is_removed_when_the_runner_fails_with_an_error(
        tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("the check broke")

    monkeypatch.setattr(runner_script, "_changed_reserved", broken)
    bundle = script_bundle(tmp_path, "open('../result.json','w').write('{}')\n")
    with pytest.raises(RuntimeError):
        run_script_bundle(bundle, SCRIPT_IMAGE, tmp_path)
    assert not os.path.lexists(tmp_path / "output" / "result.json")
