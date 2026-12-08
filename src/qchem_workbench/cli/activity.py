"""The activity lines that qcw start prints, and what its Ctrl+C does.

The lines come from the service's event stream (GET /events), the same live updates the
interface receives. Each job event carries the whole job (JobOut), so a line is printed for each
change between the job as last seen and the job in the event: a new job, a new entry in its
state history, or a change of its approval. A job not seen before prints only the changes made
since following began. Each "progress" event prints the job's stage or optimisation step, with
at most one step line per job every PROGRESS_SECONDS. Each line starts with the local time of
the change and names the job; errors give the first line of their reason, and the full detail
goes to the activity log in the data folder (logs/activity.log).
"""

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from typing import Any

from .client import ServiceUnavailable, service_running
from .job_cmds import GPU_UNAVAILABLE_LINE, _EventListener

log = logging.getLogger("qchem_workbench.activity")

OPEN_STATES = ("queued", "submitted", "running")
TERMINAL_STATES = frozenset({"finished", "failed", "cancelled"})
# GET /jobs answers at most this many jobs at once (api/app.py, list_jobs).
JOB_PAGE = 1000
# How long a second Ctrl+C confirms the first one.
CONFIRM_SECONDS = 5.0
# How long the Ctrl+C check waits for the service to list its jobs.
PENDING_WAIT_SECONDS = 3.0
# After the event stream ends, how long a follower waits for the service to answer again before
# it reports the service as stopped.
RECONNECT_SECONDS = 30.0
# The fewest seconds between two optimisation-step lines of one job. The service sends a job's
# latest progress at most once per status check (every 5 seconds); a stage change always
# prints at once.
PROGRESS_SECONDS = 30.0

RUNNING_CONTINUE = ("running jobs continue in their containers and are checked at the next "
                    "start")
# The demonstration target runs its stand-in jobs in a thread of the service (executors/stub.py),
# so they end with it, and the next start records each as failed (StubExecutor.failure).
DEMO_RUNNING_END = ("running jobs on the demonstration target end with the service and are "
                    "recorded as failed at the next start")
PRESS_AGAIN = (f"Press Ctrl+C again within {CONFIRM_SECONDS:g} seconds to stop the service; "
               "otherwise it keeps running.")


def _now() -> datetime:
    return datetime.now(UTC)


def _time(value: Any) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def stamped(at: datetime, text: str, tz: tzinfo | None = None) -> str:
    """One activity line: the local time (or tz's) of the change, then the text."""
    return f"{at.astimezone(tz):%H:%M:%S}  {text}"


def service_line(text: str, *, now: datetime, tz: tzinfo | None = None) -> str:
    return stamped(now, text, tz)


def first_line(text: str | None) -> str:
    """The first non-empty line of a message: what the researcher reads in the terminal."""
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def _finished(job: dict, summary: dict | None) -> str:
    name = job["name"]
    if summary is None:
        return f"{name}: finished; its result could not be read (see qcw jobs result)"
    if summary["status"] == "failed" or job.get("outcome") == "failed":
        failure = summary.get("failure") or {}
        if failure.get("reason") == "gpu_unavailable":
            return f"{name}: {GPU_UNAVAILABLE_LINE}"
        kept = (" The ground-state results are kept." if summary.get("ground_state_kept")
                else "")
        what = "script" if job.get("kind") == "script" else "calculation"
        return f"{name}: the {what} failed: {first_line(failure.get('message'))}{kept}"
    text = f"{name}: finished"
    if summary.get("energy_hartree") is not None:
        text += f", E = {summary['energy_hartree']:.10f} hartree"
    if summary.get("is_minimum") is False:
        text += ", NOT A MINIMUM"
        count = summary.get("imaginary_count") or 0
        if count:
            text += f": {count} imaginary frequenc{'y' if count == 1 else 'ies'}"
    if summary.get("stand_in"):
        text += ", STAND-IN VALUES from the stub engine (no calculation was run)"
    return text


