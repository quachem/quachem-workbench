import hashlib
import json
import re
from importlib.metadata import PackageNotFoundError
from pathlib import Path

import pytest

from qchem_workbench.core.calculation import Task
from qchem_workbench.core.gpu import launch_mode, parse_probe_output
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.patches import LIBXC_HOST_MEMORY, parse_patch_record, patch_libraries
from qchem_workbench.core.result import EnginePatch, GpuInfo, Provenance
from qchem_workbench.runner.device import choose_device
from qchem_workbench.runner.patches import installed_patches

ROOT = Path(__file__).parents[2]
ENGINE = ROOT / "container" / "engine"
PATCH = ENGINE / "patches" / "libxc-host-memory-7.1.2.patch"

RTX3070_WSL2 = GpuInfo(name="NVIDIA GeForce RTX 3070", compute_capability="8.6",
                       total_memory_bytes=8589410304, concurrent_managed_access=False,
                       driver_version=13030, runtime_version=12080)
A100_LINUX = RTX3070_WSL2.model_copy(update={"name": "NVIDIA A100", "compute_capability": "8.0",
                                             "concurrent_managed_access": True})
HOST_MEMORY = EnginePatch(name="libxc-host-memory", sha256="a" * 64,
                          source_commit="ec51bd32dcac670abf01a41001239c6b968d6381",
                          libxc_commit="f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9")
OTHER = HOST_MEMORY.model_copy(update={"name": "some-other-patch"})


def record(*patches: dict) -> str:
    return json.dumps({"schema": "qcw.engine-patches.v1", "patches": list(patches)})


ENTRY = {"name": "libxc-host-memory", "file": "libxc-host-memory-7.1.2.patch",
         "sha256": "b" * 64, "source_commit": "ec51bd32dcac670abf01a41001239c6b968d6381",
         "libxc_commit": "f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9",
         "library": "gpu4pyscf/lib/deps/lib/libxc.so", "library_sha256": "c" * 64}


def test_launch_mode_is_normal_with_the_libxc_host_memory_patch_without_concurrent_access():
    assert launch_mode(RTX3070_WSL2, (HOST_MEMORY,)) == "normal"


def test_launch_mode_is_synchronous_without_a_patch_record_without_concurrent_access():
    assert launch_mode(RTX3070_WSL2, ()) == "synchronous"


def test_launch_mode_is_synchronous_when_the_record_names_only_another_patch():
    assert launch_mode(RTX3070_WSL2, (OTHER,)) == "synchronous"


def test_launch_mode_is_normal_on_a_gpu_with_concurrent_managed_access_without_a_patch():
    assert launch_mode(A100_LINUX, ()) == "normal"


def test_an_auto_gpu_job_on_wsl2_uses_normal_launches_when_the_patch_is_installed():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], RTX3070_WSL2, Task.OPT_FREQ,
                           patches=(HOST_MEMORY,))
    assert (choice.device, choice.gpu_mode) == ("gpu", "normal")


def test_an_auto_gpu_job_on_wsl2_keeps_synchronous_launches_without_the_patch():
    choice = choose_device("auto", METHODS["b3lyp-d3bj"], RTX3070_WSL2, Task.OPT_FREQ)
    assert (choice.device, choice.gpu_mode) == ("gpu", "synchronous")


def test_a_record_is_read_into_patches_with_their_name_sha256_and_source_commits():
    assert parse_patch_record(record(ENTRY)) == (EnginePatch(
        name="libxc-host-memory", sha256="b" * 64,
        source_commit="ec51bd32dcac670abf01a41001239c6b968d6381",
        libxc_commit="f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9"),)


def test_a_record_with_another_schema_is_rejected():
    with pytest.raises(ValueError, match="qcw.engine-patches.v1"):
        parse_patch_record(json.dumps({"schema": "something-else", "patches": [ENTRY]}))


def test_a_record_whose_patch_has_no_sha256_is_rejected():
    entry = {k: v for k, v in ENTRY.items() if k != "sha256"}
    with pytest.raises(ValueError, match="sha256"):
        parse_patch_record(record(entry))


def test_a_record_that_is_not_json_is_rejected():
    with pytest.raises(ValueError, match="not valid JSON"):
        parse_patch_record("{not json")


def test_no_record_file_means_no_patches_are_installed(tmp_path):
    assert installed_patches(tmp_path / "engine-patches.json") == ()


