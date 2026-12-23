"""PBE0-D3(0) (core/methods.py), offered for comparison with published QM/MM work."""

import pytest

pytest.importorskip("pyscf")

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve  # noqa: E402
from qchem_workbench.runner.engine import (  # noqa: E402
    QmAtoms,
    build_scf,
    energy_terms,
    run_scf,
)

WATER = QmAtoms(elements=("O", "H", "H"),
                coordinates_angstrom=((0.0, 0.0, 0.1173), (0.0, 0.7572, -0.4692),
                                      (0.0, -0.7572, -0.4692)))


def energy(method: str, device: str = "cpu") -> tuple[float, float]:
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method=method, basis="def2-svp",
                                      device=device))
    mf = build_scf(WATER, calc, device)
    return run_scf(mf), energy_terms(mf)[1]


def test_pbe0_d3zero_energy_of_water_differs_from_d3bj_by_dispersion_only():
    e0, d0 = energy("pbe0-d3zero")
    ebj, dbj = energy("pbe0-d3bj")
    assert d0 != pytest.approx(dbj, abs=1e-6)
    assert e0 - ebj == pytest.approx(d0 - dbj, abs=1e-8)


@pytest.mark.gpu
def test_pbe0_d3zero_energy_on_the_gpu_matches_the_cpu():
    cpu, gpu = energy("pbe0-d3zero", "cpu"), energy("pbe0-d3zero", "gpu")
    assert gpu[0] == pytest.approx(cpu[0], abs=1e-8)
    assert gpu[1] == pytest.approx(cpu[1], abs=1e-10)
