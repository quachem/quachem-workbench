"""Structure record version 2: residues, atom names, B-factors, groups and a lattice
(docs/superpowers/specs/2026-12-08-editors-for-rd-design.md, "The structure record, version 2")."""

import json

import pytest
from pydantic import ValidationError

from qchem_workbench.core.annotations import Annotations, Residue
from qchem_workbench.core.molecule import StructureRecord, content_hash_of

WATER = dict(elements=("O", "H", "H"),
             coordinates_angstrom=((0.0, 0.0, 0.1173), (0.0, 0.7572, -0.4692),
                                   (0.0, -0.7572, -0.4692)))
CUBE = ((10.0, 0.0, 0.0), (0.0, 10.0, 0.0), (0.0, 0.0, 10.0))


def test_record_without_new_fields_writes_version_1():
    data = json.loads(StructureRecord(**WATER).model_dump_json())
    assert data["schema_version"] == 1
    assert set(data) == {"schema_version", "name", "elements", "coordinates_angstrom", "charge",
                         "multiplicity", "bonds", "parent_hash"}


def test_record_with_residues_writes_version_2():
    record = StructureRecord(**WATER, atom_names=("O", "H1", "H2"), residue_index=(0, 0, 0),
                             residues=(Residue(name="HOH", number=1, hetero=True),))
    data = json.loads(record.model_dump_json())
    assert data["schema_version"] == 2
    assert data["atom_names"] == ["O", "H1", "H2"]
    assert "lattice" not in data
    assert StructureRecord.model_validate_json(record.model_dump_json()) == record


def test_molecule_hash_unchanged_by_residues():
    plain = StructureRecord(**WATER)
    named = StructureRecord(**WATER, atom_names=("O", "H1", "H2"), residue_index=(0, 0, 0),
                            residues=(Residue(name="HOH", number=1),), groups={"qm": (0,)})
    assert named.content_hash == plain.content_hash
    assert plain.content_hash == content_hash_of(WATER["elements"],
                                                 WATER["coordinates_angstrom"], 0, 1)


def test_lattice_changes_hash():
    plain = StructureRecord(**WATER)
    bulk = StructureRecord(**WATER, lattice=CUBE, pbc=(True, True, True))
    slab = StructureRecord(**WATER, lattice=CUBE, pbc=(True, True, False))
    assert len({plain.content_hash, bulk.content_hash, slab.content_hash}) == 3
    # A lattice without pbc is periodic in all three directions.
    assert StructureRecord(**WATER, lattice=CUBE).content_hash == bulk.content_hash


def test_record_refuses_misaligned_annotations():
    with pytest.raises(ValidationError, match="atom_names has 2 entries for 3 atoms"):
        StructureRecord(**WATER, atom_names=("O", "H1"))


def test_record_refuses_singular_lattice():
    flat = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 1.0, 0.0))
    with pytest.raises(ValidationError, match="the lattice vectors span no volume"):
        StructureRecord(**WATER, lattice=flat)


def test_group_index_out_of_range_refused():
    with pytest.raises(ValidationError, match="group qm names atom 5, outside 0 to 2"):
        StructureRecord(**WATER, groups={"qm": (5,)})


def test_record_refuses_pbc_without_lattice():
    with pytest.raises(ValidationError, match="pbc needs a lattice"):
        StructureRecord(**WATER, pbc=(True, True, False))


def test_removing_atoms_drops_their_names_and_renumbers_groups():
    a = Annotations(atom_names=("N", "CA", "C", "O"), residue_index=(0, 0, 1, 1),
                    residues=(Residue(name="GLY", number=1), Residue(name="ALA", number=2)),
                    b_factors=(1.0, 2.0, 3.0, 4.0), groups=(("site", (1, 3)),))
    out = a.removed([0, 1], 4)
    assert out.atom_names == ("C", "O")
    assert out.residues == (Residue(name="ALA", number=2),)
    assert out.residue_index == (0, 0)
    assert out.b_factors == (3.0, 4.0)
    assert out.groups == (("site", (1,)),)


def test_appended_atom_without_partner_starts_residue_unl():
    a = Annotations(atom_names=("O",), residue_index=(0,),
                    residues=(Residue(chain="B", name="HOH", number=7),))
    out = a.appended(["Na"], [None])
    assert out.residues[-1] == Residue(chain="B", name="UNL", number=8, hetero=True)
    assert out.residue_index == (0, 1)
    assert out.atom_names == ("O", "Na1")
