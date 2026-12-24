"""GPU against CPU for the NMR step (NMR plan, Task 10). The tolerance, 1e-3 ppm in every
isotropic shielding and tensor element, is provisional (the probe of 2026-11-27 found 2.2e-4 ppm
or less for methane in def2-SVP)."""

import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.runner.nmr import nmr_shieldings

from .test_engine_nmr import ACETONE, METHANE

pytestmark = pytest.mark.gpu


def both(molecule, method, basis):
    s = resolve(CalculationRequest(task=Task.SINGLE_POINT,
                                   nmr={"method": method, "basis": basis})).nmr
    return [nmr_shieldings(molecule, s, d, d, None, None, None) for d in ("cpu", "gpu")]


@pytest.mark.parametrize("method", ["b3lyp", "pbe0"])
@pytest.mark.parametrize("molecule", [METHANE, ACETONE], ids=["methane", "acetone"])
@pytest.mark.parametrize("basis", ["def2-svp", "pcsseg-1"])
def test_gpu_and_cpu_isotropic_shieldings_agree_to_1e_3_ppm(method, molecule, basis):
    cpu, gpu = both(molecule, method, basis)
    diffs = [abs(a.isotropic_ppm - b.isotropic_ppm)
             for a, b in zip(cpu.atoms, gpu.atoms, strict=True)]
    print(f"{method} {molecule.name} {basis} max |d sigma_iso| {max(diffs):.2e} ppm")
    assert max(diffs) <= 1e-3


@pytest.mark.parametrize("method", ["b3lyp", "pbe0"])
def test_gpu_and_cpu_tensors_agree_to_1e_3_ppm_for_acetone(method):
    cpu, gpu = both(ACETONE, method, "pcsseg-1")
    worst = max(abs(x - y) for a, b in zip(cpu.atoms, gpu.atoms, strict=True)
                for ra, rb in zip(a.tensor_ppm, b.tensor_ppm, strict=True)
                for x, y in zip(ra, rb, strict=True))
    print(f"{method} acetone pcsseg-1 max |d sigma_ij| {worst:.2e} ppm")
    assert worst <= 1e-3
