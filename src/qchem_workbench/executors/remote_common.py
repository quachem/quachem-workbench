"""What the Slurm and the workstation executors share: reading a job's folder on the remote
host, reading a running job's progress, and telling whether a job carries an actor label.

A copy of the folder is streamed to a file on disk and checked member by member, so its size
is bounded by the target's max_output_mb setting rather than by memory. It has no limit on its
total time: it stops only when no data arrives for TRANSFER_IDLE_SECONDS. A copy that the
connection cuts off, or that stalls, raises EngineUnavailable, so the job manager retries it on a
later pass and never fails the job for it. A folder that is not there returns False. An archive
that is refused (larger than the limit, or holding a link, a device file or an unsafe name)
raises SubmissionFailed with a plain reason, and the same job's folder is not copied again until
a per-job PollGate allows it, so a refused archive is not downloaded on every pass.
"""

import logging
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ..core.bundle import INPUTS_DIR, OUTPUT_DIR, RESULT_FILE, JobBundle
from ..core.prepare import PREPARE_DIR
from ..core.progress import MAX_READ_BYTES, parse_progress
from ..core.qmmm_job import QMMM_DIR
from ..remote import commands as rc
from ..remote.automation import guard_outdated_message
from ..remote.polling import PollGate
from ..remote.session import OutputTooLarge
from ..remote.transfer import StageOutRefused, read_state, unpack_stage_out
from .base import EngineUnavailable, ProgressRead, Submission, SubmissionFailed, agent_labelled
from .stub import write_stub_result

# Provisional: an upload, or a copy of a job's output, stops when no data moves for this long.
# Neither has a limit on its total time.
TRANSFER_IDLE_SECONDS = 120.0
log = logging.getLogger("qchem_workbench.remote")
# An exec channel that closed without an exit status: the connection broke during the command.
NO_EXIT_STATUS = 255
# qcw-remote-guard's exit status for a command it refuses, and the start of its message.
GUARD_REFUSED_STATUS = 126
GUARD_REFUSED = "qcw-remote-guard: refused"
# Provisional: after an automation host's guard refuses the progress read or the sacct that lists
# job steps, how long that command is not sent there again while only that host is open, in case
# the guard is reinstalled.
GUARD_RETRY = timedelta(hours=1)


def script_stage_in(bundle: JobBundle, bundle_dir: Path) -> dict[str, tuple[bytes, int]]:
    """A script job's files for the upload, by their path in the job folder (script/, inputs/
    and structure/), each with mode 0644; empty for a preset job. The inputs are read from the
    bundle folder and checked against the SHA-256 recorded at submission, so a changed or
    missing input fails the submission."""
    inputs = {}
    if bundle.qmmm is not None:
        # A QM/MM job's system and topology, read from the bundle's qmmm folder.
        for item in bundle.qmmm.recorded_files():
            path = Path(bundle_dir) / QMMM_DIR / item.name
            if path.is_file():
                inputs[item.name] = path.read_bytes()
    elif bundle.prepare is not None:
        path = Path(bundle_dir) / PREPARE_DIR / bundle.prepare.structure.name
        if path.is_file():
            inputs[bundle.prepare.structure.name] = path.read_bytes()
    elif bundle.script is None:
        return {}
    else:
        for item in bundle.script.inputs:
            path = Path(bundle_dir) / INPUTS_DIR / item.name
            if path.is_file():
                inputs[item.name] = path.read_bytes()
    try:
        files = bundle.files(inputs)
    except ValueError as exc:
        raise SubmissionFailed(str(exc)) from exc
    return {name: (data, 0o644) for name, data in files.items()}


