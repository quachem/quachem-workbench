import http.client
import io
import urllib.error
import urllib.request

import pytest

from qchem_workbench.validation import fetch as fetch_module
from qchem_workbench.validation.fetch import (
    ChecksumMismatch,
    Fetcher,
    FetchError,
    RateLimited,
    http_get,
    sha256_of,
)
from qchem_workbench.validation.sources import (
    Source,
    load_cccbdb_lock,
    load_datasets,
    load_sources,
    update_cccbdb_lock,
    write_cccbdb_lock,
)

HELLO_SHA256 = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def test_sha256_of_hello_is_the_published_digest():
    assert sha256_of(b"hello") == HELLO_SHA256


def test_the_source_list_names_209_files_from_seven_datasets():
    sources = load_sources()
    assert len(sources) == 209
    assert {s.dataset for s in sources.values()} == {"gmtkn55", "psi4", "shimanouchi", "quest",
                                                     "s30l", "delta50", "mor41"}
    assert sources["gmtkn55/ISO34.tar"].sha256 == (
        "f9aa2508b0d611b4e4d74a1285821b0b767ab9a752272bb8148980d66bc301f0")


def test_every_dataset_records_a_citation_and_its_terms_with_their_source():
    datasets = load_datasets()
    assert set(datasets) == {"gmtkn55", "psi4", "shimanouchi", "cccbdb",
                             "quest", "sarkar2021", "jacquemin2009", "l7", "s30l", "teale2013",
                             "delta50", "mor41"}
    for d in datasets.values():
        # BEGDB (L7) serves its pages over HTTP only.
        assert d.citation and d.terms and d.terms_source.startswith(
            ("https://", "http://www.begdb.org/"))