def installed_library(tmp_path, content=b"patched libxc"):
    """A site-packages folder holding the record's library, and the record for it."""
    site = tmp_path / "site"
    library = site / "gpu4pyscf" / "lib" / "deps" / "lib" / "libxc.so"
    library.parent.mkdir(parents=True)
    library.write_bytes(content)
    path = tmp_path / "engine-patches.json"
    entry = {**ENTRY, "library_sha256": hashlib.sha256(b"patched libxc").hexdigest()}
    path.write_text(record(entry), encoding="utf-8")
    return path, site


def test_the_installed_patches_are_read_from_the_record_file(tmp_path):
    path, site = installed_library(tmp_path)
    assert [p.name for p in installed_patches(path, site)] == [LIBXC_HOST_MEMORY]


def test_a_record_whose_library_differs_from_the_installed_one_is_rejected(tmp_path):
    path, site = installed_library(tmp_path, content=b"the wheel's own libxc")
    with pytest.raises(ValueError, match="SHA-256 differs"):
        installed_patches(path, site)


def test_a_record_whose_library_is_not_installed_is_rejected(tmp_path):
    path, site = installed_library(tmp_path)
    (site / "gpu4pyscf" / "lib" / "deps" / "lib" / "libxc.so").unlink()
    with pytest.raises(ValueError, match="not installed"):
        installed_patches(path, site)


def test_a_record_entry_without_a_library_sha256_is_rejected():
    entry = {k: v for k, v in ENTRY.items() if k != "library_sha256"}
    with pytest.raises(ValueError, match="library_sha256"):
        patch_libraries(record(entry))


def test_a_damaged_record_in_the_probe_output_keeps_the_gpu_and_reports_the_damage():
    line = json.dumps({"available": True, **RTX3070_WSL2.model_dump(), "engine_patches": [],
                       "engine_patch_error": "the engine patch record is not valid JSON"})
    probe = parse_probe_output(line)
    assert (probe.gpu, probe.patches) == (RTX3070_WSL2, ())
    assert probe.patch_error == "the engine patch record is not valid JSON"


def test_provenance_carries_the_patch_name_sha256_and_source_commits():
    from datetime import UTC, datetime

    from qchem_workbench.core.bundle import EngineImage

    prov = Provenance(workbench_version="0", engine_versions={},
                      image=EngineImage(reference="img", digest="sha256:" + "d" * 64),
                      task=Task.SINGLE_POINT, settings={}, device="gpu", gpu=RTX3070_WSL2,
                      gpu_mode="normal", engine_patches=(HOST_MEMORY,), molecule_hash="h",
                      target="local", route="cli", actor=None, started_at=datetime.now(UTC),
                      finished_at=datetime.now(UTC))
    stored = json.loads(prov.model_dump_json())["engine_patches"]
    assert stored == [{"name": "libxc-host-memory", "sha256": "a" * 64,
                       "source_commit": "ec51bd32dcac670abf01a41001239c6b968d6381",
                       "libxc_commit": "f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9"}]


def test_a_result_written_before_patches_were_recorded_reads_as_no_patches():
    fields = {"workbench_version": "0", "engine_versions": {},
              "image": {"reference": "img", "digest": "sha256:" + "d" * 64},
              "task": "single-point", "settings": {}, "device": None, "gpu": None,
              "gpu_mode": None, "molecule_hash": "h", "target": "local", "route": "cli",
              "actor": None, "started_at": "2026-11-26T00:00:00Z",
              "finished_at": "2026-11-26T00:00:01Z"}
    assert Provenance.model_validate(fields).engine_patches == ()


def test_the_gpu_probe_output_carries_the_patch_record_to_engine_info():
    line = json.dumps({"available": True, **RTX3070_WSL2.model_dump(),
                       "engine_patches": [HOST_MEMORY.model_dump()]})
    probe = parse_probe_output(line)
    assert probe.gpu == RTX3070_WSL2 and probe.patches == (HOST_MEMORY,)


def test_a_gpu_probe_output_without_a_patch_record_reports_no_patches():
    probe = parse_probe_output(json.dumps({"available": True, **RTX3070_WSL2.model_dump()}))
    assert probe.patches == ()


def test_the_patch_file_sha256_equals_the_sha256_the_dockerfile_pins():
    pinned = re.search(r"^ARG LIBXC_HOST_MEMORY_PATCH_SHA256=([0-9a-f]{64})$",
                       (ENGINE / "Dockerfile").read_text(encoding="utf-8"), re.M)
    assert pinned is not None
    assert hashlib.sha256(PATCH.read_bytes()).hexdigest() == pinned.group(1)


