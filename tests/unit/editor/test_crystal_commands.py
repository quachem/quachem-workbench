"""Crystal commands: lattice editing, wrapping, space groups, cell conversion, supercells, slabs
and k-point meshes (chem/crystal.py, editor/builtin/crystal.py)."""

import math
from pathlib import Path

import pytest

from qchem_workbench.chem import crystal
from qchem_workbench.core.cell import to_fractional
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.cif import read_cif
from qchem_workbench.structio.common import build
from qchem_workbench.structio.poscar import read_poscar

FIXTURES = Path(__file__).parents[2] / "fixtures" / "structures"


def _text(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def _nacl():
    return read_cif(_text("nacl.cif")).structures[0]


def _si():
    return read_poscar(_text("si.poscar")).structures[0]


def _session(s) -> Session:
    return Session(default_registry(), scene_state([s]))


def _rock_salt(a: float):
    """A rock-salt conventional cell of Mg and O with lattice constant a."""
    lattice = ((a, 0.0, 0.0), (0.0, a, 0.0), (0.0, 0.0, a))
    fcc = ((0, 0, 0), (0, 0.5, 0.5), (0.5, 0, 0.5), (0.5, 0.5, 0))
    frac = [f for f in fcc] + [(x + 0.5, y, z) for x, y, z in fcc]
    coords = [tuple(c * a % a for c in f) for f in frac]
    return build(("Mg",) * 4 + ("O",) * 4, coords, name="MgO", lattice=lattice,
                 pbc=(True, True, True))


def test_cell_with_scale_keeps_fractional_coordinates():
    session = _session(_si())
    before = to_fractional(active_structure(session.state).coordinates,
                           active_structure(session.state).lattice)
    out = session.run("cell 6, 6, 6, 90, 90, 90, scale")
    assert out.ok, out.error
    s = active_structure(session.state)
    assert s.lattice == ((6.0, 0.0, 0.0), (0.0, 6.0, 0.0), (0.0, 0.0, 6.0))
    assert to_fractional(s.coordinates, s.lattice) == pytest.approx(before)


def test_wrap_moves_an_atom_back_into_the_cell():
    s = build(("He",), ((-1.0, 0.0, 0.0),), name="he", lattice=((10.0, 0, 0), (0, 10.0, 0),
                                                                  (0, 0, 10.0)))
    session = _session(s)
    assert session.run("wrap").ok
    wrapped = active_structure(session.state)
    assert to_fractional(wrapped.coordinates, wrapped.lattice)[0] == pytest.approx((0.9, 0, 0))


def test_cell_none_makes_a_molecule():
    session = _session(_nacl())
    assert session.run("cell none").ok
    assert active_structure(session.state).lattice is None


def test_nacl_is_fm3m_and_its_primitive_cell_has_two_atoms():
    s = _nacl()
    assert (crystal.space_group(s).symbol, crystal.space_group(s).number) == ("Fm-3m", 225)
    primitive = crystal.standard_cell(s, primitive=True)
    assert sorted(primitive.elements) == ["Cl", "Na"]


def test_quartz_is_p3221():
    s = read_cif(_text("quartz.cif")).structures[0]
    assert (crystal.space_group(s).symbol, crystal.space_group(s).number) == ("P3_221", 154)


def test_conventional_cell_of_the_primitive_returns_eight_atoms():
    session = _session(_nacl())
    assert session.run("primitive").message == "primitive cell of 2 atoms"
    assert session.run("conventional").message == "conventional cell of 8 atoms"


def test_silicon_2x2x2_supercell_has_64_atoms():
    session = _session(_si())
    assert session.run("supercell 2 2 2").message == "supercell of 64 atoms"
    s = active_structure(session.state)
    assert s.lattice[0] == pytest.approx((10.862, 0, 0))
    counts = [0] * 64
    for b in s.bonds:
        counts[b.a] += 1
        counts[b.b] += 1
    assert counts == [4] * 64


def test_supercell_repeats_groups():
    s = read_poscar(_text("si_selective.poscar")).structures[0]
    session = _session(s)
    assert session.run("supercell 1 1 2").ok
    assert active_structure(session.state).groups == {"fixed": (0, 2)}


def test_supercell_matrix_needs_a_positive_determinant():
    out = _session(_si()).run("supercell 0 1 0 1 0 0 0 0 1")
    assert out.error == "the supercell matrix must have a positive determinant"


def test_mgo_100_slab_has_8_atoms_and_surface_cell_a2_over_2():
    a = 4.212
    s = crystal.slab(_rock_salt(a), (1, 0, 0), 4, 15.0)
    assert len(s.elements) == 8
    assert crystal.surface_area(s) == pytest.approx(a * a / 2, abs=0.01)
    assert round(crystal.surface_area(s), 2) == 8.87
    assert s.pbc == (True, True, False)


def test_si_111_slab_surface_cell_is_a2_root3_over_4():
    s = crystal.slab(_si(), (1, 1, 1), 4, 15.0)
    assert round(crystal.surface_area(s), 2) == 12.77
    assert crystal.surface_area(s) == pytest.approx(5.431 ** 2 * math.sqrt(3) / 4, abs=0.01)


def test_slab_vacuum_is_the_gap_to_the_next_image():
    s = crystal.slab(_si(), (1, 0, 0), 4, 15.0)
    c = s.lattice[2]
    length = math.sqrt(sum(x * x for x in c))
    heights = [sum(p * q for p, q in zip(xyz, c, strict=True)) / length for xyz in s.coordinates]
    assert length - (max(heights) - min(heights)) == pytest.approx(15.0)


def test_slab_command_reports_layers_atoms_and_area():
    out = _session(_si()).run("slab 1 1 1, layers 4, vacuum 15")
    assert out.message == ("slab (1 1 1) of 4 layers, 8 atoms, surface cell 12.772 Å², "
                           "15 Å of vacuum")


def test_cubic_cell_of_5_43_at_0_2_gives_a_6x6x6_mesh():
    s = build(("Si",), ((0.0, 0.0, 0.0),), name="si",
              lattice=((5.43, 0, 0), (0, 5.43, 0), (0, 0, 5.43)))
    assert crystal.kpoint_mesh(s, 0.2) == (6, 6, 6)


def test_kpoint_mesh_is_1_along_a_vacuum_direction():
    s = crystal.slab(_si(), (1, 0, 0), 4, 15.0)
    assert crystal.kpoint_mesh(s, 0.2)[2] == 1


def test_close_contacts_across_a_face_are_found():
    s = build(("He", "He"), ((0.1, 0.0, 0.0), (9.8, 0.0, 0.0)), name="he2",
              lattice=((10.0, 0, 0), (0, 10.0, 0), (0, 0, 10.0)))
    [(i, j, d)] = crystal.close_contacts(s)
    assert (i, j) == (0, 1) and d == pytest.approx(0.3)


def test_cell_without_arguments_describes_the_lattice():
    message = _session(_nacl()).run("cell").message
    assert message.splitlines()[0] == ("a 5.6400 Å, b 5.6400 Å, c 5.6400 Å; alpha 90.000°, "
                                       "beta 90.000°, gamma 90.000°")
    assert "Cl4Na4 per cell" in message
    assert "space group Fm-3m (225)" in message
