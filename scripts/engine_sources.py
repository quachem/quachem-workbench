"""Write and check the source links of the engine images.

Usage: engine_sources.py index        rewrite the section "Source links" of SOURCES-index.md
       engine_sources.py check        check the manifests and the section offline
       engine_sources.py check-links  send a HEAD request to every link
       engine_sources.py base         rewrite the lists of the base images' packages
       engine_sources.py check-installed <base>-<arch>
                                      check the installed packages that dpkg-query lists on stdin

The manifests are container/engine/source-debs.txt, the source package of every Ubuntu package in
the apt-debs lists with its files (written by scripts/apt-debs.sh), container/engine/sources.json,
the source of every other component under the GPL, the LGPL or the MPL, and the two lists of the
packages that come with the base images (written by base): container/engine/source-debs-base.txt,
the source package of each Ubuntu package of each base with its .dsc at a pinned snapshot, and
container/engine/base-packages-nonubuntu.txt, the packages that do not come from Ubuntu (NVIDIA's
CUDA packages) with each source package's licence and source. index writes, at the end of
container/engine/licenses/SOURCES-index.md, the link to each source: the .dsc of each Ubuntu
source package at a pinned snapshot of Ubuntu's archive, which keeps every file it has published,
each upstream source at a fixed commit or as a file with its SHA-256, and the licence and source
of each package that does not come from Ubuntu. Every image copies that file into
/opt/qcw/licenses/SOURCES.md.

check reports a pinned package with no source, a source package with no .dsc, a link with no
commit, SHA-256 or snapshot time, a non-Ubuntu package with no licence or source statement, and an
index section that differs from what index writes. tests/invariants/test_engine_source_manifest.py
runs it.

check-links fails on a link that answers 404 or another 4xx. A link whose server keeps answering
5xx or does not answer after the retries gives a warning and no failure, because the snapshot
service is often unavailable for hours, and that does not mean the source is missing.

base reads the dpkg status file of each base image that the Dockerfile pins (ubuntu and the CUDA
base, each for amd64 and arm64), through a BuildKit build that copies the file out and runs nothing
in the image, so it needs no emulation. It leaves out the packages that the build installs (the
apt-debs lists), because those are linked from source-debs.txt. It looks up the .dsc of each
Ubuntu source package at the base image's creation time rounded up to a whole day, in the
components main, universe, restricted and multiverse, and at later times when that version is
missing. A package whose maintainer is NVIDIA goes to base-packages-nonubuntu.txt, which keeps the
licence and source written for each of its source packages, and gives a source package new to one
list the statement written for the same source package and version in another list (the CUDA
base's amd64 and arm64 images share NVIDIA's source packages); any other new source package gets
empty fields, which check reports until they are written in.

check-installed reads the output of dpkg-query -W -f with the format
  ${db:Status-Status}\\t${Package}\\t${Version}\\t${source:Package}\\t${source:Version}
  \\t${Maintainer}\\n (one line; .github/workflows/engine-image.yml runs it)
in an image and fails when an installed package has neither a source link for its base (the same
source package and source version) nor an entry in base-packages-nonubuntu.txt. The pull-request
engine job runs it in every image it builds. The script uses only the standard library.
"""

import datetime
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path("container") / "engine"
INDEX = ENGINE / "licenses" / "SOURCES-index.md"
HEADING = "## Source links"
VARIANTS = {"core": "cpu, gpu, cpu-full, gpu-full", "gpu": "gpu, gpu-full",
            "qmmm": "cpu-full, gpu-full", "materials": "cpu-full, gpu-full"}
LISTS = {"cpu-amd64": "cpu, cpu-full (amd64)", "cpu-arm64": "cpu, cpu-full (arm64)",
         "gpu-amd64": "gpu, gpu-full (amd64)", "gpu-arm64": "gpu, gpu-full (arm64)"}
