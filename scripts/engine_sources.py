"""Write the source bundle of the engine images, or check its manifest.

Usage: engine_sources.py bundle OUT.tar.gz [--version V] [--cache DIR] [--root DIR]
       engine_sources.py check [--root DIR]

bundle downloads the source of every Ubuntu package that the images install
(container/engine/source-debs.txt) and of every upstream component under the GPL, the LGPL or the
MPL (container/engine/sources.json), checks each file against its pinned SHA-256 and writes
OUT.tar.gz with one folder, engine-sources-<V>: README.md lists each component, its licence and
the images that hold it, SHA256SUMS lists every file, ubuntu/<source>_<version>/ holds each
Ubuntu source package and upstream/<id>/ each upstream component. V defaults to ENGINE_VERSION.
The archive is deterministic (sorted names, no times or owners, gzip without a time), so the
same manifest always gives the same bytes. Each release publishes it beside engine-images.json.

An Ubuntu file is tried from the snapshot's pool, Launchpad's copy of the primary archive and the
live archive's pool (which keeps only current versions), the order container/engine/os-packages.sh
uses, and each round of sources is retried after a wait, because the snapshot service fails for
long periods. The pinned SHA-256 checks each file, whichever server sends it. --cache keeps the
downloads in DIR and reuses a file whose SHA-256 matches.

check reads the manifest without downloading: every package of every apt-debs list has its
source package, each source package has a .dsc, and every file has a SHA-256 and a source.
tests/invariants/test_engine_sources.py runs it. The script uses only the standard library.
"""

import gzip
import hashlib
import io
import json
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path("container") / "engine"
VARIANTS = {"core": "cpu, gpu, cpu-full, gpu-full", "gpu": "gpu, gpu-full",
            "qmmm": "cpu-full, gpu-full", "materials": "cpu-full, gpu-full"}
LISTS = {"cpu-amd64": "cpu, cpu-full (amd64)", "cpu-arm64": "cpu, cpu-full (arm64)",
         "gpu-amd64": "gpu, gpu-full (amd64)"}
WAITS = (10, 30, 60, 120, 0)
CHUNK = 1 << 20

Fetch = Callable[[list[str], str, Path], None]


def _rows(path: Path) -> list[list[str]]:
    return [line.split() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def read_apt_debs(root: Path) -> dict[str, list[str]]:
    """<base>-<arch> -> the package pins of its apt-debs list."""
    return {path.stem.removeprefix("apt-debs-"): [row[2] for row in _rows(path)]
            for path in sorted((root / ENGINE).glob("apt-debs-*.txt"))}


def read_source_debs(root: Path) -> tuple[dict[str, str], dict[str, list[tuple[str, str]]]]:
    """(binary pin -> source pin, source pin -> [(pool path, sha256)])."""
    built_from: dict[str, str] = {}
    files: dict[str, list[tuple[str, str]]] = {}
    for row in _rows(root / ENGINE / "source-debs.txt"):
        if row[0] == "binary":
            built_from[row[1]] = row[2]
        else:
            files.setdefault(row[2], []).append((row[0], row[1]))
    return built_from, files


def read_components(root: Path) -> list[dict]:
    return json.loads((root / ENGINE / "sources.json").read_text(encoding="utf-8"))["components"]


def snapshot(root: Path) -> str:
    text = (root / ENGINE / "Dockerfile").read_text(encoding="utf-8")
    return re.search(r"^ARG UBUNTU_SNAPSHOT=(\S+)$", text, re.MULTILINE).group(1)


def engine_version(root: Path) -> str:
    text = (root / "src" / "qchem_workbench" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'^ENGINE_VERSION = "(.+)"$', text, re.MULTILINE).group(1)


def ubuntu_urls(pool_path: str, snapshot_time: str) -> list[str]:
    name = pool_path.rsplit("/", 1)[-1]
    return [f"https://snapshot.ubuntu.com/ubuntu/{snapshot_time}/{pool_path}",
            f"https://launchpad.net/ubuntu/+archive/primary/+files/{name}",
            f"http://archive.ubuntu.com/ubuntu/{pool_path}"]


def problems(root: Path) -> list[str]:
    """What the manifest lacks, one line each; empty when the bundle can be built."""
    found = []
    built_from, files = read_source_debs(root)
    for name, pins in read_apt_debs(root).items():
        found += [f"apt-debs-{name}.txt: {pin} has no source package in source-debs.txt"
                  for pin in pins if pin not in built_from]
    for source in sorted(set(built_from.values())):
        if not any(path.endswith(".dsc") for path, _ in files.get(source, [])):
            found.append(f"source-debs.txt: {source} has no .dsc file")
    for entries in files.values():
        found += [f"source-debs.txt: {path} has no SHA-256" for path, sha in entries
                  if not re.fullmatch(r"[0-9a-f]{64}", sha)]
    for component in read_components(root):
        for entry in component.get("files") or [{"name": "(no files)"}]:
            label = f"sources.json: {component['id']}/{entry['name']}"
            if not re.fullmatch(r"[0-9a-f]{64}", entry.get("sha256", "")):
                found.append(f"{label} has no SHA-256")
            if not entry.get("urls") and not entry.get("path"):
                found.append(f"{label} has no URL or repository path")
    return found


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(urls: list[str], sha256: str, dest: Path, waits=WAITS) -> None:
    """Download DEST from the first of URLS that serves a file with SHA256. Each round tries the
    URLs in order, and a round that finds none waits before the next."""
    partial = dest.with_name(dest.name + ".part")
    for wait in waits:
        for url in urls:
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "engine-sources"})
                with urllib.request.urlopen(request, timeout=60) as response, \
                        partial.open("wb") as out:
                    shutil.copyfileobj(response, out, CHUNK)
            except OSError as error:
                print(f"{dest.name}: {url}: {error}", file=sys.stderr)
                partial.unlink(missing_ok=True)
                continue
            if _sha256(partial) == sha256:
                partial.replace(dest)
                return
            print(f"{dest.name}: {url} served a file with another SHA-256", file=sys.stderr)
            partial.unlink(missing_ok=True)
        if wait:
            print(f"{dest.name}: no source served it; retrying in {wait} s", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"No source served file {dest.name} with SHA-256 {sha256}.")


