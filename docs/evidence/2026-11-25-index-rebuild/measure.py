"""Measure the start-up index rebuild after an unclean stop, with 1000 and 5000 jobs.

Run from the repository root: .venv/Scripts/python.exe docs/evidence/2026-11-25-index-rebuild/measure.py

Each job is submitted through the job manager in submissions of 100 molecules and settled as
finished with a stand-in result, as a real service would leave it: a bundle, its event log
(created, submitted, running, finished) and its result file. The index is then marked unclean,
as a crash leaves it, and FolderStorage.rebuild_index() is timed, which is what build_service
runs before the service listens.
"""

import json
import sys
import tempfile
import time
from pathlib import Path

from qchem_workbench.core.calculation import CalculationRequest, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.executors.stub import StubExecutor
from qchem_workbench.jobs.manager import JobManager, NewJob, SubmissionRequest
from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.storage.folders import FolderStorage

WATER = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"


def build(root: Path, n: int) -> FolderStorage:
    storage = FolderStorage(root / "index.sqlite3", root / "projects.json")
    project = storage.create_project("Rebuild", root / "project", route="cli")
    target = TargetConfig(name="stub", kind="stub", max_concurrent=64, min_free_disk_mb=0)
    manager = JobManager(storage, {"stub": StubExecutor(run_seconds=0)}, {"stub": target},
                         tick_seconds=0.0)
    manager.reconcile_at_startup()
    calc = resolve(CalculationRequest(task="single-point", method="hf", basis="def2-svp",
                                      device="cpu"))
    for start in range(0, n, 100):
        molecules = tuple(NewJob(name=f"water-{i}", molecule=Molecule.from_xyz(WATER))
                          for i in range(start, min(n, start + 100)))
        manager.submit(SubmissionRequest(project_id=project.record.project_id,
                                         calculation=calc, molecules=molecules, target="stub",
                                         route="cli"))
    while manager.active():
        manager.tick()
    return storage


def measure(n: int) -> dict:
    root = Path(tempfile.mkdtemp(prefix="qcw-rebuild-"))
    started = time.perf_counter()
    storage = build(root, n)
    made = time.perf_counter() - started
    storage.mark_clean(False)
    started = time.perf_counter()
    report = storage.rebuild_index()
    seconds = time.perf_counter() - started
    storage.close()
    return {"jobs": n, "indexed": report.jobs, "problems": len(report.problems),
            "seconds_to_create_the_jobs": round(made, 1),
            "rebuild_seconds": round(seconds, 2)}


if __name__ == "__main__":
    print(json.dumps({"python": sys.version.split()[0], "platform": sys.platform,
                      "runs": [measure(1000), measure(5000)]}, indent=2))
