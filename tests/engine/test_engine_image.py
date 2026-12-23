import importlib.util
import json
import os
import platform
import re
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, distribution, version
from pathlib import Path

import pytest
from packaging.markers import Marker

from .elf_calls import calls_to

ENGINE = Path(__file__).parents[2] / "container" / "engine"
if not Path("/opt/qcw/variant").is_file():
    pytest.skip("checks the engine image, and these tests run outside it",
                allow_module_level=True)
# The image's variant (cpu, gpu, cpu-full or gpu-full), which the Dockerfile writes. A full image
# is its plain image (BASE) with the QM/MM and Materials add-on layers.
VARIANT = Path("/opt/qcw/variant").read_text(encoding="utf-8").strip()
BASE, FULL = VARIANT.removesuffix("-full"), VARIANT.endswith("-full")
ADD_ONS = ["qmmm", "materials"] if FULL else []
# The pins and hashed locks of the layers this image holds; the engine-test image adds test.lock.
# The GPU layer installs gpu.lock on x86-64, and gpu-aarch64.lock and its own GPU4PySCF and Libxc
# builds on aarch64; the markers in each file keep it to its architecture.
GPU_FILES = ("gpu.txt", "gpu-aarch64.txt") if BASE == "gpu" else ()
PINS = [ENGINE / name for name in ("requirements.txt", *GPU_FILES,
                                   *(f"{add_on}.txt" for add_on in ADD_ONS))]
LOCKS = [ENGINE / name for name in ("build.lock", "requirements.lock", "test.lock",
                                    *(name.replace(".txt", ".lock") for name in GPU_FILES),
                                    *(f"{add_on}.lock" for add_on in ADD_ONS))]
# The packages of the add-on layers that a job imports.
ADD_ON_MODULES = ("openmm", "pdbfixer", "propka", "openforcefields", "ase", "spglib", "matplotlib")
# The pinned Ubuntu packages, and the .deb files that this image's base and architecture install
# for them (scripts/apt-debs.sh).
APT = ENGINE / "apt-packages.txt"
ARCH = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
DEBS = ENGINE / f"apt-debs-{BASE}-{ARCH}.txt"
PROPERTIES_COMMIT = "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede"


def _requirement(line: str) -> tuple[str, str] | None:
    """(name, version) for a `name==version` requirement whose marker, if any, holds on this
    machine; None for other lines and for requirements that this machine does not install."""
    spec, _, marker = line.partition(";")
    if "==" not in spec or (marker.strip() and not Marker(marker.strip()).evaluate()):
        return None
    name, pinned = spec.split("==")
    return name.strip(), pinned.strip()


def _locked(path: Path) -> dict[str, str]:
    """name -> version for every `name==version` requirement in a hashed lock that this
    machine installs."""
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip().rstrip("\\").strip()
        if line and not line.startswith(("#", "--")) and (found := _requirement(line)):
            pins[found[0]] = found[1]
    return pins


def test_installed_engine_packages_match_the_pinned_versions():
    for pins in PINS:
        for line in pins.read_text().splitlines():
            if found := _requirement(line):
                name, pinned = found
                assert version(name) == pinned, name


def test_installed_engine_packages_match_every_hashed_lock_of_the_image():
    pins = {}
    for lock in LOCKS:
        pins.update(_locked(lock))
    # The build, core and test locks name 32 packages for Linux; the gpu lock adds 5 on x86-64
    # and gpu-aarch64.lock 3 on aarch64 (CuPy, cuTENSOR, fastrlock; GPU4PySCF and its Libxc
    # wheel are built in the image), and the qmmm and materials locks add 4 and 11 for Python 3.12.
    gpu = {"amd64": 5, "arm64": 3}[ARCH] if BASE == "gpu" else 0
    assert len(pins) == 32 + gpu + (15 if FULL else 0)
    for name, locked in pins.items():
        assert version(name) == locked, name


def test_the_cpu_image_installs_no_package_of_the_gpu_lock():
    if BASE != "cpu":
        pytest.skip("cpu and cpu-full images only")
    lock = (ENGINE / "gpu.lock").read_text(encoding="utf-8")
    names = re.findall(r"^([A-Za-z0-9_.-]+)==", lock, flags=re.MULTILINE)
    assert len(names) == 5
    for name in names:
        with pytest.raises(PackageNotFoundError):
            version(name)
    for module in ("gpu4pyscf", "cupy"):
        assert importlib.util.find_spec(module) is None, module


