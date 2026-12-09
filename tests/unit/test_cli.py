import json
import re
from pathlib import Path

import pytest
from helpers import EXAMPLE, CannedExecutor, runner

from qchem_workbench.cli import main as cli
from qchem_workbench.core.gpu import GpuProbe
from qchem_workbench.core.result import GpuInfo


@pytest.fixture
def fake(monkeypatch, completed_result):
    executor = CannedExecutor(completed_result)
    monkeypatch.setattr(cli, "make_executor", lambda image: executor)
    return executor


def _write_input(tmp_path, calculation: str) -> Path:
    path = tmp_path / "job.toml"
    path.write_text(
        f"[calculation]\n{calculation}\n[[molecule]]\nname = \"water\"\nxyz = \"\"\"\n3\nwater\n"
        "O 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\nH 0.0 -0.7572 -0.4692\n\"\"\"\n",
        encoding="utf-8")
    return path


def test_unknown_device_exits_2_with_a_json_error_under_json(tmp_path, fake):
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path),
                                     "--device", "tpu", "--json"])
    assert result.exit_code == 2 and fake.bundles == []
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and error["code"] == 2 and "tpu" in error["error"]


def test_missing_input_argument_exits_2_with_a_json_error_under_json(fake):
    result = runner.invoke(cli.app, ["run", "--json"])
    assert result.exit_code == 2
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and error["code"] == 2


def test_unknown_option_exits_2_with_a_json_error_under_json(fake):
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--bogus", "--json"])
    assert result.exit_code == 2
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and "--bogus" in error["error"]


def test_a_usage_error_without_json_keeps_the_normal_message_and_exits_2(fake):
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--bogus"])
    assert result.exit_code == 2 and "No such option" in result.output
    assert not result.stdout.lstrip().startswith("{")


def test_device_choices_are_the_resolvers_choices():
    from qchem_workbench.core.calculation import DEVICES, CalculationRequest
    assert [d.value for d in cli.DeviceChoice] == list(DEVICES) == ["auto", "cpu", "gpu"]
    for d in DEVICES:
        assert CalculationRequest(task="opt", device=d).device == d


def test_missing_input_exits_2_with_a_json_error(tmp_path, fake):
    result = runner.invoke(cli.app, ["run", str(tmp_path / "nope.toml"), "--json"])
    assert result.exit_code == 2
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and "not found" in error["error"]


def test_a_misspelled_field_exits_2_and_names_the_file_and_field(tmp_path, fake):
    path = _write_input(tmp_path, 'task = "opt"\nbasiss = "def2-svp"')
    result = runner.invoke(cli.app, ["run", str(path), "--json"])
    assert result.exit_code == 2
    message = json.loads(result.stdout)["error"]
    assert str(path) in message and "calculation.basiss" in message


def test_a_setting_that_contradicts_the_method_exits_2_and_names_the_file(tmp_path, fake):
    path = _write_input(tmp_path, 'task = "opt"\nmethod = "r2scan-3c"\nbasis = "def2-svp"')
    result = runner.invoke(cli.app, ["run", str(path), "--json"])
    assert result.exit_code == 2
    message = json.loads(result.stdout)["error"]
    assert str(path) in message and "def2-mTZVPP" in message and fake.bundles == []


def test_an_unknown_method_exits_2_and_lists_the_available_methods(tmp_path, fake):
    path = _write_input(tmp_path, 'task = "opt"\nmethod = "nonsense"')
    result = runner.invoke(cli.app, ["run", str(path)])
    assert result.exit_code == 2 and "available methods" in result.output






RTX3070_WSL2 = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                       total_memory_bytes=8589410304, concurrent_managed_access=False,
                       driver_version=13030, runtime_version=12080)


