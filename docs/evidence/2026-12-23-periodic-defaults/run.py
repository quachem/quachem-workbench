"""Do ordinary crystals finish at the default settings on a CPU?

    PYTHONPATH=src python docs/evidence/2026-12-23-periodic-defaults/run.py \\
        <crystal> <folder> [cpu|gpu]

It writes the bundle of a single point whose job input sets nothing but the device, runs it as a
target would, and prints one JSON line with the time, the peak memory and the energy. The folder
keeps the result, which names the paths of the environment, so only the printed line is evidence.
Crystals: silicon mgo quartz alumina. The device is the CPU unless the last argument says gpu.
"""

import json
import os
import resource
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

os.environ.setdefault("QCW_ENVIRONMENT_PATH", sys.prefix)

from qchem_workbench.core.bundle import (  # noqa: E402
    OUTPUT_DIR,
    RESULT_FILE,
    JobBundle,
    runs_in,
)
from qchem_workbench.core.ids import new_id  # noqa: E402
from qchem_workbench.core.periodic import PeriodicRequest, prepare_periodic_job  # noqa: E402
from qchem_workbench.core.script_result import read_job_result  # noqa: E402
from qchem_workbench.runner.run import run_bundle, runs_in_from_environment  # noqa: E402
from qchem_workbench.validation.crystals.structures import (  # noqa: E402
    from_entry,
    from_prototype,
)
from qchem_workbench.validation.crystals.tier_b import load_solids  # noqa: E402

MEASURED = {solid["id"]: solid for solid in load_solids()}
CRYSTALS = {
    "silicon": lambda: from_prototype("silicon", "diamond", ["Si"], 5.431),
    "mgo": lambda: from_prototype("MgO", "rocksalt", ["Mg", "O"], 4.211),
    "quartz": lambda: from_entry(MEASURED["SiO2"]),
    "alumina": lambda: from_entry(MEASURED["Al2O3"]),
}


def main(name: str, folder: str, device: str = "cpu") -> int:
    job = prepare_periodic_job(CRYSTALS[name](), PeriodicRequest(device=device))
    bundle = JobBundle(job_id=new_id(), created_at=datetime.now(UTC), molecule=None,
                       calculation=None, periodic=job, **runs_in(runs_in_from_environment()))
    directory = Path(folder) / f"{name}-{bundle.job_id}"
    bundle.write(directory)
    start = time.time()
    code = run_bundle(directory)
    result = read_job_result(directory / OUTPUT_DIR / RESULT_FILE)
    print(json.dumps({
        "crystal": name, "device": result.provenance.device,
        "gpu": result.provenance.gpu.name if result.provenance.gpu else None,
        "gpu_memory": (result.provenance.gpu_memory.model_dump(mode="json")
                       if result.provenance.gpu_memory else None),
        "exit": code, "status": result.status,
        "failure": result.failure.message if result.failure else None,
        "atoms": len(job.structure.elements), "kmesh": job.resolved.value("kmesh"),
        "pw_cutoff_hartree": job.resolved.value("pw_cutoff_hartree"),
        "pw_mesh": result.provenance.pw_mesh, "energy_hartree": result.energy_hartree,
        "gap_ev": result.band_edges.gap_ev if result.band_edges else None,
        "warnings": list(result.warnings), "seconds": round(time.time() - start, 1),
        "peak_memory_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}))
    return code


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