def test_a_full_image_imports_the_add_ons_and_openmm_lists_its_cpu_platform():
    if not FULL:
        pytest.skip("full images only")
    for module in ADD_ON_MODULES:
        assert importlib.util.find_spec(module) is not None, module
    found = subprocess.run(
        [sys.executable, "-c", "import ase, pdbfixer, propka, spglib; from openmm import Platform; "
         "print(*(Platform.getPlatform(i).getName() for i in range(Platform.getNumPlatforms())))"],
        capture_output=True, text=True)
    assert found.returncode == 0, found.stderr
    assert "CPU" in found.stdout.split()


def test_a_full_image_has_openmms_double_precision_reference_platform_for_qmmm():
    if not FULL:
        pytest.skip("full images only")
    from openmm import Platform

    assert Platform.getPlatformByName("Reference").getName() == "Reference"


def test_a_full_image_holds_sage_2_3_0_whose_vdw_section_the_workbench_copies_unchanged():
    if not FULL:
        pytest.skip("full images only")
    import openforcefields

    from qchem_workbench.core.sage_vdw import SAGE_VDW_FILE

    folder = Path(openforcefields.get_forcefield_dirs_paths()[0])
    text = (folder / "openff-2.3.0.offxml").read_text(encoding="utf-8")
    section = re.search(r"    <vdW .*?</vdW>", text, re.S).group(0)
    copied = SAGE_VDW_FILE.read_text(encoding="utf-8")
    assert section in copied


def test_a_full_image_runs_the_add_on_commands_with_the_image_python():
    if not FULL:
        pytest.skip("full images only")
    found = subprocess.run(["/opt/venv/bin/ase", "--version"], capture_output=True, text=True)
    assert found.returncode == 0, found.stderr
    assert found.stdout.strip() == "ase-3.30.0"


def test_a_plain_image_installs_no_package_of_the_add_on_locks():
    if FULL:
        pytest.skip("plain images only")
    for add_on in ("qmmm", "materials"):
        lock = (ENGINE / f"{add_on}.lock").read_text(encoding="utf-8")
        for name in re.findall(r"^([A-Za-z0-9_.-]+)==", lock, flags=re.MULTILINE):
            with pytest.raises(PackageNotFoundError):
                version(name)
    for module in ADD_ON_MODULES:
        assert importlib.util.find_spec(module) is None, module


def test_pip_check_finds_every_dependency_of_the_installed_packages():
    found = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
    assert found.returncode == 0, found.stdout + found.stderr


@pytest.mark.parametrize("lock", ["build.lock", "requirements.lock", "gpu.lock",
                                  "gpu-aarch64.lock", "gpu-build.lock", "qmmm.lock",
                                  "materials.lock", "test.lock"])
def test_every_requirement_in_an_engine_lock_carries_a_sha256_hash(lock):
    joined = (ENGINE / lock).read_text(encoding="utf-8").replace("\\\n", " ")
    requirements = [line.strip() for line in joined.splitlines()
                    if line.strip() and not line.strip().startswith("#")]
    assert requirements
    for line in requirements:
        assert "--hash=sha256:" in line, line


def test_pyscf_properties_is_installed_from_the_pinned_commit_archive():
    direct = json.loads(distribution("pyscf-properties").read_text("direct_url.json"))
    assert direct["url"] == (
        f"https://github.com/pyscf/properties/archive/{PROPERTIES_COMMIT}.tar.gz"
    )
    assert direct["archive_info"]["hashes"]["sha256"]


def _installed_deb_version(name: str) -> str:
    return subprocess.run(["dpkg-query", "-W", "-f=${Version}", name],
                          capture_output=True, text=True, check=True).stdout


def test_installed_ubuntu_packages_match_the_pinned_versions():
    for line in APT.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, pinned = line.strip().split("=", 1)
        assert _installed_deb_version(name) == pinned, name


def test_every_deb_file_listed_for_this_base_is_installed_at_its_version():
    pins = [line.split()[2] for line in DEBS.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]
    assert pins
    for pin in pins:
        name, listed = pin.split("=", 1)
        assert _installed_deb_version(name) == listed, name


