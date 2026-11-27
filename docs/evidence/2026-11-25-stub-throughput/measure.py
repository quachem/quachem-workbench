"""Measure 300 stub jobs from submission to all finished through a real service, and where the
time goes.

Run from the repository root: .venv/Scripts/python.exe docs/evidence/2026-11-25-stub-throughput/measure.py

The service runs in this process (run_service on a thread) with one stub target that takes 64
jobs at once and a stub engine whose jobs finish during submit (run_seconds=0), so the time
measured is the workbench's own bookkeeping and the scheduler's cadence, not stand-in
calculation time. It runs twice: with the service's real 5-second scheduler pass, and with a
0.05-second pass, which leaves only the bookkeeping. os.fsync and the storage writers are
wrapped to count calls and add up their time. The waiter is the command line's own wait_for
on the event stream. Notifications are switched off.
"""

import json
import os
import sys
import tempfile
import threading
import time
from collections import defaultdict
from pathlib import Path

from qchem_workbench.cli import job_cmds
from qchem_workbench.cli.client import connect
from qchem_workbench.executors.stub import StubExecutor
from qchem_workbench.jobs.approval import ApprovalLimits
from qchem_workbench.service import host
from qchem_workbench.service.home import Home
from qchem_workbench.service.settings import NotificationSettings, SettingsStore
from qchem_workbench.core import bundle
from qchem_workbench.jobs import manager as manager_module
from qchem_workbench.storage import eventlog, files, folders, index

N = 300
WATER = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
totals: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])
lock = threading.Lock()


def timed(name, fn):
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            with lock:
                totals[name][0] += 1
                totals[name][1] += time.perf_counter() - start
    return wrapper


os.fsync = timed("os.fsync", os.fsync)
eventlog.append_event = timed("append_event (event log line, fsync)", eventlog.append_event)
folders.append_event = eventlog.append_event
files.replace_text = timed("replace_text (status and records, fsync)", files.replace_text)
folders.replace_text = files.replace_text
files.write_new_text = timed("write_new_text (new records, fsync)", files.write_new_text)
folders.write_new_text = files.write_new_text
manager_module.replace_text = files.replace_text
index.Index.upsert_job = timed("Index.upsert_job (SQLite index row)", index.Index.upsert_job)
bundle.JobBundle.write = timed("JobBundle.write (bundle folder)", bundle.JobBundle.write)


class Quiet:
    def status(self):
        return "off"

    def set_active(self, active, reason):
        pass

    def release(self):
        pass

    def send(self, notice):
        pass

    def close(self):
        pass


def measure(tick_seconds: float) -> dict:
    totals.clear()
    root = Path(tempfile.mkdtemp(prefix="qcw-throughput-"))
    home = Home(root / "home")
    home.ensure()
    home.targets.write_text(json.dumps({"schema_version": 1, "targets": [
        {"name": "stub", "kind": "stub", "max_concurrent": 64, "min_free_disk_mb": 0}]}),
        encoding="utf-8")
    store = SettingsStore(home.settings)
    store.update(approval=ApprovalLimits(max_jobs_per_submission=1000),
                 notifications=NotificationSettings(desktop=False))
    thread = threading.Thread(target=host.run_service, args=(home,), daemon=True, kwargs={
        "executors": {"stub": StubExecutor(run_seconds=0)}, "inhibitor": Quiet(),
        "notifier": Quiet(), "signin_folder": root / "signin", "tick_seconds": tick_seconds})
    thread.start()
    while host.read_service_file(home) is None:
        time.sleep(0.05)
    client = connect(home, None, autostart=False)
    project = client.post("/projects", {"name": "Throughput", "path": str(root / "project")})
    molecules = "".join(f'[[molecule]]\nname = "water-{i + 1}"\nxyz_file = "water.xyz"\n'
                        for i in range(N))
    text = ('[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\n'
            'device = "cpu"\n' + molecules)
    started = time.perf_counter()
    sub = client.post("/submissions", {"project": project["project_id"], "input_toml": text,
                                       "files": {"water.xyz": WATER}, "target": "stub"})
    submitted = time.perf_counter()
    jobs, outcome = job_cmds.wait_for(client, [j["job_id"] for j in sub["jobs"]], timeout=900)
    finished = time.perf_counter()
    client.post("/service/stop")
    thread.join(timeout=120)
    assert outcome == "done" and {j["state"] for j in jobs} == {"finished"}, outcome
    return {"tick_seconds": tick_seconds, "submit_seconds": round(submitted - started, 2),
            "submit_to_all_finished_seconds": round(finished - started, 2),
            "writes": {k: {"calls": int(c), "seconds": round(t, 2)}
                       for k, (c, t) in sorted(totals.items())}}


if __name__ == "__main__":
    results = [measure(5.0), measure(0.05)]
    print(json.dumps({"python": sys.version.split()[0], "platform": sys.platform,
                      "jobs": N, "runs": results}, indent=2))