def test_engine_info_json_reports_the_image_digest_and_a_usable_gpu_with_its_launch_mode(fake):
    fake.probe = GpuProbe(RTX3070_WSL2, "a GPU was found")
    data = json.loads(runner.invoke(cli.app, ["engine", "info", "--json"]).stdout)
    assert data == {"schema": "qcw.engine-info.v1", "image": "qcw-engine:test",
                    "digest": "sha256:" + "e" * 64,
                    "gpu": {"found": True, "name": "NVIDIA GeForce RTX 3070",
                            "compute_capability": "8.6", "total_memory_bytes": 8589410304,
                            "driver_version": 13030, "runtime_version": 12080,
                            "concurrent_managed_access": False, "usable": True, "reason": None,
                            "launch_mode": "synchronous", "engine_patches": [],
                            "engine_patch_error": None}}


def test_engine_info_reports_normal_launches_when_the_image_has_the_libxc_host_memory_patch(fake):
    from qchem_workbench.core.result import EnginePatch

    patch = EnginePatch(name="libxc-host-memory", sha256="a" * 64,
                        source_commit="ec51bd32dcac670abf01a41001239c6b968d6381",
                        libxc_commit="f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9")
    fake.probe = GpuProbe(RTX3070_WSL2, "a GPU was found", (patch,))
    gpu = json.loads(runner.invoke(cli.app, ["engine", "info", "--json"]).stdout)["gpu"]
    assert (gpu["launch_mode"], gpu["engine_patches"]) == ("normal", ["libxc-host-memory"])


def test_engine_info_json_reports_why_no_gpu_is_usable(fake):
    data = json.loads(runner.invoke(cli.app, ["engine", "info", "--json"]).stdout)
    assert data["gpu"] == {
        "found": False, "name": None, "compute_capability": None, "total_memory_bytes": None,
        "driver_version": None, "runtime_version": None, "concurrent_managed_access": None,
        "usable": False, "launch_mode": None, "engine_patches": [], "engine_patch_error": None,
        "reason": "no NVIDIA GPU was found (probe: CUDARuntimeError: no CUDA-capable device is "
                  "detected)"}


def test_engine_info_json_reports_a_gpu_below_compute_capability_7_as_not_usable(fake):
    fake.probe = GpuProbe(RTX3070_WSL2.model_copy(update={"name": "NVIDIA GeForce GTX 1080",
                                                          "compute_capability": "6.1"}), "found")
    gpu = json.loads(runner.invoke(cli.app, ["engine", "info", "--json"]).stdout)["gpu"]
    assert (gpu["found"], gpu["usable"], gpu["launch_mode"]) == (True, False, None)
    assert gpu["reason"] == ("NVIDIA GeForce GTX 1080 has compute capability 6.1; GPU4PySCF "
                             "needs 7.0 or later")


def test_engine_info_text_names_the_gpu_driver_and_launch_mode(fake):
    fake.probe = GpuProbe(RTX3070_WSL2, "a GPU was found")
    result = runner.invoke(cli.app, ["engine", "info"])
    assert result.exit_code == 0
    assert result.stdout.splitlines() == [
        "qcw-engine:test sha256:" + "e" * 64,
        "GPU: NVIDIA GeForce RTX 3070, compute capability 8.6, 8.0 GiB, CUDA driver 13.3, "
        "CUDA runtime 12.8",
        "GPU usable: yes; GPU jobs use synchronous kernel launches, because the GPU lacks "
        "concurrent managed access",
    ]


def test_engine_info_text_says_why_no_gpu_is_usable(fake):
    result = runner.invoke(cli.app, ["engine", "info"])
    assert result.stdout.splitlines()[1] == (
        "GPU: not usable: no NVIDIA GPU was found (probe: CUDARuntimeError: no CUDA-capable "
        "device is detected)")


def test_methods_json_lists_every_method_with_its_source():
    data = json.loads(runner.invoke(cli.app, ["methods", "--json"]).stdout)
    assert data["schema"] == "qcw.methods.v1"
    names = {m["name"] for m in data["methods"]}
    assert names == {"r2scan-3c", "wb97x-3c", "wb97x-v", "b3lyp-d3bj", "pbe0-d3bj", "hf"}
    assert all(m["source"] and m["notes"] for m in data["methods"])
    assert data["defaults"]["method"]["value"] == "r2scan-3c"


