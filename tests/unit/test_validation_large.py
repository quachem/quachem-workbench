"""The queued large-molecule reference sets: their fetch metadata and loaders."""

import hashlib
import io
import tarfile
import zipfile

import pytest

from qchem_workbench.validation.fetch import ChecksumMismatch
from qchem_workbench.validation.large import (
    QUEUED_SETS,
    S30L_SOURCE,
    L7System,
    load_l7_table,
    parse_s30l_res,
    read_l7,
    read_s30l,
)
from qchem_workbench.validation.profiles import LARGE_GMTKN_SUBSETS, PROFILES, QUEUED_LARGE
from qchem_workbench.validation.sources import load_datasets, load_sources

# A water dimer in the BEGDB layout: count, blank comment, then the atoms. Made-up coordinates.
DIMER = """6

O 0.000 0.000 0.000
H 0.757 0.586 0.000
H -0.757 0.586 0.000
O 0.000 0.000 3.000
H 0.757 0.586 3.000
H -0.757 0.586 3.000
"""


def _l7_system(data: bytes, **changes) -> L7System:
    fields = dict(key="W2", name="water dimer", member="9_waterdimer.xyz",
                  sha256=hashlib.sha256(data).hexdigest(), atoms=6, fragment_a_atoms=3,
                  reference_kcal_per_mol=-5.0, reference_method="CCSD(T)/CBS")
    return L7System(**(fields | changes))


def _zip(tmp_path, members: dict[str, bytes]):
    path = tmp_path / "structures.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return path


def test_the_l7_table_lists_seven_complexes_of_48_to_112_atoms_with_their_references():
    url, systems = load_l7_table()
    assert url == "http://www.begdb.org/moldown.php?id=40"
    assert [s.key for s in systems] == ["CBH", "GGG", "C3A", "C3GC", "PHE", "C2C2PD", "GCGC"]
    assert (min(s.atoms for s in systems), max(s.atoms for s in systems)) == (48, 112)
    assert {s.key: s.reference_kcal_per_mol for s in systems}["C3GC"] == -31.25
    assert {s.key: s.reference_method for s in systems}["GCGC"] == "CCSD(T)/CBS"


def test_an_l7_complex_is_split_into_its_two_fragments_as_one_interaction_reaction(tmp_path):
    data = DIMER.encode()
    loaded = read_l7(_zip(tmp_path, {"9_waterdimer.xyz": data}), [_l7_system(data)])
    reaction = loaded.reactions[0]
    assert reaction.systems == ("W2/AB", "W2/A", "W2/B")
    assert reaction.stoichiometry == (1, -1, -1)
    assert reaction.reference_kcal_per_mol == -5.0
    assert loaded.molecules["W2/A"].elements == ("O", "H", "H")
    assert loaded.molecules["W2/B"].coordinates_angstrom[0] == (0.0, 0.0, 3.0)
    assert len(loaded.molecules["W2/AB"].elements) == 6


def test_an_l7_member_whose_checksum_differs_from_the_table_is_refused(tmp_path):
    data = DIMER.encode()
    system = _l7_system(data, sha256="0" * 64)
    with pytest.raises(ChecksumMismatch, match="9_waterdimer.xyz"):
        read_l7(_zip(tmp_path, {"9_waterdimer.xyz": data}), [system])


def test_an_l7_member_with_a_different_atom_count_is_refused(tmp_path):
    data = DIMER.encode()
    with pytest.raises(ValueError, match="6 atoms, expected 7"):
        read_l7(_zip(tmp_path, {"9_waterdimer.xyz": data}), [_l7_system(data, atoms=7)])


S30L_RES = """#!/bin/bash
# S30L set
tmer=${TMER:-tmer2++}
f=$1
$tmer S30L/1_{AB,A,B}/$f    x 1 -1 -1 $w -29.04
$tmer S30L/29_{AB,A,B}/$f    x 1 -1 -1 $w -53.54
"""


def test_the_s30l_res_file_gives_one_association_reaction_per_complex():
    reactions = parse_s30l_res(S30L_RES)
    assert [(r.index, r.systems, r.stoichiometry, r.reference_kcal_per_mol)
            for r in reactions] == [
        (1, ("1/AB", "1/A", "1/B"), (1, -1, -1), -29.04),
        (29, ("29/AB", "29/A", "29/B"), (1, -1, -1), -53.54)]