WAITS = (10, 30, 60, 0)
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT_URL = re.compile(r"https://\S+/tree/[0-9a-f]{40}")
SNAPSHOT_TIME = re.compile(r"\d{8}T\d{6}Z")
COMPONENTS = ("main", "universe", "restricted", "multiverse")
# The stage of each base in the Dockerfile, and the base's lists.
BASE_STAGES = {"cpu": "ubuntu", "gpu": "cuda"}
BASE_DEBS = ENGINE / "source-debs-base.txt"
NONUBUNTU = ENGINE / "base-packages-nonubuntu.txt"
# Later snapshots to try, in days after the base's own, when a version is missing from it.
LATER_DAYS = (1, 7, 30)
NVIDIA = re.compile(r"@nvidia\.com>", re.IGNORECASE)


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


def read_base_debs(root: Path) -> tuple[dict[str, dict[str, str]],
                                        dict[tuple[str, str], tuple[str, str]]]:
    """(list -> binary pin -> source pin, (list, source pin) -> (snapshot time, .dsc pool path))."""
    binaries: dict[str, dict[str, str]] = {}
    dscs: dict[tuple[str, str], tuple[str, str]] = {}
    path = root / BASE_DEBS
    for row in _rows(path) if path.exists() else []:
        if row[0] == "binary":
            binaries.setdefault(row[1], {})[row[2]] = row[3]
        elif row[0] == "dsc":
            dscs[(row[1], row[4])] = (row[2], row[3])
    return binaries, dscs


def read_nonubuntu(root: Path) -> tuple[dict[str, dict[str, str]],
                                        dict[tuple[str, str], tuple[str, str]]]:
    """(list -> binary pin -> source pin, (list, source pin) -> (licence, source statement))."""
    binaries: dict[str, dict[str, str]] = {}
    notes: dict[tuple[str, str], tuple[str, str]] = {}
    path = root / NONUBUNTU
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for line in lines:
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith("binary "):
            _, name, pin, source = line.split()
            binaries.setdefault(name, {})[pin] = source
        elif line.startswith("source "):
            head, licence, statement = (part.strip() for part in line.split("|", 2))
            _, name, source = head.split()
            notes[(name, source)] = (licence, statement)
    return binaries, notes


def base_names(root: Path) -> dict[str, str]:
    """cpu or gpu -> the image reference (name:tag) of its base in the Dockerfile."""
    text = (root / ENGINE / "Dockerfile").read_text(encoding="utf-8")
    return {base: re.search(rf"^FROM (\S+?)@sha256:[0-9a-f]{{64}} AS {stage}$", text,
                            re.MULTILINE).group(1)
            for base, stage in BASE_STAGES.items()}


def base_refs(root: Path) -> dict[str, str]:
    """cpu or gpu -> the base image pinned by digest in the Dockerfile."""
    text = (root / ENGINE / "Dockerfile").read_text(encoding="utf-8")
    return {base: re.search(rf"^FROM (\S+@sha256:[0-9a-f]{{64}}) AS {stage}$", text,
                            re.MULTILINE).group(1)
            for base, stage in BASE_STAGES.items()}


def read_components(root: Path) -> list[dict]:
    return json.loads((root / ENGINE / "sources.json").read_text(encoding="utf-8"))["components"]


def snapshot(root: Path) -> str:
    text = (root / ENGINE / "Dockerfile").read_text(encoding="utf-8")
    return re.search(r"^ARG UBUNTU_SNAPSHOT=(\S+)$", text, re.MULTILINE).group(1)


def snapshot_url(pool_path: str, snapshot_time: str) -> str:
    return f"https://snapshot.ubuntu.com/ubuntu/{snapshot_time}/{pool_path}"


def _dsc(entries: list[tuple[str, str]]) -> str | None:
    return next((path for path, _ in entries if path.endswith(".dsc")), None)


def _ubuntu_lines(entries: dict[tuple[str, str], tuple[list[str], list[str]]]) -> list[str]:
    """One line per (source pin, .dsc URL): its binary packages and the images that hold them."""
    lines = []
    for (source, url), (built, where) in sorted(entries.items()):
        name, version = source.split("=", 1)
        lines.append(f"- `{name}` {version}, the source of {', '.join(sorted(built))}, "
                     f"in {'; '.join(where)}: {url}")
    return lines