def test_pip_is_the_version_from_the_pinned_ubuntu_wheel_package():
    assert version("pip") == "24.0"


def test_git_is_not_installed_in_the_engine_image():
    found = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True)
    assert found.returncode != 0


def test_the_engine_runs_as_the_unprivileged_qcw_user():
    assert os.getuid() == 10001


# The environment the image gave the test process, read at import: tests/conftest.py points HOME
# at a temporary folder for each test, so os.environ inside a test no longer shows the image's.
IMAGE_ENVIRONMENT = dict(os.environ)


def test_home_and_the_cupy_cache_directory_are_writable():
    assert IMAGE_ENVIRONMENT["HOME"] == "/home/qcw"
    assert IMAGE_ENVIRONMENT["CUPY_CACHE_DIR"] == "/cache/cupy"
    for directory in (Path("/home/qcw"), Path("/cache/cupy")):
        probe = directory / f"probe-{os.getpid()}"
        probe.write_text("x")
        probe.unlink()


PATCH = ENGINE / "patches" / "libxc-host-memory-7.1.2.patch"
RECORD = Path("/opt/qcw/engine-patches.json")
NO_LIBXC = "the cpu image has no GPU4PySCF and no Libxc"
has_libxc = pytest.mark.skipif(BASE == "cpu", reason=NO_LIBXC)


@pytest.fixture
def libxc_so() -> Path:
    if BASE == "cpu":
        pytest.skip(NO_LIBXC)
    return Path(distribution("pyscf").locate_file("")) / "gpu4pyscf/lib/deps/lib/libxc.so"


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _record() -> dict:
    return json.loads(RECORD.read_text(encoding="utf-8"))


def _libxc_entry() -> dict:
    entry, = (e for e in _record()["patches"] if e["name"] == "libxc-host-memory")
    return entry


@has_libxc
def test_the_image_records_the_libxc_host_memory_patch_with_the_sha256_of_the_repository_file():
    entry = _libxc_entry()
    assert (entry["name"], entry["sha256"]) == ("libxc-host-memory", _sha256(PATCH))
    assert entry["source_commit"] == "ec51bd32dcac670abf01a41001239c6b968d6381"
    assert entry["libxc_commit"] == "f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9"


def test_the_installed_libxc_library_is_the_one_the_patch_record_names(libxc_so):
    entry = _libxc_entry()
    assert _sha256(libxc_so) == entry["library_sha256"]


def test_the_installed_libxc_library_never_calls_cuda_malloc_managed(libxc_so):
    # cudaMalloc is called, so the scan does find calls; none of them is to cudaMallocManaged.
    # The scanner decodes this machine's instructions: x86-64 or AArch64.
    assert calls_to(libxc_so, "cudaMalloc", platform.machine()) > 0
    assert calls_to(libxc_so, "cudaMallocManaged", platform.machine()) == 0


@has_libxc
def test_the_patch_record_names_the_installed_libxc_wheel_it_replaced_or_was_built_into():
    entry = _libxc_entry()
    wheel = f"gpu4pyscf-libxc-cuda12x=={version('gpu4pyscf-libxc-cuda12x')}"
    if ARCH == "amd64":
        assert entry["replaces_wheel"] == wheel
        assert entry["cuda_architectures"] == "70-real;80;90-real;100-real;120-real"
    else:
        assert (entry["built_from_source"], entry["wheel"]) == (True, wheel)
        assert "replaces_wheel" not in entry
        assert entry["cuda_architectures"] == "90"


GH200 = pytest.mark.skipif(BASE != "gpu" or ARCH != "arm64",
                           reason="the arm64 gpu images only, whose GPU layer is built from source")


def _site() -> Path:
    return Path(distribution("pyscf").locate_file(""))


@GH200
def test_the_arm64_gpu_layer_installs_its_own_gpu4pyscf_and_libxc_wheels_at_the_pinned_versions():
    for name, pinned, folder in (("gpu4pyscf-cuda12x", "1.9.2", "/gpu4pyscf/wheels/"),
                                 ("gpu4pyscf-libxc-cuda12x", "0.9.0", "/libxc/wheels/")):
        assert version(name) == pinned, name
        direct = json.loads(distribution(name).read_text("direct_url.json"))
        assert direct["url"].startswith(f"file://{folder}"), name
        assert direct["url"].endswith("-linux_aarch64.whl"), name


