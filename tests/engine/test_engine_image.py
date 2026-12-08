import json
import os
import platform
import subprocess
from importlib.metadata import distribution, version
from pathlib import Path

from packaging.markers import Marker

ENGINE = Path(__file__).parents[2] / "container" / "engine"
PINS = ENGINE / "requirements.txt"
LOCK = ENGINE / "requirements.lock"
# The pinned Ubuntu packages of this machine's image (scripts/apt-versions.sh).
APT = ENGINE / {"x86_64": "apt-packages.txt",
                "aarch64": "apt-packages-arm64.txt"}[platform.machine()]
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
    for line in PINS.read_text().splitlines():
        if found := _requirement(line):
            name, pinned = found
            assert version(name) == pinned, name


def test_installed_engine_packages_match_the_hashed_lock():
    pins = _locked(LOCK)
    assert len(pins) >= 20  # 24 on aarch64, which leaves out the GPU packages
    for name, locked in pins.items():
        assert version(name) == locked, name


def test_every_requirement_in_the_engine_lock_carries_a_sha256_hash():
    joined = LOCK.read_text(encoding="utf-8").replace("\\\n", " ")
    requirements = [line.strip() for line in joined.splitlines()
                    if line.strip() and not line.strip().startswith("#")]
    assert len(requirements) >= 25
    for line in requirements:
        assert "--hash=sha256:" in line, line


def test_pyscf_properties_is_installed_from_the_pinned_commit_archive():
    direct = json.loads(distribution("pyscf-properties").read_text("direct_url.json"))
    assert direct["url"] == (
        f"https://github.com/pyscf/properties/archive/{PROPERTIES_COMMIT}.tar.gz"
    )
    assert direct["archive_info"]["hashes"]["sha256"]


def test_installed_ubuntu_packages_match_the_pinned_versions():
    for line in APT.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, pinned = line.strip().split("=", 1)
        installed = subprocess.run(["dpkg-query", "-W", "-f=${Version}", name],
                                   capture_output=True, text=True, check=True).stdout
        assert installed == pinned, name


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
SITE = Path(distribution("gpu4pyscf-cuda12x").locate_file(""))
LIBXC_SO = SITE / "gpu4pyscf" / "lib" / "deps" / "lib" / "libxc.so"


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _calls_to(path: Path, symbol: str) -> int:
    """How many call or jmp rel32 instructions in .text target `symbol` (ELF64, x86-64)."""
    import struct

    import numpy as np

    data = path.read_bytes()
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x3A)
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize)
                for i in range(shnum)]
    names = sections[shstrndx]

    def name(sec):
        start = names[4] + sec[0]
        return data[start:data.index(b"\0", start)].decode()

    by_name = {name(s): s for s in sections}
    symtab, strtab, text = by_name[".symtab"], by_name[".strtab"], by_name[".text"]
    target = None
    for off in range(symtab[4], symtab[4] + symtab[5], 24):
        st_name, _, _, _, st_value, _ = struct.unpack_from("<IBBHQQ", data, off)
        start = strtab[4] + st_name
        if data[start:data.index(b"\0", start)] == symbol.encode():
            target = st_value
            break
    assert target, f"{symbol} is not defined in the symbol table"
    assert text[3] <= target < text[3] + text[5], f"{symbol} is not in .text"
    code = np.frombuffer(data, dtype=np.uint8, count=text[5], offset=text[4])
    hits = 0
    for opcode in (0xE8, 0xE9):
        at = np.nonzero(code[:-4] == opcode)[0]
        rel = (code[at + 1].astype(np.int64) | code[at + 2].astype(np.int64) << 8
               | code[at + 3].astype(np.int64) << 16 | code[at + 4].astype(np.int64) << 24)
        rel = np.where(rel >= 2**31, rel - 2**32, rel)
        hits += int(np.count_nonzero(text[3] + at + 5 + rel == target))
    return hits


def _libxc_entry() -> dict:
    entry, = (e for e in json.loads(RECORD.read_text(encoding="utf-8"))["patches"]
              if e["name"] == "libxc-host-memory")
    return entry


def test_the_image_records_the_libxc_host_memory_patch_with_the_sha256_of_the_repository_file():
    entry = _libxc_entry()
    assert (entry["name"], entry["sha256"]) == ("libxc-host-memory", _sha256(PATCH))
    assert entry["source_commit"] == "ec51bd32dcac670abf01a41001239c6b968d6381"
    assert entry["libxc_commit"] == "f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9"


def test_the_installed_libxc_library_is_the_one_the_patch_record_names():
    entry = _libxc_entry()
    assert _sha256(LIBXC_SO) == entry["library_sha256"]


def test_the_installed_libxc_library_never_calls_cuda_malloc_managed():
    # cudaMalloc is called, so the scan does find calls; none of them is to cudaMallocManaged.
    assert _calls_to(LIBXC_SO, "cudaMalloc") > 0
    assert _calls_to(LIBXC_SO, "cudaMallocManaged") == 0


def test_the_patch_record_names_the_installed_libxc_wheel_it_replaced():
    entry = _libxc_entry()
    assert entry["replaces_wheel"] == (
        f"gpu4pyscf-libxc-cuda12x=={version('gpu4pyscf-libxc-cuda12x')}")


def test_the_image_keeps_libxc_licence_and_the_patches_applied_to_its_sources():
    sources = Path("/opt/qcw/sources")
    assert "Mozilla Public License Version 2.0" in (sources / "libxc-COPYING").read_text("utf-8")
    # The MPL Source Code Form: the unmodified Libxc source of the commit of tag 7.1.2.
    tarball = sources / "libxc-7.1.2-f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9.tar.gz"
    assert tarball.stat().st_size > 1_000_000
    assert _sha256(sources / "libxc-host-memory-7.1.2.patch") == _sha256(PATCH)
    assert _sha256(sources / "libxc_prune.patch") == (
        "e99235ecd9c6fb19d8de9d105de7dfc588135441d637e5eb9210fe15d838feda")