def test_the_patch_file_states_what_it_fixes_where_it_was_reported_and_when_to_remove_it():
    header = PATCH.read_text(encoding="utf-8").split("\ndiff ", 1)[0]
    for phrase in ("What it fixes:", "https://github.com/pyscf/gpu4pyscf/issues/1067",
                   "Remove it when:", "Mozilla Public License"):
        assert phrase in header


# The PySCF patch's entry, as container/engine/Dockerfile writes it: it has no libxc_commit.
PYSCF_ENTRY = {"name": "pyscf-krylov-per-rhs-lindep",
               "file": "pyscf-krylov-per-rhs-lindep-2.15.1.patch", "sha256": "e" * 64,
               "source_commit": "643c127ea6f86811de060a7845184bf51235e5be",
               "pyscf_source": "https://github.com/pyscf/pyscf (tag v2.15.1)",
               "replaces_wheel": "pyscf==2.15.1",
               "replaces_library_sha256":
                   "ea94c37c7e03b19d07cbfd05da56550f72befb9c11e88bed6773dff3d21adc69",
               "library": "pyscf/lib/linalg_helper.py", "library_sha256": "f" * 64}
PYSCF_PATCH = EnginePatch(name="pyscf-krylov-per-rhs-lindep", sha256="e" * 64,
                          source_commit="643c127ea6f86811de060a7845184bf51235e5be",
                          libxc_commit=None)


def test_a_record_with_the_libxc_and_pyscf_patches_is_read_into_both_in_order():
    assert [p.name for p in parse_patch_record(record(ENTRY, PYSCF_ENTRY))] == [
        "libxc-host-memory", "pyscf-krylov-per-rhs-lindep"]


def test_the_pyscf_patch_entry_is_read_with_its_pyscf_commit_and_no_libxc_commit():
    assert parse_patch_record(record(PYSCF_ENTRY)) == (PYSCF_PATCH,)
    assert PYSCF_PATCH.libxc_commit is None


def test_the_pyscf_patch_names_its_patched_file_and_sha256_for_the_installed_check():
    assert patch_libraries(record(ENTRY, PYSCF_ENTRY)) == (
        ("gpu4pyscf/lib/deps/lib/libxc.so", "c" * 64), ("pyscf/lib/linalg_helper.py", "f" * 64))


def test_a_patched_pyscf_file_that_differs_from_the_record_is_rejected(tmp_path):
    site = tmp_path / "site"
    target = site / "pyscf" / "lib" / "linalg_helper.py"
    target.parent.mkdir(parents=True)
    target.write_text("# the wheel's unpatched file\n", encoding="utf-8")
    path = tmp_path / "engine-patches.json"
    path.write_text(record(PYSCF_ENTRY), encoding="utf-8")
    with pytest.raises(ValueError, match="pyscf/lib/linalg_helper.py is not the library"):
        installed_patches(path, site)


def test_the_pyscf_patch_does_not_change_the_launch_mode_without_concurrent_access():
    assert launch_mode(RTX3070_WSL2, (PYSCF_PATCH,)) == "synchronous"


def test_provenance_records_the_pyscf_patch_with_a_null_libxc_commit():
    from datetime import UTC, datetime

    from qchem_workbench.core.bundle import EngineImage

    prov = Provenance(workbench_version="0", engine_versions={},
                      image=EngineImage(reference="img", digest="sha256:" + "d" * 64),
                      task=Task.FREQ, settings={}, device="cpu", gpu=None, gpu_mode=None,
                      engine_patches=(HOST_MEMORY, PYSCF_PATCH), molecule_hash="h",
                      target="local", route="cli", actor=None, started_at=datetime.now(UTC),
                      finished_at=datetime.now(UTC))
    stored = json.loads(prov.model_dump_json())["engine_patches"]
    assert stored[1] == {"name": "pyscf-krylov-per-rhs-lindep", "sha256": "e" * 64,
                         "source_commit": "643c127ea6f86811de060a7845184bf51235e5be",
                         "libxc_commit": None}


def test_the_repository_pyscf_patch_has_the_sha256_the_dockerfile_pins():
    dockerfile = (ENGINE / "Dockerfile").read_text(encoding="utf-8")
    pinned = re.search(r"ARG PYSCF_KRYLOV_PATCH_SHA256=([0-9a-f]{64})", dockerfile).group(1)
    patch = ENGINE / "patches" / "pyscf-krylov-per-rhs-lindep-2.15.1.patch"
    assert hashlib.sha256(patch.read_bytes()).hexdigest() == pinned


