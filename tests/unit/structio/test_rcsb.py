"""Fetching entries from the RCSB (structio/rcsb.py), with recorded answers and no network."""

import httpx
import pytest

from qchem_workbench.editor.errors import FileError
from qchem_workbench.structio.rcsb import check_pdb_id, fetch_mmcif

ANSWER = "data_1L2Y\n#\n"


def _client(handler):
    return lambda: httpx.Client(transport=httpx.MockTransport(handler))


def test_pdb_id_must_be_four_characters_starting_with_a_digit():
    assert check_pdb_id(" 1l2y ") == "1L2Y"
    assert check_pdb_id("pdb_00001L2Y") == "pdb_00001l2y"
    with pytest.raises(FileError, match="is not a PDB ID"):
        check_pdb_id("L2Y1")
    with pytest.raises(FileError, match="is not a PDB ID"):
        check_pdb_id("1l2y/../x")


def test_fetch_asks_files_rcsb_org_for_the_mmcif_and_sends_only_the_id():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, text=ANSWER)

    assert fetch_mmcif("1l2y", _client(handler)) == ("1L2Y.cif", ANSWER)
    assert str(seen[0].url) == "https://files.rcsb.org/download/1L2Y.cif"
    assert seen[0].method == "GET" and "cookie" not in seen[0].headers


def test_an_unknown_entry_is_refused():
    with pytest.raises(FileError, match="the RCSB has no entry 9ZZZ"):
        fetch_mmcif("9zzz", _client(lambda r: httpx.Response(404)))


def test_an_answer_over_the_size_limit_is_refused(monkeypatch):
    monkeypatch.setattr("qchem_workbench.structio.rcsb.MAX_RESPONSE_CHARS", 10)
    with pytest.raises(FileError, match="larger than the 10 characters"):
        fetch_mmcif("1l2y", _client(lambda r: httpx.Response(200, text="x" * 11)))


def test_an_offline_network_gives_a_plain_error():
    def handler(request):
        raise httpx.ConnectError("no route to host")

    with pytest.raises(FileError, match="the RCSB did not answer .ConnectError.; check the "
                                        "network connection"):
        fetch_mmcif("1l2y", _client(handler))
