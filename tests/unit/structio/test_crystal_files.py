"""Crystallographic CIF, POSCAR and extended XYZ (structio/cif.py, poscar.py, extxyz.py), and
bonds across cell faces (editor/structure.py, perceive_bonds with a lattice)."""

from pathlib import Path

import pytest

from qchem_workbench.editor.errors import FileError
from qchem_workbench.structio.cif import read_cif, write_cif
from qchem_workbench.structio.extxyz import read_extxyz, write_extxyz
from qchem_workbench.structio.poscar import read_poscar, write_poscar, written_order

FIXTURES = Path(__file__).parents[2] / "fixtures" / "structures"


def _text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _neighbours(s) -> list[int]:
    counts = [0] * len(s.elements)
    for b in s.bonds:
        counts[b.a] += 1
        counts[b.b] += 1
    return counts


def test_nacl_cif_expands_to_the_conventional_cell():
    s = read_cif(_text("nacl.cif")).structures[0]
    assert sorted(s.elements) == ["Cl"] * 4 + ["Na"] * 4
    assert s.lattice == ((5.64, 0.0, 0.0), (0.0, 5.64, 0.0), (0.0, 0.0, 5.64))
    assert s.pbc == (True, True, True)


def test_quartz_cif_gives_nine_atoms():
    s = read_cif(_text("quartz.cif")).structures[0]
    assert sorted(s.elements) == ["O"] * 6 + ["Si"] * 3


def test_disordered_cif_is_refused_naming_the_site():
    with pytest.raises(FileError, match=r"the sites O1 \(0.5\) are partly occupied"):
        read_cif(_text("disorder.cif"))


def test_p1_cif_reads_back_to_the_same_atoms_and_lattice():
    s = read_cif(_text("quartz.cif")).structures[0]
    again = read_cif(write_cif(s)).structures[0]
    assert again.elements == s.elements
    for row, original in zip(again.lattice, s.lattice, strict=True):
        assert row == pytest.approx(original, abs=1e-6)
    for p, q in zip(again.coordinates, s.coordinates, strict=True):
        assert p == pytest.approx(q, abs=1e-6)


def test_every_atom_of_nacl_has_six_neighbours_across_faces():
    s = read_cif(_text("nacl.cif")).structures[0]
    assert _neighbours(s) == [6] * 8


def test_every_atom_of_silicon_has_four_neighbours():
    s = read_poscar(_text("si.poscar")).structures[0]
    assert _neighbours(s) == [4] * 8


def test_silicon_primitive_cell_bonds_go_through_images():
    s = read_poscar(_text("si_selective.poscar")).structures[0]
    assert _neighbours(s) == [4, 4]
    assert sorted(b.image for b in s.bonds) == [(-1, 0, 0), (0, -1, 0), (0, 0, -1), (0, 0, 0)]


def test_poscar_direct_coordinates_and_scale():
    s = read_poscar(_text("si.poscar")).structures[0]
    assert s.lattice[0] == (5.431, 0.0, 0.0)
    assert s.coordinates[4] == pytest.approx((1.35775, 1.35775, 1.35775))


def test_poscar_selective_dynamics_fixed_atoms_become_the_fixed_group():
    s = read_poscar(_text("si_selective.poscar")).structures[0]
    assert s.groups == {"fixed": (0,)}


def test_vasp4_poscar_without_species_is_refused():
    with pytest.raises(FileError, match="line 6 must name the species"):
        read_poscar(_text("si_vasp4.poscar"))


def test_poscar_round_trip_keeps_atoms_to_1e_9():
    s = read_poscar(_text("si_selective.poscar")).structures[0]
    text = write_poscar(s)
    assert "Selective dynamics" in text
    again = read_poscar(text).structures[0]
    order = written_order(s)
    for k, i in enumerate(order):
        assert again.coordinates[k] == pytest.approx(s.coordinates[i], abs=1e-9)
    assert again.groups == {"fixed": (order.index(0),)}


def test_poscar_without_lattice_is_refused():
    from qchem_workbench.structio.common import build

    with pytest.raises(FileError, match="needs a lattice"):
        write_poscar(build(("He",), ((0.0, 0.0, 0.0),), name="he"))


def test_extxyz_reads_lattice_and_pbc():
    s = read_extxyz(_text("si.extxyz")).structures[0]
    assert s.lattice[0] == (0.0, 2.7155, 2.7155)
    assert s.pbc == (True, True, True)
    again = read_extxyz(write_extxyz(s)).structures[0]
    assert again.lattice == s.lattice and again.coordinates == s.coordinates


def test_extxyz_slab_keeps_its_non_periodic_direction():
    text = ('1\nLattice="3 0 0 0 3 0 0 0 20" Properties=species:S:1:pos:R:3 pbc="T T F"\n'
            "Cu 0 0 10\n")
    s = read_extxyz(text).structures[0]
    assert s.pbc == (True, True, False)
