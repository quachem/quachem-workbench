"""Each release publishes the source of the engine images beside them
(engine-sources-<ENGINE_VERSION>.tar.gz, written by scripts/engine_sources.py). These tests keep
its manifest complete: every pinned Ubuntu package has its source package in
container/engine/source-debs.txt, every file of the bundle has a pinned SHA-256, and every GPL,
LGPL or MPL component that a layer's SOURCES.md names has its source in
container/engine/sources.json under the id that SOURCES.md gives as `upstream/<id>`. The pull
request check (.github/workflows/engine-image.yml) downloads every file, so a source that
disappears fails before a release depends on it."""

import hashlib
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
ENGINE = ROOT / "container" / "engine"
LICENSES = ENGINE / "licenses"
SHA256 = re.compile(r"[0-9a-f]{64}")
COPYLEFT = re.compile(r"\b(?:L?GPL|MPL)\b")


def _script():
    path = ROOT / "scripts" / "engine_sources.py"
    spec = importlib.util.spec_from_file_location("engine_sources", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _lines(path: Path) -> list[list[str]]:
    return [line.split() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def _components() -> list[dict]:
    return json.loads((ENGINE / "sources.json").read_text(encoding="utf-8"))["components"]


def _blocks(text: str) -> list[str]:
    """The paragraphs and list items of a Markdown file."""
    return [block for block in re.split(r"\n\s*\n|\n(?=- )", text) if block.strip()]


def test_every_pinned_ubuntu_package_has_its_source_package_and_a_dsc_in_source_debs():
    rows = _lines(ENGINE / "source-debs.txt")
    built_from = {row[1]: row[2] for row in rows if row[0] == "binary"}
    dsc = {row[2] for row in rows if row[0] != "binary" and row[0].endswith(".dsc")}
    lists = sorted(ENGINE.glob("apt-debs-*.txt"))
    assert len(lists) == 3
    for path in lists:
        for _, _, pin in _lines(path):
            assert pin in built_from, f"{path.name}: {pin} has no source package"
            assert built_from[pin] in dsc, f"{built_from[pin]} has no .dsc"


def test_every_ubuntu_source_file_has_a_pool_path_and_a_sha256():
    files = [row for row in _lines(ENGINE / "source-debs.txt") if row[0] != "binary"]
    assert files
    for path, sha, source in files:
        assert path.startswith("pool/") and SHA256.fullmatch(sha) and "=" in source, path


def test_every_upstream_file_has_a_sha256_and_a_url_or_a_repository_file_that_matches_it():
    for component in _components():
        assert component["files"], component["id"]
        for entry in component["files"]:
            assert SHA256.fullmatch(entry["sha256"]), entry["name"]
            if "path" in entry:
                data = (ROOT / entry["path"]).read_bytes()
                assert hashlib.sha256(data).hexdigest() == entry["sha256"], entry["path"]
            else:
                assert entry["urls"] and all(url.startswith("https://") for url in entry["urls"])


def test_every_copyleft_component_a_layer_names_has_its_source_in_sources_json_and_back():
    by_layer: dict[str, set[str]] = {}
    for component in _components():
        by_layer.setdefault(component["layer"], set()).add(component["id"])
    known = {component["id"] for component in _components()}
    for folder in sorted(p for p in LICENSES.iterdir() if p.is_dir()):
        named = set(re.findall(r"`upstream/([a-z0-9.-]+)`",
                               (folder / "SOURCES.md").read_text(encoding="utf-8")))
        # A layer may also point to a component listed with another layer (the GPU layer's
        # GCC runtime libraries are the core's).
        assert named <= known, f"{folder.name}: {sorted(named - known)} not in sources.json"
        missing = by_layer.get(folder.name, set()) - named
        assert not missing, f"{folder.name}/SOURCES.md does not name {sorted(missing)}"


def test_every_paragraph_naming_a_copyleft_licence_points_to_the_source_bundle():
    for path in sorted(LICENSES.glob("*/SOURCES.md")):
        for block in _blocks(path.read_text(encoding="utf-8")):
            # Licence file names (`GPL-3.0.txt`) and links name no component.
            prose = re.sub(r"https?://\S+", "", re.sub(r"`[^`]*`", "", block))
            if COPYLEFT.search(prose) and not block.rstrip().endswith(":"):  # a lead-in
                assert re.search(r"`(?:upstream|ubuntu)/", block), f"{path}: {block[:80]}"


def test_the_gpu_images_libxc_patches_in_the_source_list_are_the_ones_the_dockerfile_applies():
    dockerfile = (ENGINE / "Dockerfile").read_text(encoding="utf-8")
    patches = {entry["name"]: entry for component in _components()
               if component["id"] == "libxc-gpu" for entry in component["files"]}
    host = re.search(r"ARG LIBXC_HOST_MEMORY_PATCH_SHA256=([0-9a-f]{64})", dockerfile).group(1)
    prune = re.search(r"--checksum=sha256:([0-9a-f]{64})\s*\\\s*\n\s*\S+libxc_prune\.patch",
                      dockerfile).group(1)
    assert patches["libxc-host-memory-7.1.2.patch"]["sha256"] == host
    assert patches["libxc_prune.patch"]["sha256"] == prune


def test_the_offline_source_check_finds_no_problem():
    assert _script().problems(ROOT) == []
