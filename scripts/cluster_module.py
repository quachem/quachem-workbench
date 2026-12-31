"""The files a cluster's operators install the quachem-engine module from (cluster-module/).

    python scripts/cluster_module.py --write     write cluster-module/packages.md from the locks
    python scripts/cluster_module.py dist        make dist/quachem-engine-module-<version>.tar.gz

The archive holds cluster-module/, the engine's lock files and the engine version, and is
attached to each GitHub release (RELEASING.md). The same files always give the same archive.
"""

import argparse
import gzip
import io
import re
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCKS = {
    "requirements.lock": "The engine",
    "build.lock": "Build tools for the two source packages",
    "gpu.lock": "GPU packages, only with --gpu",
}
FILES = ("README.md", "install.sh", "packages.md", "quachem-engine.tcl")
_PIN = re.compile(r"^([A-Za-z0-9_.-]+)(?:==([^ ;]+)| @ (\S+))(?: ; (.*?))? \\$")
INTRODUCTION = """# Packages in the quachem-engine module

`scripts/cluster_module.py` writes this list from the lock files. Every package comes from pypi.org, except where the list gives an address. The lock files hold the SHA-256 of each file that may be installed. The licences are recorded in [docs/decisions.md](https://github.com/quachem/quachem-workbench/blob/main/docs/decisions.md#dependency-licences).
"""  # noqa: E501


def engine_version(root: Path = ROOT) -> str:
    text = (root / "src" / "qchem_workbench" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'^ENGINE_VERSION = "([^"]+)"', text, re.M).group(1)


def pins(lock: str) -> list[tuple[str, str]]:
    """(package, version or address) of each package a lock installs on Linux."""
    found = []
    for line in lock.splitlines():
        match = _PIN.match(line)
        if match and "win32" not in (match.group(4) or ""):
            found.append((match.group(1), match.group(2) or match.group(3)))
    return found


def package_list(root: Path = ROOT) -> str:
    parts = [INTRODUCTION]
    for name, title in LOCKS.items():
        rows = pins((root / "container" / "engine" / name).read_text(encoding="utf-8"))
        parts.append(f"## {title} (`{name}`, {len(rows)} packages)\n\n"
                     "| Package | Version |\n|---|---|\n"
                     + "".join(f"| {package} | {version} |\n" for package, version in rows))
    return "\n".join(parts)


def archive_files(root: Path = ROOT) -> dict[str, bytes]:
    files = {name: (root / "cluster-module" / name).read_bytes() for name in FILES}
    files |= {name: (root / "container" / "engine" / name).read_bytes() for name in LOCKS}
    files["VERSION"] = f"{engine_version(root)}\n".encode()
    return {name: data.replace(b"\r\n", b"\n") for name, data in sorted(files.items())}


def write_archive(folder: Path, root: Path = ROOT) -> Path:
    name = f"quachem-engine-module-{engine_version(root)}"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for path, data in archive_files(root).items():
            info = tarfile.TarInfo(f"{name}/{path}")
            info.size, info.mode = len(data), 0o755 if path.endswith(".sh") else 0o644
            tar.addfile(info, io.BytesIO(data))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.tar.gz"
    target.write_bytes(gzip.compress(buffer.getvalue(), mtime=0))
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", type=Path, help="where to put the archive")
    parser.add_argument("--write", action="store_true", help="write packages.md")
    args = parser.parse_args()
    if args.write:
        (ROOT / "cluster-module" / "packages.md").write_text(package_list(), encoding="utf-8",
                                                             newline="\n")
    if args.folder:
        print(write_archive(args.folder))
    if not args.write and not args.folder:
        parser.error("give --write or a folder")


if __name__ == "__main__":
    main()
