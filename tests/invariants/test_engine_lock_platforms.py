"""The engine's locks fit its layers: the core lock and the QM/MM and Materials add-on locks
install on x86-64 and aarch64, the GPU lock installs only on x86-64 and the aarch64 GPU lock only
on aarch64, at the same CuPy and cuTENSOR versions, and no layer copied into the core's
site-packages holds a package that the core or another layer already installs.

The core venv is built from build.lock and requirements.lock, the GPU layer from gpu.lock, the
add-on layers of the full images from qmmm.lock and materials.lock, and the engine-test image adds
test.lock to the venv. psutil carries a Windows-only marker from PySCF and legacy-cgi a Python
3.13 marker from PDBFixer, so neither is installed in the engine's Python 3.12."""

from pathlib import Path

from packaging.markers import Marker

ENGINE = Path(__file__).parents[2] / "container" / "engine"
CORE_LOCKS = ("build.lock", "requirements.lock")
LAYER_LOCKS = ("gpu.lock", "gpu-aarch64.lock", "qmmm.lock", "materials.lock")
ADDON_LOCKS = ("qmmm.lock", "materials.lock")
NOT_ON_PYTHON_3_12 = {"psutil", "legacy-cgi"}
GPU_PACKAGES = {"gpu4pyscf-cuda12x", "gpu4pyscf-libxc-cuda12x", "cupy-cuda12x", "cutensor-cu12",
                "fastrlock"}
AARCH64 = {"platform_machine": "aarch64", "sys_platform": "linux", "python_version": "3.12"}
X86_64 = dict(AARCH64, platform_machine="x86_64")


def _requirements(lock: str) -> dict[str, tuple[str, str | None]]:
    """name -> (version, marker text or None) for each requirement line of a lock."""
    found = {}
    for line in (ENGINE / lock).read_text(encoding="utf-8").splitlines():
        if line and not line[0].isspace() and not line.startswith("#") and "==" in line:
            spec, _, marker = line.rstrip(" \\").partition(";")
            name, version = (part.strip() for part in spec.split("=="))
            found[name] = (version, marker.strip() or None)
    return found


def _installs(marker: str | None, environment: dict) -> bool:
    return marker is None or Marker(marker).evaluate(environment)


def test_every_core_package_installs_on_both_architectures():
    for lock in CORE_LOCKS:
        for name, (_, marker) in _requirements(lock).items():
            if name not in NOT_ON_PYTHON_3_12:
                assert _installs(marker, X86_64) and _installs(marker, AARCH64), (lock, name)


def test_the_gpu_lock_holds_exactly_the_gpu_packages_and_installs_them_only_on_x86_64():
    gpu = _requirements("gpu.lock")
    assert set(gpu) == GPU_PACKAGES
    for name, (_, marker) in gpu.items():
        assert _installs(marker, X86_64) and not _installs(marker, AARCH64), name


def test_the_aarch64_gpu_lock_holds_cupy_and_cutensor_at_the_x86_64_versions_for_aarch64_only():
    # GPU4PySCF and its Libxc wheel have no aarch64 files on PyPI; the image builds both.
    gpu, aarch64 = _requirements("gpu.lock"), _requirements("gpu-aarch64.lock")
    assert set(aarch64) == GPU_PACKAGES - {"gpu4pyscf-cuda12x", "gpu4pyscf-libxc-cuda12x"}
    for name, (version, marker) in aarch64.items():
        assert version == gpu[name][0], name
        assert _installs(marker, AARCH64) and not _installs(marker, X86_64), name


def test_the_gpu_build_lock_holds_only_wheel_which_no_image_installs():
    assert set(_requirements("gpu-build.lock")) == {"wheel"}


def test_every_add_on_package_installs_on_both_architectures():
    for lock in ADDON_LOCKS:
        for name, (_, marker) in _requirements(lock).items():
            if name not in NOT_ON_PYTHON_3_12:
                assert _installs(marker, X86_64) and _installs(marker, AARCH64), (lock, name)


def test_the_add_on_locks_hold_their_approved_packages_and_the_dependencies_the_core_lacks():
    assert set(_requirements("qmmm.lock")) == {"openmm", "pdbfixer", "propka", "openff-forcefields",
                                               "legacy-cgi"}
    assert set(_requirements("materials.lock")) == {
        "ase", "spglib", "matplotlib", "contourpy", "cycler", "fonttools", "kiwisolver", "pillow",
        "pyparsing", "python-dateutil", "tzdata"}


def test_no_package_is_in_two_layers_of_the_engine():
    # gpu.lock and gpu-aarch64.lock are the GPU layer of one architecture each, so no image
    # installs both.
    one_architecture_each = {"gpu.lock", "gpu-aarch64.lock"}
    for index, layer in enumerate(LAYER_LOCKS):
        packages = set(_requirements(layer))
        for other in (*CORE_LOCKS, *LAYER_LOCKS[index + 1:]):
            if {layer, other} != one_architecture_each:
                assert packages.isdisjoint(_requirements(other)), (layer, other)


def test_a_package_in_several_engine_locks_has_the_same_version_in_each():
    versions: dict[str, set[str]] = {}
    for lock in (*CORE_LOCKS, *LAYER_LOCKS, "test.lock", "gpu-build.lock"):
        for name, (version, _) in _requirements(lock).items():
            versions.setdefault(name, set()).add(version)
    assert {name: found for name, found in versions.items() if len(found) > 1} == {}
