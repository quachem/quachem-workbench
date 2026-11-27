"""GPU-against-CPU agreement for the methods enabled on the GPU, on the water fixture in def2-SVP.

Run inside qcw-engine-test:dev with the GPU visible, from the repository root:
MSYS_NO_PATHCONV=1 docker run --rm --gpus all --network none -v "$PWD":/repo -w /repo \n  --entrypoint python qcw-engine-test:dev docs/evidence/2026-11-23-gpu-agreement/measure.py
"""

import json
import os

import numpy as np

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.device import probe_gpu

GPU = probe_gpu()
if GPU is not None and not GPU.concurrent_managed_access:
    os.environ["CUDA_LAUNCH_BLOCKING"] = "1"

from qchem_workbench.runner.engine import build_scf, run_scf  # noqa: E402
from qchem_workbench.runner.frequencies import vibrational_analysis  # noqa: E402

WATER = Molecule.from_xyz("O 0.0000 0.0000 0.1173\nH 0.0000 0.7572 -0.4692\n"
                          "H 0.0000 -0.7572 -0.4692", name="water")
rows = []
for method in ("b3lyp-d3bj", "pbe0-d3bj", "hf"):
    calc = resolve(CalculationRequest(task=Task.FREQ, method=method, basis="def2-svp"))
    out = {}
    for device in ("cpu", "gpu"):
        mf = build_scf(WATER, calc, device)
        energy = run_scf(mf)
        vib, _ = vibrational_analysis(mf, calc, device)
        out[device] = (energy, vib)
    (e_c, v_c), (e_g, v_g) = out["cpu"], out["gpu"]
    rows.append({
        "method": method, "basis": "def2-svp",
        "energy_cpu_hartree": e_c, "energy_gpu_hartree": e_g,
        "energy_difference_hartree": abs(e_g - e_c),
        "gradient_max_difference_hartree_per_bohr": float(np.abs(
            np.asarray(v_g.residual_gradient.gradient_hartree_per_bohr)
            - np.asarray(v_c.residual_gradient.gradient_hartree_per_bohr)).max()),
        "frequencies_cpu_cm1": v_c.frequencies_cm1, "frequencies_gpu_cm1": v_g.frequencies_cm1,
        "frequency_max_difference_cm1": float(np.abs(
            np.subtract(v_g.frequencies_cm1, v_c.frequencies_cm1)).max()),
        "intensities_cpu_km_mol": v_c.ir_intensities_km_mol,
        "intensities_gpu_km_mol": v_g.ir_intensities_km_mol,
        "intensity_max_difference_km_mol": float(np.abs(
            np.subtract(v_g.ir_intensities_km_mol, v_c.ir_intensities_km_mol)).max()),
    })
print(json.dumps({"gpu": GPU.model_dump() if GPU else None, "results": rows}, indent=2))
