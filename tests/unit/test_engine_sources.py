"""The engine's source links (scripts/engine_sources.py): the section "Source links" of
SOURCES-index.md, written from the manifests, the offline check of the manifests, the online
check of every link, the lists of the base images' packages and the check of an image's installed
packages against the links. The fixtures are a small engine folder with literal package lists,
and the online check and the lookup of each .dsc get their HTTP statuses from a fake."""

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
DOCKERFILE = (
    "FROM ubuntu:24.04@sha256:" + "1" * 64 + " AS ubuntu\n"
    "FROM nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:" + "2" * 64 + " AS cuda\n"
    "ARG UBUNTU_SNAPSHOT=20261124T000000Z\n")
NCCL_COMMIT = "68b542363f9a44cdaac480f51ebe0fc26de96139"
BASE_DEBS = (
    "# header\n"
    "binary cpu-amd64 libc6=2.39-0ubuntu8.6 glibc=2.39-0ubuntu8.6\n"
    "binary cpu-arm64 libc6=2.39-0ubuntu8.6 glibc=2.39-0ubuntu8.6\n"
    "binary gpu-amd64 libc6=2.39-0ubuntu8.3 glibc=2.39-0ubuntu8.3\n"
    "binary gpu-amd64 libc-bin=2.39-0ubuntu8.3 glibc=2.39-0ubuntu8.3\n"
    "dsc cpu-amd64 20261124T000000Z pool/main/g/glibc/glibc_2.39-0ubuntu8.6.dsc "
    "glibc=2.39-0ubuntu8.6\n"
    "dsc cpu-arm64 20261124T000000Z pool/main/g/glibc/glibc_2.39-0ubuntu8.6.dsc "
    "glibc=2.39-0ubuntu8.6\n"
    "dsc gpu-amd64 20241123T000000Z pool/main/g/glibc/glibc_2.39-0ubuntu8.3.dsc "
    "glibc=2.39-0ubuntu8.3\n")
NONUBUNTU = (
    "# header\n"
    "binary gpu-amd64 libnccl2=2.23.4-1+cuda12.6 nccl=2.23.4-1+cuda12.6\n"
    "binary gpu-amd64 cuda-cudart-12-6=12.6.77-1 cuda-cudart=12.6.77-1\n"
    "source gpu-amd64 cuda-cudart=12.6.77-1 | the CUDA EULA | proprietary, distributed in binary "
    "form under NVIDIA's terms, no source\n"
    "source gpu-amd64 nccl=2.23.4-1+cuda12.6 | BSD-3-Clause | "
    f"https://github.com/NVIDIA/nccl/tree/{NCCL_COMMIT} (tag v2.23.4-1)\n")


def _engine(tmp_path: Path) -> Path:
    engine = tmp_path / "container" / "engine"
    (engine / "licenses").mkdir(parents=True)
    (engine / "Dockerfile").write_text(DOCKERFILE, encoding="utf-8")
    (engine / "apt-debs-cpu-amd64.txt").write_text(APT_CPU, encoding="utf-8")
    (engine / "apt-debs-gpu-amd64.txt").write_text(APT_GPU, encoding="utf-8")
    (engine / "source-debs.txt").write_text(SOURCE_DEBS, encoding="utf-8")
    (engine / "sources.json").write_text(SOURCES_JSON, encoding="utf-8")
    (engine / "source-debs-base.txt").write_text(BASE_DEBS, encoding="utf-8")
    (engine / "base-packages-nonubuntu.txt").write_text(NONUBUNTU, encoding="utf-8")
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


