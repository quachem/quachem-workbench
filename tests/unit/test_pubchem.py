"""The PubChem client against a fake PubChem: every test uses httpx.MockTransport, so no test
contacts the real service. ACETALDEHYDE is PubChem's own answer for "acetaldehyde", requested
once by hand on 2026-11-25 (docs/decisions.md, "Molecule name lookup")."""

import json

import httpx
import pytest

from qchem_workbench.chem.pubchem import (
    MAX_CACHE_ENTRIES,
    MAX_LOOKUPS_PER_MINUTE,
    MAX_RESPONSE_BYTES,
    PUG_REST,
    LookupNotFound,
    LookupTurnedOff,
    LookupUnavailable,
    PubChemClient,
    throttle_pause,
)
from qchem_workbench.core.errors import InputError
from qchem_workbench.service.auth import check_private_file, write_private_file

ACETALDEHYDE = {"PropertyTable": {"Properties": [{"CID": 177, "MolecularFormula": "C2H4O",
                                                  "SMILES": "CC=O", "Charge": 0,
                                                  "Title": "Acetaldehyde"}]}}
GREEN = ("Request Count status: Green (0%), Request Time status: Green (0%), "
         "Service status: Green (33%)")
BLACK = ("Request Count status: Black (100%), Request Time status: Green (0%), "
         "Service status: Green (10%)")


class Clock:
    def __init__(self):
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(round(seconds, 3))
        self.now += seconds


def client(tmp_path, handler, clock=None, **options):
    clock = clock or Clock()
    return PubChemClient(tmp_path / "pubchem-cache.json", transport=httpx.MockTransport(handler),
                         clock=clock, sleep=clock.sleep, **options), clock


def answer(properties):
    return httpx.Response(200, json={"PropertyTable": {"Properties": [properties]}})


def good(**changes):
    return {"CID": 1, "SMILES": "C", "Title": "Methane", "MolecularFormula": "CH4", "Charge": 0,
            **changes}


def test_a_name_returns_the_compound_with_its_smiles_and_attribution(tmp_path):
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(200, json=ACETALDEHYDE, headers={"X-Throttling-Control": GREEN})

    pubchem, _ = client(tmp_path, handler)
    found = pubchem.lookup("  Acetaldehyde ")
    assert (found.cid, found.smiles, found.formula, found.title) == (
        177, "CC=O", "C2H4O", "Acetaldehyde")
    assert found.url == "https://pubchem.ncbi.nlm.nih.gov/compound/177"
    assert "PubChem" in found.attribution and "National Library of Medicine" in found.attribution
    assert [(r.method, r.url.path, r.content.decode()) for r in sent] == [
        ("POST", "/rest/pug/compound/name/property/Title,SMILES,MolecularFormula,Charge/JSON",
         "name=Acetaldehyde")]


def test_a_lookup_sends_only_the_name_over_https_with_a_generic_user_agent(tmp_path):
    sent = []
    pubchem, _ = client(tmp_path, lambda r: sent.append(r) or answer(good()))
    pubchem.lookup("methane")
    request = sent[0]
    assert PUG_REST.startswith("https://") and request.url.scheme == "https"
    assert request.url.query == b"" and request.content == b"name=methane"
    assert set(request.headers) <= {"host", "accept", "accept-encoding", "connection",
                                    "user-agent", "content-length", "content-type"}
    assert request.headers["user-agent"].startswith("qchem-workbench")
    assert len(request.headers["user-agent"]) < 60


def test_a_redirect_is_not_followed(tmp_path):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(302, headers={"Location": "http://elsewhere.example/steal"})

    pubchem, _ = client(tmp_path, handler)
    with pytest.raises(LookupUnavailable, match="HTTP 302"):
        pubchem.lookup("benzene")
    assert seen == [f"{PUG_REST}/compound/name/property/Title,SMILES,MolecularFormula,Charge/JSON"]


def test_a_name_is_sent_once_and_then_read_from_the_cache(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200, json=ACETALDEHYDE)

    pubchem, _ = client(tmp_path, handler)
    pubchem.lookup("acetaldehyde")
    pubchem.lookup("ACETALDEHYDE")
    again, _ = client(tmp_path, handler)  # a new client reads the cache file
    again.lookup("acetaldehyde")
    assert len(calls) == 1


def test_the_cache_file_holds_only_names_and_public_pubchem_data_and_is_private(tmp_path):
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(200, json=ACETALDEHYDE))
    pubchem.lookup("Acetaldehyde")
    path = tmp_path / "pubchem-cache.json"
    check_private_file(path)
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert list(stored) == ["acetaldehyde"]
    assert set(stored["acetaldehyde"]) == {"query", "matches"}
    assert set(stored["acetaldehyde"]["matches"][0]) == {
        "cid", "title", "smiles", "formula", "charge", "url", "attribution"}


