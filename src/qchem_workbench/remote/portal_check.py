"""`qcw portal check`: does the workbench work with this Open OnDemand portal? It goes through
every step that a job needs, with a small file of its own that it deletes, and submits no job:
sbatch --test-only makes Slurm check a job script and discard it."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass

from .portal_session import FOLDER, PortalSession
from .session import CommandTimedOut, SessionClosed

COMMAND_SECONDS = 60.0
FILE_BYTES = 300_000  # larger than one line, one web socket message and one pipe buffer
_SCRIPT = b"#!/bin/bash\n#SBATCH --ntasks=1 --time=1\ntrue\n"


@dataclass(frozen=True)
class Step:
    name: str
    passed: bool
    note: str = ""


@dataclass(frozen=True)
class PortalCheck:
    version: str | None
    known_version: bool
    steps: tuple[Step, ...]

    @property
    def passed(self) -> bool:
        return all(step.passed for step in self.steps)


async def check_portal(session: PortalSession, *,
                       on_step: Callable[[Step], None] = lambda step: None) -> PortalCheck:
    steps: list[Step] = []

    def done(name: str, passed: bool, note: str = "") -> bool:
        steps.append(Step(name, passed, note))
        on_step(steps[-1])
        return passed

    try:
        await session.open("cli")
        if done("sign-in and terminal", session.state == "open", session.last_error or ""):
            await _use(session, done)
    finally:
        await session.close()
    return PortalCheck(session.browser.version, session.browser.known_version, tuple(steps))


async def _use(session: PortalSession, done: Callable[..., bool]) -> None:
    async def attempt(name: str, command: str, input: bytes | None, good) -> None:
        try:
            result = await session.run(command, input=input, timeout=COMMAND_SECONDS)
        except (SessionClosed, CommandTimedOut) as exc:
            done(name, False, str(exc))
            return
        done(name, good(result), result.stderr.strip()[-500:])

    await attempt("a command, its error text and its exit status",
                  "printf out; printf error >&2; exit 3", None,
                  lambda r: (r.stdout, r.stderr, r.exit_status) == (b"out", "error", 3))
    data = secrets.token_bytes(FILE_BYTES)
    await attempt("a file sent and copied back unchanged",
                  f"cat > ~/{FOLDER}/check && cat ~/{FOLDER}/check; rm -f ~/{FOLDER}/check", data,
                  lambda r: r.stdout == data)
    # A cluster may refuse a job without an account or a partition; either answer is Slurm's.
    await attempt("Slurm answers", "command -v sbatch squeue && sbatch --test-only", _SCRIPT,
                  lambda r: r.stdout.count(b"\n") >= 2)
