"""The classical system of a QM/MM job in OpenMM (runner/qmmm/mm.py), on the capped alanine
fixture: ACE 0-5, ALA N 6, H 7, CA 8, HA 9, CB 10, HB1-HB3 11-13, C 14, O 15, NME 16-21 and
two waters 22-27."""

import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("openmm")

import openmm  # noqa: E402
from openmm import app, unit  # noqa: E402

from qchem_workbench.core.protein import ProteinSystem  # noqa: E402
from qchem_workbench.core.units import BOHR_IN_ANGSTROM, HARTREE_TO_KJ_PER_MOL  # noqa: E402
from qchem_workbench.runner.qmmm.mm import (  # noqa: E402
    BOUNDARY_BONDED_GROUP,
    CLASSICAL_BONDED_GROUP,
    apply_quantum_region,
    build_mm_system,
    mm_energy,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
SIDE_CHAIN = (10, 11, 12, 13)


def ala_system(**changes) -> ProteinSystem:
    data = json.loads((FIXTURES / "ala-dipeptide-water.system.json").read_text("utf-8"))
    data.update(changes)
    return ProteinSystem.model_validate(data)


def xyz(system):
    return np.array([a.xyz for a in system.atoms])


def bonded_terms(model, group):
    counts = {}
    for force in model.system.getForces():
        if force.getForceGroup() != group:
            continue
        name = type(force).__name__
        if name == "HarmonicBondForce":
            counts[name] = force.getNumBonds()
        elif name == "HarmonicAngleForce":
            counts[name] = force.getNumAngles()
        elif name in ("PeriodicTorsionForce", "CMAPTorsionForce"):
            counts[name] = force.getNumTorsions()
    return counts


def test_mm_system_from_ff14sb_has_the_fixture_total_charge_and_atom_count():
    model = build_mm_system(ala_system())
    assert model.system.getNumParticles() == 28
    assert model.charges.sum() == pytest.approx(0.0, abs=1e-6)
    assert model.force_field_files == ("amber14-all.xml", "amber14/tip3p.xml")


def test_mm_system_gives_alanine_its_ff14sb_charges():
    model = build_mm_system(ala_system())
    # Amber ff14SB alanine, as amber14/protein.ff14SB.xml lists it: N, H, CA, HA, CB, HB1.
    assert model.charges[[6, 7, 8, 9, 10, 11]] == pytest.approx(
        [-0.4157, 0.2719, 0.0337, 0.0823, -0.1825, 0.0603], abs=1e-6)


def test_mm_system_from_prmtop_reads_charges_and_lj_from_the_file():
    prmtop = FIXTURES / "alanine-dipeptide-implicit.prmtop"
    inpcrd = app.AmberInpcrdFile(str(FIXTURES / "alanine-dipeptide-implicit.inpcrd"))
    top = app.AmberPrmtopFile(str(prmtop)).topology
    positions = inpcrd.getPositions(asNumpy=True).value_in_unit(unit.angstrom)
    atoms = [{"element": a.element.symbol, "name": a.name, "residue": a.residue.name,
              "residue_number": int(a.residue.id), "chain": "A", "xyz": list(map(float, p))}
             for a, p in zip(top.atoms(), positions, strict=True)]
    bonds = [[b[0].index, b[1].index, 1.0] for b in top.bonds()]
    system = ProteinSystem.model_validate({
        "atoms": atoms, "bonds": bonds,
        "force_field": {"name": "amber-prmtop", "prmtop_sha256": "2ce81216c7e18fd4d354fac44e22"
                        "ba3843d89e297884bd6389a4cd57c74ecf6e"},
        "origin": {"imported": [{"name": prmtop.name, "sha256": "2ce81216c7e18fd4d354fac44e22ba"
                                 "3843d89e297884bd6389a4cd57c74ecf6e"}]}})
    model = build_mm_system(system, prmtop=prmtop)
    text = prmtop.read_text().split("%FLAG CHARGE")[1].split("%FLAG")[0].split("\n", 2)[2]
    first_charge = float(text.split()[0]) / 18.2223
    assert model.system.getNumParticles() == 22
    assert model.charges[0] == pytest.approx(first_charge, abs=1e-9)
    nonbonded = [f for f in model.system.getForces() if isinstance(f, openmm.NonbondedForce)][0]
    direct = app.AmberPrmtopFile(str(prmtop)).createSystem(nonbondedMethod=app.NoCutoff)
    direct_nb = [f for f in direct.getForces() if isinstance(f, openmm.NonbondedForce)][0]
    for i in range(22):
        ours, theirs = nonbonded.getParticleParameters(i), direct_nb.getParticleParameters(i)
        assert [x._value for x in ours] == [x._value for x in theirs]


def test_mm_system_ligand_atoms_get_sage_lj_and_zero_charge():
    data = json.loads((FIXTURES / "ala-dipeptide-water.system.json").read_text("utf-8"))
    for atom in data["atoms"][25:28]:
        atom["residue"] = "LIG"
    # Sage 2.3.0's TIP3P entries: n-tip3p-O (epsilon 0.1521 kcal/mol, sigma 3.1507 Å, so
    # rmin_half = 3.1507 x 2^(1/6) / 2) and n-tip3p-H (epsilon 0, sigma 1 Å).
    o = {"parameter_id": "n-tip3p-O", "epsilon_kj_per_mol": 0.1521 * 4.184,
         "rmin_half_angstrom": 3.1507 * 2 ** (1 / 6) / 2}
    h = {"parameter_id": "n-tip3p-H", "epsilon_kj_per_mol": 0.0,
         "rmin_half_angstrom": 1.0 * 2 ** (1 / 6) / 2}
    data["ligands"] = [{"residue_number": 5, "chain": "A", "name": "LIG",
                        "formal_charges": [0, 0, 0], "bond_orders": [[25, 26, 1.0], [25, 27, 1.0]],
                        "vdw": [o, h, h]}]
    model = build_mm_system(ProteinSystem.model_validate(data))
    nonbonded = [f for f in model.system.getForces() if isinstance(f, openmm.NonbondedForce)][0]
    charge, sigma, epsilon = nonbonded.getParticleParameters(25)
    assert charge._value == 0.0
    assert sigma._value == pytest.approx(0.31507, abs=1e-12)
    assert epsilon._value == pytest.approx(0.6363864, abs=1e-9)


def test_mm_system_has_no_cutoff_and_uses_the_double_precision_reference_platform():
    model = build_mm_system(ala_system())
    nonbonded = [f for f in model.system.getForces() if isinstance(f, openmm.NonbondedForce)][0]
    assert nonbonded.getNonbondedMethod() == openmm.NonbondedForce.NoCutoff
    assert model.context.getPlatform().getName() == "Reference"


def test_mm_energy_with_empty_quantum_region_equals_unmodified_openmm_energy():
    system = ala_system()
    model = build_mm_system(system)
    direct = model.context.getState(getEnergy=True).getPotentialEnergy().value_in_unit(
        unit.kilojoule_per_mole)
    energy = mm_energy(apply_quantum_region(model, ()), xyz(system))
    assert energy.total * HARTREE_TO_KJ_PER_MOL == pytest.approx(direct, abs=1e-8)
    assert energy.quantum_classical_lj == 0.0
    assert energy.boundary_bonded == 0.0


def test_mm_energy_drops_bonds_angles_and_torsions_wholly_inside_quantum_region():
    model = build_mm_system(ala_system())
    before = bonded_terms(apply_quantum_region(model, ()), CLASSICAL_BONDED_GROUP)
    after = apply_quantum_region(model, SIDE_CHAIN)
    inside = bonded_terms(after, CLASSICAL_BONDED_GROUP)
    boundary = bonded_terms(after, BOUNDARY_BONDED_GROUP)
    # Wholly quantum: the bonds CB-HB1, CB-HB2, CB-HB3 and the angles HB-CB-HB (3); no torsion
    # has four side-chain atoms.
    assert before["HarmonicBondForce"] - inside["HarmonicBondForce"] \
        - boundary["HarmonicBondForce"] == 3
    assert before["HarmonicAngleForce"] - inside["HarmonicAngleForce"] \
        - boundary["HarmonicAngleForce"] == 3
    assert before["PeriodicTorsionForce"] == inside["PeriodicTorsionForce"] \
        + boundary["PeriodicTorsionForce"]


def test_mm_energy_keeps_bonded_terms_crossing_the_boundary():
    after = apply_quantum_region(build_mm_system(ala_system()), SIDE_CHAIN)
    bonds = [f for f in after.system.getForces() if isinstance(f, openmm.HarmonicBondForce)
             and f.getForceGroup() == BOUNDARY_BONDED_GROUP][0]
    pairs = {tuple(sorted(bonds.getBondParameters(k)[:2])) for k in range(bonds.getNumBonds())}
    assert pairs == {(8, 10)}


def test_mm_energy_has_no_electrostatics_from_quantum_atoms():
    system = ala_system()
    plain = build_mm_system(system)
    charged = build_mm_system(system)
    nonbonded = [f for f in charged.system.getForces()
                 if isinstance(f, openmm.NonbondedForce)][0]
    _, s, e = nonbonded.getParticleParameters(10)
    nonbonded.setParticleParameters(10, 1.0, s, e)
    a = mm_energy(apply_quantum_region(plain, SIDE_CHAIN), xyz(system))
    b = mm_energy(apply_quantum_region(charged, SIDE_CHAIN), xyz(system))
    assert b.total == pytest.approx(a.total, abs=1e-12)


def test_mm_energy_components_sum_to_total():
    system = ala_system()
    energy = mm_energy(apply_quantum_region(build_mm_system(system), SIDE_CHAIN), xyz(system))
    assert energy.environment + energy.quantum_classical_lj + energy.boundary_bonded \
        == pytest.approx(energy.total, abs=1e-12)
    assert energy.quantum_classical_lj != 0.0
    assert energy.boundary_bonded > 0.0


def test_mm_forces_match_finite_differences_of_mm_energy():
    system = ala_system()
    model = apply_quantum_region(build_mm_system(system), SIDE_CHAIN)
    coords = xyz(system)
    gradient = mm_energy(model, coords).gradient
    step = 1e-4 * BOHR_IN_ANGSTROM
    for atom in (8, 10, 14, 22):
        for k in range(3):
            plus, minus = coords.copy(), coords.copy()
            plus[atom, k] += step
            minus[atom, k] -= step
            numeric = (mm_energy(model, plus).total - mm_energy(model, minus).total) / 2e-4
            assert gradient[atom, k] == pytest.approx(numeric, abs=1e-8)
