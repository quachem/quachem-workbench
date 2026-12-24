"""Setting up a cluster from its address (docs/decisions.md, "Setting up a cluster from its
address").

A cluster setup is a Slurm target that does not exist yet: the hub holds its address and login,
and the job manager does not know it, so it can take no job. After the sign-in the service runs
the read-only checks (remote/discovery.py) on a thread of their own and works out a proposal
(remote/proposal.py). The researcher can submit the short test job (remote/cluster_test.py) after
seeing its script, and accepting the settings hands the open login to the new target. Setups are
kept in memory and end with the service.

The test job's state is read through the target's PollGate, so no more often than every two
minutes, over the researcher's login only.
"""

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Literal

from ..executors.base import ExecutionState
from ..jobs.targets import TargetConfig
from ..storage.folders import utc_now
from .cluster_test import (
    Alternative,
    acceptance_script,
    describe,
    next_alternative,
    node_script,
    output_folder,
    output_path,
    parse_output,
    refusal,
)
from .commands import mkdir, sacct, squeue
from .discovery import CHECKS, PYTHON_ALONE, Check, CheckResult, run_check
from .environment import parse_check
from .hub import NotConnected
from .proposal import ClusterSettings, Proposal, propose, settings_config, settings_values
from .slurm import execution_state, parse_sacct, parse_sbatch, parse_squeue
from .support_report import support_report

log = logging.getLogger("qchem_workbench.remote.cluster_setup")

POLL_PARTY = "setup-test"
FIRST_CHECK_SECONDS = 20.0  # provisional: a job that starts at once has ended by then
WATCH_SECONDS = 5.0  # how often the watcher asks the poll gate, which decides
SOFTWARE_LABEL = "Python and PySCF"
SOFTWARE_CHECK = "environment check"
# The order in which the checks run and are listed.
CHECK_LIST = tuple((c.id, c.label, c.optional) for c in CHECKS) + (
    ("software", SOFTWARE_LABEL, False),)


class SetupBusy(Exception):
    """The checks or the test job of this setup are running."""


class ScriptChanged(Exception):
    """The script to submit is not the one the researcher saw."""


@dataclass(frozen=True)
class SetupTest:
    state: Literal["none", "waiting", "running", "passed", "failed", "refused"] = "none"
    message: str = ""
    slurm_id: str | None = None
    slurm_message: str | None = None  # Slurm's own words after a refusal or a failure
    alternative: Alternative | None = None
    findings: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    submitted_at: datetime | None = None
    output: str | None = None  # the path of the job's output on the cluster
    values: dict[str, Any] = field(default_factory=dict)


@dataclass
class _Setup:
    config: TargetConfig
    checks: dict[str, CheckResult] = field(default_factory=dict)
    running: bool = False
    current: str | None = None
    checked_at: datetime | None = None
    test: SetupTest = field(default_factory=SetupTest)
    tried: list[dict[str, Any]] = field(default_factory=list)
    unseen: int = 0  # polls that found neither the job in the queue nor its output
    submitting: bool = False


@dataclass(frozen=True)
class SetupSnapshot:
    config: TargetConfig
    checks: dict[str, CheckResult]
    running: bool
    current: str | None
    checked_at: datetime | None
    test: SetupTest
    next_test_check: datetime | None


@dataclass(frozen=True)
class ScriptPreview:
    script: str
    sha256: str
    folder: str


def _slurm_lines(text: str) -> str | None:
    """The lines of a job's output that Slurm itself wrote, such as the notice that the job
    reached its time limit."""
    lines = [line.strip() for line in text.splitlines()
             if line.startswith(("slurmstepd:", "slurmd:", "srun:"))]
    return "\n".join(lines)[:2000] or None