def test_the_cache_keeps_at_most_the_newest_entries(tmp_path):
    names = iter(range(1, 1000))
    pubchem, _ = client(tmp_path, lambda r: answer(good(CID=next(names))), max_entries=3)
    for name in ("a", "b", "c", "d"):
        pubchem.lookup(name)
    assert list(json.loads((tmp_path / "pubchem-cache.json").read_text())) == ["b", "c", "d"]
    assert 0 < MAX_CACHE_ENTRIES <= 5000


def test_a_cache_file_that_other_users_can_write_is_not_trusted(tmp_path):
    import os

    if os.name == "nt":
        pytest.skip("POSIX permission bits")
    entry = {"query": "x", "cid": 1, "title": "x", "smiles": "C", "formula": "CH4", "charge": 0,
             "url": "https://pubchem.ncbi.nlm.nih.gov/compound/1",
             "attribution": "Structure from PubChem (National Library of Medicine), compound 1"}
    path = tmp_path / "pubchem-cache.json"
    write_private_file(path, json.dumps({"x": entry}))
    path.chmod(0o666)
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(404, json={}))
    with pytest.raises(LookupNotFound):
        pubchem.lookup("x")


def test_an_unusable_cache_file_is_ignored_and_replaced(tmp_path):
    (tmp_path / "pubchem-cache.json").write_text("{not json")
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(200, json=ACETALDEHYDE))
    assert pubchem.lookup("acetaldehyde").cid == 177
    assert "acetaldehyde" in json.loads((tmp_path / "pubchem-cache.json").read_text())


def test_a_cache_entry_that_fails_validation_is_dropped_when_the_file_is_read(tmp_path):
    entry = {"query": "x", "cid": 1, "title": "x", "smiles": "C", "formula": "CH4", "charge": 0,
             "url": "https://pubchem.ncbi.nlm.nih.gov/compound/1",
             "attribution": "Structure from PubChem (National Library of Medicine), compound 1"}
    write_private_file(tmp_path / "pubchem-cache.json", json.dumps({
        "ok": entry, "bad-smiles": {**entry, "smiles": "C C<script>"},
        "bad-url": {**entry, "url": "http://evil.example/"}, "not-a-dict": 5}))
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(404, json={}))
    assert pubchem.lookup("ok").cid == 1  # the earlier single-entry form still reads
    for name in ("bad-smiles", "bad-url", "not-a-dict"):
        with pytest.raises(LookupNotFound):
            pubchem.lookup(name)


def test_a_cache_file_larger_than_the_limit_is_not_read(tmp_path):
    write_private_file(tmp_path / "pubchem-cache.json", " " * (6 * 1024 * 1024))
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(200, json=ACETALDEHYDE))
    assert pubchem.lookup("acetaldehyde").cid == 177


def test_requests_are_spaced_at_least_a_fifth_of_a_second_apart(tmp_path):
    pubchem, clock = client(tmp_path, lambda r: answer(good()))
    pubchem.lookup("methane")
    pubchem.lookup("ethane")
    assert clock.slept == [0.2]


def test_more_lookups_than_the_per_minute_cap_are_refused_until_the_minute_passes(tmp_path):
    pubchem, clock = client(tmp_path, lambda r: answer(good()))
    for i in range(MAX_LOOKUPS_PER_MINUTE):
        pubchem.lookup(f"name{i}")
    with pytest.raises(LookupUnavailable, match="too many name lookups"):
        pubchem.lookup("one more")
    clock.now += 61
    assert pubchem.lookup("one more").cid == 1


def test_an_unknown_name_is_reported_as_not_found(tmp_path):
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(404, json={"Fault": {
        "Code": "PUGREST.NotFound"}}))
    with pytest.raises(LookupNotFound, match="PubChem has no compound named 'notamolecule'"):
        pubchem.lookup("notamolecule")
    assert not (tmp_path / "pubchem-cache.json").exists()


def test_a_black_throttling_status_pauses_every_lookup_for_a_minute(tmp_path):
    pubchem, clock = client(tmp_path, lambda r: httpx.Response(
        503, headers={"X-Throttling-Control": BLACK}))
    with pytest.raises(LookupUnavailable, match="HTTP 503"):
        pubchem.lookup("benzene")
    clock.now += 30
    with pytest.raises(LookupUnavailable,
                       match="PubChem asked clients to pause; try again in 30 s"):
        pubchem.lookup("toluene")


