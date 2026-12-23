"""The SSH workstation executor (spec section 3: "a remote workstation reached over SSH").

The workstation is a Linux machine with Docker or Apptainer, or with its own Python and PySCF
(runtime "cluster", remote/environment.py). submit() copies the bundle, the
launch script and the helper qcw-ws.sh into the job's folder and starts the job detached with
setsid nohup, so it keeps running when the connection drops. The helper decides whether the job
is alive from the state files the job wrote itself (its process ID, the boot ID and the process
start time), so a check after the connection returns, or after the process ID has been reused,
gives the job's real state. A poll runs the helper's status for each tracked job whose state is
not final, no more often than poll_seconds (120 s by default), backing off while nothing
changes. The workbench does not own delayed starts on a workstation; the scheduler starts a job
at its start time, so find_submission() never reports a begin time.

A workstation has no automation host, so every command goes over the researcher's interactive
login; commands of a job with an actor label are still sent as an agent job's, so the hub's
rule holds if that ever changes.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .. import __version__
from ..core.bundle import BUNDLE_FILE, EngineEnvironment, EngineImage, JobBundle
from ..core.gpu import job_wants_gpu
from ..remote import commands as rc
from ..remote.environment import environment_reference, remote_home
from ..remote.hub import ConnectionHub, NotConnected
from ..remote.images import check_layers, engine_image
from ..remote.jobscript import RunSpec, environment_failure, workstation_script, ws_helper
from ..remote.runner_files import ensure_runner
from ..remote.transfer import pack_stage_in
from ..storage.folders import utc_now
from .arch import job_kind, required_layers
from .base import (
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    ExecutorDefaults,
    Submission,
    SubmissionFailed,
    TargetFailure,
    agent_labelled,
)
from .remote_common import NO_EXIT_STATUS, RemoteJobFolders, script_stage_in

# The shell's answers when the job folder, and with it the helper, is not there.
_NO_FOLDER = ("No such file", "cannot open")
_FINAL_WORDS = {"exited", "cancelled", "vanished", "missing"}
# Exit statuses of a submission command after which the job may be running: no exit status
# (the channel was lost), 65 (the helper found the job started before) and 70 (the job did not
# record itself within 10 s).
_MAY_HAVE_STARTED = (NO_EXIT_STATUS, 65, 70)


@dataclass(frozen=True)
class _Seen:
    word: str  # running, exited, cancelled, vanished or missing; "submitted" until checked
    value: str


class SshWorkstationExecutor(RemoteJobFolders, ExecutorDefaults):
    owns_delayed_start = False

    def __init__(self, name: str, hub: ConnectionHub, bundle_dir_of: Callable[[str], Path], *,
                 clock: Callable[[], datetime] = utc_now):
        self.name, self.hub = name, hub
        self._bundle_dir_of = bundle_dir_of
        self._clock = clock
        self.last_error: str | None = None
        self.last_error_scope = "target"
        self._lock = threading.RLock()
        self._tracked: dict[str, bool] = {}  # job ID -> carries an actor label
        self._seen: dict[str, _Seen] = {}
        self._confirmed: dict[str, datetime] = {}
        self._poll_error: str | None = None
        # The target's gate, which the image-build watcher shares (ConnectionHub.poll_gate).
        self.gate = hub.poll_gate(name)

    @property
    def config(self):
        return self.hub.config(self.name)

    @property
    def min_poll_seconds(self) -> float:
        return self.config.remote.poll_seconds

    @property
    def max_poll_seconds(self) -> float:
        return self.config.remote.max_poll_seconds

    def _dir(self, job_id: str) -> str:
        return rc.job_dir(self._root_of(job_id), job_id)

    def _helper(self, job_id: str, verb: str) -> list[str]:
        return rc.ws(self._root_of(job_id), job_id, verb)

    def _agent(self, job_id: str) -> bool:
        with self._lock:
            agent = self._tracked.get(job_id)
        if agent is None:
            agent = self._actor_is_agent(job_id)
            with self._lock:
                self._tracked.setdefault(job_id, agent)
        return agent

    # Protocol: target ---------------------------------------------------------------------

    def image_reference(self) -> EngineImage | EngineEnvironment:
        self.hub.require_reachable(self.name)
        if self.config.engine == "real" and self.config.remote.runtime == "cluster":
            return environment_reference(self.hub, self.name)
        return engine_image(self.hub, self.name)

    def login_wait(self) -> str | None:
        return self.hub.login_wait(self.name)

    def capacity(self) -> Capacity:
        facts = self.hub.facts(self.name)
        if facts is None or not self.hub.interactive_open(self.name):
            self.hub.require_reachable(self.name)  # raises NotConnected with the reason
            raise NotConnected(f"The workbench has not checked {self.config.remote.host} "
                               "yet; it does so right after each login.")
        return Capacity(cpus=max(facts.cpus, 1), gpu_devices=facts.gpus)

    def stage_in(self, bundle_dir: Path) -> None:
        return None  # submit() sends the bundle with the scripts

    # Protocol: jobs -----------------------------------------------------------------------

    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission:
        if begin_at is not None:
            raise ValueError("a workstation target does not own delayed starts")
        bundle_dir = Path(bundle_dir)
        bundle = JobBundle.read(bundle_dir)
        agent = agent_labelled(bundle.actor)
        config = self.config
        remote = config.remote
        cpus = allocation.cpus if allocation is not None else self.capacity().cpus
        gpu = None
        cluster = config.engine == "real" and remote.runtime == "cluster"
        if job_wants_gpu(bundle.calculation, bundle.script, frozenset() if cluster else None,
                         periodic=bundle.periodic):
            gpu = (allocation.gpu_device if allocation is not None
                   and allocation.gpu_device is not None else "all")
        image, environment, runner = None, None, None
        if cluster:
            environment = bundle.environment or self.image_reference()
            runner = ensure_runner(self.hub, self.name, remote_home(self.hub, self.name))
        elif config.engine == "real":
            image = self.image_reference()
            check_layers(self.hub, self.name, image, required_layers(job_kind(bundle)))
        spec = RunSpec(job_id=bundle.job_id, root=remote.remote_root, cpus=cpus, image=image,
                       engine=config.engine, runtime=remote.runtime, modules=remote.modules,
                       isolate_network=remote.isolate_network, gpu=gpu,
                       script=bundle.script is not None,
                       gpu_memory=allocation.gpu_memory if allocation is not None else None,
                       environment=environment, runner_dir=runner)
        script = workstation_script(spec, version=__version__)
        # Kept beside the bundle, so the job page can show the script that ran.
        (bundle_dir / rc.JOB_SCRIPT).write_bytes(script.encode("utf-8"))
        archive = pack_stage_in({
            BUNDLE_FILE: ((bundle_dir / BUNDLE_FILE).read_bytes(), 0o644),
            **script_stage_in(bundle, bundle_dir),
            rc.JOB_SCRIPT: (script.encode(), 0o755),
            rc.WS_HELPER: (ws_helper().encode(), 0o755)})
        directory = self._dir(bundle.job_id)
        steps = ((rc.mkdir(directory), None), (rc.untar_into(directory), archive),
                 (self._helper(bundle.job_id, "start"), None))
        for command, data in steps:
            result = self._run(command, agent=agent, input=data)
            if result.exit_status == 0:
                continue
            what = f"{' '.join(command[:2])} failed on {remote.host} (exit {result.exit_status})"
            if result.exit_status in _MAY_HAVE_STARTED:
                # The command may have taken effect (a lost channel), the job may still start
                # (it did not record itself within 10 s), or an earlier attempt started it. The
                # next pass adopts it through find_submission, and the helper's start-once rule
                # keeps it from running twice.
                raise EngineUnavailable(f"{what}: {result.stderr.strip() or 'no message'}; "
                                        "the workbench checks at its next pass whether the job "
                                        "started")
            raise SubmissionFailed(f"{what}: {result.stderr.strip()}")
        now = self._clock()
        with self._lock:
            self._tracked[bundle.job_id] = agent
            self._seen[bundle.job_id] = _Seen("submitted", "")
            self._confirmed[bundle.job_id] = now
        self.gate.nudge()
        return Submission(job_id=bundle.job_id, handle=f"ws:{bundle.job_id}",
                          remote_folder=directory)

    def _check(self, job_id: str, agent: bool) -> _Seen:
        result = self._run(self._helper(job_id, "status"), agent=agent)
        host = self.config.remote.host
        if result.exit_status == NO_EXIT_STATUS:
            raise EngineUnavailable(f"the connection to {host} broke while job {job_id} was "
                                    "checked")
        if result.exit_status != 0:
            if any(t in result.stderr for t in _NO_FOLDER):
                return _Seen("missing", "")
            raise EngineUnavailable(f"the job helper failed on {host}: "
                                    f"{result.stderr.strip()}")
        word, _, value = result.text.strip().partition(" ")
        if word not in ("running", "exited", "cancelled", "vanished"):
            raise EngineUnavailable(f"the job helper on {host} answered {result.text.strip()!r}")
        return _Seen(word, value)

    def _refresh(self) -> None:
        remote = self.config.remote
        self.gate.set_limits(remote.poll_seconds, remote.max_poll_seconds)
        now = self._clock()
        fresh_for = timedelta(seconds=self.gate.min_seconds)
        with self._lock:
            tracked = {j: a for j, a in self._tracked.items()
                       if self._seen.get(j, _Seen("", "")).word not in _FINAL_WORDS}
            # The helper's answer to start confirms a new job until the minimum interval passes.
            stale = [j for j in tracked if self._seen.get(j, _Seen("", "")).word != "submitted"
                     or now - self._confirmed.get(j, now) >= fresh_for]
        if not stale or not self.gate.begin_if_due():
            return
        seen: dict[str, _Seen] = {}
        try:
            for job_id in sorted(tracked):
                seen[job_id] = self._check(job_id, tracked[job_id])
        except EngineUnavailable as exc:
            with self._lock:
                self._poll_error = str(exc)
            # A failed poll learned nothing: the next one is due after the minimum interval.
            self.gate.finished(changed=True)
            self.hub.record_check(self.name, now, self.gate.next_at_for())
            return
        with self._lock:
            changed = any(self._seen.get(j) != s for j, s in seen.items())
            self._seen.update(seen)
            for job_id in seen:
                self._confirmed[job_id] = now
            self._poll_error = None
        self.gate.finished(changed)
        self.hub.record_check(self.name, now, self.gate.next_at_for())

    def status(self, submission: Submission) -> ExecutionState:
        self._remember(submission)
        self._agent(submission.job_id)
        self._refresh()
        with self._lock:
            error = self._poll_error
            seen = self._seen.get(submission.job_id)
        final = seen is not None and seen.word in _FINAL_WORDS
        if (error is not None and not final) or seen is None:
            self.last_error = error or "The workbench has not checked this job yet."
            self.last_error_scope = "target" if error else "job"
            return ExecutionState.UNKNOWN
        self.last_error, self.last_error_scope = None, "target"
        if seen.word in ("running", "submitted"):
            return ExecutionState.RUNNING
        if seen.word == "cancelled":
            return ExecutionState.CANCELLED
        if seen.word == "missing":
            return ExecutionState.GONE
        if seen.word == "exited" and seen.value in ("0", "2"):
            return ExecutionState.COMPLETED
        return ExecutionState.FAILED

    def failure(self, submission: Submission) -> TargetFailure | None:
        with self._lock:
            seen = self._seen.get(submission.job_id)
        host = self.config.remote.host
        if seen is None:
            return None
        if seen.word == "vanished":
            return TargetFailure(
                "remote_process_vanished",
                f"The job's process on {host} stopped without recording an exit code, for "
                "example because the workstation restarted. Re-run the job.")
        if seen.word == "missing":
            return TargetFailure("remote_record_missing",
                                 f"The job's folder on {host} no longer exists. Re-run the job.")
        if seen.word == "exited" and seen.value not in ("0", "2"):
            found = environment_failure(seen.value, self._bundle_dir_of(submission.job_id))
            if found is not None:
                return TargetFailure(*found)
            return TargetFailure(
                "engine_crashed",
                f"The engine on {host} exited with code {seen.value} without a result. Its "
                "output is in qcw-state/job.log in the job folder.")
        return None

    def confirmed_at(self, submission: Submission) -> datetime | None:
        """The time of the poll (or the submission) that produced the current answer."""
        with self._lock:
            return self._confirmed.get(submission.job_id)

    def find_submission(self, job_id: str) -> Submission | None:
        """Find a job that a crash left unrecorded: its folder holds the process ID the job
        recorded when it started. A workstation never holds a job for a later start, so the
        begin time is always None."""
        agent = self._agent(job_id)
        state = self._remote_state(job_id, agent)
        if state is None or "pid" not in state:
            return None
        return Submission(job_id=job_id, handle=f"ws:{job_id}", remote_folder=self._dir(job_id))

    def cancel(self, submission: Submission, actor: str | None = None) -> None:
        """Run the helper's cancel. A job that has already finished stays finished, and a job
        whose folder is gone has nothing left to stop, so both succeed."""
        self._remember(submission)
        result = self._run(self._helper(submission.job_id, "cancel"),
                           agent=self._agent(submission.job_id) or agent_labelled(actor))
        if result.exit_status != 0 and not any(t in result.stderr for t in _NO_FOLDER):
            raise EngineUnavailable(f"cancel failed on {self.config.remote.host} (exit "
                                    f"{result.exit_status}): {result.stderr.strip()}")
        self.gate.nudge()

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        """Copy output/ and qcw-state/ back. A transport failure raises EngineUnavailable; a
        folder that is missing or holds something the workbench does not copy raises
        SubmissionFailed."""
        bundle_dir = Path(bundle_dir)
        self._remember(submission)
        if not self._read_folder(submission.job_id, self._agent(submission.job_id), bundle_dir):
            raise SubmissionFailed(f"the job folder {self._dir(submission.job_id)} on "
                                   f"{self.config.remote.host} could not be read")
        self._write_stub_result(bundle_dir)

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 120.0
                          ) -> ExecutionState:
        submission = self.submit(bundle_dir)
        while (state := self.status(submission)) in (ExecutionState.RUNNING,
                                                      ExecutionState.UNKNOWN):
            time.sleep(max(poll_seconds, self.min_poll_seconds))
        if state not in (ExecutionState.GONE, ExecutionState.CANCELLED):
            self.stage_out(submission, bundle_dir)
        return state
