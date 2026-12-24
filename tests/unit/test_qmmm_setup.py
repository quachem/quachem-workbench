"""The QM/MM setup checks (core/qmmm.py) on the capped-residue fixtures.

Ace-Ala-NMe with two waters (tests/fixtures/protein/ala-dipeptide-water.system.json): ACE 0-5,
ALA N 6, H 7, CA 8, HA 9, CB 10, HB1 11, HB2 12, HB3 13, C 14, O 15, NME 16-21 (N 16), waters
22-24 and 25-27. Ace-Asp-NMe: ASP CB 10, HB2 11, HB3 12, CG 13, OD1 14, OD2 15.
"""

import json
from pathlib import Path

import pytest

from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import (
    METAL_NOTE,
    QmmmRequest,
    QmmmSetup,
    boundary_bonds,
    check_setup,
    metal_note,
    movable_atoms,
    open_shell_metal_note,
    resolve_qmmm,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
ALA_SIDE_CHAIN = (10, 11, 12, 13)


def load(name: str = "ala-dipeptide-water") -> dict:
    return json.loads((FIXTURES / f"{name}.system.json").read_text(encoding="utf-8"))


def system_of(data: dict) -> ProteinSystem:
    return ProteinSystem.model_validate(data)


def setup_for(system: ProteinSystem, quantum, charge=0, multiplicity=1, **kw) -> QmmmSetup:
    return QmmmSetup(system_hash=system.content_hash(), quantum_atoms=tuple(quantum),
                     charge=charge, multiplicity=multiplicity, **kw)


def with_zinc_bound_to_first_water() -> ProteinSystem:
    data = load()
    o = data["atoms"][22]["xyz"]
    data["atoms"].append({"element": "Zn", "name": "ZN", "residue": "ZN", "residue_number": 6,
                          "chain": "A", "xyz": [o[0], o[1], o[2] - 2.0]})
    data["bonds"].append([22, 28, 1.0])
    return system_of(data)


def water_box(count: int) -> ProteinSystem:
    atoms, bonds = [], []
    for k in range(count):
        x, y, z = 2.5 * (k % 6), 2.5 * (k // 6 % 6), 2.5 * (k // 36)
        n0 = len(atoms)
        for name, element, d in (("O", "O", (0, 0, 0)), ("H1", "H", (0.9572, 0, 0)),
                                 ("H2", "H", (-0.24, 0.9266, 0))):
            atoms.append({"element": element, "name": name, "residue": "HOH",
                          "residue_number": k + 1, "chain": "W",
                          "xyz": [x + d[0], y + d[1], z + d[2]]})
        bonds += [[n0, n0 + 1, 1.0], [n0, n0 + 2, 1.0]]
    return system_of({"atoms": atoms, "bonds": bonds,
                      "force_field": {"name": "amber-ff14sb-tip3p"},
                      "origin": {"preparation_job": "job-1"}})


def test_setup_cut_at_ca_cb_gives_one_boundary_bond_ca_to_cb():
    system = system_of(load())
    assert boundary_bonds(system, set(ALA_SIDE_CHAIN)) == [(10, 8, 1.0)]
    assert check_setup(system, setup_for(system, ALA_SIDE_CHAIN)) == []


def test_setup_refuses_cut_through_peptide_bond_because_q1_is_not_sp3_carbon():
    system = system_of(load())
    problems = check_setup(system, setup_for(system, range(16, 22)))
    assert problems == [
        "The selection cuts the bond between N of NME A3 (atom 16) and C of ALA A2 (atom 14), "
        "but a cut needs an sp3 carbon (four single bonds) on the quantum side; move the "
        "boundary to a C-C bond such as CA-CB."]


def test_setup_refuses_cut_through_double_bond():
    system = system_of(load())
    problems = check_setup(system, setup_for(system, [15], multiplicity=2))
    assert problems[0] == ("The selection cuts the bond of order 2 between O of ALA A2 (atom 15) "
                           "and C of ALA A2 (atom 14); only single bonds can be cut.")


def test_setup_refuses_ligand_split_between_regions_without_topology():
    data = load()
    for atom in data["atoms"][22:25]:
        atom["residue"] = "LIG"
    data["ligands"] = [{"residue_number": 4, "chain": "A", "name": "LIG",
                        "formal_charges": [0, 0, 0],
                        "bond_orders": [[22, 23, 1.0], [22, 24, 1.0]]}]
    system = system_of(data)
    problems = check_setup(system, setup_for(system, [22, 23], multiplicity=2))
    assert ("The ligand LIG A4 is split between the regions; without an imported topology a "
            "ligand lies wholly in the quantum region.") in problems


def test_setup_refuses_charge_that_differs_from_formal_charges_of_quantum_atoms():
    system = system_of(load("asp-dipeptide-water"))
    problems = check_setup(system, setup_for(system, range(10, 16), charge=0))
    assert problems == ["The quantum region's charge is 0, but the formal charges of its atoms "
                        "add up to -1.",
                        "The quantum region has 31 electrons, which cannot have multiplicity 1."]
    assert check_setup(system, setup_for(system, range(10, 16), charge=-1)) == []


def test_setup_refuses_more_than_150_quantum_atoms_including_link_atoms():
    system = water_box(51)
    problems = check_setup(system, setup_for(system, range(153)))
    assert problems == ["The quantum region has 153 atoms including 0 link atoms; the most is "
                        "150."]


def test_setup_movable_radius_5_selects_whole_residues_and_waters():
    system = system_of(load())
    moved = movable_atoms(system, setup_for(system, ALA_SIDE_CHAIN), 5.0)
    assert moved == list(range(22))


def test_setup_movable_radius_2_leaves_out_the_waters_and_the_far_cap():
    system = system_of(load())
    moved = movable_atoms(system, setup_for(system, ALA_SIDE_CHAIN), 2.0)
    assert moved == list(range(6, 16))


def test_setup_refuses_more_than_500_movable_atoms():
    system = water_box(170)
    problems = check_setup(system, setup_for(system, [0, 1, 2]), movable_radius=20.0)
    assert problems == ["An optimisation would move 510 atoms; the most is 500. Choose a smaller "
                        "movable radius or fewer movable atoms."]


def test_setup_accepts_zinc_in_quantum_region_and_sets_the_metal_note():
    system = with_zinc_bound_to_first_water()
    setup = setup_for(system, [22, 23, 24, 28], charge=2)
    assert check_setup(system, setup) == []
    assert metal_note(system, setup) == "Metals are unvalidated. Please check your work."
    assert METAL_NOTE == "Metals are unvalidated. Please check your work."


def test_setup_without_a_metal_has_no_metal_note():
    system = system_of(load())
    assert metal_note(system, setup_for(system, ALA_SIDE_CHAIN)) is None


def test_setup_refuses_cut_through_a_bond_to_a_metal():
    system = with_zinc_bound_to_first_water()
    problems = check_setup(system, setup_for(system, [28], charge=2))
    assert problems[0] == (
        "The selection cuts the bond from ZN of ZN A6 (atom 28) to O of HOH A4 (atom 22), a bond "
        "to a metal; a metal's whole first coordination shell must be in the quantum region.")


def test_setup_accepts_a_doublet_with_an_odd_electron_count_and_refuses_one_with_an_even_count():
    system = system_of(load())
    # CB, three H and one link H: 6 + 3 + 1 = 10 electrons when neutral, 9 as a cation.
    assert check_setup(system, setup_for(system, ALA_SIDE_CHAIN, charge=1, multiplicity=2)) \
        == ["The quantum region's charge is 1, but the formal charges of its atoms add up to 0."]
    assert check_setup(system, setup_for(system, ALA_SIDE_CHAIN, charge=0, multiplicity=2)) \
        == ["The quantum region has 10 electrons, which cannot have multiplicity 2."]


def test_setup_refuses_system_hash_mismatch():
    system = system_of(load())
    other = system_of(load("asp-dipeptide-water"))
    problems = check_setup(system, setup_for(other, ALA_SIDE_CHAIN))
    assert problems == ["The setup was made for another version of the system (its system hash "
                        "differs); select the quantum region again."]


def test_resolve_qmmm_defaults_to_wb97x_3c_rcd_and_5_angstrom_with_sources():
    resolved = resolve_qmmm(QmmmRequest())
    assert resolved.calculation.value("method") == "wb97x-3c"
    assert resolved.calculation.settings["method"].origin == "default"
    assert "Müller et al." in resolved.calculation.settings["method"].source
    assert resolved.value("boundary_charges") == "rcd"
    assert resolved.value("movable_radius_angstrom") == 5.0
    assert resolved.value("link_ratio") == 0.714
    assert resolved.settings["boundary_charges"].provisional is True


def test_resolve_qmmm_takes_the_researchers_scheme_and_method():
    resolved = resolve_qmmm(QmmmRequest(task="opt", method="r2scan-3c", boundary_charges="z1"))
    assert resolved.calculation.value("method") == "r2scan-3c"
    assert resolved.calculation.settings["method"].origin == "user"
    assert resolved.settings["boundary_charges"].origin == "user"
    assert resolved.value("boundary_charges") == "z1"


@pytest.mark.parametrize("scheme", ["rcd", "z1"])
def test_qmmm_request_accepts_both_boundary_schemes(scheme):
    assert QmmmRequest(boundary_charges=scheme).boundary_charges == scheme


def with_iron_bound_to_first_water() -> ProteinSystem:
    data = load()
    o = data["atoms"][22]["xyz"]
    data["atoms"].append({"element": "Fe", "name": "FE", "residue": "FE2", "residue_number": 6,
                          "chain": "A", "xyz": [o[0], o[1], o[2] - 2.1]})
    data["bonds"].append([22, 28, 1.0])
    return system_of(data)


def test_a_high_spin_iron_quantum_region_gets_the_open_shell_warning():
    system = with_iron_bound_to_first_water()
    # Fe(II) and water: 26 + 10 - 2 = 34 electrons, a quintet.
    setup = setup_for(system, [22, 23, 24, 28], charge=2, multiplicity=5)
    assert check_setup(system, setup) == []
    note = open_shell_metal_note(system, setup)
    assert note.startswith("The quantum region holds Fe in a state of multiplicity 5. ")
    assert "an iron(II) quintet did not converge on the CPU or the GPU" in note


def test_a_low_spin_iron_or_an_open_shell_zinc_region_gets_no_open_shell_warning():
    iron = with_iron_bound_to_first_water()
    assert open_shell_metal_note(iron, setup_for(iron, [22, 23, 24, 28], charge=2)) is None
    zinc = with_zinc_bound_to_first_water()
    assert open_shell_metal_note(zinc, setup_for(zinc, [22, 23, 24, 28], charge=1,
                                                 multiplicity=2)) is None