@GH200
def test_the_arm64_gpu4pyscf_libraries_are_built_for_aarch64_and_hold_sm_90_code():
    libraries = sorted((_site() / "gpu4pyscf" / "lib").glob("lib*.so"))
    names = {path.name for path in libraries}
    assert {"libcupy_helper.so", "libgvhf_rys.so", "libsolvent.so", "libgdft.so"} <= names
    for path in libraries:
        header = path.read_bytes()[:20]
        assert header[:4] == b"\x7fELF" and header[18:20] == b"\xb7\x00", path  # EM_AARCH64
    # cuobjdump (CUDA's, in the gpu base) names the architecture of each kernel image and PTX file
    # in a library's fat binary; the arm64 build holds sm_90 machine code and sm_90 PTX only.
    cuobjdump = "/usr/local/cuda/bin/cuobjdump"
    for path in (*libraries, _site() / "gpu4pyscf" / "lib" / "deps" / "lib" / "libxc.so"):
        listed = ""
        for kind in ("--list-elf", "--list-ptx"):
            listed += subprocess.run([cuobjdump, kind, str(path)], capture_output=True,
                                     text=True).stdout
        found = set(re.findall(r"\.(sm_\d+a?)\.(?:cubin|ptx)", listed))
        assert found <= {"sm_90"}, (path, found)
    for name in ("libgvhf_rys.so", "libcupy_helper.so"):
        listed = subprocess.run([cuobjdump, "--list-elf", str(_site() / "gpu4pyscf/lib" / name)],
                                capture_output=True, text=True, check=True).stdout
        assert ".sm_90.cubin" in listed, name


@GH200
def test_every_arm64_gpu4pyscf_library_finds_its_dependencies_apart_from_the_driver():
    # libcuda.so.1 comes from the NVIDIA driver at run time; libsolvent.so finds the bundled
    # libgfortran 5 through its RUNPATH ($ORIGIN).
    for path in sorted((_site() / "gpu4pyscf" / "lib").rglob("*.so")):
        found = subprocess.run(["ldd", str(path)], capture_output=True, text=True, check=True)
        missing = [line.split()[0] for line in found.stdout.splitlines() if "not found" in line]
        assert set(missing) <= {"libcuda.so.1"}, (path, missing)


@GH200
def test_the_arm64_image_records_the_ubuntu_libgfortran_it_bundles():
    bundled = _site() / "gpu4pyscf" / "lib" / "libgfortran.so.5"
    assert bundled.read_bytes()[:4] == b"\x7fELF"
    package, source = (Path("/opt/qcw/sources") / "libgfortran5-ubuntu.txt").read_text(
        "utf-8").split()
    assert package.startswith("libgfortran5=14.2.0-")
    assert source == "gcc-14=" + package.split("=", 1)[1]


@has_libxc
def test_the_image_keeps_libxc_licence_and_the_patches_applied_to_its_sources():
    sources = Path("/opt/qcw/sources")
    assert "Mozilla Public License Version 2.0" in (sources / "libxc-COPYING").read_text("utf-8")
    # The MPL Source Code Form: the unmodified Libxc source of the commit of tag 7.1.2.
    tarball = sources / "libxc-7.1.2-f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9.tar.gz"
    assert tarball.stat().st_size > 1_000_000
    assert _sha256(sources / "libxc-host-memory-7.1.2.patch") == _sha256(PATCH)
    assert _sha256(sources / "libxc_prune.patch") == (
        "e99235ecd9c6fb19d8de9d105de7dfc588135441d637e5eb9210fe15d838feda")


def test_the_image_records_the_build_time_patches_of_the_layers_it_holds():
    # The PySCF Krylov fix is applied by the runner at run time (runner/runtime_patches.py).
    assert [e["name"] for e in _record()["patches"]] == {
        "cpu": [],
        "gpu": ["libxc-host-memory", "gpu4pyscf-3c-gcp"],
    }[BASE]


