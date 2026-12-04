"""The workbench service the validation suite runs its jobs through.

The suite computes every value through the product path a researcher uses: ``qcw run`` submits
the job to a workbench service, whose local executor runs the pinned engine image. The service
has a data folder of its own (``validation-runs/service-home`` by default), so a researcher's
projects, settings and approvals are never touched. ``ServiceSession`` starts that service when
none answers in the folder, sets the engine image and turns desktop notifications off through
``qcw settings set``, and stops the service again at the end, also after a failure or Ctrl+C.
It also sets the service's local target to run ``parallel`` jobs at once, with that many
jobs per GPU and the CPUs shared among them (``qcw targets set``), so ``run --parallel N`` runs
N jobs at once and ``--parallel 1`` one job at a time with every CPU and a GPU of its own. A
service that already answered in the folder is used as it is found, apart from those
settings, and is left running.
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from ..core.processes import hidden_window_options

QCW = [sys.executable, "-m", "qchem_workbench.cli.main"]
# `qcw service start` waits up to 30 s for the service to answer; `stop` waits up to 75 s.
COMMAND_TIMEOUT_S = 120.0


class ServiceError(Exception):
    """The workbench service could not be started, configured or stopped."""


def _run(args: list[str], env: dict) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=COMMAND_TIMEOUT_S,
                          **hidden_window_options())


class ServiceSession:
    """Use a workbench service with its own data folder for the length of a ``with`` block."""

    def __init__(self, home: Path, image: str, demo: bool = False, parallel: int = 1,
                 command: Callable[[list[str], dict], subprocess.CompletedProcess] = _run,
                 log: Callable[[str], None] = print):
        self.home = Path(home).resolve()
        self.image = image
        self.demo = demo
        self.parallel = parallel
        self.command = command
        self.log = log
        # True once this session started the service, which makes it the session's to stop.
        self.started = False

    @property
    def env(self) -> dict:
        """The environment of the qcw commands that use the service. A service that has gone
        away is an error and is not started again, because a service started on the fly would
        run with the default engine image and not the pinned one."""
        return {**os.environ, "QCW_HOME": str(self.home), "QCW_NO_AUTOSTART": "1",
                "PYTHONUTF8": "1"}

    def _qcw(self, *args: str, autostart: bool = False) -> dict:
        env = self.env
        if autostart:
            env.pop("QCW_NO_AUTOSTART")
        try:
            proc = self.command([*QCW, *args, "--json"], env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ServiceError(f"qcw {' '.join(args)} could not run: {exc}") from exc
        try:
            document = json.loads(proc.stdout)
        except ValueError:
            document = None
        if proc.returncode != 0:
            detail = (document or {}).get("error") if isinstance(document, dict) else None
            raise ServiceError(f"qcw {' '.join(args)} exited with code {proc.returncode}: "
                               f"{detail or proc.stderr.strip() or proc.stdout.strip()}")
        if not isinstance(document, dict):
            raise ServiceError(f"qcw {' '.join(args)} printed no JSON document")
        return document

    def start(self) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        if self._qcw("service", "status")["running"]:
            self.log(f"using the workbench service already running in {self.home}")
        else:
            self.log(f"starting a workbench service in {self.home}")
            self.started = True  # set first: an interrupt during the start must still stop it
            self._qcw("service", "start", *(["--demo"] if self.demo else []), autostart=True)
        try:
            self._qcw("settings", "set", "--engine-image", self.image, "--desktop", "off")
            if not self.demo:  # the demonstration target already runs several stub jobs
                self._qcw("targets", "set", "local", "--max-concurrent", str(self.parallel),
                          "--jobs-per-gpu", str(self.parallel), "--all-cpus")
        except BaseException:
            self.stop()
            raise

    def stop(self) -> None:
        """Stop the service this session started. A service it only found is left running."""
        if not self.started:
            return
        self.started = False
        try:
            self._qcw("service", "stop")
            self.log("stopped the workbench service")
        except ServiceError as exc:
            self.log(f"warning: the workbench service may still run: {exc}")

    def __enter__(self) -> "ServiceSession":
        self.start()
        return self

    def __exit__(self, *exc_info) -> None:
        self.stop()