def test_a_source_with_an_unknown_dataset_is_rejected(tmp_path):
    path = tmp_path / "sources.toml"
    path.write_text('[dataset.a]\ncitation = "c"\nterms = "t"\nterms_source = "https://x"\n'
                    '[[file]]\nkey = "k"\nurl = "https://x/k"\nsha256 = "' + HELLO_SHA256
                    + '"\ndataset = "b"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown dataset 'b'"):
        load_sources(path)


def test_the_cccbdb_lock_round_trips_through_its_file(tmp_path):
    path = tmp_path / "cccbdb.lock.toml"
    write_cccbdb_lock({"geometry-7732185": "sha256:" + "1" * 64}, path)
    assert load_cccbdb_lock(path) == {"geometry-7732185": "sha256:" + "1" * 64}


def test_new_cccbdb_checksums_keep_those_of_other_molecules(tmp_path):
    path = tmp_path / "cccbdb.lock.toml"
    write_cccbdb_lock({"bands-7732185": "sha256:a", "bands-74828": "sha256:b"}, path)
    update_cccbdb_lock({"bands-7803512": "sha256:c", "bands-74828": "sha256:d"}, path)
    assert load_cccbdb_lock(path) == {"bands-7732185": "sha256:a", "bands-74828": "sha256:d",
                                      "bands-7803512": "sha256:c"}


def test_a_missing_cccbdb_lock_reads_as_empty(tmp_path):
    assert load_cccbdb_lock(tmp_path / "absent.toml") == {}


SOURCE = Source("psi4/a/input.dat", "https://example.org/a", HELLO_SHA256, "psi4")


def test_a_download_that_matches_its_checksum_is_cached_and_returned(tmp_path):
    calls = []
    fetcher = Fetcher(tmp_path, get=lambda url: calls.append(url) or b"hello")
    path = fetcher.file(SOURCE)
    assert path == tmp_path / "psi4" / "a" / "input.dat"
    assert path.read_bytes() == b"hello"
    assert fetcher.file(SOURCE) == path
    assert calls == ["https://example.org/a"]


def test_a_cached_file_that_changed_is_rejected(tmp_path):
    (tmp_path / "psi4" / "a").mkdir(parents=True)
    (tmp_path / "psi4" / "a" / "input.dat").write_bytes(b"hellO")
    with pytest.raises(ChecksumMismatch, match="does not match the recorded"):
        Fetcher(tmp_path, get=lambda url: b"hello").file(SOURCE)


def test_a_download_with_the_wrong_checksum_is_kept_as_rejected_and_not_used(tmp_path):
    with pytest.raises(ChecksumMismatch, match="kept as"):
        Fetcher(tmp_path, get=lambda url: b"tampered").file(SOURCE)
    assert not (tmp_path / "psi4" / "a" / "input.dat").exists()
    assert (tmp_path / "psi4" / "a" / "input.dat.rejected").read_bytes() == b"tampered"


def test_requests_to_cccbdb_are_spaced_fifteen_seconds_apart(tmp_path):
    now, sleeps = [100.0], []

    def sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    fetcher = Fetcher(tmp_path, get=lambda url: b"page", sleep=sleep, clock=lambda: now[0])
    fetcher.page("https://cccbdb.nist.gov/exp2x.asp?casno=1", "cccbdb/a.html")
    fetcher.page("https://cccbdb.nist.gov/exp2x.asp?casno=2", "cccbdb/b.html")
    assert sleeps == [15.0]


def test_a_rate_limited_request_waits_120_seconds_and_retries():
    answers = [RateLimited("slow down"), b"ok"]

    def get(url):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    sleeps = []
    fetcher = Fetcher("unused", get=get, sleep=sleeps.append)
    assert fetcher.download("https://example.org/x") == b"ok"
    assert sleeps == [120.0]


def test_a_request_still_rate_limited_after_three_attempts_fails():
    def get(url):
        raise RateLimited("slow down")

    sleeps = []
    with pytest.raises(FetchError, match="still rate limited after 3 attempts"):
        Fetcher("unused", get=get, sleep=sleeps.append).download("https://example.org/x")
    assert sleeps == [120.0, 120.0]


def test_http_get_treats_a_cloudflare_1015_body_as_rate_limited(monkeypatch):
    seen = {}

    def urlopen(request, timeout):
        seen["agent"] = request.get_header("User-agent")
        return io.BytesIO(b"error code: 1015")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(RateLimited):
        http_get("https://cccbdb.nist.gov/exp2x.asp?casno=1")
    assert seen["agent"] == fetch_module.USER_AGENT == "qchem-workbench-validation"


class _Response(io.BytesIO):
    def __init__(self, error=None):
        super().__init__(b"")
        self.error = error

    def read(self, *args):
        raise self.error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _http_error(code):
    return urllib.error.HTTPError("https://example.org/x", code, "reason", {}, io.BytesIO(b""))


@pytest.mark.parametrize("code", [429, 503])
def test_http_get_maps_http_429_and_503_to_rate_limited(monkeypatch, code):
    def urlopen(request, timeout):
        raise _http_error(code)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(RateLimited, match=f"HTTP {code}"):
        http_get("https://example.org/x")


@pytest.mark.parametrize("error", [
    _http_error(404),
    urllib.error.URLError("refused"),
    TimeoutError("timed out"),
])
def test_http_get_maps_a_failed_request_to_fetch_error(monkeypatch, error):
    def urlopen(request, timeout):
        raise error

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(FetchError, match="https://example.org/x"):
        http_get("https://example.org/x")


def test_http_get_maps_a_truncated_transfer_to_fetch_error(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: _Response(
        http.client.IncompleteRead(b"ab", 10)))
    with pytest.raises(FetchError, match="IncompleteRead"):
        http_get("https://example.org/x")


def test_a_cached_page_is_returned_without_a_second_download(tmp_path):
    calls = []
    fetcher = Fetcher(tmp_path, get=lambda url: calls.append(url) or b"<html>page</html>")
    first = fetcher.page("https://example.org/p", "cccbdb/p.html")
    assert fetcher.page("https://example.org/p", "cccbdb/p.html") == first
    assert first.read_bytes() == b"<html>page</html>"
    assert calls == ["https://example.org/p"]


def test_an_empty_page_is_refused_and_not_cached(tmp_path):
    with pytest.raises(FetchError, match="empty"):
        Fetcher(tmp_path, get=lambda url: b"").page("https://example.org/p", "cccbdb/p.html")
    assert not (tmp_path / "cccbdb" / "p.html").exists()


@pytest.mark.parametrize("body, error", [
    (b"<title>Just a moment...</title>", FetchError),
    (b"<form id='challenge-form'> cf-chl-bypass", FetchError),
    (b"<title>Attention Required! | Cloudflare</title>", FetchError),
    (b"error code: 1015", RateLimited),
])
def test_a_cloudflare_page_is_refused_and_not_cached(tmp_path, body, error):
    with pytest.raises(error):
        Fetcher(tmp_path, get=lambda url: body).page("https://example.org/p", "cccbdb/p.html")
    assert not (tmp_path / "cccbdb" / "p.html").exists()


def test_a_verified_download_removes_a_stale_rejected_file(tmp_path):
    folder = tmp_path / "psi4" / "a"
    folder.mkdir(parents=True)
    (folder / "input.dat.rejected").write_bytes(b"tampered")
    Fetcher(tmp_path, get=lambda url: b"hello").file(SOURCE)
    assert not (folder / "input.dat.rejected").exists()


def test_a_failed_write_leaves_no_part_file(tmp_path, monkeypatch):
    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(fetch_module.os, "replace", broken_replace)
    with pytest.raises(OSError, match="disk full"):
        Fetcher(tmp_path, get=lambda url: b"hello").file(SOURCE)
    assert list((tmp_path / "psi4" / "a").glob("*")) == []


@pytest.mark.parametrize(
    "key", ["../evil", "a/../b", "/abs/file", "a" + chr(92) + "b", "C:/x", "a//b", ""])
def test_a_page_key_that_could_leave_the_cache_is_rejected(tmp_path, key):
    with pytest.raises(ValueError, match="key"):
        Fetcher(tmp_path, get=lambda url: b"page").page("https://example.org/p", key)


@pytest.mark.parametrize("key", ["../evil", "a/../b", "/abs/file", "C:/x", "a//b"])
def test_a_source_key_that_could_leave_the_cache_is_rejected(tmp_path, key):
    path = tmp_path / "sources.toml"
    path.write_text(
        '[dataset.a]\ncitation = "c"\nterms = "t"\nterms_source = "https://x"\n'
        f'[[file]]\nkey = "{key}"\nurl = "https://x/k"\nsha256 = "{HELLO_SHA256}"\n'
        'dataset = "a"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="key"):
        load_sources(path)
