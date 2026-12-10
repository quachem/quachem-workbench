import hashlib
import importlib.util
import io
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "fetch_debs.py"
spec = importlib.util.spec_from_file_location("fetch_debs", SCRIPT)
fetch_debs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch_debs)

DEB = b"a pinned deb"
SHA = hashlib.sha256(DEB).hexdigest()
POOL = "pool/main/p/patch/patch_2.7.6-7build3_amd64.deb"


class _Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _opener(served: dict[str, bytes]):
    seen = []

    def open_url(url, timeout):
        seen.append(url)
        if url not in served:
            raise urllib.error.URLError("503")
        return _Answer(served[url])

    return open_url, seen


def test_a_file_comes_from_launchpad_when_the_snapshot_does_not_answer(tmp_path):
    launchpad = "https://launchpad.net/ubuntu/+archive/primary/+files/patch_2.7.6-7build3_amd64.deb"
    opener, seen = _opener({launchpad: DEB})
    assert fetch_debs.fetch(POOL, SHA, "amd64", tmp_path, opener=opener) == launchpad
    assert (tmp_path / "patch_2.7.6-7build3_amd64.deb").read_bytes() == DEB
    assert seen[0].startswith("https://snapshot.ubuntu.com/ubuntu/20261124T000000Z/pool/")


def test_a_file_whose_sha256_differs_is_refused_from_every_source(tmp_path):
    served = {url: b"something else" for url in fetch_debs.sources(POOL, "amd64")}
    opener, _ = _opener(served)
    with pytest.raises(RuntimeError, match="No source served patch_2.7.6-7build3_amd64.deb"):
        fetch_debs.fetch(POOL, SHA, "amd64", tmp_path, waits=(1, 0), opener=opener,
                         sleep=lambda s: None)
    assert not (tmp_path / "patch_2.7.6-7build3_amd64.deb").exists()


def test_a_file_already_in_the_folder_with_the_pinned_sha256_is_not_downloaded_again(tmp_path):
    (tmp_path / "patch_2.7.6-7build3_amd64.deb").write_bytes(DEB)
    opener, seen = _opener({})
    assert fetch_debs.fetch(POOL, SHA, "amd64", tmp_path, opener=opener) == "already present"
    assert seen == []


def test_arm64_files_fall_back_to_the_ports_archive():
    assert fetch_debs.sources(POOL, "arm64")[-1] == f"http://ports.ubuntu.com/ubuntu-ports/{POOL}"
