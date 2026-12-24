"""Reading and writing PDB and mmCIF files (structio/pdb.py)."""

from pathlib import Path

import pytest

from qchem_workbench.core.annotations import Residue
from qchem_workbench.editor.errors import FileError
from qchem_workbench.structio.pdb import read_pdb, write_mmcif, write_pdb

FIXTURES = Path(__file__).parents[2] / "fixtures" / "structures"


def _read(name: str, **kwargs):
    return read_pdb((FIXTURES / name).read_text(encoding="utf-8"), name, **kwargs)


def test_pdb_reads_residues_chains_names_and_b_factors():
    s = _read("gly_ala.pdb").structures[0]
    a = s.annotations
    assert len(s.elements) == 11
    assert a.atom_names[:5] == ("N", "CA", "C", "O", "N")
    assert a.residues == (Residue(chain="A", name="GLY", number=1),
                          Residue(chain="A", name="ALA", number=2),
                          Residue(chain="A", name="HOH", number=101, hetero=True))
    assert a.residue_index == (0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 2)
    assert a.b_factors[0] == 11.0 and a.b_factors[10] == 21.0
    assert s.coordinates[9] == (-2.904, 0.725, 0.979)
    assert s.lattice is None


def test_pdb_bonds_take_template_double_bonds():
    s = _read("gly_ala.pdb").structures[0]
    bonds = {(b.a, b.b): b.order for b in s.bonds}
    # Glycine C=O and alanine C=O are double; the peptide bond C-N and C-OXT are single.
    assert bonds[(2, 3)] == 2.0 and bonds[(6, 7)] == 2.0
    assert bonds[(2, 4)] == 1.0 and bonds[(6, 9)] == 1.0
    assert len(s.bonds) == 9


def test_pdb_without_hydrogens_leaves_the_charge_at_zero_with_a_note():
    result = _read("gly_ala.pdb")
    assert result.structures[0].charge == 0
    assert any("no hydrogens" in n for n in result.notes)


def test_mmcif_gives_the_same_structure_as_pdb():
    pdb = _read("gly_ala.pdb").structures[0]
    cif = _read("gly_ala.cif", mmcif=True).structures[0]
    assert cif.elements == pdb.elements
    assert cif.coordinates == pdb.coordinates
    assert cif.annotations.atom_names == pdb.annotations.atom_names
    assert [r.name for r in cif.annotations.residues] == ["GLY", "ALA", "HOH"]


def test_altloc_keeps_the_higher_occupancy_location():
    result = _read("altloc.pdb")
    s = result.structures[0]
    assert s.annotations.atom_names == ("N", "CA", "C", "O", "CB")
    assert s.coordinates[4] == (-1.95, 1.1, -1.3)
    assert "1 alternate location dropped; the editor keeps the location with the highest " \
           "occupancy" in result.notes


def test_helix_and_sheet_records_mark_residues():
    s = _read("helix_sheet.pdb").structures[0]
    marks = [r.secondary for r in s.annotations.residues]
    assert marks == ["none", "helix", "helix", "helix", "helix", "none", "none", "strand",
                     "strand", "strand", "none", "none"]


def test_pdb_round_trip_keeps_atoms_names_and_residues():
    s = _read("gly_ala.pdb").structures[0]
    again = read_pdb(write_pdb(s)).structures[0]
    assert again.elements == s.elements
    assert again.annotations.atom_names == s.annotations.atom_names
    assert again.annotations.residues == s.annotations.residues
    for p, q in zip(again.coordinates, s.coordinates, strict=True):
        assert p == pytest.approx(q, abs=5e-4)


def test_mmcif_round_trip_keeps_atoms_names_and_residues():
    s = _read("gly_ala.pdb").structures[0]
    again = read_pdb(write_mmcif(s), mmcif=True).structures[0]
    assert again.annotations.atom_names == s.annotations.atom_names
    assert again.annotations.residues == s.annotations.residues


def test_structure_without_residues_writes_unl_with_element_numbered_names():
    from qchem_workbench.structio.common import build

    water = build(("O", "H", "H"), ((0, 0, 0.12), (0, 0.76, -0.47), (0, -0.76, -0.47)),
                  name="water")
    again = read_pdb(write_pdb(water)).structures[0]
    assert again.annotations.atom_names == ("O1", "H1", "H2")
    assert again.annotations.residues == (Residue(name="UNL", number=1, hetero=True),)


def test_unreadable_pdb_is_refused():
    with pytest.raises(FileError, match="no model|no atoms"):
        read_pdb("REMARK nothing here\nEND\n")


def test_protein_without_helix_or_strand_records_gets_a_note():
    notes = _read("gly_ala.pdb").notes
    assert ("the file has no helix or strand records (HELIX and SHEET, or _struct_conf), so the "
            "cartoon draws every residue as a loop; the editor does not compute secondary "
            "structure yet") in notes
    assert not any("helix or strand" in n for n in _read("helix_sheet.pdb").notes)
