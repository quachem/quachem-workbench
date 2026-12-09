"""The engine's locks fit its layers: the core lock installs on x86-64 and aarch64, the GPU lock
installs only on x86-64, and the GPU layer, copied into the core's site-packages, never holds a
package that the core already installs.

The core venv is built from build.lock and requirements.lock, the GPU layer from gpu.lock, and
the engine-test image adds test.lock to the venv. psutil carries a Windows-only marker from PySCF
and is installed on neither Linux architecture."""

from pathlib import Path

from packaging.markers import Marker

ENGINE = Path(__file__).parents[2] / "container" / "engine"
CORE_LOCKS = ("build.lock", "requirements.lock")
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
            if name != "psutil":
                assert _installs(marker, X86_64) and _installs(marker, AARCH64), (lock, name)


def test_the_gpu_lock_holds_exactly_the_gpu_packages_and_installs_them_only_on_x86_64():
    gpu = _requirements("gpu.lock")
    assert set(gpu) == GPU_PACKAGES
    for name, (_, marker) in gpu.items():
        assert _installs(marker, X86_64) and not _installs(marker, AARCH64), name


def test_no_package_is_in_both_the_core_locks_and_the_gpu_lock():
    gpu = set(_requirements("gpu.lock"))
    for lock in CORE_LOCKS:
        assert gpu.isdisjoint(_requirements(lock)), lock


def test_a_package_in_several_engine_locks_has_the_same_version_in_each():
    versions: dict[str, set[str]] = {}
    for lock in (*CORE_LOCKS, "gpu.lock", "test.lock"):
        for name, (version, _) in _requirements(lock).items():
            versions.setdefault(name, set()).add(version)
    assert {name: found for name, found in versions.items() if len(found) > 1} == {}