def _add(entries: dict, key: tuple[str, str], pins: list[str], where: str) -> None:
    built, images = entries.setdefault(key, ([], []))
    built += [pin for pin in pins if pin not in built]
    if where not in images:
        images.append(where)


def _by_source(pins: dict[str, str]) -> dict[str, list[str]]:
    sources: dict[str, list[str]] = {}
    for pin, source in pins.items():
        sources.setdefault(source, []).append(pin)
    return sources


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
        "Written by `scripts/engine_sources.py index` from `container/engine/source-debs.txt`, "
        "`container/engine/source-debs-base.txt`, `container/engine/base-packages-nonubuntu.txt` "
        "and `container/engine/sources.json`.", "",
        "### Ubuntu packages that the build installs", "",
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
    base_binaries, dscs = read_base_debs(root)
    other_binaries, notes = read_nonubuntu(root)
    names = base_names(root)
    lines += [
        "", "### Packages of the base images", "",
        "These packages come with the base images, which are pinned by digest. Each Ubuntu "
        "package links the `.dsc` of its exact source version at a snapshot of Ubuntu's archive "
        "at which that version is published, and the link names the snapshot time: the base "
        "image's creation day, or a later day when the version is missing from that snapshot. "
        "Each package's licence is in `/usr/share/doc/<package>/copyright`. The packages that "
        "do not come from Ubuntu are listed with their licence and source.",
    ]
    for base, image in names.items():
        lines += ["", f"#### `{image}`, the base of the {base} images", ""]
        entries: dict[tuple[str, str], tuple[list[str], list[str]]] = {}
        for name in LISTS:
            if not name.startswith(f"{base}-"):
                continue
            for source, pins in _by_source(base_binaries.get(name, {})).items():
                found = dscs.get((name, source))
                url = snapshot_url(found[1], found[0]) if found else "(no .dsc)"
                _add(entries, (source, url), pins, LISTS[name])
        lines += _ubuntu_lines(entries)
        others: dict[tuple[str, str], tuple[list[str], list[str]]] = {}
        for name in LISTS:
            if name.startswith(f"{base}-"):
                for source, pins in _by_source(other_binaries.get(name, {})).items():
                    _add(others, (source, "\x00".join(notes.get((name, source), ("", "")))),
                         pins, LISTS[name])
        if others:
            lines += ["", "The packages of this base that do not come from Ubuntu:", ""]
            for (source, note), (built, where) in sorted(others.items()):
                name, version = source.split("=", 1)
                licence, statement = note.split("\x00")
                lines.append(f"- `{name}` {version}, the source of {', '.join(sorted(built))}, "
                             f"in {'; '.join(where)}. Licence: {licence}. Source: {statement}.")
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
    found += base_problems(root)
    if not found and (root / INDEX).read_text(encoding="utf-8") != index_text(root):
        found.append(f"{INDEX.as_posix()} differs from the manifests; "
                     "run python scripts/engine_sources.py index")
    return found


def _dsc_name(source: str) -> str:
    name, version = source.split("=", 1)
    return f"{name}_{version.split(':', 1)[-1]}.dsc"


def base_problems(root: Path) -> list[str]:
    """What the lists of the base images' packages lack, one line each."""
    found = []
    binaries, dscs = read_base_debs(root)
    for name, pins in binaries.items():
        found += [f"{BASE_DEBS.name}: {name} {pin} has no .dsc for {source}"
                  for pin, source in pins.items() if (name, source) not in dscs]
    for (name, source), (when, path) in sorted(dscs.items()):
        if not SNAPSHOT_TIME.fullmatch(when):
            found.append(f"{BASE_DEBS.name}: {name} {source} names no snapshot time: {when}")
        elif not re.fullmatch(rf"pool/({'|'.join(COMPONENTS)})/[a-z0-9]+/[^/]+/"
                              rf"{re.escape(_dsc_name(source))}", path):
            found.append(f"{BASE_DEBS.name}: {path} is not the .dsc of {source}")
    others, notes = read_nonubuntu(root)
    for name, pins in others.items():
        for source in sorted(set(pins.values())):
            licence, statement = notes.get((name, source), ("", ""))
            if not licence:
                found.append(f"{NONUBUNTU.name}: {name} {source} has no licence")
            elif not statement:
                found.append(f"{NONUBUNTU.name}: {name} {source} has no source statement")
    return found


