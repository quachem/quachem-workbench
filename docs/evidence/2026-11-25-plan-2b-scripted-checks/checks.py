"""The checks of plan-2b-manual-checks.md that a script can do, run against a real service
process on a temporary data folder. Run from the repository root on Windows:

    .venv/Scripts/python.exe docs/evidence/2026-11-25-plan-2b-scripted-checks/checks.py

It prints one JSON document. The login-mode autostart check writes the HKCU Run value and
removes it again, and it refuses to run when a qchem-workbench Run value already exists, so a
real installation is never changed. Desktop notifications are switched off: a banner cannot be
seen by a script.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(tempfile.mkdtemp(prefix="qcw-checks-"))
HOME = ROOT / "home"
USER = ROOT / "user"
USER.mkdir()
EXAMPLE = Path("examples/water-opt-freq.toml").resolve()
QCW = [sys.executable, "-m", "qchem_workbench.cli.main"]
ENV = {**os.environ, "QCW_HOME": str(HOME), "USERPROFILE": str(USER), "HOME": str(USER)}
results: dict = {"data_folder": str(HOME)}


def qcw(*args, env=ENV):
    done = subprocess.run([*QCW, *args, "--json"], capture_output=True, text=True, env=env,
                          timeout=300)
    return done.returncode, json.loads(done.stdout) if done.stdout.strip() else None


def run_value():
    done = subprocess.run(["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                           "/v", "qchem-workbench"], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


# Autostart at login (manual checks 1 and 7) ---------------------------------------------------
if run_value() is not None:
    results["autostart"] = "skipped: a qchem-workbench Run value already exists"
else:
    code, installed = qcw("service", "install")
    value = run_value()
    code2, removed = qcw("service", "uninstall")
    results["autostart"] = {"install_exit": code, "install": installed, "reg_query": value,
                            "uninstall_exit": code2, "after_uninstall": run_value()}

# A real service process with the demonstration target ------------------------------------------
HOME.mkdir(parents=True, exist_ok=True)
(HOME / "settings.json").write_text(json.dumps({"schema_version": 1, "notifications": {
    "desktop": False}}), encoding="utf-8")
started = time.perf_counter()
process = subprocess.Popen([sys.executable, "-m", "qchem_workbench.service", "run", "--home",
                            str(HOME), "--demo"], env=ENV, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
try:
    while not (HOME / "service.json").exists():
        time.sleep(0.05)
    info = json.loads((HOME / "service.json").read_text(encoding="utf-8"))
    while True:
        try:
            if httpx.get(info["url"] + "/api/v1/health", timeout=1).status_code == 200:
                break
        except httpx.TransportError:
            time.sleep(0.05)
    results["start_to_health_seconds"] = round(time.perf_counter() - started, 2)
    token = (HOME / "token").read_text(encoding="utf-8").strip()
    auth = {"Authorization": f"Bearer {token}"}

    # Sleep prevention as the service reports it (manual check 3, the service's own view).
    sleep = {"before": qcw("service", "status")[1]["service"]["sleep"]}
    held = subprocess.Popen([*QCW, "run", str(EXAMPLE), "--out", str(ROOT / "results"),
                             "--target", "stub", "--json"], env=ENV, stdout=subprocess.PIPE,
                            text=True)
    seen = set()
    while held.poll() is None:
        seen.add(qcw("service", "status")[1]["service"]["sleep"])
        time.sleep(0.3)
    run = json.loads(held.stdout.read())
    sleep["while_the_job_was_queued_or_running"] = sorted(seen)
    time.sleep(6)  # the scheduler's next pass releases the request
    sleep["after"] = qcw("service", "status")[1]["service"]["sleep"]
    results["sleep"] = sleep
    results["stub_run"] = {k: run["jobs"][0][k] for k in ("status", "stand_in", "phase")}

    # Sign-in through the file that qcw open writes (manual check 6, without a browser).
    code, opened = qcw("open", "--print-url")
    page = Path(opened["url"].removeprefix("file:///"))
    link = re.search(r'url=([^"]+)"', page.read_text(encoding="utf-8")).group(1)
    link = link.replace("&amp;", "&")
    first = httpx.get(link, timeout=5)
    file_after = page.exists()
    second = httpx.get(link, timeout=5)
    results["sign_in"] = {
        "url_printed_holds_a_code": "code=" in opened["url"],
        "first_use": [first.status_code, "qcw_session" in first.cookies],
        "sign_in_file_exists_after_use": file_after,
        "second_use": [second.status_code, "not accepted" in second.text]}

    code, stopped = qcw("service", "stop")
    process.wait(timeout=60)
    results["stop"] = {"exit": code, "service_exit": process.returncode,
                       "service_json_left": (HOME / "service.json").exists()}
finally:
    if process.poll() is None:
        process.kill()

print(json.dumps(results, indent=2))
