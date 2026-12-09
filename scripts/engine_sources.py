"""Write and check the source links of the engine images.

Usage: engine_sources.py index        rewrite the section "Source links" of SOURCES-index.md
       engine_sources.py check        check the manifests and the section offline
       engine_sources.py check-links  send a HEAD request to every link

The manifests are container/engine/source-debs.txt, the source package of every Ubuntu package in
the apt-debs lists with its files (written by scripts/apt-debs.sh), and
container/engine/sources.json, the source of every other component under the GPL, the LGPL or the
MPL. index writes, at the end of container/engine/licenses/SOURCES-index.md, the link to each
source: the .dsc of each Ubuntu source package at the pinned snapshot of Ubuntu's archive, which
keeps every file it has published, and each upstream source at a fixed commit or as a file with
its SHA-256. Every image copies that file into /opt/qcw/licenses/SOURCES.md.

check reports a pinned package with no source, a source package with no .dsc, a link with no
commit or SHA-256, and an index section that differs from what index writes.
tests/invariants/test_engine_source_manifest.py runs it.

check-links fails on a link that answers 404 or another 4xx. A link whose server keeps answering
5xx or does not answer after the retries gives a warning and no failure, because the snapshot
service is often unavailable for hours, and that does not mean the source is missing. The script
uses only the standard library.
"""

import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path("container") / "engine"
INDEX = ENGINE / "licenses" / "SOURCES-index.md"
HEADING = "## Source links"
VARIANTS = {"core": "cpu, gpu, cpu-full, gpu-full", "gpu": "gpu, gpu-full",
            "qmmm": "cpu-full, gpu-full", "materials": "cpu-full, gpu-full"}
LISTS = {"cpu-amd64": "cpu, cpu-full (amd64)", "cpu-arm64": "cpu, cpu-full (arm64)",
         "gpu-amd64": "gpu, gpu-full (amd64)"}
WAITS = (10, 30, 60, 0)
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT_URL = re.compile(r"https://\S+/tree/[0-9a-f]{40}")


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


def snapshot_url(pool_path: str, snapshot_time: str) -> str:
    return f"https://snapshot.ubuntu.com/ubuntu/{snapshot_time}/{pool_path}"


def _dsc(entries: list[tuple[str, str]]) -> str | None:
    return next((path for path, _ in entries if path.endswith(".dsc")), None)


def index_section(root: Path) -> str:
    """The section "Source links" that ends SOURCES-index.md."""
    snapshot_time = snapshot(root)
    built_from, files = read_source_debs(root)
    binaries: dict[str, list[str]] = {}
    images: dict[str, list[str]] = {}
    for name, pins in read_apt_debs(root).items():
        for pin in pins:
            source = built_from.get(pin)
            if source is None:
                continue
            if pin not in binaries.setdefault(source, []):
                binaries[source].append(pin)
            if LISTS[name] not in images.setdefault(source, []):
                images[source].append(LISTS[name])
    lines = [
        HEADING, "",
        "Written by `scripts/engine_sources.py index` from `container/engine/source-debs.txt` and "
        "`container/engine/sources.json`.", "",
        "### Ubuntu packages", "",
        "The build installs these Ubuntu packages on the base image from the snapshot "
        f"{snapshot_time} of Ubuntu's archive (https://snapshot.ubuntu.com), which keeps every "
        "file it has published. Each link is the `.dsc` of the exact source version at that "
        "snapshot, and the source files it names are in the same folder. Each package's licence "
        "is in `/usr/share/doc/<package>/copyright`.", "",
    ]
    for source in sorted(files):
        name, version = source.split("=", 1)
        built = ", ".join(sorted(binaries.get(source, [])))
        where = "; ".join(images.get(source, []))
        dsc = _dsc(files[source])
        lines.append(f"- `{name}` {version}, the source of {built}, in {where}: "
                     f"{snapshot_url(dsc, snapshot_time) if dsc else '(no .dsc)'}")
    lines += [
        "", "### Other components", "",
        "Each layer's section below names its components by these names. A link to a "
        "repository names the commit, and a link to a file gives its SHA-256.", "",
    ]
    for component in read_components(root):
        lines.append(f"- `{component['id']}`: {component['name']}. {component['licence']}; "
                     f"{component['layer']} layer, in {VARIANTS[component['layer']]}.")
        for link in component["links"]:
            target = link.get("url") or f"`{link.get('path')}`"
            sha = f", SHA-256 {link['sha256']}" if link.get("sha256") else ""
            lines.append(f"  - {link['label']}: {target}{sha}")
    return "\n".join(lines) + "\n"


