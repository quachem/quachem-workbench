"""Run one molecule through the job runner at several GPU memory shares, and print for each run
its result, the GPU memory it added at its peak and the largest size of CuPy's pool.

    docker run --rm --gpus all --network none -v <repo>:/repo -w /repo \
        -e PYTHONPATH=/repo/src -e QCW_IMAGE_REFERENCE=<tag> -e QCW_IMAGE_DIGEST=<image ID> \
        -e PROBE_MOL=ethanol -e PROBE_TASK=freq \
        <engine-test image> python docs/evidence/2026-12-09-gpu-memory-cap/probe.py none 3:1:none

Each argument is a QCW_GPU_MEMORY value, or "none" to leave the variable unset (the default
share). PROBE_MOL is aspirin, ethanol, pyridine or formaldehyde; PROBE_TASK is a task name;
PROBE_UV=1 runs a Hartree-Fock/def2-SVP single point with the default UV-Vis step, as the UV-Vis
benchmark does. A run whose GPU memory grows more than 3500 MiB above the first reading is
stopped, so the probe never fills the developer's 8 GB card.
"""

import json
import os
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.molecule import Molecule

HERE = Path(__file__).parent
LIMIT_MIB = 3500
ASPIRIN = Molecule.from_xyz(
    (HERE.parent / "2026-12-08-r2scan3c-gpu" / "aspirin.xyz").read_text(), name="aspirin")
ETHANOL = Molecule.from_xyz(
    "C -0.0007 -0.5530 0.0000\nC 1.2005 0.3816 0.0000\nO -1.1752 0.2475 0.0000\n"
    "H -0.0353 -1.1990 0.8828\nH -0.0353 -1.1990 -0.8828\nH 2.1288 -0.1918 0.0000\n"
    "H 1.1764 1.0250 0.8834\nH 1.1764 1.0250 -0.8834\nH -1.9461 -0.3247 0.0000", name="ethanol")
# QUESTDB at commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f, as in the engine tests.
PYRIDINE = Molecule.from_xyz(
    "C 0 0 -1.40999814\nC 0 1.19326760 -0.69888348\nC 0 -1.19326760 -0.69888348\n"
    "C 0 1.13983982 0.69147364\nC 0 -1.13983982 0.69147364\nN 0 0 1.39056567\n"
    "H 0 0 -2.49052666\nH 0 2.14723361 -1.20454149\nH 0 -2.14723361 -1.20454149\n"
    "H 0 2.05351939 1.27183237\nH 0 -2.05351939 1.27183237", name="pyridine")
FORMALDEHYDE = Molecule.from_xyz(
    "C 0 0 -0.5285\nO 0 0 0.6775\nH 0 0.9344 -1.1115\nH 0 -0.9344 -1.1115", name="formaldehyde")
MOLECULES = {"aspirin": ASPIRIN, "ethanol": ETHANOL, "pyridine": PYRIDINE,
             "formaldehyde": FORMALDEHYDE}


def used_mib() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True).stdout
    return int(out.split()[0])


def main() -> None:
    molecule = MOLECULES[os.environ.get("PROBE_MOL", "aspirin")]
    extra = {"method": "hf", "basis": "def2-svp", "uv_vis": {}} if os.environ.get("PROBE_UV") else {}
    calc = resolve(CalculationRequest(task=os.environ.get("PROBE_TASK", "single-point"),
                                      scf_conv_tol=1e-10, device="gpu", **extra))
    image = EngineImage(reference=os.environ["QCW_IMAGE_REFERENCE"],
                        digest=os.environ["QCW_IMAGE_DIGEST"])
    for share in sys.argv[1:]:
        directory = Path(f"/tmp/job-{share.replace(':', '_')}")
        JobBundle(job_id="00000000-0000-4000-8000-000000000001", created_at=datetime.now(UTC),
                  molecule=molecule, calculation=calc, image=image).write(directory)
        env = {k: v for k, v in os.environ.items() if k != "QCW_GPU_MEMORY"}
        if share != "none":
            env["QCW_GPU_MEMORY"] = share
        base = used_mib()
        peak, stop = [base], threading.Event()

        def sample():
            while not stop.wait(0.2):
                peak[0] = max(peak[0], used_mib())

        sampler = threading.Thread(target=sample)
        sampler.start()
        start = time.time()
        proc = subprocess.Popen([sys.executable, "-m", "qchem_workbench.runner", str(directory)],
                                env=env)
        stopped = False
        while proc.poll() is None:
            if peak[0] - base > LIMIT_MIB:
                proc.kill()
                stopped = True
            time.sleep(0.2)
        stop.set()
        sampler.join()
        if stopped:
            print(json.dumps({"share": share, "stopped_at_mib_above_baseline": peak[0] - base}))
            continue
        result = json.loads((directory / "output" / "result.json").read_text())
        use = result["provenance"].get("gpu_memory")
        print(json.dumps({
            "share": share, "status": result["status"], "seconds": round(time.time() - start, 1),
            "failure": (result.get("failure") or {}).get("message"),
            "energy_hartree": result.get("energy_hartree"),
            "peak_mib_above_baseline": peak[0] - base,
            "largest_pool_mib": use and round(use["largest_pool_bytes"] / 2**20, 1),
            "pool_limit_mib": use and round(use["pool_limit_bytes"] / 2**20, 1),
            "frequencies_cm1": (result.get("vibrations") or {}).get("frequencies_cm1"),
            "excitations_ev": [s["energy_ev"] for s in
                               (result.get("excited_states") or {}).get("states", [])],
        }), flush=True)


if __name__ == "__main__":
    main()
