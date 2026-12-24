"""The command log as text: one canonical command per line, which a person can read and the
editor can replay. Each line keeps how it was made (typed, hotkey, mouse or script), the API
route and the actor label as a trailing comment, and a line whose result came from RDKit or the
symmetry code also records the resulting content hash."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from .errors import ReplayError
from .parsing import strip_comment
from .session import LogEntry, Route, Session
from .state import EditorState, active_structure, scene_atoms

LOG_HEADER = "# qcw editor log 1"
# A replay's work is bounded by the atoms its lines act on: each line counts the atoms of every
# structure in the scene, and a log whose lines would count more than this is refused, so one replay
# holds its session for at most a few minutes (docs/decisions.md, "Editor limits").
MAX_REPLAY_ATOM_LINES = 10_000_000
# The commands whose cost is the force field, RDKit or the symmetry search, not the editor's own
# arithmetic. A replayed line of one of them counts for CHEMISTRY_WEIGHT atom-lines for each atom
# of the active structure, up to CHEMISTRY_ATOM_CAP atoms (the clean-up's own limit), because
# on the development machine the slowest, a named symmetrize that widens its tolerance to 1 bohr,
# took 4.2 s for 294 atoms (14 ms for each atom) against 3.9 microseconds for each atom of an
# ordinary line (docs/decisions.md, "Editor limits"). tests/unit/editor checks
# that every command that records a chemistry result is listed here.
HEAVY_COMMANDS = frozenset({"clean", "addh", "symmetrize", "replicate", "pointgroup", "validate",
                            "primitive", "conventional", "slab", "spacegroup", "protonate",
                            "conformers", "ligand"})
CHEMISTRY_WEIGHT = 3600
CHEMISTRY_ATOM_CAP = 500


def _line_cost(session: Session, line: str) -> int:
    """The atom-lines one replayed line counts for."""
    word = line.strip().split(None, 1)[0] if line.strip() else ""
    spec = session.registry.get(word)
    if spec is not None and spec.name in HEAVY_COMMANDS:
        atoms = len(active_structure(session.state).elements)
        return max(1, min(atoms, CHEMISTRY_ATOM_CAP)) * CHEMISTRY_WEIGHT
    return max(1, scene_atoms(session.state))
_START = re.compile(r"^#\s*start\s+(sha256:[0-9a-f]{64})\s*$")
_END = re.compile(r"^#\s*end\s+(sha256:[0-9a-f]{64})\s*$")
_RESULT = re.compile(r"\bresult (sha256:[0-9a-f]{64})")


def _comment(entry: LogEntry) -> str:
    parts = [entry.source]
    if entry.route:
        parts.append(entry.route)
    if entry.chemistry:
        parts.append(f"result {entry.hash}")
    if entry.actor:
        parts.append(f"actor {entry.actor}")
    return " ".join(parts)


def format_log(initial: EditorState, entries) -> str:
    lines = [LOG_HEADER, f"# start {active_structure(initial).content_hash}"]
    lines += [f"{entry.line}  # {_comment(entry)}" for entry in entries]
    # The structure the commands end on, which replay checks.
    final = entries[-1].hash if entries else active_structure(initial).content_hash
    lines.append(f"# end {final}")
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class LogLine:
    line: str
    result: str | None  # the recorded result hash of a chemistry command


@dataclass(frozen=True)
class ParsedLog:
    start_hash: str | None
    end_hash: str | None
    lines: tuple[LogLine, ...]


def parse_log(text: str) -> ParsedLog:
    start, end, lines = None, None, []
    for raw in text.splitlines():
        match = _START.match(raw.strip())
        if match:
            start = match.group(1)
        match = _END.match(raw.strip())
        if match:
            end = match.group(1)
        line = strip_comment(raw)
        if line:
            result = _RESULT.search(raw)
            lines.append(LogLine(line, result.group(1) if result else None))
    return ParsedLog(start, end, tuple(lines))


def replay_log(session: Session, text: str, *, route: Route | None = None,
               actor: str | None = None,
               stop_reason: Callable[[], str | None] = lambda: None) -> int:
    """Runs a log's lines on the session and returns how many ran. It refuses a log that
    started from a structure other than the session's active one, stops at the first line that
    fails, stops when a chemistry command now gives a different structure from the one
    recorded, and reports a final structure that differs from the one the log ends on.
    The lines that ran stay in the session, where undo can take them back. stop_reason is
    asked before each line; when it gives a reason, such as a closed session, the replay stops
    there. A log that would act on more than MAX_REPLAY_ATOM_LINES atom-lines is refused
    before its first line, and a replay whose structure grows past that stops."""
    parsed = parse_log(text)
    actual = active_structure(session.state).content_hash
    if parsed.start_hash is not None and parsed.start_hash != actual:
        raise ReplayError(f"the log starts from {parsed.start_hash}, but this structure is "
                          f"{actual}", ran=0)
    atoms = max(1, scene_atoms(session.state))
    estimate = sum(_line_cost(session, entry.line) for entry in parsed.lines)
    if estimate > MAX_REPLAY_ATOM_LINES:
        raise ReplayError(f"this log has {len(parsed.lines)} lines for a scene of {atoms} "
                          f"atoms, more than one replay runs ({MAX_REPLAY_ATOM_LINES:,} "
                          "atom-lines); clean-up, hydrogen, symmetry and check lines count "
                          f"{CHEMISTRY_WEIGHT:,} times as much; split it into smaller logs",
                          ran=0)
    work = 0
    for number, entry in enumerate(parsed.lines, start=1):
        reason = stop_reason()
        if reason is not None:
            raise ReplayError(f"the replay stopped before line {number}: {reason}",
                              ran=number - 1)
        work += _line_cost(session, entry.line)
        if work > MAX_REPLAY_ATOM_LINES:
            raise ReplayError(f"the replay stopped before line {number}: the scene grew, "
                              "and the lines so far acted on more than "
                              f"{MAX_REPLAY_ATOM_LINES:,} atom-lines", ran=number - 1)
        outcome = session.run(entry.line, "script", route=route, actor=actor)
        if not outcome.ok:
            raise ReplayError(f'line {number}, "{entry.line}": {outcome.error}', ran=number - 1)
        now = active_structure(session.state).content_hash
        if entry.result is not None and entry.result != now:
            raise ReplayError(f'line {number}, "{entry.line}": the result is now {now}, but the '
                              f"log recorded {entry.result}", ran=number)
    now = active_structure(session.state).content_hash
    if parsed.end_hash is not None and parsed.end_hash != now:
        raise ReplayError(f"the log ends at {parsed.end_hash}, but replaying it gave {now}",
                          ran=len(parsed.lines))
    return len(parsed.lines)