def index_text(root: Path) -> str:
    """SOURCES-index.md with its section "Source links" as index_section writes it."""
    text = (root / INDEX).read_text(encoding="utf-8")
    head = text.split(HEADING, 1)[0].rstrip()
    return head + "\n\n" + index_section(root)


def problems(root: Path) -> list[str]:
    """What the manifests or the index lack, one line each; empty when complete."""
    found = []
    built_from, files = read_source_debs(root)
    for name, pins in read_apt_debs(root).items():
        found += [f"apt-debs-{name}.txt: {pin} has no source package in source-debs.txt"
                  for pin in pins if pin not in built_from]
    for source in sorted(set(built_from.values())):
        dsc = _dsc(files.get(source, []))
        name, version = source.split("=", 1)
        if dsc is None:
            found.append(f"source-debs.txt: {source} has no .dsc file")
        elif dsc.rsplit("/", 1)[-1] != f"{name}_{version.split(':', 1)[-1]}.dsc":
            found.append(f"source-debs.txt: {dsc} is not the .dsc of {source}")
    for entries in files.values():
        found += [f"source-debs.txt: {path} has no SHA-256" for path, sha in entries
                  if not SHA256.fullmatch(sha)]
    for component in read_components(root):
        for link in component.get("links") or [{"label": "(no links)"}]:
            label = f"sources.json: {component['id']}: {link['label']}"
            url, path, sha = link.get("url"), link.get("path"), link.get("sha256", "")
            if not url and not path:
                found.append(f"{label} has no URL or repository path")
            elif sha and not SHA256.fullmatch(sha):
                found.append(f"{label} has a malformed SHA-256")
            elif not sha and not (url and COMMIT_URL.fullmatch(url)):
                found.append(f"{label} names no commit and no SHA-256")
    if not found and (root / INDEX).read_text(encoding="utf-8") != index_text(root):
        found.append(f"{INDEX.as_posix()} differs from the manifests; "
                     "run python scripts/engine_sources.py index")
    return found


def links(root: Path) -> list[str]:
    """Every source link of the section "Source links", in order."""
    return [url for line in index_section(root).splitlines() if line.lstrip().startswith("- ")
            for url in re.findall(r"https://[^\s,)]+", line)]


def head_status(url: str) -> int | None:
    """The HTTP status of URL after redirects, or None when the server does not answer."""
    for method in ("HEAD", "GET"):
        request = urllib.request.Request(url, method=method,
                                         headers={"User-Agent": "engine-sources-check"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.status
        except urllib.error.HTTPError as error:
            if error.code != 405 or method == "GET":  # 405: the server refuses HEAD
                return error.code
        except OSError:
            return None
    return None


def check_links(urls: list[str], status: Callable[[str], int | None] = head_status,
                waits=WAITS) -> tuple[list[str], list[str]]:
    """(failures, warnings): a 4xx fails, a 5xx or no answer after the retries warns."""
    failures, warnings = [], []
    for url in urls:
        for wait in waits:
            code = status(url)
            if code is not None and code < 500:
                break
            if wait:
                time.sleep(wait)
        if code is not None and 400 <= code < 500:
            failures.append(f"{url}: HTTP {code}")
        elif code is None or code >= 500:
            warnings.append(f"{url}: {'no answer' if code is None else f'HTTP {code}'} "
                            "after retries")
    return failures, warnings


def main(argv: list[str]) -> int:
    args = list(argv)
    root = ROOT
    if "--root" in args:
        index = args.index("--root")
        root = Path(args[index + 1])
        del args[index:index + 2]
    if args == ["index"]:
        (root / INDEX).write_text(index_text(root), encoding="utf-8", newline="\n")
        return 0
    if args == ["check"]:
        found = problems(root)
        for line in found:
            print(line, file=sys.stderr)
        if found:
            return 1
        _, files = read_source_debs(root)
        print(f"The source links are complete: {len(files)} Ubuntu source packages, "
              f"{len(read_components(root))} other components, {len(links(root))} links.")
        return 0
    if args == ["check-links"]:
        urls = links(root)
        failures, warnings = check_links(urls)
        for line in warnings:
            print(f"::warning::{line}")
        for line in failures:
            print(f"::error::{line}")
        print(f"{len(urls)} links: {len(failures)} missing, {len(warnings)} not answering")
        return 1 if failures else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