# The GPU4PySCF patch's entry, as container/engine/Dockerfile writes it: it changes several
# files, so it lists them under "libraries".
GPU4PYSCF_ENTRY = {"name": "gpu4pyscf-3c-gcp", "file": "gpu4pyscf-3c-gcp-1.9.2.patch",
                   "sha256": "a" * 64,
                   "source_commit": "8536a80c1e03260aab030e108ef1d181a3709057",
                   "replaces_wheel": "gpu4pyscf-cuda12x==1.9.2",
                   "libraries": [{"library": "gpu4pyscf/scf/gcp.py", "library_sha256": "1" * 64},
                                 {"library": "gpu4pyscf/scf/hf.py", "library_sha256": "2" * 64}]}


def test_a_patch_entry_with_a_list_of_libraries_names_each_file_for_the_installed_check():
    assert patch_libraries(record(PYSCF_ENTRY, GPU4PYSCF_ENTRY)) == (
        ("pyscf/lib/linalg_helper.py", "f" * 64), ("gpu4pyscf/scf/gcp.py", "1" * 64),
        ("gpu4pyscf/scf/hf.py", "2" * 64))


def test_a_patch_entry_with_an_empty_list_of_libraries_is_rejected():
    with pytest.raises(ValueError, match="empty or invalid list of libraries"):
        patch_libraries(record(GPU4PYSCF_ENTRY | {"libraries": []}))


def test_a_patch_entry_whose_listed_library_has_no_valid_sha256_is_rejected():
    entry = GPU4PYSCF_ENTRY | {"libraries": [{"library": "gpu4pyscf/scf/hf.py",
                                              "library_sha256": "not a digest"}]}
    with pytest.raises(ValueError, match="no valid library and library_sha256"):
        patch_libraries(record(entry))


def test_one_changed_file_of_a_several_file_patch_that_differs_from_the_record_is_rejected(
        tmp_path):
    site = tmp_path / "site"
    (site / "gpu4pyscf" / "scf").mkdir(parents=True)
    (site / "gpu4pyscf" / "scf" / "gcp.py").write_bytes(b"# gcp\n")
    (site / "gpu4pyscf" / "scf" / "hf.py").write_bytes(b"# the wheel's unpatched file\n")
    entry = GPU4PYSCF_ENTRY | {"libraries": [
        {"library": "gpu4pyscf/scf/gcp.py",
         "library_sha256": hashlib.sha256(b"# gcp\n").hexdigest()},
        {"library": "gpu4pyscf/scf/hf.py", "library_sha256": "2" * 64}]}
    path = tmp_path / "engine-patches.json"
    path.write_text(record(entry), encoding="utf-8")
    with pytest.raises(ValueError, match="gpu4pyscf/scf/hf.py is not the library"):
        installed_patches(path, site)


GPU4PYSCF_PATCH = ENGINE / "patches" / "gpu4pyscf-3c-gcp-1.9.2.patch"


def test_the_repository_gpu4pyscf_patch_has_the_sha256_the_dockerfile_pins():
    dockerfile = (ENGINE / "Dockerfile").read_text(encoding="utf-8")
    pinned = re.search(r"ARG GPU4PYSCF_3C_PATCH_SHA256=([0-9a-f]{64})", dockerfile).group(1)
    assert hashlib.sha256(GPU4PYSCF_PATCH.read_bytes()).hexdigest() == pinned


def test_the_gpu4pyscf_patch_file_states_what_it_fixes_its_source_and_when_to_remove_it():
    header = GPU4PYSCF_PATCH.read_text(encoding="utf-8").split("\ndiff ", 1)[0]
    for phrase in ("What it fixes:", "pyscf/gpu4pyscf#1032", "Remove it when",
                   "Apache License 2.0"):
        assert phrase in header


class _FakeDist:
    def __init__(self, site: Path):
        self.site = site

    def locate_file(self, path):
        return self.site / path


def test_the_patch_record_is_checked_without_the_libxc_wheel_installed(tmp_path, monkeypatch):
    from qchem_workbench.runner import patches

    site = tmp_path / "site"
    (site / "pyscf" / "lib").mkdir(parents=True)
    (site / "pyscf" / "lib" / "linalg_helper.py").write_bytes(b"patched\n")
    path = tmp_path / "engine-patches.json"
    path.write_text(record(dict(PYSCF_ENTRY, library="pyscf/lib/linalg_helper.py",
                                library_sha256=hashlib.sha256(b"patched\n").hexdigest())),
                    encoding="utf-8")

    def only_pyscf(name):
        if name != "pyscf":
            raise PackageNotFoundError(name)
        return _FakeDist(site)

    monkeypatch.setattr(patches, "distribution", only_pyscf)
    assert [p.name for p in patches.installed_patches(path)] == ["pyscf-krylov-per-rhs-lindep"]