def job_lines(previous: dict | None, job: dict, *, since: datetime, now: datetime,
              summary: dict | None = None, tz: tzinfo | None = None) -> list[str]:
    """The lines for one job event. previous is the job as last seen, or None; since is when
    following began; summary is the result summary of a job that has just finished."""
    name, out = job["name"], []
    if previous is None:
        created = _time(job["created_at"])
        if created >= since:
            what = (f"script {job['script']['name']}" if job.get("kind") == "script"
                    else f"{job['task']}, {job['method']}/{job['basis']}")
            text = f"{name}: submitted ({what}) to target {job['target']}"
            if job.get("not_before") and _time(job["not_before"]) > now:
                text += (f", scheduled to start at "
                         f"{_time(job['not_before']).astimezone(tz):%Y-%m-%d %H:%M}")
            out.append(stamped(created, text, tz))
            if job["approval"] == "pending":
                reasons = "; ".join([*(job.get("submission_reasons") or []),
                                     *(job.get("approval_reasons") or [])])
                out.append(stamped(created, f"{name}: waits for your approval in the workbench "
                                            "window" + (f" ({reasons})" if reasons else ""), tz))
        new = [e for e in job["history"] if _time(e["at"]) >= since]
    else:
        new = job["history"][len(previous["history"]):]
        if previous["approval"] == "pending" and job["approval"] == "approved":
            out.append(stamped(now, f"{name}: approved", tz))
    for entry in new:
        at = _time(entry["at"])
        state = entry["state"]
        if state == "submitted" or (state == "running" and not any(
                e["state"] == "submitted" for e in job["history"])):
            # Started once the target has the job: a container that docker has started, or a
            # stand-in job, which can finish before a scheduler pass sees it running.
            out.append(stamped(at, f"{name}: started on target {job['target']}", tz))
        elif state == "finished":
            out.append(stamped(at, _finished(job, summary), tz))
        elif state == "failed":
            reason = first_line((job.get("failure") or {}).get("message"))
            out.append(stamped(at, f"{name}: failed" + (f": {reason}" if reason else ""), tz))
        elif state == "cancelled":
            text = ("rejected, so it was cancelled" if job["approval"] == "rejected"
                    else "cancelled")
            out.append(stamped(at, f"{name}: {text}", tz))
        # queued prints nothing: the submission line says it.
    return out


def target_lines(previous: dict | None, target: dict, *, now: datetime,
                 tz: tzinfo | None = None) -> list[str]:
    """The line for a target event: connected, cannot be reached, dropped or reconnected."""
    before = previous.get("available") if previous else None
    after = target["available"]
    name = f"target {target['name']}"
    reason = first_line(target.get("unavailable_reason")) or "no reason was given"
    if after is True and before is None:
        return [stamped(now, f"{name}: connected", tz)]
    if after is True and before is False:
        return [stamped(now, f"{name}: reconnected", tz)]
    if after is False and before is True:
        return [stamped(now, f"{name}: connection dropped: {reason}", tz)]
    if after is False and before is None:
        return [stamped(now, f"{name}: cannot be reached: {reason}", tz)]
    return []


@dataclass(frozen=True)
class Pending:
    """Jobs that a stop affects: running (handed to the target or running), queued (waiting
    to start, including those that wait for approval) and scheduled (a start time later than
    now). demo_running counts the running jobs, among running, that run on the demonstration
    target, which a stop ends."""

    running: int
    queued: int
    scheduled: int
    demo_running: int = 0

    @property
    def any(self) -> bool:
        return bool(self.running or self.queued or self.scheduled)


def pending_jobs(jobs: list[dict], now: datetime,
                 demo_targets: frozenset[str] = frozenset()) -> Pending:
    """Count jobs (GET /jobs items) for a stop; demo_targets names the demonstration targets."""
    active = [j for j in jobs if j["state"] in ("submitted", "running")]
    queued = [j for j in jobs if j["state"] == "queued"]
    scheduled = sum(bool(j.get("not_before")) and _time(j["not_before"]) > now for j in queued)
    return Pending(running=len(active), queued=len(queued) - scheduled, scheduled=scheduled,
                   demo_running=sum(j.get("target") in demo_targets for j in active))


def demo_target_names(targets: list[dict]) -> frozenset[str]:
    """The names of the demonstration targets among GET /targets' items."""
    return frozenset(t["name"] for t in targets if t["config"]["kind"] == "stub")


def fetch_stop_pending(client) -> Pending:
    """The service's pending jobs, with the running ones on the demonstration target counted."""
    return pending_jobs(open_jobs(client), _now(), demo_target_names(client.get("/targets")))


def _counted(n: int, state: str) -> str:
    return f"{n} job is {state}" if n == 1 else f"{n} jobs are {state}"


def stop_notice(pending: Pending) -> str | None:
    """What stopping the service now does to the pending jobs, with the second Ctrl+C that
    confirms it, or None when there are none."""
    effect = stop_effect(pending)
    return None if effect is None else f"{effect} {PRESS_AGAIN}"


