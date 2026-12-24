"""r2SCAN-3c on the GPU against the CPU, through the workbench's own build_scf, in the engine
image with the GPU4PySCF patch (gpu4pyscf-3c-gcp-1.9.2.patch).

    docker run --rm --gpus all --network none -v <repo>:/repo -w /repo \
        qcw-engine-test:r2scan python docs/evidence/2026-12-08-r2scan3c-gpu/measure.py

Water is the engine tests' fixture; aspirin (21 atoms) is aspirin.xyz. SCF tolerance 1e-10,
grid level 3 (the single-point default), RI-J with def2-mTZVPP-RIJ. Times are the SCF alone,
on one RTX 3070 and the host's CPU threads. The rows go to stderr and to result.json.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import build_scf, run_scf, to_numpy

HERE = Path(__file__).parent
WATER = Molecule.from_xyz("O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692", name="water")
ASPIRIN = Molecule.from_xyz((HERE / "aspirin.xyz").read_text(), name="aspirin")

calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, scf_conv_tol=1e-10))
rows = []
for molecule in (WATER, ASPIRIN):
    out = {}
    for device in ("cpu", "gpu"):
        mf = build_scf(molecule, calc, device)
        start = time.perf_counter()
        energy = run_scf(mf)
        seconds = time.perf_counter() - start
        gradient = to_numpy(mf.Gradients().kernel())
        out[device] = dict(energy_hartree=energy, scf_seconds=round(seconds, 1),
                           dispersion_hartree=float(mf.scf_summary["dispersion"]),
                           gcp_hartree=float(mf.scf_summary["gcp"]),
                           auxbasis=str(mf.with_df.auxbasis), gradient=gradient)
    rows.append({
        "molecule": molecule.name, "atoms": len(molecule.elements),
        **{f"{k}_{d}": v for d in ("cpu", "gpu") for k, v in out[d].items() if k != "gradient"},
        "energy_gpu_minus_cpu_hartree": out["gpu"]["energy_hartree"] - out["cpu"]["energy_hartree"],
        "max_gradient_difference_hartree_per_bohr":
            float(np.abs(out["gpu"]["gradient"] - out["cpu"]["gradient"]).max()),
    })
    print(json.dumps(rows[-1]), file=sys.stderr, flush=True)
# PySCF logs to stdout, so the rows are written to result.json beside this script.
(HERE / "result.json").write_text(json.dumps({"results": rows}, indent=2) + "\n")