def test_an_s30l_reaction_line_in_another_form_is_refused_with_its_line_number():
    with pytest.raises(ValueError, match="line 2"):
        parse_s30l_res("# S30L\n$tmer S30L/1_{AB,A,B}/$f x 1 -1 $w -29.04\n")


def _s30l_archive(tmp_path, complexes: int):
    members = {".res": "".join(f"$tmer S30L/{n}_{{AB,A,B}}/$f x 1 -1 -1 $w -{n}.5\n"
                               for n in range(1, complexes + 1))}
    for n in range(1, complexes + 1):
        members[f"S30L/{n}/AB/mol.xyz"] = DIMER
        members[f"S30L/{n}/A/mol.xyz"] = "3\n\nO 0 0 0\nH 0.757 0.586 0\nH -0.757 0.586 0\n"
        members[f"S30L/{n}/B/mol.xyz"] = "3\n\nO 0 0 3\nH 0.757 0.586 3\nH -0.757 0.586 3\n"
    # Complex 2's guest is a hydroxide anion in this fixture, as S30L marks charges with .CHRG.
    members["S30L/2/B/mol.xyz"] = "2\n\nO 0 0 3\nH 0 0 3.97\n"
    members["S30L/2/B/.CHRG"] = "-1\n"
    path = tmp_path / "benchmark-S30L.tar.gz"
    with tarfile.open(path, "w:gz") as tar:
        for name, text in members.items():
            data = text.encode()
            info = tarfile.TarInfo(f"benchmark-S30L-71dadff9/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def test_the_s30l_archive_gives_thirty_reactions_with_the_charges_of_the_chrg_files(tmp_path):
    loaded = read_s30l(_s30l_archive(tmp_path, 30))
    assert len(loaded.reactions) == 30
    assert loaded.reactions[2].reference_kcal_per_mol == -3.5
    assert loaded.molecules["2/B"].charge == -1
    assert loaded.molecules["1/B"].charge == 0
    assert len(loaded.molecules) == 90


def test_an_s30l_archive_with_fewer_than_thirty_complexes_is_refused(tmp_path):
    with pytest.raises(ValueError, match="lists 29 reactions, expected 30"):
        read_s30l(_s30l_archive(tmp_path, 29))


def test_every_queued_set_has_its_fetch_metadata_and_a_cited_dataset():
    sources, datasets = load_sources(), load_datasets()
    for subset in LARGE_GMTKN_SUBSETS:
        for key in (f"gmtkn55/{subset}.tar", f"gmtkn55/CHARGE_MULTIPLICITY_{subset}.txt",
                    f"gmtkn55/results/{subset}/r2SCAN-3c.html",
                    f"gmtkn55/results/{subset}/PBE0.html"):
            assert sources[key].dataset == "gmtkn55"
    assert sources[S30L_SOURCE].sha256 == (
        "157ad82f9a89726e823c7ecf8da27b5c34c29581c7109e9faaa0e77e3ca3b1d6")
    assert "71dadff95584512c864e6b2c3d8d09ea676a6b9d" in sources[S30L_SOURCE].url
    assert "10.1021/ct400036b" in datasets["l7"].citation
    assert "10.1021/acs.jctc.5b00296" in datasets["s30l"].citation


def test_the_queued_sets_span_33_to_205_atoms():
    assert [s.name for s in QUEUED_SETS] == ["PCONF21", "MCONF", "L7", "S30L"]
    assert min(s.smallest_atoms for s in QUEUED_SETS) == 33
    assert max(s.largest_atoms for s in QUEUED_SETS) == 205


def test_only_the_conformers_profile_runs_the_large_conformer_subsets():
    running = {name for name, profile in PROFILES.items() for plan in profile.gmtkn
               if set(plan.subsets) & set(LARGE_GMTKN_SUBSETS)}
    assert running == {"conformers"}
    assert PROFILES["conformers"].gmtkn == QUEUED_LARGE
    assert {p.subsets for p in QUEUED_LARGE} == {LARGE_GMTKN_SUBSETS}