def stop_effect(pending: Pending) -> str | None:
    """What stopping the service now does to the pending jobs, or None when there are none.
    qcw service stop and restart print it before they stop the service, and qcw start and
    qcw open print it before they offer to restart a service that runs other code."""
    if not pending.any:
        return None
    counts = [_counted(n, state) for n, state in ((pending.running, "running"),
                                                  (pending.queued, "queued"),
                                                  (pending.scheduled, "scheduled")) if n]
    listed = counts[0] if len(counts) == 1 else ", ".join(counts[:-1]) + " and " + counts[-1]
    consequences = [RUNNING_CONTINUE] if pending.running > pending.demo_running else []
    if pending.demo_running:
        consequences.append(DEMO_RUNNING_END)
    waiting = [state for n, state in ((pending.queued, "queued"),
                                      (pending.scheduled, "scheduled")) if n]
    if waiting:
        consequences.append(f"{' and '.join(waiting)} jobs wait until the next start")
    said = (consequences[0] if len(consequences) == 1
            else ", ".join(consequences[:-1]) + ", and " + consequences[-1])
    return f"{listed}. If the service stops now, {said}."


def unknown_stop_effect(reason: str) -> str:
    """What a stop does when the service cannot list its jobs, so the counts are unknown."""
    return (f"The workbench service could not list its jobs ({reason}). If it stops now, "
            f"{RUNNING_CONTINUE}, {DEMO_RUNNING_END}, and queued and scheduled jobs wait until "
            "the next start.")


def unknown_stop_notice(reason: str) -> str:
    return f"{unknown_stop_effect(reason)} {PRESS_AGAIN}"


class StopGuard:
    """What Ctrl+C does in qcw start.

    With no job queued, scheduled or running, the first Ctrl+C stops the service. Otherwise it
    prints what a stop does to those jobs (running jobs continue in their containers and are
    checked at the next start; running jobs on the demonstration target end with the service;
    queued and scheduled jobs wait until the next start), and a
    second Ctrl+C within CONFIRM_SECONDS stops the service. A second Ctrl+C is the
    confirmation, rather than a typed answer, for three reasons: the researcher's hand is
    already on the key; a Ctrl+C works the same in both of the command line's modes
    (cli/interaction.py), and reading the terminal while the service prints its activity would
    mix the two; and a stop never cancels a job, so a light confirmation is enough. When the
    jobs cannot be listed, the guard says so and asks for the second Ctrl+C too, because it
    cannot rule out pending jobs.

    on_sigint is what the service's Ctrl+C handler calls (service/host.py, _Server). It runs in
    the signal handler, so it hands the check to a thread and returns at once. Until the guard
    is armed (the service answers), and once a stop has been requested, it returns False and
    the service's own handler acts: it stops the service at once, or, for a Ctrl+C during the
    stop, stops waiting for open connections."""

    def __init__(self, pending: Callable[[], Pending], stop: Callable[[], None],
                 echo: Callable[[str], None], *, clock: Callable[[], float] = time.monotonic,
                 now: Callable[[], datetime] = _now, tz: tzinfo | None = None,
                 window: float = CONFIRM_SECONDS):
        self._pending, self._stop_service, self._echo = pending, stop, echo
        self._clock, self._now, self._tz, self._window = clock, now, tz, window
        self._lock = threading.Lock()
        self._warned_at: float | None = None
        self.stop_requested = False
        self.armed = False

    def on_sigint(self) -> bool:
        if not self.armed or self.stop_requested:
            return False
        threading.Thread(target=self.interrupt, daemon=True, name="qcw-ctrl-c").start()
        return True

    def interrupt(self) -> None:
        with self._lock:
            if self.stop_requested:
                return
            now = self._clock()
            if self._warned_at is not None and now - self._warned_at <= self._window:
                self._request_stop()
                return
            try:
                notice = stop_notice(self._pending())
            except Exception as exc:
                log.warning("the pending jobs could not be listed for the stop", exc_info=True)
                notice = unknown_stop_notice(first_line(str(exc)) or type(exc).__name__)
            if notice is None:
                self._request_stop()
                return
            self._echo(stamped(self._now(), notice, self._tz))
            self._warned_at = now

    def _request_stop(self) -> None:
        self.stop_requested = True
        self._echo(stamped(self._now(), "stopping the workbench service", self._tz))
        self._stop_service()


def open_jobs(client) -> list[dict]:
    """Every queued, submitted or running job, a page at a time."""
    jobs: list[dict] = []
    while True:
        page = client.get("/jobs", state=list(OPEN_STATES), limit=JOB_PAGE, offset=len(jobs))
        jobs.extend(page["items"])
        if not page["items"] or len(jobs) >= page["total"]:
            return jobs