# The licence files of each layer, kept inside the layer in /opt/qcw/licenses/<layer>, so that a
# shared layer stays byte-identical in every image that holds it. Licence texts that the core
# layer already holds (the GPL, LGPL and MPL texts and the GCC Runtime Library Exception) are not
# repeated in the other layers; their SOURCES.md points to ../core.
LICENCES = Path("/opt/qcw/licenses")
LAYERS = ["core", *(["gpu"] if BASE == "gpu" else []), *ADD_ONS]
LAYER_LICENCE_FILES = {
    "core": {"SOURCES.md", "LICENSE", "NOTICE", "geomeTRIC-LICENSE", "GPL-2.0.txt",
             "GPL-3.0.txt", "LGPL-2.1.txt", "LGPL-3.0.txt", "MPL-2.0.txt",
             "GCC-RUNTIME-LIBRARY-EXCEPTION.txt"},
    "gpu": {"SOURCES.md", "NVIDIA-Deep-Learning-Container-License.txt", "CUTLASS-LICENSE.txt",
            "CCCL-LICENSE.txt"},
    "qmmm": {"SOURCES.md", "OpenMM-Licenses.txt", "openff-forcefields-LICENSE"},
    # matplotlib's wheel leaves out the licences of the fonts and code it bundles, apart from
    # DejaVu and STIX, so the layer carries them from matplotlib's LICENSE folder.
    "materials": {"SOURCES.md", *(f"matplotlib-LICENSE_{name}" for name in (
        "AMSFONTS", "BAKOMA", "COLORBREWER", "COURIERTEN", "FREETYPE", "HARFBUZZ",
        "JSXTOOLS_RESIZE_OBSERVER", "LAST_RESORT_FONT", "LIBRAQM", "QT4_EDITOR", "SHEENBIDI",
        "SOLARIZED", "YORICK"))},
}


def test_the_image_holds_a_licence_folder_for_each_of_its_layers_and_no_other():
    assert {p.name for p in LICENCES.iterdir() if p.is_dir()} == set(LAYERS)


def test_each_layer_carries_its_licence_files_readable_by_the_qcw_user():
    for layer in LAYERS:
        folder = LICENCES / layer
        assert {p.name for p in folder.iterdir()} == LAYER_LICENCE_FILES[layer], layer
        for path in folder.iterdir():
            assert path.read_bytes(), path


def test_the_licence_texts_are_the_ones_their_names_say():
    core = LICENCES / "core"
    assert "Version 2, June 1991" in (core / "GPL-2.0.txt").read_text("utf-8")
    assert "Version 3, 29 June 2007" in (core / "GPL-3.0.txt").read_text("utf-8")
    lgpl3 = (core / "LGPL-3.0.txt").read_text("utf-8")
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in lgpl3 and "Version 3, 29 June 2007" in lgpl3
    assert "Version 2.1, February 1999" in (core / "LGPL-2.1.txt").read_text("utf-8")
    assert "Mozilla Public License Version 2.0" in (core / "MPL-2.0.txt").read_text("utf-8")
    assert "GCC RUNTIME LIBRARY EXCEPTION" in (
        core / "GCC-RUNTIME-LIBRARY-EXCEPTION.txt").read_text("utf-8")
    assert "Apache License" in (core / "LICENSE").read_text("utf-8")
    geometric = Path(distribution("geometric").locate_file("")) / (
        "geometric-1.1.1.dist-info/licenses/LICENSE")
    assert (core / "geomeTRIC-LICENSE").read_bytes() == geometric.read_bytes()


def test_a_gpu_image_carries_nvidia_s_container_licence_from_its_cuda_base():
    if BASE != "gpu":
        pytest.skip("gpu and gpu-full images only")
    assert (LICENCES / "gpu" / "NVIDIA-Deep-Learning-Container-License.txt").read_bytes() == (
        Path("/NGC-DL-CONTAINER-LICENSE").read_bytes())


def test_the_sources_index_holds_the_sources_of_every_layer_the_image_holds():
    index = (LICENCES / "SOURCES.md").read_text("utf-8")
    assert "org.opencontainers.image.revision" in index
    # Unidecode (GPL-2.0-or-later) in the core layer: its source distribution and SHA-256.
    assert "Unidecode-1.4.0.tar.gz" in index
    assert "ce35985008338b676573023acc382d62c264f307c8f7963733405add37ea2b23" in index
    for layer in LAYER_LICENCE_FILES:
        fragment = (ENGINE / "licenses" / layer / "SOURCES.md").read_text("utf-8")
        assert (fragment in index) == (layer in LAYERS), layer
        if layer in LAYERS:
            assert (LICENCES / layer / "SOURCES.md").read_text("utf-8") == fragment, layer
