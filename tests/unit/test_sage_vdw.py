"""Sage 2.3.0 van der Waals typing with RDKit (core/sage_vdw.py), against the OpenFF toolkit's
own labels for 30 molecules (tests/fixtures/sage/vdw-expected.json, written by
docs/evidence/2026-12-08-sage-vdw-fixtures/make_fixtures.py)."""

import json
from pathlib import Path

import pytest

from qchem_workbench.core.sage_vdw import assign_vdw, vdw_types

EXPECTED = json.loads((Path(__file__).parents[1] / "fixtures" / "sage" / "vdw-expected.json")
                      .read_text(encoding="utf-8"))["molecules"]


def test_the_fixture_holds_30_molecules():
    assert len(EXPECTED) == 30


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_sage_vdw_typing_matches_openff_toolkit_for_every_fixture_atom(name):
    molecule = EXPECTED[name]
    atoms = molecule["atoms"]
    assigned = assign_vdw([a["element"] for a in atoms], [a["formal_charge"] for a in atoms],
                          [tuple(b) for b in molecule["bonds"]])
    assert [v.parameter_id for v in assigned] == [a["parameter_id"] for a in atoms]
    for v, a in zip(assigned, atoms, strict=True):
        assert v.epsilon_kj_per_mol == pytest.approx(a["epsilon_kj_per_mol"], rel=1e-12)
        assert v.rmin_half_angstrom == pytest.approx(a["rmin_half_angstrom"], rel=1e-12)


def test_sage_vdw_reads_parameters_from_the_installed_offxml():
    types = vdw_types()
    assert len(types) == 38
    first = types[0]
    assert (first.smirks, first.parameter_id) == ("[#1:1]", "n1")
    assert first.epsilon_kj_per_mol == pytest.approx(0.0157 * 4.184, rel=1e-12)
    assert first.rmin_half_angstrom == 0.6


def test_sage_vdw_treats_aromatic_bond_orders_like_their_kekule_form():
    benzene_kekule = [(0, 1, 2.0), (1, 2, 1.0), (2, 3, 2.0), (3, 4, 1.0), (4, 5, 2.0),
                      (5, 0, 1.0)] + [(i, i + 6, 1.0) for i in range(6)]
    benzene_aromatic = [(a, b, 1.5 if b < 6 or (a, b) == (5, 0) else o)
                        for a, b, o in benzene_kekule]
    elements = ["C"] * 6 + ["H"] * 6
    kekule = assign_vdw(elements, [0] * 12, benzene_kekule)
    aromatic = assign_vdw(elements, [0] * 12, benzene_aromatic)
    assert [v.parameter_id for v in aromatic] == [v.parameter_id for v in kekule]
