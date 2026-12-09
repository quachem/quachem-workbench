"""The engine's source links (scripts/engine_sources.py): the section "Source links" of
SOURCES-index.md, written from the manifests, the offline check of the manifests and the online
check of every link. The fixtures are a small engine folder with literal package lists, and the
online check gets its HTTP statuses from a fake."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).parents[2]
SHA_A, SHA_B, SHA_C, SHA_D = ("a" * 64, "b" * 64, "c" * 64, "d" * 64)
SNAPSHOT = "https://snapshot.ubuntu.com/ubuntu/20261124T000000Z"


def _script():
    path = ROOT / "scripts" / "engine_sources.py"
    spec = importlib.util.spec_from_file_location("engine_sources", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


APT_CPU = (
    "# a comment\n"
    f"pool/main/p/patch/patch_2.7.6-7build3_amd64.deb {'1' * 64} patch=2.7.6-7build3\n"
    f"pool/main/p/python3-defaults/python3_3.12.3-0ubuntu2.1_amd64.deb {'2' * 64} "
    "python3=3.12.3-0ubuntu2.1\n")
APT_GPU = f"pool/main/p/patch/patch_2.7.6-7build3_amd64.deb {'1' * 64} patch=2.7.6-7build3\n"
SOURCE_DEBS = (
    "# header\n"
    "binary patch=2.7.6-7build3 patch=2.7.6-7build3\n"
    "binary python3=3.12.3-0ubuntu2.1 python3-defaults=3.12.3-0ubuntu2.1\n"
    f"pool/main/p/patch/patch_2.7.6-7build3.dsc {SHA_A} patch=2.7.6-7build3\n"
    f"pool/main/p/patch/patch_2.7.6.orig.tar.xz {SHA_B} patch=2.7.6-7build3\n"
    f"pool/main/p/python3-defaults/python3-defaults_3.12.3-0ubuntu2.1.dsc {SHA_C} "
    "python3-defaults=3.12.3-0ubuntu2.1\n")
SOURCES_JSON = f"""{{"schema": "qcw.engine-sources.v2", "components": [
  {{"id": "unidecode", "name": "Unidecode 1.4.0", "licence": "GPL-2.0-or-later", "layer": "core",
    "links": [{{"label": "source distribution", "sha256": "{SHA_D}",
               "url": "https://example.org/Unidecode-1.4.0.tar.gz"}}]}},
  {{"id": "openmm", "name": "OpenMM 8.6.1", "licence": "LGPL-3.0", "layer": "qmmm",
    "links": [{{"label": "repository at tag 8.6.1",
               "url": "https://example.org/openmm/tree/{"b399af47" * 5}"}}]}}
]}}
"""
INDEX_HEAD = "# Sources and licences of this engine image\n\nIntroduction.\n"


def _engine(tmp_path: Path) -> Path:
    engine = tmp_path / "container" / "engine"
    (engine / "licenses").mkdir(parents=True)
    (engine / "Dockerfile").write_text("ARG UBUNTU_SNAPSHOT=20261124T000000Z\n", encoding="utf-8")
    (engine / "apt-debs-cpu-amd64.txt").write_text(APT_CPU, encoding="utf-8")
    (engine / "apt-debs-gpu-amd64.txt").write_text(APT_GPU, encoding="utf-8")
    (engine / "source-debs.txt").write_text(SOURCE_DEBS, encoding="utf-8")
    (engine / "sources.json").write_text(SOURCES_JSON, encoding="utf-8")
    (engine / "licenses" / "SOURCES-index.md").write_text(INDEX_HEAD, encoding="utf-8")
    assert _script().main(["index", "--root", str(tmp_path)]) == 0
    return tmp_path


def _index(root: Path) -> str:
    return (root / "container" / "engine" / "licenses" / "SOURCES-index.md").read_text("utf-8")


def test_the_index_links_each_ubuntu_source_dsc_at_the_snapshot_with_the_packages_it_builds(
        tmp_path):
    text = _index(_engine(tmp_path))
    assert text.startswith(INDEX_HEAD + "\n## Source links\n")
    assert ("- `patch` 2.7.6-7build3, the source of patch=2.7.6-7build3, in cpu, cpu-full "
            f"(amd64); gpu, gpu-full (amd64): {SNAPSHOT}/pool/main/p/patch/"
            "patch_2.7.6-7build3.dsc\n") in text
    assert ("- `python3-defaults` 3.12.3-0ubuntu2.1, the source of python3=3.12.3-0ubuntu2.1, "
            f"in cpu, cpu-full (amd64): {SNAPSHOT}/pool/main/p/python3-defaults/"
            "python3-defaults_3.12.3-0ubuntu2.1.dsc\n") in text


def test_the_index_links_each_other_component_with_its_sha256_or_commit(tmp_path):
    text = _index(_engine(tmp_path))
    assert ("- `unidecode`: Unidecode 1.4.0. GPL-2.0-or-later; core layer, in cpu, gpu, "
            "cpu-full, gpu-full.\n  - source distribution: "
            f"https://example.org/Unidecode-1.4.0.tar.gz, SHA-256 {SHA_D}\n") in text
    assert f"  - repository at tag 8.6.1: https://example.org/openmm/tree/{'b399af47' * 5}\n" \
        in text


def test_writing_the_index_twice_gives_the_same_text(tmp_path):
    root = _engine(tmp_path)
    first = _index(root)
    assert _script().main(["index", "--root", str(root)]) == 0
    assert _index(root) == first


def test_the_links_are_every_dsc_and_upstream_url(tmp_path):
    assert _script().links(_engine(tmp_path)) == [
        f"{SNAPSHOT}/pool/main/p/patch/patch_2.7.6-7build3.dsc",
        f"{SNAPSHOT}/pool/main/p/python3-defaults/python3-defaults_3.12.3-0ubuntu2.1.dsc",
        "https://example.org/Unidecode-1.4.0.tar.gz",
        f"https://example.org/openmm/tree/{'b399af47' * 5}",
    ]


def test_check_finds_no_problem_in_complete_manifests(tmp_path):
    assert _script().problems(_engine(tmp_path)) == []


def test_check_reports_a_pinned_package_with_no_source(tmp_path):
    root = _engine(tmp_path)
    lists = root / "container" / "engine" / "apt-debs-gpu-amd64.txt"
    lists.write_text(APT_GPU + f"pool/main/n/netbase/netbase_6.4_all.deb {'3' * 64} netbase=6.4\n",
                     encoding="utf-8")
    assert _script().problems(root) == [
        "apt-debs-gpu-amd64.txt: netbase=6.4 has no source package in source-debs.txt"]


def test_check_reports_a_source_package_without_a_dsc(tmp_path):
    root = _engine(tmp_path)
    path = root / "container" / "engine" / "source-debs.txt"
    path.write_text("\n".join(line for line in SOURCE_DEBS.splitlines()
                              if "python3-defaults_3.12.3-0ubuntu2.1.dsc" not in line) + "\n",
                    encoding="utf-8")
    assert _script().problems(root) == [
        "source-debs.txt: python3-defaults=3.12.3-0ubuntu2.1 has no .dsc file"]


def test_check_reports_a_repository_link_that_names_no_commit(tmp_path):
    root = _engine(tmp_path)
    path = root / "container" / "engine" / "sources.json"
    path.write_text(SOURCES_JSON.replace(f"tree/{'b399af47' * 5}", "tree/main"), encoding="utf-8")
    assert _script().problems(root) == [
        "sources.json: openmm: repository at tag 8.6.1 names no commit and no SHA-256"]


def test_check_reports_an_index_that_differs_from_the_manifests(tmp_path):
    root = _engine(tmp_path)
    path = root / "container" / "engine" / "licenses" / "SOURCES-index.md"
    path.write_text(_index(root).replace("patch_2.7.6-7build3.dsc", "patch_2.7.6-7.dsc"),
                    encoding="utf-8")
    assert _script().problems(root) == [
        "container/engine/licenses/SOURCES-index.md differs from the manifests; "
        "run python scripts/engine_sources.py index"]


def test_a_link_that_answers_404_fails_the_online_check():
    failures, warnings = _script().check_links(
        ["https://example.org/gone", "https://example.org/here"],
        status={"https://example.org/gone": 404, "https://example.org/here": 200}.get,
        waits=(0,))
    assert (failures, warnings) == (["https://example.org/gone: HTTP 404"], [])


def test_a_link_whose_server_keeps_answering_503_gives_a_warning_and_no_failure():
    calls = []

    def status(url):
        calls.append(url)
        return 503

    failures, warnings = _script().check_links(["https://example.org/busy"], status,
                                               waits=(0, 0, 0))
    assert (failures, warnings) == ([], ["https://example.org/busy: HTTP 503 after retries"])
    assert len(calls) == 3


def test_a_link_that_answers_after_a_503_passes_the_online_check():
    answers = iter([503, 200])
    failures, warnings = _script().check_links(["https://example.org/x"],
                                               lambda url: next(answers), waits=(0, 0, 0))
    assert (failures, warnings) == ([], [])


def test_a_server_that_does_not_answer_gives_a_warning():
    failures, warnings = _script().check_links(["https://example.org/x"], lambda url: None,
                                               waits=(0,))
    assert (failures, warnings) == ([], ["https://example.org/x: no answer after retries"])