def test_a_503_or_429_without_a_throttling_header_also_pauses_lookups(tmp_path):
    for status in (429, 503):
        pubchem, _ = client(tmp_path, lambda r, status=status: httpx.Response(status))
        with pytest.raises(LookupUnavailable, match=f"HTTP {status}"):
            pubchem.lookup("benzene")
        with pytest.raises(LookupUnavailable, match="asked clients to pause"):
            pubchem.lookup("toluene")


def test_the_worst_throttling_status_sets_the_pause():
    assert throttle_pause(GREEN) == 0.0
    assert throttle_pause("Request Count status: Yellow (60%), "
                          "Request Time status: Red (80%)") == 10.0
    assert throttle_pause("Service status: Black (99%)") == 60.0
    assert throttle_pause(None) == 0.0
    assert throttle_pause("nonsense") == 0.0


def test_a_network_failure_is_reported_as_unavailable(tmp_path):
    def handler(request):
        raise httpx.ConnectError("no route to host")

    pubchem, _ = client(tmp_path, handler)
    with pytest.raises(LookupUnavailable, match="PubChem did not answer"):
        pubchem.lookup("benzene")


def test_an_answer_larger_than_the_limit_is_refused_and_not_cached(tmp_path):
    big = json.dumps({"PropertyTable": {"Properties": [good(Title="x" * MAX_RESPONSE_BYTES)]}})
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(200, content=big.encode()))
    with pytest.raises(LookupUnavailable, match="larger than"):
        pubchem.lookup("benzene")
    assert not (tmp_path / "pubchem-cache.json").exists()