def test_an_unexpected_exception_exits_1_with_an_internal_error_document(
        tmp_path, fake, monkeypatch):
    def boom(request):
        raise RuntimeError("surprise")
    from qchem_workbench.cli import job_cmds

    monkeypatch.setattr(job_cmds, "resolve", boom)
    result = runner.invoke(cli.app, ["run", str(EXAMPLE), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 1
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1" and error["reason"] == "internal_error"
    assert error["code"] == 1 and "surprise" in error["error"]
    assert "Traceback" in result.stderr


def test_text_output_names_the_imaginary_frequency_when_present(capsys):
    cli._print_job({"status": "completed", "energy_hartree": -56.0, "is_minimum": False,
                    "imaginary_count": 1, "not_minimum_cause": "1 imaginary frequency (845i cm⁻¹)",
                    "warnings": []})
    assert capsys.readouterr().out == (
        "  completed: E = -56.0000000000 hartree  NOT A MINIMUM: 1 imaginary frequency "
        "(845i cm⁻¹)\n"
    )


def test_printing_a_job_without_failure_detail_does_not_raise(capsys):
    cli._print_job({"status": "failed", "failure": None})
    assert "failed" in capsys.readouterr().out


class _FakeBuild:
    def __init__(self, lines, code):
        self.stdout, self._code = iter(lines), code

    def wait(self):
        return self._code


def test_a_failed_engine_build_exits_4_names_the_step_and_keeps_stdout_clean(monkeypatch):
    lines = ["#5 [engine 3/9] RUN pip install x\n", "#5 ERROR: it broke\n"]
    monkeypatch.setattr(cli.subprocess, "Popen", lambda *a, **k: _FakeBuild(lines, 1))
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == 4
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1"
    assert "[engine 3/9] RUN pip install x" in error["error"]
    assert "it broke" in result.stderr


def test_a_successful_engine_build_prints_one_json_document(monkeypatch, fake):
    monkeypatch.setattr(cli.subprocess, "Popen",
                        lambda *a, **k: _FakeBuild(["#1 [engine 1/1] FROM x\n"], 0))
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == {"schema": "qcw.engine-build.v1",
                                         "image": "qcw-engine:test", "digest": "sha256:" + "e" * 64}


@pytest.mark.parametrize(("args", "jobs"), [([], "2"), (["--jobs", "6"], "6")])
def test_the_engine_build_passes_the_compile_jobs_to_docker(monkeypatch, fake, args, jobs):
    commands = []

    def popen(command, *a, **k):
        commands.append(command)
        return _FakeBuild([], 0)
    monkeypatch.setattr(cli.subprocess, "Popen", popen)
    assert runner.invoke(cli.app, ["engine", "build", "--json", *args]).exit_code == 0
    at = commands[0].index(f"BUILD_JOBS={jobs}")
    assert commands[0][at - 1] == "--build-arg"


@pytest.mark.parametrize(("machine", "nvidia_smi", "target"), [
    ("x86_64", "/usr/bin/nvidia-smi", "engine-gpu"),
    ("AMD64", "C:/Windows/System32/nvidia-smi.exe", "engine-gpu"),
    ("x86_64", None, "engine-cpu"),
    ("aarch64", "/usr/bin/nvidia-smi", "engine-cpu"),
    ("arm64", None, "engine-cpu"),
])
def test_the_engine_build_chooses_the_gpu_image_only_on_x86_64_with_an_nvidia_gpu(
        monkeypatch, fake, machine, nvidia_smi, target):
    commands = []

    def popen(command, *a, **k):
        commands.append(command)
        return _FakeBuild([], 0)
    monkeypatch.setattr(cli.subprocess, "Popen", popen)
    monkeypatch.setattr(cli, "_machine", lambda: machine)
    monkeypatch.setattr(cli.shutil, "which", lambda name: nvidia_smi)
    assert runner.invoke(cli.app, ["engine", "build", "--json"]).exit_code == 0
    assert commands[0][commands[0].index("--target") + 1] == target


def test_the_engine_build_refuses_fewer_than_one_compile_job():
    assert runner.invoke(cli.app, ["engine", "build", "--jobs", "0"]).exit_code == 2


@pytest.mark.parametrize("args", [["methods"], ["methods", "--json"]])
def test_ctrl_c_in_a_command_exits_130_with_and_without_json(monkeypatch, args):
    def interrupt(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(cli, "asdict", interrupt)
    assert runner.invoke(cli.app, args).exit_code == 130


def test_an_unknown_basis_set_exits_2_and_names_the_basis(tmp_path, fake):
    path = _write_input(tmp_path, 'task = "single-point"\nmethod = "b3lyp-d3bj"\n'
                                  'basis = "def2-svpp"')
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 2
    assert "unknown basis set 'def2-svpp'" in json.loads(result.output)["error"]
    assert fake.bundles == []


def _write_molecules(tmp_path, calculation: str, molecules: dict[str, str]) -> Path:
    text = f"[calculation]\n{calculation}\n"
    for name, atoms in molecules.items():
        count = len(atoms.split(";"))
        body = "\n".join(atoms.split(";"))
        text += f'[[molecule]]\nname = "{name}"\nxyz = """\n{count}\n{name}\n{body}\n"""\n'
    path = tmp_path / "job.toml"
    path.write_text(text, encoding="utf-8")
    return path


BARIUM_DIFLUORIDE = "Ba 0 0 0;F 0 0 2.16;F 0 0 -2.16"
RADON_DIFLUORIDE = "Rn 0 0 0;F 0 0 2.05;F 0 0 -2.05"
STO3G = 'task = "single-point"\nmethod = "b3lyp-d3bj"\nbasis = "sto-3g"'


def test_a_molecule_with_an_element_its_basis_lacks_exits_2_naming_molecule_basis_and_element(
        tmp_path, fake):
    path = _write_molecules(tmp_path, STO3G, {"rnf2": RADON_DIFLUORIDE})
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 2
    error = json.loads(result.output)["error"]
    assert "molecule 'rnf2'" in error
    assert "STO-3G does not cover Rn" in error
    assert fake.bundles == []


def test_every_molecule_whose_element_the_basis_lacks_is_reported_in_one_error(tmp_path, fake):
    path = _write_molecules(tmp_path, STO3G, {"baf2": BARIUM_DIFLUORIDE,
                                              "water": "O 0 0 0.117;H 0 0.757 -0.469;"
                                                       "H 0 -0.757 -0.469",
                                              "rnf2": RADON_DIFLUORIDE})
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 2
    error = json.loads(result.output)["error"]
    assert "molecule 'baf2'" in error and "molecule 'rnf2'" in error
    assert "molecule 'water'" not in error
    assert fake.bundles == []


def test_a_fixed_basis_composite_method_runs_a_molecule_its_basis_covers(tmp_path, cli_env):
    path = _write_input(tmp_path, 'task = "single-point"\nmethod = "r2scan-3c"')
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path / "results"),
                                     "--json"])
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)["jobs"]) == 1


