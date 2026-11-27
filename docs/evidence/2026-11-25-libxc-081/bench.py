"""Time to solution of B3LYP-D3(BJ)/def2-SVP opt-freq jobs through the engine's runner.

Run in an engine-test image: python bench.py <out.json> <mode> [<case> ...]
mode is one of:
  gpu-normal       device gpu, the runner forced to normal launch mode (CUDA_LAUNCH_BLOCKING unset)
  gpu-synchronous  device gpu, the runner's own choice (synchronous on this GPU)
  cpu              device cpu
Each job runs as a fresh `python -m qchem_workbench.runner <bundle>` process, so the time
includes process start, CUDA initialisation and the CuPy kernel cache lookup. A first GPU job
on water is run and discarded to fill the CuPy kernel cache of the container.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.ids import new_id
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.result import read_result

WATER = """3
water
O 0.000000 0.000000 0.117300
H 0.000000 0.757200 -0.469200
H 0.000000 -0.757200 -0.469200
"""
# Ethanol, staggered anti conformer, approximate geometry in angstrom.
ETHANOL = """9
ethanol
C -0.0480 0.5520 0.0000
C 1.2560 -0.2290 0.0000
O -1.1220 -0.3730 0.0000
H -0.1000 1.1950 0.8830
H -0.1000 1.1950 -0.8830
H 2.1110 0.4470 0.0000
H 1.3080 -0.8670 0.8830
H 1.3080 -0.8670 -0.8830
H -1.9500 0.1150 0.0000
"""
CASES = {"water": WATER, "ethanol": ETHANOL}

FORCE_NORMAL = (
    "import runpy, sys\n"
    "import qchem_workbench.runner.device as d\n"
    "d.launch_mode = lambda gpu: 'normal'\n"
    "sys.argv = ['qchem_workbench.runner', sys.argv[1]]\n"
    "runpy.run_module('qchem_workbench.runner', run_name='__main__')\n"
)


def run(case, mode, parent):
    molecule = Molecule.from_xyz(CASES[case], name=case)
    device = "cpu" if mode == "cpu" else "gpu"
    bundle = JobBundle(
        job_id=new_id(), created_at=datetime.now(UTC), molecule=molecule,
        calculation=resolve(CalculationRequest(task="opt-freq", method="b3lyp-d3bj",
                                               basis="def2-svp", device=device)),
        image=EngineImage(reference=os.environ["QCW_IMAGE_REFERENCE"],
                          digest=os.environ["QCW_IMAGE_DIGEST"]),
    )
    directory = Path(parent) / bundle.job_id
    bundle.write(directory)
    env = dict(os.environ)
    env.pop("CUDA_LAUNCH_BLOCKING", None)
    if mode == "gpu-normal":
        command = [sys.executable, "-c", FORCE_NORMAL, str(directory)]
    else:
        command = [sys.executable, "-m", "qchem_workbench.runner", str(directory)]
    start = time.perf_counter()
    proc = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
    seconds = time.perf_counter() - start
    row = {"case": case, "mode": mode, "returncode": proc.returncode, "seconds": round(seconds, 2)}
    if proc.returncode == 0:
        result = read_result(directory / OUTPUT_DIR / RESULT_FILE)
        prov = result.provenance
        row.update(energy_hartree=result.energy_hartree, device=prov.device,
                   gpu_mode=prov.gpu_mode,
                   frequencies_cm1=list(result.vibrations.frequencies_cm1),
                   ir_intensities_km_mol=list(result.vibrations.ir_intensities_km_mol),
                   final_xyz=result.final_molecule.to_xyz() if result.final_molecule else None)
    else:
        row["stderr_tail"] = proc.stderr.strip().splitlines()[-12:]
    return row


if __name__ == "__main__":
    out, mode, cases = sys.argv[1], sys.argv[2], sys.argv[3:] or ["water", "ethanol"]
    import importlib.metadata as md
    rows = []
    with tempfile.TemporaryDirectory() as parent:
        if mode != "cpu":
            warm = run("water", mode, parent)
            warm["warm_up"] = True
            rows.append(warm)
            print(json.dumps({k: warm[k] for k in ("case", "mode", "returncode", "seconds")}),
                  flush=True)
        for case in cases:
            row = run(case, mode, parent)
            rows.append(row)
            print(json.dumps({k: row.get(k) for k in ("case", "mode", "returncode", "seconds",
                                                       "energy_hartree", "gpu_mode")}), flush=True)
    meta = {"libxc_wheel": md.version("gpu4pyscf-libxc-cuda12x"),
            "image": os.environ["QCW_IMAGE_REFERENCE"], "digest": os.environ["QCW_IMAGE_DIGEST"],
            "omp_num_threads": os.environ.get("OMP_NUM_THREADS")}
    Path(out).write_text(json.dumps({"meta": meta, "rows": rows}, indent=1))
