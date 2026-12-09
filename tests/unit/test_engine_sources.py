"""The engine's source bundle (scripts/engine_sources.py) holds the source of every Ubuntu package
and every GPL, LGPL or MPL component of the engine images. Each release publishes it as
engine-sources-<ENGINE_VERSION>.tar.gz. The fixtures are a small engine folder with literal
package lists, and the downloads come from a fake fetcher or from file:// URLs."""

import gzip
import hashlib
import importlib.util
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


def _script():
    path = ROOT / "scripts" / "engine_sources.py"
    spec = importlib.util.spec_from_file_location("engine_sources", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


PATCH_DSC = b"Source: patch\n"
PATCH_ORIG = b"patch orig tarball"
PY_DSC = b"Source: python3-defaults\n"
UNIDECODE = b"unidecode sdist"
LOCAL_PATCH = b"--- a/x\n+++ b/x\n"

APT_CPU = (
    "# a comment\n"
    f"pool/main/p/patch/patch_2.7.6-7build3_amd64.deb {'1' * 64} patch=2.7.6-7build3\n"
    f"pool/main/p/python3-defaults/python3_3.12.3-0ubuntu2.1_amd64.deb {'2' * 64} "
    "python3=3.12.3-0ubuntu2.1\n")
APT_GPU = f"""pool/main/p/patch/patch_2.7.6-7build3_amd64.deb {"1" * 64} patch=2.7.6-7build3
"""
SOURCE_DEBS = f"""# header
binary patch=2.7.6-7build3 patch=2.7.6-7build3
binary python3=3.12.3-0ubuntu2.1 python3-defaults=3.12.3-0ubuntu2.1
pool/main/p/patch/patch_2.7.6-7build3.dsc {_sha(PATCH_DSC)} patch=2.7.6-7build3
pool/main/p/patch/patch_2.7.6.orig.tar.xz {_sha(PATCH_ORIG)} patch=2.7.6-7build3
pool/main/p/python3-defaults/python3-defaults_3.12.3-0ubuntu2.1.dsc {_sha(PY_DSC)} {{py}}
""".replace("{py}", "python3-defaults=3.12.3-0ubuntu2.1")
SOURCES_JSON = f"""{{"schema": "qcw.engine-sources.v1", "components": [
  {{"id": "unidecode", "name": "Unidecode 1.4.0", "licence": "GPL-2.0-or-later", "layer": "core",
    "files": [{{"name": "Unidecode-1.4.0.tar.gz", "sha256": "{_sha(UNIDECODE)}",
               "urls": ["https://example.org/Unidecode-1.4.0.tar.gz"]}}]}},
  {{"id": "libxc-gpu", "name": "Libxc patches", "licence": "MPL-2.0", "layer": "gpu",
    "files": [{{"name": "host.patch", "sha256": "{_sha(LOCAL_PATCH)}",
               "path": "container/engine/patches/host.patch"}}]}}
]}}
"""
CONTENT = {
    "https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/patch/patch_2.7.6-7build3.dsc":
        PATCH_DSC,
    "https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/patch/patch_2.7.6.orig.tar.xz":
        PATCH_ORIG,
    "https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/python3-defaults/"
    "python3-defaults_3.12.3-0ubuntu2.1.dsc": PY_DSC,
    "https://example.org/Unidecode-1.4.0.tar.gz": UNIDECODE,
}


def _engine(tmp_path: Path) -> Path:
    engine = tmp_path / "container" / "engine"
    (engine / "patches").mkdir(parents=True)
    (engine / "Dockerfile").write_text("ARG UBUNTU_SNAPSHOT=20261124T000000Z\n", encoding="utf-8")
    (engine / "apt-debs-cpu-amd64.txt").write_text(APT_CPU, encoding="utf-8")
    (engine / "apt-debs-gpu-amd64.txt").write_text(APT_GPU, encoding="utf-8")
    (engine / "source-debs.txt").write_text(SOURCE_DEBS, encoding="utf-8")
    (engine / "sources.json").write_text(SOURCES_JSON, encoding="utf-8")
    (engine / "patches" / "host.patch").write_bytes(LOCAL_PATCH)
    return tmp_path


def _fake_fetch(urls, sha256, dest):
    dest.write_bytes(CONTENT[urls[0]])


def _members(path: Path) -> dict[str, tarfile.TarInfo]:
    with tarfile.open(path, "r:gz") as tar:
        return {member.name: member for member in tar.getmembers()}


def _read(path: Path, name: str) -> bytes:
    with tarfile.open(path, "r:gz") as tar:
        return tar.extractfile(name).read()


def test_the_bundle_holds_every_ubuntu_source_file_and_upstream_file_under_one_folder(tmp_path):
    root = _engine(tmp_path)
    out = tmp_path / "engine-sources-0.6.0.tar.gz"
    _script().bundle(root, out, "0.6.0", fetch=_fake_fetch)
    files = {name for name, member in _members(out).items() if member.isfile()}
    assert files == {
        "engine-sources-0.6.0/README.md",
        "engine-sources-0.6.0/SHA256SUMS",
        "engine-sources-0.6.0/ubuntu/patch_2.7.6-7build3/patch_2.7.6-7build3.dsc",
        "engine-sources-0.6.0/ubuntu/patch_2.7.6-7build3/patch_2.7.6.orig.tar.xz",
        "engine-sources-0.6.0/ubuntu/python3-defaults_3.12.3-0ubuntu2.1/"
        "python3-defaults_3.12.3-0ubuntu2.1.dsc",
        "engine-sources-0.6.0/upstream/unidecode/Unidecode-1.4.0.tar.gz",
        "engine-sources-0.6.0/upstream/libxc-gpu/host.patch",
    }
    assert _read(out, "engine-sources-0.6.0/upstream/libxc-gpu/host.patch") == LOCAL_PATCH


def test_building_the_bundle_twice_gives_the_same_bytes(tmp_path):
    root = _engine(tmp_path)
    first, second = tmp_path / "first.tar.gz", tmp_path / "second.tar.gz"
    _script().bundle(root, first, "0.6.0", fetch=_fake_fetch)
    _script().bundle(root, second, "0.6.0", fetch=_fake_fetch)
    assert first.read_bytes() == second.read_bytes()
    with gzip.open(first) as stream:
        assert stream.read(1)  # a valid gzip stream
    for member in _members(first).values():
        owner = (member.mtime, member.uid, member.gid, member.uname, member.gname)
        assert owner == (0, 0, 0, "", "")


def test_sha256sums_lists_every_file_of_the_bundle_with_its_hash(tmp_path):
    root = _engine(tmp_path)
    out = tmp_path / "bundle.tar.gz"
    _script().bundle(root, out, "0.6.0", fetch=_fake_fetch)
    sums = _read(out, "engine-sources-0.6.0/SHA256SUMS").decode()
    assert f"{_sha(UNIDECODE)}  upstream/unidecode/Unidecode-1.4.0.tar.gz" in sums
    assert f"{_sha(PATCH_DSC)}  ubuntu/patch_2.7.6-7build3/patch_2.7.6-7build3.dsc" in sums
    assert f"{_sha(_read(out, 'engine-sources-0.6.0/README.md'))}  README.md" in sums
    assert len(sums.splitlines()) == 6


def test_the_readme_names_each_component_its_licence_and_the_images_that_hold_it(tmp_path):
    root = _engine(tmp_path)
    out = tmp_path / "bundle.tar.gz"
    _script().bundle(root, out, "0.6.0", fetch=_fake_fetch)
    readme = _read(out, "engine-sources-0.6.0/README.md").decode()
    assert readme.startswith("# Sources of the Quachem engine images 0.6.0\n")
    assert ("| `upstream/unidecode` | Unidecode 1.4.0 | GPL-2.0-or-later | core "
            "| cpu, gpu, cpu-full, gpu-full |") in readme
    assert "| `upstream/libxc-gpu` | Libxc patches | MPL-2.0 | gpu | gpu, gpu-full |" in readme
    assert ("| `ubuntu/patch_2.7.6-7build3` | patch=2.7.6-7build3 "
            "| cpu, cpu-full (amd64); gpu, gpu-full (amd64) |") in readme
    assert ("| `ubuntu/python3-defaults_3.12.3-0ubuntu2.1` | python3=3.12.3-0ubuntu2.1 "
            "| cpu, cpu-full (amd64) |") in readme


def test_an_ubuntu_file_is_fetched_from_the_snapshot_then_launchpad_then_the_live_archive():
    urls = _script().ubuntu_urls("pool/main/p/patch/patch_2.7.6.orig.tar.xz", "20261124T000000Z")
    assert urls == [
        "https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/main/p/patch/patch_2.7.6.orig.tar.xz",
        "https://launchpad.net/ubuntu/+archive/primary/+files/patch_2.7.6.orig.tar.xz",
        "http://archive.ubuntu.com/ubuntu/pool/main/p/patch/patch_2.7.6.orig.tar.xz",
    ]


def test_fetch_skips_a_source_whose_file_has_the_wrong_sha256(tmp_path):
    wrong, right = tmp_path / "wrong", tmp_path / "right"
    wrong.write_bytes(b"tampered")
    right.write_bytes(UNIDECODE)
    dest = tmp_path / "out" / "Unidecode-1.4.0.tar.gz"
    dest.parent.mkdir()
    _script().fetch([wrong.as_uri(), right.as_uri()], _sha(UNIDECODE), dest, waits=(0,))
    assert dest.read_bytes() == UNIDECODE


def test_fetch_fails_when_no_source_serves_the_pinned_file(tmp_path):
    wrong = tmp_path / "wrong"
    wrong.write_bytes(b"tampered")
    dest = tmp_path / "file"
    with pytest.raises(RuntimeError, match="No source served file"):
        _script().fetch([wrong.as_uri(), (tmp_path / "missing").as_uri()], _sha(UNIDECODE), dest,
                        waits=(0, 0))
    assert not dest.exists()


def test_the_bundle_refuses_a_repository_file_that_differs_from_its_pin(tmp_path):
    root = _engine(tmp_path)
    (root / "container" / "engine" / "patches" / "host.patch").write_bytes(b"edited")
    with pytest.raises(RuntimeError, match="host.patch"):
        _script().bundle(root, tmp_path / "bundle.tar.gz", "0.6.0", fetch=_fake_fetch)


def test_check_finds_no_problem_in_a_complete_manifest(tmp_path):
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


def test_check_reports_an_upstream_file_without_a_sha256_or_a_source(tmp_path):
    root = _engine(tmp_path)
    path = root / "container" / "engine" / "sources.json"
    url = '"urls": ["https://example.org/Unidecode-1.4.0.tar.gz"]'
    path.write_text(SOURCES_JSON.replace(f'"sha256": "{_sha(UNIDECODE)}",', '"sha256": "",')
                    .replace(url, '"urls": []'), encoding="utf-8")
    assert _script().problems(root) == [
        "sources.json: unidecode/Unidecode-1.4.0.tar.gz has no SHA-256",
        "sources.json: unidecode/Unidecode-1.4.0.tar.gz has no URL or repository path",
    ]


def test_main_check_exits_zero_on_a_complete_manifest(tmp_path, capsys):
    assert _script().main(["check", "--root", str(_engine(tmp_path))]) == 0
    assert "2 source packages, 2 upstream components" in capsys.readouterr().out


def test_the_bundle_needs_no_download_for_a_file_already_in_the_cache(tmp_path):
    root = _engine(tmp_path)
    cache = tmp_path / "cache"
    _script().bundle(root, tmp_path / "a.tar.gz", "0.6.0", cache=cache, fetch=_fake_fetch)

    def no_fetch(urls, sha256, dest):
        raise AssertionError(f"downloaded {urls[0]}")

    _script().bundle(root, tmp_path / "b.tar.gz", "0.6.0", cache=cache, fetch=no_fetch)
    assert (tmp_path / "a.tar.gz").read_bytes() == (tmp_path / "b.tar.gz").read_bytes()
