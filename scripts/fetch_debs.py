"""Download the pinned Ubuntu .deb files of the engine images into one folder, checking each
against its SHA-256, so that a build can take them from there with
`docker build --build-context debs=<folder>` (the debs stage in container/engine/Dockerfile).

The Ubuntu snapshot service and Launchpad each stop answering for minutes at a time, and a
build step that waits inside BuildKit fails the whole image. CI runs this script before the
build and keeps the folder in its cache, keyed by the pinned lists, so a build normally needs
no Ubuntu server at all. Each file is tried from the same sources as os-packages.sh: the
snapshot's pool, Launchpad's copy of the primary archive, then the live archive's pool.

Usage: python scripts/fetch_debs.py <folder> container/engine/apt-debs-cpu-amd64.txt ...
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SNAPSHOT = "20261124T000000Z"
ARCHIVES = {"amd64": "http://archive.ubuntu.com/ubuntu",
            "arm64": "http://ports.ubuntu.com/ubuntu-ports"}
WAITS = (10, 30, 60, 120, 240, 300, 300, 300, 300, 0)  # about 30 minutes in all


def pinned(list_file: Path) -> list[tuple[str, str]]:
    """(pool path, sha256) for each line of an apt-debs list."""
    found = []
    for line in list_file.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            path, sha, *_ = line.split()
            found.append((path, sha))
    return found


def sources(path: str, arch: str, snapshot: str = SNAPSHOT) -> list[str]:
    name = path.rsplit("/", 1)[-1]
    return [f"https://snapshot.ubuntu.com/ubuntu/{snapshot}/{path}",
            f"https://launchpad.net/ubuntu/+archive/primary/+files/{name}",
            f"{ARCHIVES[arch]}/{path}"]


def matches(file: Path, sha: str) -> bool:
    return file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() == sha


def fetch(path: str, sha: str, arch: str, folder: Path, waits=WAITS, opener=urllib.request.urlopen,
          sleep=time.sleep) -> str:
    """Put one file in `folder` and return where it came from; raise RuntimeError when no
    source serves it with the pinned SHA-256 after every round."""
    target = folder / path.rsplit("/", 1)[-1]
    if matches(target, sha):
        return "already present"
    for wait in waits:
        for url in sources(path, arch):
            try:
                with opener(url, timeout=60) as answer:
                    data = answer.read()
            except (urllib.error.URLError, TimeoutError, OSError):
                continue
            if hashlib.sha256(data).hexdigest() == sha:
                target.write_bytes(data)
                return url
        if wait:
            print(f"{target.name}: no source answered; retrying in {wait} s", file=sys.stderr)
            sleep(wait)
    raise RuntimeError(f"No source served {target.name} with SHA-256 {sha}.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("lists", nargs="+", type=Path)
    args = parser.parse_args(argv)
    args.folder.mkdir(parents=True, exist_ok=True)
    for list_file in args.lists:
        arch = "arm64" if "arm64" in list_file.name else "amd64"
        for path, sha in pinned(list_file):
            print(f"{path.rsplit('/', 1)[-1]}: {fetch(path, sha, arch, args.folder)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