class RemoteJobFolders:
    """A mixin for executors that have `name`, `hub`, `config`, `_bundle_dir_of` and `_dir`."""

    def _root_of(self, job_id: str) -> str:
        """The remote root a job was put under: the one its recorded folder names, or the
        target's current root for a job seen without a recorded folder."""
        return self.__dict__.get("_recorded_roots", {}).get(job_id,
                                                              self.config.remote.remote_root)

    def _remember(self, submission: Submission) -> None:
        """Keep the root of the folder the job manager recorded for this job."""
        folder = submission.remote_folder
        suffix = f"/jobs/{submission.job_id}"
        if folder and folder.endswith(suffix):
            self.__dict__.setdefault("_recorded_roots", {})[submission.job_id] = (
                folder[:-len(suffix)])

    def _actor_is_agent(self, job_id: str) -> bool:
        try:
            return agent_labelled(JobBundle.read(self._bundle_dir_of(job_id)).actor)
        except FileNotFoundError:
            return True  # without its bundle, treat the job as an agent's: interactive only

    def _run(self, command, *, agent: bool, input: bytes | None = None,
             timeout: float | None = None):
        """Run command; with input, send it as an upload that fails only when the host accepts
        no bytes for TRANSFER_IDLE_SECONDS."""
        if input is not None:
            return self.hub.upload(self.name, command, input, agent=agent,
                                   idle_seconds=TRANSFER_IDLE_SECONDS)
        return self.hub.run(self.name, command, agent=agent, timeout=timeout)

    def _refusal(self, job_id: str) -> tuple[PollGate, str] | None:
        return self.__dict__.setdefault("_refusals", {}).get(job_id)

    def _refuse(self, job_id: str, message: str) -> SubmissionFailed:
        """Record a refused archive; the job's folder is copied again only when its PollGate
        allows (the target's poll interval, doubling up to its maximum)."""
        refusals = self.__dict__.setdefault("_refusals", {})
        remote = self.config.remote
        gate = refusals.get(job_id, (None, ""))[0] or PollGate(
            remote.poll_seconds, remote.max_poll_seconds, self._clock)
        gate.started()
        gate.finished(changed=False)
        refusals[job_id] = (gate, message)
        return SubmissionFailed(message)

    def _read_folder(self, job_id: str, agent: bool, into: Path) -> bool:
        """Copy the job folder's output/ and qcw-state/ into `into`. Returns False when the
        folder is not there. A connection that breaks during the copy, or a copy that stalls or
        is cut off, raises EngineUnavailable, so the caller tries again later."""
        remote = self.config.remote
        host = remote.host
        refused = self._refusal(job_id)
        if refused is not None and not refused[0].due():
            raise SubmissionFailed(f"{refused[1]} The workbench tries again after "
                                   f"{refused[0].next_at:%Y-%m-%d %H:%M} UTC.")
        limit = remote.max_output_mb * 2**20
        into = Path(into)
        into.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(prefix=".qcw-copy-", suffix=".tar", dir=into)
        archive = Path(name)
        try:
            with os.fdopen(handle, "wb") as sink:
                try:
                    result = self.hub.stream(self.name, rc.tar_out(self._dir(job_id)), sink,
                                             agent=agent, idle_seconds=TRANSFER_IDLE_SECONDS,
                                             max_bytes=limit)
                except OutputTooLarge:
                    raise self._refuse(job_id, (
                        f"The output of job {job_id} on {host} is larger than "
                        f"{remote.max_output_mb} MB, the limit that max_output_mb sets in the "
                        f"settings of target {self.name}. Raise that limit, or copy the job "
                        f"folder {self._dir(job_id)} yourself.")) from None
            if result.exit_status == NO_EXIT_STATUS:
                raise EngineUnavailable(f"the copy of job {job_id}'s folder from {host} was cut "
                                        "off; the workbench tries again on its next check")
            if result.exit_status not in (0, 2) or archive.stat().st_size == 0:
                return False
            try:
                unpack_stage_out(archive, into, max_bytes=limit)
            except StageOutRefused as exc:
                if result.exit_status == 0:
                    raise self._refuse(job_id, (
                        f"The workbench did not copy the output of job {job_id} from {host}, "
                        f"because {exc}.")) from None
                raise EngineUnavailable(f"the copy of job {job_id}'s folder from {host} was "
                                        f"incomplete ({exc}); the workbench tries again") from None
        finally:
            archive.unlink(missing_ok=True)
        self.__dict__.setdefault("_refusals", {}).pop(job_id, None)
        return True

    def read_progress(self, submission: Submission, bundle_dir: Path,
                      offset: int) -> ProgressRead:
        """The progress records the job added after byte `offset` of its remote
        output/progress.jsonl, read with one `tail -c` over the open connection (docs/decisions.md,
        "Live progress of running jobs"). It reads only once per status poll of the target: when
        no poll has confirmed the job since the last read, it sends nothing and returns no
        records, so progress never adds polling to the target's own schedule. A file that is not
        there yet gives no records; a connection that breaks raises EngineUnavailable, and the
        manager keeps the last progress."""
        job_id = submission.job_id
        self._remember(submission)
        polled = self.confirmed_at(submission)
        reads = self.__dict__.setdefault("_progress_read_at", {})
        if polled is None or reads.get(job_id) == polled:
            return ProgressRead((), offset)
        if self._guard_refuses(rc.PROGRESS_READ_GUARD):
            return ProgressRead((), offset)  # the automation host's guard refuses the read
        result = self._run(rc.tail_progress(self._dir(job_id), offset),
                           agent=self._actor_is_agent(job_id))
        if result.exit_status == NO_EXIT_STATUS:
            raise EngineUnavailable(f"the connection to {self.config.remote.host} broke while "
                                    f"the progress of job {job_id} was read")
        reads[job_id] = polled
        if self._refused_by_guard(result, rc.PROGRESS_READ_GUARD):
            return ProgressRead((), offset)
        if result.exit_status != 0:
            return ProgressRead((), offset)  # no progress file yet
        records, end = parse_progress(result.stdout[:MAX_READ_BYTES], offset)
        return ProgressRead(tuple(records), end)

    def _guard_refuses(self, needs: int) -> bool:
        """Whether the automation host's guard refused, within GUARD_RETRY, a command that guard
        version `needs` first allows, while only that host is open. Such a command is not sent
        there again until then, in case the guard is reinstalled."""
        refused_at = self.__dict__.get("_guard_refused_at", {}).get(needs)
        return (refused_at is not None and not self.hub.interactive_open(self.name)
                and self._clock() - refused_at < GUARD_RETRY)

    def _refused_by_guard(self, result, needs: int) -> bool:
        """Whether the automation host's guard refused the command of `result`, which guard
        version `needs` first allows. The target then shows the outdated guard
        (TargetOut.automation_guard), and the log says so once per target and version, not on
        every poll. A command allowed there clears what an older refusal recorded."""
        refused_at = self.__dict__.setdefault("_guard_refused_at", {})
        if (result.via == "automation" and result.exit_status == GUARD_REFUSED_STATUS
                and GUARD_REFUSED in result.stderr):
            if self.hub.record_guard_refusal(self.name, needs):
                auto = self.config.remote.automation
                log.warning("%s", guard_outdated_message(
                    self.name, auto.host, self.hub.guard_installed_version(self.name)))
            refused_at[needs] = self._clock()
            return True
        if result.via == "automation":
            refused_at.pop(needs, None)
            self.hub.record_guard_allowed(self.name, needs)
        return False

    def _remote_state(self, job_id: str, agent: bool) -> dict[str, str] | None:
        """The job folder's qcw-state/ files, or None when the folder does not exist."""
        with tempfile.TemporaryDirectory() as scratch:
            try:
                if not self._read_folder(job_id, agent, Path(scratch)):
                    return None
            except SubmissionFailed as exc:
                raise EngineUnavailable(str(exc)) from None
            return read_state(Path(scratch))

    def _write_stub_result(self, bundle_dir: Path) -> None:
        """For a target with engine = "stub", whose job script only sleeps: write the stand-in
        result once the copied state shows that the script finished."""
        if self.config.engine != "stub":
            return
        out = bundle_dir / OUTPUT_DIR / RESULT_FILE
        state = read_state(bundle_dir)
        if out.exists() or state.get("exit_code") != "0":
            return
        try:
            started = datetime.fromisoformat(state["started_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            started = datetime.now(UTC)
        write_stub_result(bundle_dir, started)
