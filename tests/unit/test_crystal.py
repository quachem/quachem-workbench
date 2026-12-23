"""The periodic structure record (core/crystal.py): its checks, its hash and its k-meshes."""

import pytest
from periodic_cases import ALUMINIUM, SILICON, cubic, slab
from pydantic import ValidationError

from qchem_workbench.core.crystal import PeriodicStructure, StructureOrigin, kmesh_for, vacuum_gap
from qchem_workbench.core.molecule import StructureRecord


def test_silicon_content_hash_is_stable():
    assert SILICON.content_hash == (
        "sha256:812d0f376d6694d6c73f258d1497705efed62e73507ceb714e1ad5af44613640")


def test_the_hash_ignores_origin_and_name_and_changes_with_the_fixed_atoms():
    named = SILICON.model_copy(update={
        "name": "other", "origin": StructureOrigin(source_format="cif", source_name="si.cif")})
    assert named.content_hash == SILICON.content_hash
    fixed = SILICON.model_copy(update={"fixed_atoms": (0,)})
    assert fixed.content_hash != SILICON.content_hash


def test_lattice_parameters_of_silicon():
    p = SILICON.lattice_parameters()
    assert (p.a_angstrom, p.b_angstrom, p.c_angstrom) == pytest.approx((3.8403,) * 3, abs=1e-4)
    assert (p.alpha_degrees, p.beta_degrees, p.gamma_degrees) == pytest.approx((60.0,) * 3)
    assert p.volume_angstrom3 == pytest.approx(40.048, abs=1e-3)


def test_kmesh_for_silicon_at_25_angstrom_is_7_7_7():
    assert kmesh_for(SILICON, 25.0) == ((7, 7, 7), False)


def test_kmesh_for_a_slab_is_1_along_c():
    assert kmesh_for(slab(), 25.0) == ((7, 7, 1), False)


def test_kmesh_is_capped_at_12_with_a_flag():
    helium = cubic(1.5, [("He", (0, 0, 0))])
    assert kmesh_for(helium, 25.0) == ((12, 12, 12), True)


def test_wrapped_moves_an_atom_at_fractional_1_25_to_0_25():
    s = cubic(10.0, [("He", (1.25, -0.25, 0.5))]).wrapped()
    assert s.coordinates_angstrom[0] == pytest.approx((2.5, 7.5, 5.0))


def test_formula_units_are_counted_from_the_atom_counts():
    assert (ALUMINIUM.formula, ALUMINIUM.formula_units, ALUMINIUM.reduced_formula) == (
        "Al4", 4, "Al")


@pytest.mark.parametrize(("make", "message"), [
    (lambda: cubic(5.0, [("Si", (0, 0, 0)), ("Si", (1, 0, 0))]), "closer than 0.5 Å"),
    (lambda: SILICON.model_validate({**SILICON.model_dump(), "lattice_vectors_angstrom": (
        (2.7155, 0, 2.7155), (0, 2.7155, 2.7155), (2.7155, 2.7155, 0))}), "left-handed"),
    (lambda: slab(periodic=(False, True, True)), "the vacuum direction must be c"),
    (lambda: slab(c=(0.0, 0.0, 10.36)), "the vacuum along c is 9.00 Å"),
    (lambda: slab(c=(1.0, 0.0, 20.0)), "must be perpendicular"),
    (lambda: cubic(30.0, [("He", (i / 6 + 0.01, j / 6, k / 6)) for i in range(6)
                          for j in range(6) for k in range(6)][:201]), "at most 200"),
    (lambda: cubic(5.0, [("Al", (0, 0, 0))]), "odd number of electrons"),
    (lambda: cubic(5.0, [("He", (0, 0, 0))], charge=1), "neutral cell"),
    (lambda: cubic(5.0, [("La", (0, 0, 0)), ("La", (0.5, 0.5, 0.5))]), "La has no GTH"),
    (lambda: cubic(5.0, [("He", (0, 0, 0))], fixed_atoms=(1,)), "outside 0 to 0"),
], ids=["two atoms at fractional 0 and 1", "left-handed lattice", "vacuum along a",
        "9 Å of vacuum", "tilted slab", "201 atoms", "odd electrons", "charged cell",
        "element without a basis", "fixed atom outside the cell"])
def test_a_structure_the_job_cannot_compute_is_refused_with_the_reason(make, message):
    with pytest.raises(ValidationError, match=message):
        make()


def test_a_transition_metal_oxide_is_accepted():
    rutile_like = cubic(4.6, [("Ti", (0, 0, 0)), ("O", (0.3, 0.3, 0)), ("O", (0.7, 0.7, 0))])
    assert rutile_like.reduced_formula == "O2Ti"


def test_the_vacuum_of_a_slab_across_the_cell_face_is_measured_whole():
    gap, start = vacuum_gap(((3.84, 0, 0), (0, 3.84, 0), (0, 0, 20)),
                            ((0, 0, 19.0), (1.92, 1.92, 1.0)))
    assert (gap, start) == (pytest.approx(18.0), pytest.approx(0.95))


def test_a_structure_record_round_trips_with_its_fixed_group():
    fixed = SILICON.model_copy(update={"fixed_atoms": (1,)})
    record = StructureRecord.model_validate_json(fixed.to_record().model_dump_json())
    assert record.groups == {"fixed": (1,)}
    assert PeriodicStructure.from_record(record).content_hash == fixed.content_hash