def _plan(root: Path) -> list[tuple[str, str, list[str] | None, Path | None]]:
    """(path in the bundle, sha256, URLs or None, repository file or None) for each file."""
    snapshot_time = snapshot(root)
    _, files = read_source_debs(root)
    plan = []
    for source, entries in files.items():
        folder = "ubuntu/" + source.replace("=", "_")
        for path, sha in entries:
            plan.append((f"{folder}/{path.rsplit('/', 1)[-1]}", sha,
                         ubuntu_urls(path, snapshot_time), None))
    for component in read_components(root):
        for entry in component["files"]:
            local = root / entry["path"] if "path" in entry else None
            plan.append((f"upstream/{component['id']}/{entry['name']}", entry["sha256"],
                         entry.get("urls"), local))
    return sorted(plan)


def readme(root: Path, version: str) -> str:
    built_from, files = read_source_debs(root)
    images: dict[str, list[str]] = {}
    binaries: dict[str, set[str]] = {}
    for name, pins in read_apt_debs(root).items():
        for pin in pins:
            source = built_from[pin]
            binaries.setdefault(source, set()).add(pin)
            if LISTS[name] not in images.setdefault(source, []):
                images[source].append(LISTS[name])
    lines = [
        f"# Sources of the Quachem engine images {version}", "",
        f"This archive holds the complete source of every component of the engine images "
        f"`ghcr.io/quachem/engine:{version}-<variant>` that is under the GPL, the LGPL or the "
        "MPL, and of every Ubuntu package that the image build installs. Each workbench release "
        "that lists these images in its `engine-images.json` publishes this archive beside it "
        "(https://github.com/quachem/quachem-workbench/releases).", "",
        "The image itself is built from `container/engine/Dockerfile` of "
        "https://github.com/quachem/quachem-workbench at the commit in the image's label "
        "`org.opencontainers.image.revision`, and that Dockerfile rebuilds the image. The "
        "licence files of each layer are in the image's `/opt/qcw/licenses`, and "
        "`/opt/qcw/licenses/SOURCES.md` says which component each folder below belongs to.", "",
        "`SHA256SUMS` lists the SHA-256 of every file. The SHA-256 of each Ubuntu file comes "
        "from the archive's signed indexes, and that of each upstream file was pinned when it "
        "was added to `container/engine/sources.json`.", "",
        "## Upstream components", "",
        "| Folder | Component | Licence | Layer | Images |", "|---|---|---|---|---|",
    ]
    for component in sorted(read_components(root), key=lambda c: c["id"]):
        lines.append(f"| `upstream/{component['id']}` | {component['name']} | "
                     f"{component['licence']} | {component['layer']} | "
                     f"{VARIANTS[component['layer']]} |")
    lines += [
        "", "## Ubuntu source packages", "",
        "Each Ubuntu package's licence is in the image's `/usr/share/doc/<package>/copyright` "
        "and in the `debian/copyright` file of its source. The images' base layers come from "
        "the pinned `ubuntu:24.04` and `nvidia/cuda` base images, which this archive does not "
        "cover.", "",
        "| Folder | Binary packages | Images |", "|---|---|---|",
    ]
    for source in sorted(files):
        lines.append(f"| `ubuntu/{source.replace('=', '_')}` | "
                     f"{', '.join(sorted(binaries.get(source, [])))} | "
                     f"{'; '.join(images.get(source, []))} |")
    return "\n".join(lines) + "\n"


