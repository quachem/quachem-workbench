"""The QM/MM energy and gradient (runner/qmmm/total.py) on the capped alanine fixture with the
alanine side chain (CB 10 and HB1-HB3 11-13) quantum, cut at CA (8)-CB. HF/6-31G* keeps the
quantum region cheap; the SCF threshold is tightened for the finite differences."""

from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("openmm")

from pyscf import gto, qmmm, scf  # noqa: E402

from qchem_workbench.core.boundary import boundary_charges, link_positions  # noqa: E402
from qchem_workbench.core.protein import ProteinSystem  # noqa: E402
from qchem_workbench.core.qmmm import QmmmRequest, QmmmSetup, resolve_qmmm  # noqa: E402
from qchem_workbench.core.units import BOHR_IN_ANGSTROM  # noqa: E402
from qchem_workbench.runner.qmmm.mm import mm_energy  # noqa: E402
from qchem_workbench.runner.qmmm.total import QmmmModel  # noqa: E402

FIXTURES = Path(__file__).parents[1] / "fixtures" / "protein"
SIDE_CHAIN = (10, 11, 12, 13)


def model(scheme="rcd", radius=2.0) -> QmmmModel:
    system = ProteinSystem.model_validate_json(
        (FIXTURES / "ala-dipeptide-water.system.json").read_text("utf-8"))
    setup = QmmmSetup(system_hash=system.content_hash(), quantum_atoms=SIDE_CHAIN, charge=0)
    resolved = resolve_qmmm(QmmmRequest(method="hf", basis="6-31g*", boundary_charges=scheme,
                                        movable_radius_angstrom=radius, scf_conv_tol=1e-12))
    return QmmmModel(system, setup, resolved, "cpu")


def test_total_energy_is_embedded_quantum_energy_plus_mm_energy():
    m = model()
    result = m.evaluate(m.coordinates)
    links = link_positions(m.coordinates, m.boundary, 0.714)
    embedding = boundary_charges(m.charges, m.coordinates, m.quantum_set, m.boundary,
                                 m.neighbours, "rcd")
    atoms = [(m.elements[i], m.coordinates[i]) for i in SIDE_CHAIN] + [("H", links[0])]
    direct = qmmm.mm_charge(scf.RHF(gto.M(atom=atoms, basis="6-31g*", unit="Angstrom",
                                          verbose=0)),
                            embedding.positions, embedding.charges, unit="Angstrom")
    direct.conv_tol = 1e-12
    e_mm = mm_energy(m.mm, m.coordinates).total
    assert result.parts.embedded_quantum == pytest.approx(direct.kernel(), abs=1e-8)
    assert result.energy == pytest.approx(result.parts.embedded_quantum + e_mm, abs=1e-12)


def check_gradient(m: QmmmModel, atoms):
    analytic = m.evaluate(m.coordinates).gradient
    step = 1e-3 * BOHR_IN_ANGSTROM
    for atom in atoms:
        for k in range(3):
            plus, minus = m.coordinates.copy(), m.coordinates.copy()
            plus[atom, k] += step
            minus[atom, k] -= step
            numeric = (m.evaluate(plus).energy - m.evaluate(minus).energy) / 2e-3
            assert analytic[atom, k] == pytest.approx(numeric, abs=1e-5), (atom, k)


def test_total_gradient_matches_finite_difference_for_quantum_and_movable_atoms_with_rcd():
    # CB and HB1 (quantum), CA (M1), N, HA and C (M2, which carry RCD midpoint charges) and a
    # water oxygen.
    check_gradient(model("rcd"), (10, 11, 8, 6, 9, 14, 22))


def test_total_gradient_matches_finite_difference_with_z1():
    check_gradient(model("z1"), (10, 8, 6))


def test_fixed_atoms_get_no_gradient_entries():
    m = model(radius=2.0)
    assert m.movable == list(range(6, 16))
    energy, gradient, _ = m.energy_and_gradient(m.coordinates[m.movable])
    assert gradient.shape == (10, 3)
    assert energy == pytest.approx(m.evaluate(m.coordinates).energy, abs=1e-10)
    assert np.isfinite(gradient).all()