class Follower:
    """Turns the service's events into activity lines, remembering each open job and each
    target as last seen."""

    def __init__(self, client, echo: Callable[[str], None], *, since: datetime | None = None,
                 now: Callable[[], datetime] = _now, tz: tzinfo | None = None):
        self.client, self.echo, self._now, self.tz = client, echo, now, tz
        self.since = since if since is not None else now()
        self.jobs: dict[str, dict] = {}
        self.ended: set[str] = set()  # jobs that ended while followed; their events are old
        self.targets: dict[str, dict] = {}
        # Per job: when its last optimisation-step line was printed.
        self._step_shown: dict[str, datetime] = {}

    def seed(self) -> None:
        """Read the targets and the open jobs, without printing, so that the next events print
        only what changes."""
        self.targets = {t["name"]: t for t in self.client.get("/targets")}
        self.jobs = {j["job_id"]: j for j in open_jobs(self.client)}

    def handle(self, kind: str, data: dict) -> None:
        try:
            if kind == "job":
                self._job(data)
            elif kind == "progress":
                self._progress(data)
            elif kind == "target":
                for line in target_lines(self.targets.get(data["name"]), data,
                                         now=self._now(), tz=self.tz):
                    self.echo(line)
                self.targets[data["name"]] = data
            elif kind == "resync":  # events were missed: read the current state again
                self.seed()
        except Exception as exc:
            log.exception("the %s event could not be shown: %r", kind, data)
            self.echo(stamped(self._now(), f"an update could not be shown "
                                           f"({type(exc).__name__}: {first_line(str(exc))}); "
                                           "see logs/activity.log", self.tz))

    def _job(self, job: dict) -> None:
        job_id = job["job_id"]
        if job_id in self.ended:
            return
        previous = self.jobs.get(job_id)
        if previous is not None and len(job["history"]) < len(previous["history"]):
            return  # an event older than the job in hand
        summary = None
        if job["state"] == "finished" and (previous is None or previous["state"] != "finished"):
            summary = self._summary(job_id)
        for line in job_lines(previous, job, since=self.since, now=self._now(),
                              summary=summary, tz=self.tz):
            self.echo(line)
        if job["state"] in TERMINAL_STATES:
            self.jobs.pop(job_id, None)
            self._step_shown.pop(job_id, None)
            self.ended.add(job_id)
        else:
            self.jobs[job_id] = job

    def _progress(self, data: dict) -> None:
        """One line per progress event of a job being followed. A record without a step is a
        stage line and always prints; optimisation-step lines, and a script's messages, print
        at most once every PROGRESS_SECONDS, counted from the last such line only."""
        job = self.jobs.get(data["job_id"])
        if job is None:
            return  # a job that has ended, or one this follower has not seen yet
        progress, now = data["progress"], self._now()
        if progress.get("step") is not None or progress.get("message") is not None:
            last = self._step_shown.get(job["job_id"])
            if last is not None and (now - last).total_seconds() < PROGRESS_SECONDS:
                return
            self._step_shown[job["job_id"]] = now
        self.echo(stamped(_time(progress["at"]), f"{job['name']}: {progress['summary']}",
                          self.tz))

    def _summary(self, job_id: str) -> dict | None:
        try:
            return self.client.get(f"/jobs/{job_id}/result")["summary"]
        except Exception:
            log.exception("the result of job %s could not be read", job_id)
            return None


def _back(client, seconds: float) -> bool:
    """After the event stream ended: whether the service answers again within seconds. False
    as soon as no service holds the data folder."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if client.home is not None and not service_running(client.home):
            time.sleep(0.5)  # a restart releases the lock for a moment
            if not service_running(client.home):
                return False
        try:
            client.reconnect()
            return True
        except ServiceUnavailable:
            time.sleep(1.0)
    return False


def follow_activity(client, echo: Callable[[str], None], *,
                    stop: threading.Event | None = None, announce_stop: bool = False,
                    tz: tzinfo | None = None) -> None:
    """Print the service's activity until stop is set or, with announce_stop, until the
    service stops, which it then reports. Without announce_stop (the service runs in this
    process) a broken stream is opened again until stop is set."""
    stop = stop if stop is not None else threading.Event()
    follower = Follower(client, echo, tz=tz)
    while not stop.is_set():
        listener = _EventListener(client)
        listener.start()
        try:
            while not listener.opened.wait(0.1):
                if listener.done.is_set() or stop.is_set():
                    break
            if listener.opened.is_set():
                # The stream is open before the state is read, so no change falls between.
                try:
                    follower.seed()
                except Exception:
                    log.exception("the targets and open jobs could not be read")
                while not stop.is_set():
                    try:
                        kind, data = listener.messages.get(timeout=0.25)
                    except queue.Empty:
                        if listener.done.is_set() and listener.messages.empty():
                            break
                        continue
                    follower.handle(kind, data)
        finally:
            listener.close()
        if stop.is_set():
            return
        log.info("the event stream ended")
        if announce_stop:
            if not _back(client, RECONNECT_SECONDS):
                echo(service_line("the workbench service has stopped", now=_now(), tz=tz))
                return
        else:
            stop.wait(1.0)