def links(root: Path) -> list[str]:
    """Every source link of the section "Source links", in order, each once."""
    found = [url.rstrip(".") for line in index_section(root).splitlines()
             if line.lstrip().startswith("- ")
             for url in re.findall(r"https://[^\s,;)]+", line)]
    return list(dict.fromkeys(found))


def head_status(url: str) -> int | None:
    """The HTTP status of URL after redirects, or None when the server does not answer."""
    for method in ("HEAD", "GET"):
        request = urllib.request.Request(url, method=method,
                                         headers={"User-Agent": "engine-sources-check"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status
        except urllib.error.HTTPError as error:
            if error.code != 405 or method == "GET":  # 405: the server refuses HEAD
                return error.code
        except OSError:
            return None
    return None


def check_links(urls: list[str], status: Callable[[str], int | None] = head_status,
                waits=WAITS, workers: int = 16) -> tuple[list[str], list[str]]:
    """(failures, warnings): a 4xx fails, a 5xx or no answer after the retries warns. The links
    are checked in parallel, because each one that the snapshot service answers with 5xx waits
    through every retry, and one at a time that took hours in CI."""

    def check(url: str) -> tuple[str | None, str | None]:
        code = None
        for wait in waits:
            code = status(url)
            if code is not None and code < 500:
                break
            if wait:
                time.sleep(wait)
        if code is not None and 400 <= code < 500:
            return f"{url}: HTTP {code}", None
        if code is None or code >= 500:
            return None, f"{url}: {'no answer' if code is None else f'HTTP {code}'} after retries"
        return None, None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(check, urls))
    return ([f for f, _ in results if f], [w for _, w in results if w])


Package = tuple[str, str, str, str, str]  # name, version, source, source version, maintainer


def parse_status(text: str) -> list[Package]:
    """The installed packages of a dpkg status file, in its order."""
    found = []
    for block in re.split(r"\n\s*\n", text):
        fields = dict(re.findall(r"^([A-Za-z0-9-]+): ?(.*)$", block, re.MULTILINE))
        if not fields.get("Status", "").endswith(" installed"):
            continue
        name, version = fields["Package"], fields["Version"]
        source = re.fullmatch(r"(\S+)(?: \((\S+)\))?", fields.get("Source", name))
        found.append((name, version, source.group(1), source.group(2) or version,
                      fields.get("Maintainer", "")))
    return found


def parse_dpkg_query(text: str) -> list[Package]:
    """The installed packages of a dpkg-query listing in the format that check-installed reads."""
    found = []
    for line in text.splitlines():
        if not line.strip():
            continue
        status, name, version, source, source_version, maintainer = line.split("\t", 5)
        if status == "installed":
            found.append((name, version, source, source_version, maintainer))
    return found


def _build_pins(root: Path, name: str) -> dict[str, str]:
    """The packages that the build installs on one base: name -> pin."""
    return {pin.split("=", 1)[0]: pin for pin in read_apt_debs(root).get(name, [])}


def uncovered(root: Path, name: str, installed: list[Package]) -> list[str]:
    """The installed packages of an image of base <name> with no source link and no entry."""
    built_from, _ = read_source_debs(root)
    linked = {built_from[pin] for pin in _build_pins(root, name).values() if pin in built_from}
    base_binaries, dscs = read_base_debs(root)
    linked |= {source for (list_name, source) in dscs if list_name == name}
    others, _ = read_nonubuntu(root)
    listed = set(others.get(name, {}))
    return [f"{package}={version} (source {source}={source_version}) has no source link and no "
            f"entry in {NONUBUNTU.name}"
            for package, version, source, source_version, _ in installed
            if f"{source}={source_version}" not in linked and f"{package}={version}" not in listed]


def base_snapshot(created: str) -> str:
    """The snapshot time of a base image: its creation time rounded up to a whole day (UTC)."""
    when = datetime.datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1",
                                                  created.replace("Z", "+00:00")))
    day = datetime.datetime(when.year, when.month, when.day, tzinfo=datetime.UTC)
    if when > day:
        day += datetime.timedelta(days=1)
    return day.strftime("%Y%m%dT%H%M%SZ")


