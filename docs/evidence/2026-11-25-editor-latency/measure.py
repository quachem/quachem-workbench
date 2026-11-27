"""Measure how long one committed editor command takes through a real service, for ethanol and
for hexadecane (50 atoms, the spec's molecule-size target).

Run from the repository root: .venv/Scripts/python.exe docs/evidence/2026-11-25-editor-latency/measure.py

The service runs in this process (run_service on a thread) and listens on 127.0.0.1. The client
is the command line's own ServiceClient (httpx), so each request crosses the loopback socket,
uvicorn, the credential check and the route. Each structure opens one editor session and runs
20 warm-up commands and then 500 measured ones, alternating between two lengths of the first
C-C bond, so every command is a real edit that moves atoms, is made undoable and is logged.
"""

import json
import math
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

from qchem_workbench.cli.client import connect
from qchem_workbench.executors.stub import StubExecutor
from qchem_workbench.service import host
from qchem_workbench.service.home import Home
from qchem_workbench.service.settings import NotificationSettings, SettingsStore

WARM_UP, MEASURED = 20, 500

ETHANOL = """9
ethanol
C   -0.0012 -0.0042  0.0000
C    1.5131 -0.0042  0.0000
O    1.9922  1.3436  0.0000
H   -0.3785  1.0247  0.0000
H   -0.3785 -0.5191  0.8909
H   -0.3785 -0.5191 -0.8909
H    1.8902 -0.5191  0.8909
H    1.8902 -0.5191 -0.8909
H    2.9622  1.3133  0.0000
"""


def hexadecane() -> str:
    """An all-trans hexadecane chain in the xy plane: C-C 1.54 Å at the tetrahedral angle, and
    C-H 1.09 Å with the hydrogens above and below the plane, pointing away from the chain."""
    half = math.acos(-1 / 3) / 2
    dx, dy = 1.54 * math.sin(half), 1.54 * math.cos(half)
    rows = []
    carbons = [(i * dx, dy / 2 if i % 2 else -dy / 2, 0.0) for i in range(16)]
    rows += [("C", c) for c in carbons]
    for i, (x, y, _) in enumerate(carbons):
        out = 1 if i % 2 else -1  # away from the chain's midline
        for z in (0.89, -0.89):
            rows.append(("H", (x, y + out * 0.63, z)))
        if i in (0, 15):
            rows.append(("H", (x + (-1.09 if i == 0 else 1.09), y, 0.0)))
    lines = [str(len(rows)), "hexadecane"]
    lines += [f"{e} {x:.4f} {y:.4f} {z:.4f}" for e, (x, y, z) in rows]
    return "\n".join(lines) + "\n"


class Quiet:
    def status(self):
        return "off"

    def set_active(self, active, reason):
        return None

    def release(self):
        return None

    def send(self, notice):
        return None

    def close(self):
        return None


def measure(client, name: str, xyz: str, lengths: tuple[float, float]) -> dict:
    state = client.post("/editor/sessions", {"file": {"name": f"{name}.xyz", "text": xyz}})
    sid = state["session_id"]
    atoms = len(state["structures"][0]["elements"])
    times = []
    for i in range(WARM_UP + MEASURED):
        line = f"distance 1, 2, {lengths[i % 2]}"
        started = time.perf_counter()
        body = client.post(f"/editor/sessions/{sid}/commands", {"line": line})
        elapsed = time.perf_counter() - started
        assert body["ok"], body["error"]
        if i >= WARM_UP:
            times.append(elapsed * 1000)
    client.request("DELETE", f"/editor/sessions/{sid}")
    times.sort()
    return {"structure": name, "atoms": atoms, "commands": len(times),
            "median_ms": round(statistics.median(times), 2),
            "p95_ms": round(times[int(0.95 * len(times)) - 1], 2),
            "max_ms": round(times[-1], 2)}


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="qcw-editor-latency-"))
    home = Home(root / "home")
    home.ensure()
    home.targets.write_text(json.dumps({"schema_version": 1, "targets": [
        {"name": "stub", "kind": "stub", "max_concurrent": 1, "min_free_disk_mb": 0}]}),
        encoding="utf-8")
    SettingsStore(home.settings).update(notifications=NotificationSettings(desktop=False))
    thread = threading.Thread(target=host.run_service, args=(home,), daemon=True, kwargs={
        "executors": {"stub": StubExecutor(run_seconds=0)}, "inhibitor": Quiet(),
        "notifier": Quiet(), "signin_folder": root / "signin"})
    thread.start()
    while host.read_service_file(home) is None:
        time.sleep(0.05)
    client = connect(home, None, autostart=False)
    try:
        results = [measure(client, "ethanol", ETHANOL, (1.50, 1.52)),
                   measure(client, "hexadecane", hexadecane(), (1.53, 1.55))]
    finally:
        client.post("/service/stop")
        thread.join(timeout=60)
    document = {"platform": sys.platform, "python": sys.version.split()[0], "results": results}
    out = Path(__file__).with_name("result.json")
    out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(document, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