def test_the_links_are_every_dsc_and_upstream_url_once(tmp_path):
    assert _script().links(_engine(tmp_path)) == [
        f"{SNAPSHOT}/pool/main/p/patch/patch_2.7.6-7build3.dsc",
        f"{SNAPSHOT}/pool/main/p/python3-defaults/python3-defaults_3.12.3-0ubuntu2.1.dsc",
        f"{SNAPSHOT}/pool/main/g/glibc/glibc_2.39-0ubuntu8.6.dsc",
        "https://snapshot.ubuntu.com/ubuntu/20241123T000000Z/pool/main/g/glibc/"
        "glibc_2.39-0ubuntu8.3.dsc",
        f"https://github.com/NVIDIA/nccl/tree/{NCCL_COMMIT}",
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


# The packages of the base images.

def test_the_index_links_each_base_ubuntu_source_at_its_base_snapshot_grouped_by_base(tmp_path):
    text = _index(_engine(tmp_path))
    cpu = text.index("#### `ubuntu:24.04`, the base of the cpu images")
    gpu = text.index("#### `nvidia/cuda:12.6.3-devel-ubuntu24.04`, the base of the gpu images")
    line = ("- `glibc` 2.39-0ubuntu8.6, the source of libc6=2.39-0ubuntu8.6, in cpu, cpu-full "
            f"(amd64); cpu, cpu-full (arm64): {SNAPSHOT}/pool/main/g/glibc/"
            "glibc_2.39-0ubuntu8.6.dsc\n")
    assert cpu < text.index(line) < gpu
    line = ("- `glibc` 2.39-0ubuntu8.3, the source of libc-bin=2.39-0ubuntu8.3, "
            "libc6=2.39-0ubuntu8.3, in gpu, gpu-full (amd64): https://snapshot.ubuntu.com/ubuntu/"
            "20241123T000000Z/pool/main/g/glibc/glibc_2.39-0ubuntu8.3.dsc\n")
    assert gpu < text.index(line) < text.index("### Other components")


def test_the_index_lists_each_nvidia_package_with_its_licence_and_source(tmp_path):
    text = _index(_engine(tmp_path))
    assert ("- `nccl` 2.23.4-1+cuda12.6, the source of libnccl2=2.23.4-1+cuda12.6, in gpu, "
            "gpu-full (amd64). Licence: BSD-3-Clause. Source: "
            f"https://github.com/NVIDIA/nccl/tree/{NCCL_COMMIT} (tag v2.23.4-1).\n") in text
    assert ("- `cuda-cudart` 12.6.77-1, the source of cuda-cudart-12-6=12.6.77-1, in gpu, "
            "gpu-full (amd64). Licence: the CUDA EULA. Source: proprietary, distributed in binary "
            "form under NVIDIA's terms, no source.\n") in text


def _replace(root: Path, name: str, old: str, new: str) -> None:
    path = root / "container" / "engine" / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_check_reports_a_base_dsc_without_a_pinned_snapshot(tmp_path):
    root = _engine(tmp_path)
    _replace(root, "source-debs-base.txt", "dsc gpu-amd64 20241123T000000Z", "dsc gpu-amd64 latest")
    assert _script().problems(root) == [
        "source-debs-base.txt: gpu-amd64 glibc=2.39-0ubuntu8.3 names no snapshot time: latest"]


def test_check_reports_a_base_package_whose_source_has_no_dsc(tmp_path):
    root = _engine(tmp_path)
    _replace(root, "source-debs-base.txt", "dsc cpu-arm64", "# dsc cpu-arm64")
    assert _script().problems(root) == [
        "source-debs-base.txt: cpu-arm64 libc6=2.39-0ubuntu8.6 has no .dsc for "
        "glibc=2.39-0ubuntu8.6"]


def test_check_reports_a_base_dsc_of_another_version(tmp_path):
    root = _engine(tmp_path)
    _replace(root, "source-debs-base.txt", "glibc_2.39-0ubuntu8.3.dsc", "glibc_2.39-0ubuntu8.1.dsc")
    assert _script().problems(root) == [
        "source-debs-base.txt: pool/main/g/glibc/glibc_2.39-0ubuntu8.1.dsc is not the .dsc of "
        "glibc=2.39-0ubuntu8.3"]


def test_check_reports_a_non_ubuntu_package_without_a_licence_or_a_source_statement(tmp_path):
    root = _engine(tmp_path)
    _replace(root, "base-packages-nonubuntu.txt", "| the CUDA EULA |", "|  |")
    assert _script().problems(root) == [
        "base-packages-nonubuntu.txt: gpu-amd64 cuda-cudart=12.6.77-1 has no licence"]


# The check of an image's installed packages against the links.

def _installed(*rows: str) -> list[tuple[str, ...]]:
    text = "".join(row.replace(" ", "\t") + "\n" for row in rows)
    return _script().parse_dpkg_query(text)


def test_an_image_whose_packages_all_have_a_link_or_an_entry_passes_the_installed_check(
        tmp_path):
    rows = _installed(
        "installed libc6 2.39-0ubuntu8.3 glibc 2.39-0ubuntu8.3 Ubuntu",
        "installed patch 2.7.6-7build3 patch 2.7.6-7build3 Ubuntu",
        "installed libnccl2 2.23.4-1+cuda12.6 nccl 2.23.4-1+cuda12.6 cudatools",
        "config-files oldpkg 1.0 oldpkg 1.0 Ubuntu")
    assert len(rows) == 3
    assert _script().uncovered(_engine(tmp_path), "gpu-amd64", rows) == []


def test_an_installed_package_of_another_source_version_fails_the_installed_check(tmp_path):
    rows = _installed("installed libc6 2.39-0ubuntu8.4 glibc 2.39-0ubuntu8.4 Ubuntu")
    assert _script().uncovered(_engine(tmp_path), "gpu-amd64", rows) == [
        "libc6=2.39-0ubuntu8.4 (source glibc=2.39-0ubuntu8.4) has no source link and no entry "
        "in base-packages-nonubuntu.txt"]


def test_a_package_linked_only_for_another_base_fails_the_installed_check(tmp_path):
    rows = _installed("installed libnccl2 2.23.4-1+cuda12.6 nccl 2.23.4-1+cuda12.6 cudatools",
                      "installed libc6 2.39-0ubuntu8.3 glibc 2.39-0ubuntu8.3 Ubuntu")
    assert _script().uncovered(_engine(tmp_path), "cpu-amd64", rows) == [
        "libnccl2=2.23.4-1+cuda12.6 (source nccl=2.23.4-1+cuda12.6) has no source link and no "
        "entry in base-packages-nonubuntu.txt",
        "libc6=2.39-0ubuntu8.3 (source glibc=2.39-0ubuntu8.3) has no source link and no entry "
        "in base-packages-nonubuntu.txt"]


def test_the_installed_check_command_fails_on_an_unlinked_package(tmp_path, monkeypatch, capsys):
    import io
    root = _engine(tmp_path)
    monkeypatch.setattr("sys.stdin", io.StringIO(
        "installed\tlibfoo1\t1.0\tfoo\t1.0\tUbuntu\n"))
    assert _script().main(["check-installed", "cpu-amd64", "--root", str(root)]) == 1
    assert "libfoo1=1.0 (source foo=1.0)" in capsys.readouterr().out


# Writing the base lists.

STATUS = """Package: libc6
Status: install ok installed
Maintainer: Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>
Architecture: amd64
Source: glibc
Version: 2.39-0ubuntu8.3

Package: libpam0g
Status: hold ok installed
Maintainer: Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>
Source: pam (1.5.3-5ubuntu5.1)
Version: 1.5.3-5ubuntu5.1build1

Package: patch
Status: install ok installed
Maintainer: Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>
Version: 2.7.6-7build3

Package: removed
Status: deinstall ok config-files
Maintainer: Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>
Version: 1.0

Package: libnccl2
Status: hold ok installed
Maintainer: cudatools <cudatools@nvidia.com>
Source: nccl
Version: 2.23.4-1+cuda12.6

Package: cuda-libraries-12-6
Status: install ok installed
Maintainer: cudatools <cudatools@nvidia.com>
Version: 12.6.3-1
Description: a metapackage
 with a continuation line
"""


def test_reading_a_dpkg_status_file_gives_each_installed_package_with_its_source():
    assert _script().parse_status(STATUS) == [
        ("libc6", "2.39-0ubuntu8.3", "glibc", "2.39-0ubuntu8.3",
         "Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>"),
        ("libpam0g", "1.5.3-5ubuntu5.1build1", "pam", "1.5.3-5ubuntu5.1",
         "Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>"),
        ("patch", "2.7.6-7build3", "patch", "2.7.6-7build3",
         "Ubuntu Developers <ubuntu-devel-discuss@lists.ubuntu.com>"),
        ("libnccl2", "2.23.4-1+cuda12.6", "nccl", "2.23.4-1+cuda12.6",
         "cudatools <cudatools@nvidia.com>"),
        ("cuda-libraries-12-6", "12.6.3-1", "cuda-libraries-12-6", "12.6.3-1",
         "cudatools <cudatools@nvidia.com>"),
    ]


def test_the_base_snapshot_is_the_creation_time_rounded_up_to_a_whole_day():
    script = _script()
    assert script.base_snapshot("2024-11-22T18:39:23.274529315Z") == "20241123T000000Z"
    assert script.base_snapshot("2026-11-30T23:59:59Z") == "20261201T000000Z"
    assert script.base_snapshot("2026-11-20T00:00:00Z") == "20261120T000000Z"


def test_the_dsc_lookup_tries_each_component_then_a_later_snapshot():
    found = {
        "https://snapshot.ubuntu.com/ubuntu/20241124T000000Z/pool/universe/libf/libfoo/"
        "libfoo_1.0-1.dsc": 200,
    }
    asked = []

    def status(url):
        asked.append(url)
        return found.get(url, 404)

    assert _script().find_dsc("libfoo=1:1.0-1", ["20241123T000000Z", "20241124T000000Z"],
                              status, waits=(0,)) == (
        "20241124T000000Z", "pool/universe/libf/libfoo/libfoo_1.0-1.dsc")
    assert [url.split("/")[4] + "/" + url.split("/")[6] for url in asked] == [
        "20241123T000000Z/main", "20241123T000000Z/universe", "20241123T000000Z/restricted",
        "20241123T000000Z/multiverse", "20241124T000000Z/main", "20241124T000000Z/universe"]


def test_the_dsc_lookup_stops_when_the_snapshot_keeps_failing():
    import pytest
    with pytest.raises(RuntimeError, match="HTTP 503"):
        _script().find_dsc("foo=1.0", ["20241123T000000Z"], lambda url: 503, waits=(0, 0))


def test_writing_the_base_lists_links_ubuntu_packages_and_keeps_the_notes_of_nvidia_ones(
        tmp_path):
    root = _engine(tmp_path)
    script = _script()
    rows = script.parse_status(STATUS)
    pools = {"glibc": "pool/main/g/glibc/glibc_2.39-0ubuntu8.3.dsc",
             "pam": "pool/main/p/pam/pam_1.5.3-5ubuntu5.1.dsc"}
    published = {f"https://snapshot.ubuntu.com/ubuntu/20241123T000000Z/{path}"
                 for path in pools.values()}
    script.write_base(root, {"gpu-amd64": ("20241123T000000Z", rows)},
                      status=lambda url: 200 if url in published else 404, waits=(0,))
    base = (root / "container" / "engine" / "source-debs-base.txt").read_text(encoding="utf-8")
    rows_of = [line for line in base.splitlines() if " gpu-amd64 " in line]
    # patch is the build's own package (apt-debs-gpu-amd64.txt), so the base list leaves it out.
    # The lists not given (cpu-amd64, cpu-arm64) keep their rows.
    assert "dsc cpu-arm64 20261124T000000Z pool/main/g/glibc/glibc_2.39-0ubuntu8.6.dsc" in base
    assert rows_of == [
        "binary gpu-amd64 libc6=2.39-0ubuntu8.3 glibc=2.39-0ubuntu8.3",
        "binary gpu-amd64 libpam0g=1.5.3-5ubuntu5.1build1 pam=1.5.3-5ubuntu5.1",
        "dsc gpu-amd64 20241123T000000Z pool/main/g/glibc/glibc_2.39-0ubuntu8.3.dsc "
        "glibc=2.39-0ubuntu8.3",
        "dsc gpu-amd64 20241123T000000Z pool/main/p/pam/pam_1.5.3-5ubuntu5.1.dsc "
        "pam=1.5.3-5ubuntu5.1",
    ]
    other = (root / "container" / "engine" / "base-packages-nonubuntu.txt").read_text("utf-8")
    rows_of = [line for line in other.splitlines() if not line.startswith("#")]
    assert rows_of == [
        "binary gpu-amd64 cuda-libraries-12-6=12.6.3-1 cuda-libraries-12-6=12.6.3-1",
        "binary gpu-amd64 libnccl2=2.23.4-1+cuda12.6 nccl=2.23.4-1+cuda12.6",
        "source gpu-amd64 cuda-libraries-12-6=12.6.3-1 |  | ",
        "source gpu-amd64 nccl=2.23.4-1+cuda12.6 | BSD-3-Clause | "
        f"https://github.com/NVIDIA/nccl/tree/{NCCL_COMMIT} (tag v2.23.4-1)",
    ]
    # The new NVIDIA package needs its licence and source written in by hand.
    assert "base-packages-nonubuntu.txt: gpu-amd64 cuda-libraries-12-6=12.6.3-1 has no licence" \
        in script.problems(root)


def test_writing_the_base_lists_keeps_each_known_dsc_and_reports_the_ones_still_missing(
        tmp_path):
    import pytest
    root = _engine(tmp_path)
    script = _script()
    rows = script.parse_status(STATUS)
    asked = []

    def status(url):
        asked.append(url)
        return 503

    with pytest.raises(RuntimeError, match="gpu-amd64 pam=1.5.3-5ubuntu5.1: .*HTTP 503"):
        script.write_base(root, {"gpu-amd64": ("20241123T000000Z", rows)}, status=status,
                          waits=(0,))
    # glibc 2.39-0ubuntu8.3 was in the list already, so only pam was asked for.
    assert all("/pam/" in url for url in asked)
    assert "source-debs-base.txt: gpu-amd64 libpam0g=1.5.3-5ubuntu5.1build1 has no .dsc for " \
        "pam=1.5.3-5ubuntu5.1" in script.problems(root)


def test_the_online_check_reports_results_in_the_order_of_the_links_when_run_in_parallel():
    codes = {f"https://example.org/{i}": (404 if i % 3 == 0 else 200) for i in range(20)}
    failures, warnings = _script().check_links(list(codes), codes.get, waits=(0,), workers=8)
    assert failures == [f"https://example.org/{i}: HTTP 404" for i in range(0, 20, 3)]
    assert warnings == []


def test_an_nvidia_source_package_new_to_the_arm64_list_takes_the_statement_written_for_amd64(
        tmp_path):
    root = _engine(tmp_path)
    script = _script()
    rows = [("libnccl2", "2.23.4-1+cuda12.6", "nccl", "2.23.4-1+cuda12.6",
             "cudatools <cudatools@nvidia.com>"),
            ("cuda-libraries-12-6", "12.6.3-1", "cuda-libraries-12-6", "12.6.3-1",
             "cudatools <cudatools@nvidia.com>")]
    script.write_base(root, {"gpu-arm64": ("20241123T000000Z", rows)},
                      status=lambda url: 404, waits=(0,))
    other = (root / "container" / "engine" / "base-packages-nonubuntu.txt").read_text("utf-8")
    sources = [line for line in other.splitlines() if line.startswith("source gpu-arm64 ")]
    # nccl has a statement in the amd64 list; cuda-libraries-12-6 has none anywhere.
    assert sources == [
        "source gpu-arm64 cuda-libraries-12-6=12.6.3-1 |  | ",
        "source gpu-arm64 nccl=2.23.4-1+cuda12.6 | BSD-3-Clause | "
        f"https://github.com/NVIDIA/nccl/tree/{NCCL_COMMIT} (tag v2.23.4-1)",
    ]