def _add(tar: tarfile.TarFile, name: str, data: bytes | None = None, path: Path | None = None):
    info = tarfile.TarInfo(name)
    info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
    if data is None and path is None:
        info.type, info.mode = tarfile.DIRTYPE, 0o755
        tar.addfile(info)
        return
    info.mode = 0o644
    if path is not None:
        info.size = path.stat().st_size
        with path.open("rb") as stream:
            tar.addfile(info, stream)
    else:
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))


def bundle(root: Path, out: Path, version: str, cache: Path | None = None,
           fetch: Fetch = fetch) -> None:
    plan = _plan(root)
    with tempfile.TemporaryDirectory() as temporary:
        store = cache or Path(temporary)
        store.mkdir(parents=True, exist_ok=True)
        local: dict[str, Path] = {}
        for name, sha, urls, repo_file in plan:
            if repo_file is not None:
                if _sha256(repo_file) != sha:
                    raise RuntimeError(f"{repo_file} differs from its pinned SHA-256 {sha}.")
                local[name] = repo_file
                continue
            target = store / sha / name.rsplit("/", 1)[-1]
            if not (target.is_file() and _sha256(target) == sha):
                target.parent.mkdir(parents=True, exist_ok=True)
                fetch(urls, sha, target)
                if _sha256(target) != sha:
                    raise RuntimeError(f"{name} differs from its pinned SHA-256 {sha}.")
            local[name] = target
        text = readme(root, version).encode("utf-8")
        sums = {name: sha for name, sha, _, _ in plan}
        sums["README.md"] = hashlib.sha256(text).hexdigest()
        sums_text = "".join(f"{sums[name]}  {name}\n" for name in sorted(sums)).encode("utf-8")
        top = f"engine-sources-{version}"
        folders = sorted({top} | {f"{top}/{'/'.join(name.split('/')[:i])}"
                                  for name, *_ in plan for i in (1, 2)})
        members: list[tuple[str, bytes | None, Path | None]] = [(f, None, None) for f in folders]
        members += [(f"{top}/README.md", text, None), (f"{top}/SHA256SUMS", sums_text, None)]
        members += [(f"{top}/{name}", None, local[name]) for name, *_ in plan]
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("wb") as raw, \
                gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz, \
                tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
            for name, data, path in sorted(members, key=lambda m: m[0]):
                _add(tar, name, data, path)


def main(argv: list[str]) -> int:
    args = list(argv)
    options = {}
    for option in ("--version", "--cache", "--root"):
        if option in args:
            index = args.index(option)
            options[option] = args[index + 1]
            del args[index:index + 2]
    root = Path(options.get("--root", ROOT))
    if args == ["check"]:
        found = problems(root)
        for line in found:
            print(line, file=sys.stderr)
        if found:
            return 1
        _, files = read_source_debs(root)
        print(f"The source manifest is complete: {len(files)} source packages, "
              f"{len(read_components(root))} upstream components.")
        return 0
    if len(args) == 2 and args[0] == "bundle":
        found = problems(root)
        if found:
            print("\n".join(found), file=sys.stderr)
            return 1
        out = Path(args[1])
        cache = Path(options["--cache"]) if "--cache" in options else None
        bundle(root, out, options.get("--version") or engine_version(root), cache)
        _, files = read_source_debs(root)
        print(f"{out}: {out.stat().st_size / 1e6:.1f} MB, {len(files)} Ubuntu source packages, "
              f"{len(read_components(root))} upstream components")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
