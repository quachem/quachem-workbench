"""The ProteinSystem record (core/protein.py) on the capped alanine fixture: Ace-Ala-NMe with two
waters, 28 atoms (tests/fixtures/protein/make_fixtures.py)."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from qchem_workbench.core.protein import ProteinSystem

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"


def load(name: str = "ala-dipeptide-water") -> dict:
    return json.loads((FIXTURES / f"{name}.system.json").read_text(encoding="utf-8"))


def test_protein_system_fixture_has_28_atoms_and_two_waters():
    system = ProteinSystem.model_validate(load())
    assert len(system.atoms) == 28
    assert [a.residue for a in system.atoms].count("HOH") == 6


def test_protein_system_hash_ignores_the_order_of_keys_but_not_coordinates():
    data = load()
    reordered = json.loads(json.dumps(data, sort_keys=True))
    reordered["atoms"] = [dict(reversed(list(a.items()))) for a in reordered["atoms"]]
    moved = load()
    moved["atoms"][10]["xyz"][0] += 0.001
    base = ProteinSystem.model_validate(data).content_hash()
    assert ProteinSystem.model_validate(reordered).content_hash() == base
    assert ProteinSystem.model_validate(moved).content_hash() != base


def test_protein_system_rejects_more_than_20000_atoms():
    data = load()
    data["atoms"] = data["atoms"][:1] * 20_001
    data["bonds"] = []
    with pytest.raises(ValidationError, match="at most 20000 items"):
        ProteinSystem.model_validate(data)


def test_protein_system_rejects_bond_to_missing_atom():
    data = load()
    data["bonds"].append([3, 28, 1.0])
    with pytest.raises(ValidationError, match="joins atom 28, which is not in the system of 28"):
        ProteinSystem.model_validate(data)


def test_protein_system_rejects_ligand_without_bond_orders():
    data = load()
    data["ligands"] = [{"residue_number": 4, "chain": "A", "name": "HOH",
                        "formal_charges": [0, 0, 0], "bond_orders": []}]
    with pytest.raises(ValidationError, match="the ligand HOH A4 has no bond orders"):
        ProteinSystem.model_validate(data)


def test_protein_system_prmtop_choice_needs_sha256():
    data = load()
    data["force_field"] = {"name": "amber-prmtop"}
    with pytest.raises(ValidationError, match="needs the topology file's SHA-256"):
        ProteinSystem.model_validate(data)


def test_protein_system_round_trips_through_json():
    system = ProteinSystem.model_validate(load())
    again = ProteinSystem.model_validate_json(system.model_dump_json())
    assert again == system
    assert again.content_hash() == system.content_hash()


def test_formal_charges_put_minus_one_on_the_asp_carboxylate_and_zero_elsewhere():
    system = ProteinSystem.model_validate(load("asp-dipeptide-water"))
    charges = system.formal_charges()
    assert [(system.atoms[i].name, c) for i, c in enumerate(charges) if c] == [("OD2", -1)]
