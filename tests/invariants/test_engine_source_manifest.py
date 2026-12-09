"""Every engine image names the exact source of its GPL, LGPL and MPL components in
/opt/qcw/licenses/SOURCES.md, whose first part is container/engine/licenses/SOURCES-index.md.
Its section "Source links" is written by scripts/engine_sources.py from two manifests:
container/engine/source-debs.txt, the source package of every pinned Ubuntu package, and
container/engine/sources.json, the source of every other component. These tests keep the links
complete and the section in step with the manifests. The pull-request engine job
(.github/workflows/engine-image.yml) also sends a request to every link."""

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
NAMED = re.compile(r"[Ss]ource links?:? ((?:`[a-z0-9.-]+`(?:,? and |, )?)+)")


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


def _index() -> str:
    return (LICENSES / "SOURCES-index.md").read_text(encoding="utf-8")


def _snapshot() -> str:
    dockerfile = (ENGINE / "Dockerfile").read_text(encoding="utf-8")
    return re.search(r"^ARG UBUNTU_SNAPSHOT=(\S+)$", dockerfile, re.MULTILINE).group(1)


def _blocks(text: str) -> list[str]:
    """The paragraphs and list items of a Markdown file."""
    return [block for block in re.split(r"\n\s*\n|\n(?=- )", text) if block.strip()]


def test_every_pinned_ubuntu_package_has_a_dsc_link_at_the_pinned_snapshot_with_its_version():
    built_from = {row[1]: row[2] for row in _lines(ENGINE / "source-debs.txt")
                  if row[0] == "binary"}
    index = _index()
    lists = sorted(ENGINE.glob("apt-debs-*.txt"))
    assert len(lists) == 3
    for path in lists:
        for _, _, pin in _lines(path):
            assert pin in built_from, f"{path.name}: {pin} has no source package"
            name, version = built_from[pin].split("=", 1)
            line = next((line for line in index.splitlines()
                         if line.startswith(f"- `{name}` {version}, ")), None)
            assert line is not None, f"{pin}: no source link for {name} {version}"
            assert re.search(rf"[ ,]{re.escape(pin)}[ ,]", line), f"{pin} not in its line"
            url = re.fullmatch(r".*: (https://\S+)", line).group(1)
            assert re.fullmatch(
                rf"https://snapshot\.ubuntu\.com/ubuntu/{_snapshot()}/pool/(main|universe)/"
                rf"[a-z0-9]+/{re.escape(name)}/{re.escape(name)}_"
                rf"{re.escape(version.split(':', 1)[-1])}\.dsc", url), url


def test_every_ubuntu_source_file_has_a_pool_path_and_a_sha256():
    files = [row for row in _lines(ENGINE / "source-debs.txt") if row[0] != "binary"]
    assert files
    for path, sha, source in files:
        assert path.startswith("pool/") and SHA256.fullmatch(sha) and "=" in source, path


def test_every_other_source_link_names_a_commit_or_a_file_with_its_sha256():
    for component in _components():
        assert component["links"], component["id"]
        for link in component["links"]:
            if "path" in link:
                data = (ROOT / link["path"]).read_bytes()
                assert hashlib.sha256(data).hexdigest() == link["sha256"], link["path"]
            elif "sha256" in link:
                assert SHA256.fullmatch(link["sha256"]) and link["url"].startswith("https://")
            else:
                assert re.fullmatch(r"https://\S+/tree/[0-9a-f]{40}", link["url"]), link["url"]


def test_the_source_links_section_is_the_one_the_manifests_give():
    assert _index() == _script().index_text(ROOT), (
        "Run python scripts/engine_sources.py index")


def test_every_component_a_layer_names_has_a_source_link_and_every_link_is_named():
    by_layer: dict[str, set[str]] = {}
    for component in _components():
        by_layer.setdefault(component["layer"], set()).add(component["id"])
    known = {component["id"] for component in _components()}
    for folder in sorted(p for p in LICENSES.iterdir() if p.is_dir()):
        text = (folder / "SOURCES.md").read_text(encoding="utf-8")
        named = {name for group in NAMED.findall(text)
                 for name in re.findall(r"`([a-z0-9.-]+)`", group)}
        # A layer may also name a component listed with another layer (the GPU layer's GCC
        # runtime libraries are the core's).
        assert named <= known, f"{folder.name}: {sorted(named - known)} not in sources.json"
        missing = by_layer.get(folder.name, set()) - named
        assert not missing, f"{folder.name}/SOURCES.md does not name {sorted(missing)}"


def test_every_paragraph_naming_a_copyleft_licence_names_its_source_link():
    for path in sorted(LICENSES.glob("*/SOURCES.md")):
        for block in _blocks(path.read_text(encoding="utf-8")):
            # Licence file names (`GPL-3.0.txt`) and links name no component.
            prose = re.sub(r"https?://\S+", "", re.sub(r"`[^`]*`", "", block))
            if COPYLEFT.search(prose) and not block.rstrip().endswith(":"):  # a lead-in
                assert NAMED.search(block), f"{path}: {block[:80]}"


def test_no_offer_of_source_on_request_remains():
    for path in sorted(LICENSES.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert "three years" not in text and "on request" not in text, path


def test_the_gpu_images_libxc_patches_in_the_source_links_are_the_ones_the_dockerfile_applies():
    dockerfile = (ENGINE / "Dockerfile").read_text(encoding="utf-8")
    links = [link for component in _components() if component["id"] == "libxc-gpu"
             for link in component["links"]]
    host = re.search(r"ARG LIBXC_HOST_MEMORY_PATCH_SHA256=([0-9a-f]{64})", dockerfile).group(1)
    prune = re.search(r"--checksum=sha256:([0-9a-f]{64})\s*\\\s*\n\s*\S+libxc_prune\.patch",
                      dockerfile).group(1)
    commit = re.search(r"ARG LIBXC_COMMIT=([0-9a-f]{40})", dockerfile).group(1)
    assert {link.get("sha256") for link in links} >= {host, prune}
    assert any(link.get("url", "").endswith(f"/tree/{commit}") for link in links)


def test_the_offline_source_check_finds_no_problem():
    assert _script().problems(ROOT) == []
