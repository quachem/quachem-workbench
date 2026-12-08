"""The engine lock installs on x86-64 and aarch64: the GPU packages carry an x86-64 marker, and
every other package installs on both.

fastrlock is reached only through CuPy, and packaging only through GPU4PySCF, so the lock gives
them the same marker; build.lock installs packaging on both architectures. psutil carries a
Windows-only marker from PySCF and is installed on neither Linux architecture."""

from pathlib import Path

from packaging.markers import Marker

LOCK = Path(__file__).parents[2] / "container" / "engine" / "requirements.lock"
X86_ONLY = {"gpu4pyscf-cuda12x", "gpu4pyscf-libxc-cuda12x", "cupy-cuda12x", "cutensor-cu12",
            "fastrlock", "packaging"}
AARCH64 = {"platform_machine": "aarch64", "sys_platform": "linux", "python_version": "3.12"}
X86_64 = dict(AARCH64, platform_machine="x86_64")


def _requirements() -> dict[str, str | None]:
    """name -> marker text (None without a marker) for each requirement line of the lock."""
    found = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        if line and not line[0].isspace() and not line.startswith("#") and "==" in line:
            spec, _, marker = line.rstrip(" \\").partition(";")
            found[spec.split("==")[0].strip()] = marker.strip() or None
    return found


def test_only_the_gpu_packages_are_left_out_of_the_aarch64_install():
    left_out = {name for name, marker in _requirements().items()
                if marker and Marker(marker).evaluate(X86_64)
                and not Marker(marker).evaluate(AARCH64)}
    assert left_out == X86_ONLY


def test_the_gpu_packages_are_still_installed_on_x86_64():
    for name in X86_ONLY:
        assert Marker(_requirements()[name]).evaluate(X86_64), name