class ClusterSetupService:
    def __init__(self, hub, environments, *, clock: Callable[[], datetime] = utc_now,
                 watch: bool = True):
        self.hub, self.environments = hub, environments
        self._clock, self._watch_tests = clock, watch
        self._setups: dict[str, _Setup] = {}
        self._lock = threading.RLock()
        hub.connected_listeners.append(self._connected)

    # The setups -----------------------------------------------------------------------------

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._setups)

    def __contains__(self, name: str) -> bool:
        with self._lock:
            return name in self._setups

    def create(self, config: TargetConfig) -> None:
        with self._lock:
            self._setups[config.name] = _Setup(config)
        self.hub.set_config(config)

    def remove(self, name: str) -> None:
        """End the setup and close its login. A submitted test job ends by itself."""
        with self._lock:
            self._setups.pop(name, None)
        self.hub.remove(name)

    def release(self, name: str) -> None:
        """End the setup and leave its login open for the target that takes its name."""
        with self._lock:
            self._setups.pop(name, None)
        self.hub.poll_gate(name).withdraw(POLL_PARTY)

    def restore(self, setup: "_Setup") -> None:
        """Put back a setup whose target could not be created; its login may have closed."""
        with self._lock:
            self._setups[setup.config.name] = setup
        self.hub.set_config(setup.config)

    def get(self, name: str) -> _Setup:
        with self._lock:
            return self._setups[name]

    def snapshot(self, name: str) -> SetupSnapshot:
        with self._lock:
            s = self._setups[name]
            active = s.test.state in ("waiting", "running")
            shot = SetupSnapshot(s.config, dict(s.checks), s.running, s.current, s.checked_at,
                                 s.test, None)
        if not active:
            return shot
        first = shot.test.submitted_at + timedelta(seconds=FIRST_CHECK_SECONDS)
        due = self.hub.poll_gate(name).next_at_for(POLL_PARTY)
        return replace(shot, next_test_check=max(first, due) if due else first)

    # The checks -----------------------------------------------------------------------------

    def _connected(self, name: str) -> None:
        # The hub calls its listeners from its loop thread, which the checks need.
        if name in self:
            try:
                self.start_checks(name)
            except (SetupBusy, NotConnected, KeyError):
                pass

    def start_checks(self, name: str) -> None:
        if not self.hub.interactive_open(name):
            raise NotConnected(f"Connect to {self.hub.config(name).remote.host} first; the "
                               "checks run over your login.")
        with self._lock:
            setup = self._setups[name]
            if setup.running:
                raise SetupBusy("the workbench is already looking at this cluster")
            setup.running, setup.current = True, None
        threading.Thread(target=self.run_checks, args=(name, setup), daemon=True,
                         name=f"qcw-discover-{name}").start()

    def run_checks(self, name: str, setup: _Setup) -> None:
        def run(command: str, seconds: float) -> str:
            return self.hub.run(name, command, agent=False, timeout=seconds,
                                interactive_only=True).text

        checks: dict[str, Check | None] = {c.id: c for c in CHECKS} | {"software": None}
        try:
            for key, check in checks.items():
                with self._lock:
                    if self._setups.get(name) is not setup:
                        return
                    setup.current = key
                self.hub.announce(name)
                result = self._software(name, run) if check is None else run_check(check, run)
                with self._lock:
                    setup.checks[key] = result
        finally:
            with self._lock:
                setup.running, setup.current = False, None
                setup.checked_at = self._clock()
            self.hub.announce(name)

    def _software(self, name: str, run) -> CheckResult:
        """The existing environment check, or the login node's python3 alone without it."""
        try:
            return CheckResult("software", SOFTWARE_LABEL, False, "known",
                               self.environments.check(name), SOFTWARE_CHECK)
        except Exception as exc:  # one failed check never stops the discovery
            first = (SOFTWARE_CHECK, str(exc) or type(exc).__name__)
        second = run_check(Check("software", SOFTWARE_LABEL, (PYTHON_ALONE,)), run)
        value = parse_check(second.value, self._clock()) if second.state == "known" else None
        return replace(second, value=value, failed=(first, *second.failed))

    # The proposal ---------------------------------------------------------------------------

    def proposal(self, name: str, changes: ClusterSettings | None = None) -> Proposal:
        given = changes.model_dump(exclude_unset=True) if changes is not None else {}
        return propose(self.snapshot(name).checks, given)

    def target_config(self, name: str, changes: ClusterSettings) -> TargetConfig:
        """The target these settings describe. ChoiceNeeded while a setting needs a choice."""
        return settings_config(self.get(name).config, self.proposal(name, changes), changes)

    def report(self, name: str) -> str | None:
        shot, proposal = self.snapshot(name), self.proposal(name)
        values = shot.test.values or {s.key: s.value for s in proposal.settings}
        if not shot.checks or shot.running:
            return None
        remote = shot.config.remote
        return support_report(shot.checks, proposal,
                              missing=(*proposal.missing, *shot.test.missing),
                              slurm_message=shot.test.slurm_message, values=values,
                              user=remote.username, host=remote.host)

    # The test job ---------------------------------------------------------------------------

    def preview(self, name: str, changes: ClusterSettings) -> ScriptPreview:
        config = self.target_config(name, changes)
        script = node_script(config)
        return ScriptPreview(script, hashlib.sha256(script.encode()).hexdigest(),
                             output_folder(config))

    def start_test(self, name: str, changes: ClusterSettings, sha256: str) -> None:
        """Submit the test job, only for the script whose SHA-256 the researcher saw."""
        preview = self.preview(name, changes)
        if preview.sha256 != sha256:
            raise ScriptChanged("The settings changed after the script was shown. Look at the "
                                "script again, then submit it.")
        config = self.target_config(name, changes)
        proposal = self.proposal(name, changes)
        values = settings_values(proposal, changes)
        if not self.hub.interactive_open(name):
            raise NotConnected(f"Connect to {config.remote.host} first; the test job is "
                               "submitted over your login.")
        with self._lock:
            setup = self._setups[name]
            if setup.submitting or setup.test.state in ("waiting", "running"):
                raise SetupBusy("a test job of this cluster is already under way")
            setup.submitting = True
        try:
            given = changes.model_dump(exclude_unset=True)

            def outcome(more: dict[str, Any]) -> dict[str, Any]:
                wanted = ClusterSettings.model_validate(given | more)
                return settings_values(self.proposal(name, wanted), wanted)

            test = self._submit(name, config, preview, proposal, values, setup.tried, outcome)
            with self._lock:
                setup.tried.append(values)
                setup.test, setup.unseen = test, 0
        finally:
            with self._lock:
                setup.submitting = False
        self.hub.announce(name)
        if test.state == "waiting" and self._watch_tests:
            threading.Thread(target=self._watch, args=(name, setup), daemon=True,
                             name=f"qcw-setup-test-{name}").start()

    def _submit(self, name: str, config: TargetConfig, preview: ScriptPreview,
                proposal: Proposal, values: dict[str, Any], tried: list,
                outcome: Callable[[dict[str, Any]], dict[str, Any]]) -> SetupTest:
        def run(command: list[str], input: str | None = None):
            return self.hub.run(name, command, agent=False, interactive_only=True,
                                input=None if input is None else input.encode())

        def refused(result) -> SetupTest:
            text = (result.stderr.strip() or result.text.strip()
                    or f"exit code {result.exit_status}")[:2000]
            why = refusal(text)
            return SetupTest("refused", why.message, slurm_message=text, values=values,
                           alternative=next_alternative(why.kind, proposal, values,
                                                        [*tried, values], outcome))

        result = run(["sbatch", "--test-only"], acceptance_script(config))
        if result.exit_status != 0:
            return refused(result)
        result = run(mkdir(preview.folder))
        if result.exit_status != 0:
            return SetupTest("failed", f"The workbench could not create {preview.folder}. Choose "
                           "another folder.", values=values,
                           missing=("The folder for job files could not be created.",))
        result = run(["sbatch", "--parsable"], preview.script)
        if result.exit_status != 0:
            return refused(result)
        slurm_id = parse_sbatch(result.text)
        return SetupTest("waiting", "Slurm accepted the test job, and it waits to start.",
                       slurm_id, submitted_at=self._clock(), values=values,
                       output=output_path(config, slurm_id))

    def _watch(self, name: str, setup: _Setup) -> None:
        while True:
            time.sleep(WATCH_SECONDS)
            with self._lock:
                if (self._setups.get(name) is not setup
                        or setup.test.state not in ("waiting", "running")):
                    return
            try:
                self.check_test(name)
            except Exception as exc:  # a closed login: the next pass asks again
                log.info("the test job of cluster setup %s could not be checked: %s", name, exc)

    def check_test(self, name: str) -> bool:
        """Read the test job's state when the poll gate allows it. Returns whether it asked."""
        setup = self.get(name)
        test = setup.test
        if test.state not in ("waiting", "running"):
            return False
        if self._clock() < test.submitted_at + timedelta(seconds=FIRST_CHECK_SECONDS):
            return False
        if not self.hub.interactive_open(name):
            return False
        gate = self.hub.poll_gate(name)
        if not gate.begin_if_due(POLL_PARTY):
            return False
        new = test
        try:
            new = self._read_test(name, setup, test)
        finally:
            gate.finished(changed=new.state != test.state)
        with self._lock:
            if setup.test is test:
                setup.test = new
        if new.state not in ("waiting", "running"):
            gate.withdraw(POLL_PARTY)
        self.hub.announce(name)
        return True

    def _read_test(self, name: str, setup: _Setup, test: SetupTest) -> SetupTest:
        def run(command: list[str]):
            return self.hub.run(name, command, agent=False, interactive_only=True)

        listed = run(squeue(setup.config.remote.username))
        record = parse_squeue(listed.text).get(test.slurm_id)
        if record is not None and execution_state(record) is ExecutionState.QUEUED:
            return replace(test, message=f"The test job waits in the queue ({record.reason}).")
        printed = run(["cat", test.output])
        config = settings_config(setup.config, propose(setup.checks, test.values),
                                 ClusterSettings.model_validate(test.values))
        findings = parse_output(printed.text, self._clock()) if printed.exit_status == 0 else None
        if findings is not None and findings.complete:
            said, missing = describe(findings, config)
            message = ("The test job ran, and something is missing on the compute node."
                       if missing else "The test job ran. These settings work.")
            return replace(test, state="failed" if missing else "passed", message=message,
                           findings=tuple(said), missing=tuple(missing))
        if record is not None or listed.exit_status != 0:
            return replace(test, state="running", message="The test job is running.")
        setup.unseen += 1
        if setup.unseen < 2:  # the job has just ended, and its output may still be on its way
            return replace(test, message="The test job has left the queue. The workbench looks "
                                         "for its output again.")
        ended = parse_sacct(run(sacct([test.slurm_id])).text).get(test.slurm_id)
        state = f"Slurm reports it as {ended.state}. " if ended is not None else ""
        why = (f"The test job ended without its results. {state}"
               + ("It started and did not finish within its limits." if findings is not None else
                  f"Its output is not in {output_folder(config)} on the login node, so the "
                  "compute nodes may not share that folder."))
        return replace(test, state="failed", message=why,
                       slurm_message=_slurm_lines(printed.text) if findings is not None else None,
                       missing=("The test job started and did not finish." if findings is not None
                                else "The login node cannot read what a compute node writes in "
                                     "the folder for job files.",))