def later_snapshots(first: str) -> list[str]:
    """The snapshot times to try for a base: its own, then LATER_DAYS after it."""
    day = datetime.datetime.strptime(first, "%Y%m%dT%H%M%SZ")
    return [first] + [(day + datetime.timedelta(days=d)).strftime("%Y%m%dT%H%M%SZ")
                      for d in LATER_DAYS]


def pool_dsc(source: str, component: str) -> str:
    name = source.split("=", 1)[0]
    prefix = name[:4] if name.startswith("lib") else name[0]
    return f"pool/{component}/{prefix}/{name}/{_dsc_name(source)}"


def find_dsc(source: str, times: list[str], status: Callable[[str], int | None] = head_status,
             waits=WAITS) -> tuple[str, str] | None:
    """(snapshot time, pool path) of the first snapshot and component that has the source's
    .dsc, or None. A server that keeps failing raises RuntimeError, because a missing answer
    does not show that the file is missing."""
    for when in times:
        for component in COMPONENTS:
            path = pool_dsc(source, component)
            url = snapshot_url(path, when)
            for wait in waits:
                code = status(url)
                if code is not None and code < 500:
                    break
                if wait:
                    time.sleep(wait)
            if code == 200:
                return when, path
            if code is None or code >= 500:
                raise RuntimeError(f"{url}: {'no answer' if code is None else f'HTTP {code}'}")
    return None


def write_base(root: Path, inventories: dict[str, tuple[str, list[Package]]],
               status: Callable[[str], int | None] = head_status, waits=WAITS) -> None:
    """Write source-debs-base.txt and base-packages-nonubuntu.txt from each base's installed
    packages: list -> (snapshot time of the base, packages). A list not given keeps its rows."""
    old_binaries, old_dscs = read_base_debs(root)
    old_others, notes = read_nonubuntu(root)
    binaries = {name: pins for name, pins in old_binaries.items() if name not in inventories}
    dscs = {key: value for key, value in old_dscs.items() if key[0] not in inventories}
    others = {name: pins for name, pins in old_others.items() if name not in inventories}
    wanted: dict[tuple[str, str], str] = {}
    for name, (when, packages) in inventories.items():
        build = _build_pins(root, name)
        for package, version, source, source_version, maintainer in packages:
            if package in build:
                continue  # the build's own package, linked from source-debs.txt
            pin, source_pin = f"{package}={version}", f"{source}={source_version}"
            if NVIDIA.search(maintainer):
                others.setdefault(name, {})[pin] = source_pin
            else:
                binaries.setdefault(name, {})[pin] = source_pin
                wanted[(name, source_pin)] = when
    # A source version already in the list keeps its .dsc, so a run that the snapshot service
    # interrupts can be repeated and asks only for the rest.
    for key in list(wanted):
        if key in old_dscs:
            dscs[key] = old_dscs[key]
            del wanted[key]

    # Each source version is looked up once per snapshot time, so the amd64 and arm64 lists of
    # one base share their requests.
    lookups = sorted({(source, when) for (_, source), when in wanted.items()})

    def look_up(item: tuple[str, str]) -> tuple[str, str] | str | None:
        try:
            found = find_dsc(item[0], later_snapshots(item[1]), status, waits)
        except RuntimeError as error:
            found = str(error)
        print(f"{item[0]}: {' '.join(found) if isinstance(found, tuple) else found}",
              file=sys.stderr, flush=True)
        return found

    with ThreadPoolExecutor(4) as pool:
        results = dict(zip(lookups, pool.map(look_up, lookups), strict=True))
    missing = []
    for (name, source), when in wanted.items():
        found = results[(source, when)]
        if isinstance(found, tuple):
            dscs[(name, source)] = found
        else:
            missing.append(f"{name} {source}: {found or 'no .dsc at any snapshot tried'}")
    lines = [
        "# The Ubuntu packages that come with the base images, and the .dsc of each source package",
        "# at a snapshot of https://snapshot.ubuntu.com/ubuntu that has it. Written by",
        "# python scripts/engine_sources.py base. <list> is <base>-<arch>, as in apt-debs-*.txt.",
        "# binary <list> <package>=<version> <source>=<version>",
    ]
    lines += sorted(f"binary {name} {pin} {source}" for name, pins in binaries.items()
                    for pin, source in pins.items())
    lines.append("# dsc <list> <snapshot time> <pool path> <source>=<version>")
    lines += sorted(f"dsc {name} {when} {path} {source}"
                    for (name, source), (when, path) in dscs.items())
    (root / BASE_DEBS).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    lines = [
        "# The packages of the base images that do not come from Ubuntu (NVIDIA's CUDA packages).",
        "# Written by python scripts/engine_sources.py base, which keeps the licence and source",
        "# written for each source package; a new source package gets empty fields to fill in.",
        "# binary <list> <package>=<version> <source>=<version>",
    ]
    lines += sorted(f"binary {name} {pin} {source}" for name, pins in others.items()
                    for pin, source in pins.items())
    lines.append("# source <list> <source>=<version> | <licence> | <source>")
    sources = sorted({(name, source) for name, pins in others.items() for source in pins.values()})
    shared = {source: note for (_, source), note in sorted(notes.items()) if all(note)}

    def note(name: str, source: str) -> tuple[str, str]:
        written = notes.get((name, source), ("", ""))
        return written if all(written) else shared.get(source, written)

    lines += [f"source {name} {source} | {' | '.join(note(name, source))}"
              for name, source in sources]
    (root / NONUBUNTU).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    if missing:
        raise RuntimeError("These source packages have no .dsc yet; run base again when the "
                           "snapshot service answers:\n" + "\n".join(missing))