@pytest.mark.parametrize("response", [
    httpx.Response(200, content=b"<html>maintenance</html>"),
    httpx.Response(200, json=[]),
    httpx.Response(200, json={"PropertyTable": {"Properties": []}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": ["x"]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [{"CID": 1}]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(CID=True)]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(CID=-3)]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(CID="1")]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(SMILES="C C")]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(SMILES="<script>")]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(SMILES="C(C")]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(SMILES="C" * 3000)]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(SMILES=5)]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(Charge=99)]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(Charge="0")]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(MolecularFormula="<b>")]}}),
    httpx.Response(200, json={"PropertyTable": {"Properties": [good(Title=["x"])]}}),
], ids=lambda r: str(r.content[:70]))
def test_an_answer_that_fails_validation_is_refused_and_not_cached(tmp_path, response):
    pubchem, _ = client(tmp_path, lambda r: response)
    with pytest.raises(LookupUnavailable, match="PubChem answered with data"):
        pubchem.lookup("benzene")
    assert not (tmp_path / "pubchem-cache.json").exists()


def test_a_title_is_kept_as_text_without_control_characters_and_within_the_length_limit(tmp_path):
    title = "<b>Methane</b>\x00\x1b[31m" + "x" * 500
    pubchem, _ = client(tmp_path, lambda r: answer(good(Title=title)))
    found = pubchem.lookup("methane")
    assert found.title.startswith("<b>Methane</b>") and len(found.title) <= 200
    assert all(c.isprintable() for c in found.title)


def test_a_missing_title_falls_back_to_the_name_typed(tmp_path):
    properties = good()
    del properties["Title"]
    pubchem, _ = client(tmp_path, lambda r: answer(properties))
    assert pubchem.lookup("Methane").title == "Methane"


@pytest.mark.parametrize("name", ["", "   ", "a\x00b", "line\nbreak", "x" * 201])
def test_a_name_that_cannot_be_a_name_is_refused_before_anything_is_sent(tmp_path, name):
    sent = []
    pubchem, _ = client(tmp_path, lambda r: sent.append(r) or answer(good()))
    with pytest.raises(InputError):
        pubchem.lookup(name)
    assert sent == []


def test_nothing_is_sent_and_nothing_is_read_from_the_cache_while_lookup_is_off(tmp_path):
    sent = []
    pubchem, _ = client(tmp_path, lambda r: sent.append(r) or httpx.Response(
        200, json=ACETALDEHYDE))
    pubchem.lookup("acetaldehyde")
    sent.clear()
    off, _ = client(tmp_path, lambda r: sent.append(r) or answer(good()), allowed=lambda: False)
    with pytest.raises(LookupTurnedOff, match="turned off"):
        off.lookup("acetaldehyde")
    assert sent == []


def test_a_yellow_status_makes_the_next_request_wait_a_second(tmp_path):
    yellow = "Request Count status: Yellow (60%), Request Time status: Green (0%)"
    pubchem, clock = client(tmp_path, lambda r: httpx.Response(
        200, json={"PropertyTable": {"Properties": [good()]}},
        headers={"X-Throttling-Control": yellow}))
    pubchem.lookup("methane")
    pubchem.lookup("ethane")
    assert clock.slept == [1.0]


def test_after_a_red_status_a_lookup_is_refused_at_once_instead_of_waiting_ten_seconds(tmp_path):
    red = "Request Count status: Red (80%), Request Time status: Green (0%)"
    pubchem, clock = client(tmp_path, lambda r: httpx.Response(
        200, json={"PropertyTable": {"Properties": [good()]}},
        headers={"X-Throttling-Control": red}))
    pubchem.lookup("methane")
    with pytest.raises(LookupUnavailable, match="asked clients to slow down; try again in 10 s"):
        pubchem.lookup("ethane")
    assert clock.slept == []


def test_the_client_verifies_certificates_and_every_phase_has_a_timeout():
    import inspect

    from qchem_workbench.chem import pubchem

    source = inspect.getsource(pubchem.PubChemClient.__init__)
    assert "verify=False" not in source and "timeout=REQUEST_TIMEOUT" in source
    assert "follow_redirects=False" in source
    timeout = pubchem.REQUEST_TIMEOUT
    assert (timeout.connect, timeout.read, timeout.write, timeout.pool) == (5.0, 5.0, 5.0, 5.0)
    assert pubchem.LOOKUP_DEADLINE_S == 20.0


# Concurrency: a lookup stuck on the network does not hold anything else up -------------------

def _stuck_client(tmp_path, release, entered, **options):
    """A client whose fake PubChem blocks every request until `release` is set."""
    import threading

    def handler(request):
        entered.release()
        release.wait(timeout=10)
        return httpx.Response(200, json=ACETALDEHYDE)

    return PubChemClient(tmp_path / "pubchem-cache.json", transport=httpx.MockTransport(handler),
                         **options), threading


def test_a_cached_name_answers_at_once_while_another_lookup_is_stuck_on_the_network(tmp_path):
    import threading
    import time

    release, entered = threading.Event(), threading.Semaphore(0)
    pubchem, _ = _stuck_client(tmp_path, release, entered)
    pubchem._remember("acetaldehyde", pubchem_found())
    stuck = threading.Thread(target=lambda: _ignore(pubchem.lookup, "benzene"))
    stuck.start()
    assert entered.acquire(timeout=5)  # the other lookup is now inside the network call
    started = time.monotonic()
    assert pubchem.lookup("Acetaldehyde").cid == 177
    assert time.monotonic() - started < 1.0
    release.set()
    stuck.join(timeout=10)


def pubchem_found():
    from qchem_workbench.chem.pubchem import _from_row, _lookup_of

    return _lookup_of("acetaldehyde", [
        _from_row("acetaldehyde", ACETALDEHYDE["PropertyTable"]["Properties"][0])])


def _ignore(call, *args):
    try:
        call(*args)
    except Exception:
        pass


def test_a_lookup_that_cannot_get_a_turn_is_refused_with_a_plain_reason(tmp_path):
    import threading
    import time

    release, entered = threading.Event(), threading.Semaphore(0)
    pubchem, _ = _stuck_client(tmp_path, release, entered, slot_wait_s=1.0)
    threads = [threading.Thread(target=lambda n=n: _ignore(pubchem.lookup, n))
               for n in ("one", "two")]
    for t in threads:
        t.start()
    assert entered.acquire(timeout=5) and entered.acquire(timeout=5)  # both slots are in use
    started = time.monotonic()
    with pytest.raises(LookupUnavailable,
                       match="a PubChem lookup is already waiting; try again shortly"):
        pubchem.lookup("three")
    assert time.monotonic() - started < 3.0
    release.set()
    for t in threads:
        t.join(timeout=10)


def test_the_network_call_and_the_sleep_happen_outside_the_lock(tmp_path):
    seen = []

    class Probe(PubChemClient):
        def _post(self, query, deadline):
            seen.append(("post", self._state.locked()))
            return super()._post(query, deadline)

    clock = Clock()

    def sleeping(seconds):
        seen.append(("sleep", pubchem._state.locked()))
        clock.sleep(seconds)

    pubchem = Probe(tmp_path / "pubchem-cache.json", transport=httpx.MockTransport(
        lambda r: answer(good())), clock=clock, sleep=sleeping)
    pubchem.lookup("methane")
    pubchem.lookup("ethane")
    assert seen == [("post", False), ("sleep", False), ("post", False)]


def test_a_trickling_answer_is_stopped_at_the_overall_deadline(tmp_path):
    clock = Clock()

    def trickle():
        for _ in range(100):
            clock.now += 5.0  # five seconds pass before each byte arrives
            yield b" "

    pubchem = PubChemClient(tmp_path / "pubchem-cache.json", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, content=trickle())), clock=clock, sleep=clock.sleep)
    with pytest.raises(LookupUnavailable, match="did not finish answering within 20 seconds"):
        pubchem.lookup("benzene")
    assert clock.now <= 100.0 + 25.0  # stopped after four chunks, not after all hundred
    assert not (tmp_path / "pubchem-cache.json").exists()


# PubChem's 400, and the cache file while lookup is off ------------------------------------------

def test_a_name_that_pubchem_rejects_with_400_is_a_422_style_input_error_and_not_cached(tmp_path):
    from qchem_workbench.chem.pubchem import LookupRejected

    pubchem, _ = client(tmp_path, lambda r: httpx.Response(400, json={"Fault": {
        "Code": "PUGREST.BadRequest"}}))
    with pytest.raises(LookupRejected, match="PubChem cannot use this name") as info:
        pubchem.lookup("not a name (")
    assert isinstance(info.value, InputError) and not isinstance(info.value, LookupUnavailable)
    assert not (tmp_path / "pubchem-cache.json").exists()


def test_the_cache_file_is_not_read_while_lookup_is_off_and_is_read_at_the_first_allowed_lookup(
        tmp_path, monkeypatch):
    from qchem_workbench.chem import pubchem as module

    pubchem, _ = client(tmp_path, lambda r: httpx.Response(200, json=ACETALDEHYDE))
    pubchem.lookup("acetaldehyde")
    reads = []
    real = module.read_private_file
    monkeypatch.setattr(module, "read_private_file", lambda path: reads.append(path) or real(path))
    on = {"allowed": False}
    fresh = PubChemClient(tmp_path / "pubchem-cache.json", transport=httpx.MockTransport(
        lambda r: httpx.Response(404, json={})), allowed=lambda: on["allowed"])
    for _ in range(2):
        with pytest.raises(LookupTurnedOff):
            fresh.lookup("acetaldehyde")
    assert reads == []
    on["allowed"] = True
    assert fresh.lookup("acetaldehyde").cid == 177 and len(reads) == 1
    fresh.lookup("acetaldehyde")
    assert len(reads) == 1


ETHANOL_ROWS = [{"CID": 702, "Title": "Ethanol", "SMILES": "CCO", "MolecularFormula": "C2H6O",
                 "Charge": 0},
                {"CID": 6432036, "Title": "Ethanol-d", "SMILES": "[2H]OCC",
                 "MolecularFormula": "C2H6O", "Charge": 0}]


def test_a_name_with_several_compounds_returns_each_of_them_in_pubchems_order(tmp_path):
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(
        200, json={"PropertyTable": {"Properties": ETHANOL_ROWS}}))
    found = pubchem.lookup("ethanol")
    assert [(m.cid, m.title) for m in found.matches] == [(702, "Ethanol"), (6432036, "Ethanol-d")]
    assert (found.cid, found.title) == (702, "Ethanol")