def test_a_fixed_basis_method_whose_basis_lacks_an_element_exits_2_naming_method_and_molecule(
        tmp_path, fake, monkeypatch):
    from qchem_workbench.core import basis

    coverage = {"methods": {"r2scan-3c": {"basis": "def2mtzvpp", "elements": "H C",
                                          "ecp": "", "ecp_required": ""}}}
    monkeypatch.setattr(basis, "_shipped", lambda: coverage)
    path = _write_input(tmp_path, 'task = "single-point"\nmethod = "r2scan-3c"')
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 2
    error = json.loads(result.output)["error"]
    assert "molecule 'water'" in error and "r2scan-3c (def2mtzvpp) does not cover O" in error
    assert fake.bundles == []


def test_a_basis_whose_core_potential_the_engine_cannot_load_exits_2_naming_the_element(
        tmp_path, fake, monkeypatch):
    from qchem_workbench.core import basis

    coverage = {"pyscf": {"def2svp": "H I"}, "bse": {},
                "ecp": {"def2svp": {"needed": "I", "loadable": ""}}}
    monkeypatch.setattr(basis, "_shipped", lambda: coverage)
    path = _write_molecules(tmp_path, 'task = "single-point"\nmethod = "b3lyp-d3bj"\n'
                                      'basis = "def2-svp"', {"hi": "H 0 0 0;I 0 0 1.609"})
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path), "--json"])
    assert result.exit_code == 2
    error = json.loads(result.output)["error"]
    assert "molecule 'hi'" in error
    assert "def2-svp needs an effective core potential for I that the engine cannot load" in error
    assert fake.bundles == []