def _docker(*args: str, stdin: str | None = None) -> str:
    return subprocess.run(["docker", *args], input=stdin, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def read_base_image(ref: str, arch: str) -> tuple[str, list[Package]]:
    """(snapshot time, installed packages) of a base image for one architecture. A BuildKit
    build copies the dpkg status file out of the image, so nothing runs in it."""
    image = json.loads(_docker("buildx", "imagetools", "inspect", ref, "--format",
                               "{{json .Image}}"))
    config = image.get(f"linux/{arch}", image)
    with tempfile.TemporaryDirectory() as folder:
        _docker("buildx", "build", "-q", "--platform", f"linux/{arch}", "-o",
                f"type=local,dest={folder}", "-",
                stdin=f"FROM {ref} AS base\nFROM scratch\n"
                      "COPY --from=base /var/lib/dpkg/status /status\n")
        text = (Path(folder) / "status").read_text(encoding="utf-8")
    return base_snapshot(config["created"]), parse_status(text)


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
    if args == ["base"]:
        refs = base_refs(root)
        inventories = {name: read_base_image(refs[name.split("-")[0]], name.split("-")[1])
                       for name in LISTS}
        for name, (when, packages) in inventories.items():
            print(f"{name}: {len(packages)} packages, snapshot {when}")
        status = 0
        try:
            write_base(root, inventories)
        except RuntimeError as error:
            print(error, file=sys.stderr)
            status = 1
        (root / INDEX).write_text(index_text(root), encoding="utf-8", newline="\n")
        return status
    if len(args) in (2, 3) and args[0] == "check-installed" and args[1] in LISTS:
        text = Path(args[2]).read_text(encoding="utf-8") if len(args) == 3 else sys.stdin.read()
        installed = parse_dpkg_query(text)
        found = problems(root) + uncovered(root, args[1], installed)
        for line in found:
            print(f"::error::{line}")
        print(f"{args[1]}: {len(installed)} installed packages, {len(found)} problems")
        return 1 if found or not installed else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