def test_at_most_five_compounds_are_kept_from_one_answer(tmp_path):
    rows = [good(CID=i + 1, Title=f"c{i}") for i in range(8)]
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(
        200, json={"PropertyTable": {"Properties": rows}}))
    assert [m.cid for m in pubchem.lookup("many").matches] == [1, 2, 3, 4, 5]


def test_a_compound_that_fails_its_checks_is_dropped_and_the_others_are_kept(tmp_path):
    rows = [good(CID=1, SMILES="C C"), good(CID=2, Title="Ethane", SMILES="CC")]
    pubchem, _ = client(tmp_path, lambda r: httpx.Response(
        200, json={"PropertyTable": {"Properties": rows}}))
    assert [m.cid for m in pubchem.lookup("ethane").matches] == [2]


def test_a_cache_entry_from_before_matches_reads_as_one_match(tmp_path):
    write_private_file(tmp_path / "pubchem-cache.json", json.dumps({"acetaldehyde": {
        "query": "acetaldehyde", "cid": 177, "title": "Acetaldehyde", "smiles": "CC=O",
        "formula": "C2H4O", "charge": 0, "url": "https://pubchem.ncbi.nlm.nih.gov/compound/177",
        "attribution": "Structure from PubChem (National Library of Medicine), compound 177"}}))

    def refuse(request):
        raise AssertionError("the cache should have answered")

    pubchem, _ = client(tmp_path, refuse)
    found = pubchem.lookup("acetaldehyde")
    assert [(m.cid, m.title) for m in found.matches] == [(177, "Acetaldehyde")]