def test_a_heavy_element_with_a_loadable_core_potential_is_submitted(tmp_path, cli_env):
    path = _write_molecules(tmp_path, 'task = "single-point"\nmethod = "b3lyp-d3bj"\n'
                                      'basis = "def2-svp"', {"hi": "H 0 0 0;I 0 0 1.609"})
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path / "results"),
                                     "--json"])
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)["jobs"]) == 1


def test_aug_cc_pvdz_pp_is_accepted_for_diiodine(tmp_path, cli_env):
    path = _write_molecules(tmp_path, 'task = "single-point"\nmethod = "hf"\n'
                                      'basis = "aug-cc-pVDZ-PP"', {"i2": "I 0 0 0;I 0 0 2.67"})
    result = runner.invoke(cli.app, ["run", str(path), "--out", str(tmp_path / "results"),
                                     "--json"])
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)["jobs"]) == 1


def test_methods_json_gives_each_default_a_plain_label():
    data = json.loads(runner.invoke(cli.app, ["methods", "--json"]).stdout)
    assert data["defaults"]["grid_level"]["label"] == "integration grid"


def test_methods_json_gives_each_uv_vis_default_a_plain_label():
    data = json.loads(runner.invoke(cli.app, ["methods", "--json"]).stdout)
    assert data["uv_vis_defaults"]["approximation"]["label"] == "UV-Vis approximation"


def _help_text(args: list[str]) -> str:
    """The help output as plain words: Rich colours it and wraps it at the terminal's width,
    which differs between a developer's console and CI, so a phrase can break across lines."""
    output = runner.invoke(cli.app, args).output
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", output).replace("│", " ").split())


def test_the_exit_codes_are_listed_once_in_the_top_level_help():
    assert _help_text(["--help"]).count("Exit codes:") == 1


@pytest.mark.parametrize("args", [["jobs", "--help"], ["service", "--help"], ["run", "--help"],
                                  ["start", "--help"], ["submit", "--help"]])
def test_a_command_help_leaves_the_exit_codes_to_the_top_level_help(args):
    assert "Exit codes:" not in _help_text(args)


def test_methods_json_lists_the_uv_vis_methods_and_the_refused_ones_with_their_reasons():
    from qchem_workbench.cli.documents import document

    data = json.loads(runner.invoke(cli.app, ["methods", "--json"]).stdout)
    assert [m["name"] for m in data["uv_vis_methods"]] == [
        "cam-b3lyp", "pbe0", "b3lyp", "wb97x-3c", "hf"]
    assert {r["name"]: r["reason"].startswith(r["display"]) for r in data["uv_vis_refused"]} == {
        "r2scan-3c": True, "wb97x-v": True}
    assert data["uv_vis_defaults"]["method"]["value"] == "cam-b3lyp"
    assert document("qcw.methods.v1", **{k: v for k, v in data.items() if k != "schema"})
