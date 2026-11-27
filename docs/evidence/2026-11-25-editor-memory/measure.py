"""Measure the memory of an editor session's undo history and the time of a replay at its
work limit, after the final review of Plan 5a.

Run from the repository root: .venv/Scripts/python.exe docs/evidence/2026-11-25-editor-memory/measure.py

Structures are grids of carbon atoms 1.5 Å apart, so each atom has up to six bonds. Memory is
the growth of Python's traced allocations (tracemalloc) over the edits, which includes the undo
steps, the log and anything else the edits keep.
"""

import json
import sys
import time
import tracemalloc
from pathlib import Path

from qchem_workbench.editor.log import MAX_REPLAY_ATOM_LINES, replay_log
from qchem_workbench.editor.session import MAX_UNDO_ATOM_STEPS, Session
from qchem_workbench.editor.state import scene_state
from qchem_workbench.editor.structure import Structure, perceive_bonds
from qchem_workbench.editor.vocabulary import default_registry


def grid(n: int) -> Structure:
    elements = ("C",) * n
    coordinates = tuple(((i % 30) * 1.5, ((i // 30) % 30) * 1.5, (i // 900) * 1.5)
                        for i in range(n))
    return Structure(elements=elements, coordinates=coordinates,
                     bonds=perceive_bonds(elements, coordinates))


def history(n: int, lines: list[str], steps: int) -> dict:
    session = Session(default_registry(), scene_state([grid(n)]))
    tracemalloc.start()
    before = tracemalloc.get_traced_memory()[0]
    started = time.perf_counter()
    for i in range(steps):
        assert session.run(lines[i % len(lines)], "script").ok
    seconds = time.perf_counter() - started
    grown = tracemalloc.get_traced_memory()[0] - before
    tracemalloc.stop()
    return {"atoms": n, "edit": lines[0], "edits": steps, "undo_steps_kept": session.undo_steps,
            "memory_mb": round(grown / 1e6, 1),
            "ms_per_edit_with_tracemalloc": round(seconds / steps * 1000, 1)}


def replay(n: int) -> dict:
    session = Session(default_registry(), scene_state([grid(n)]))
    count = MAX_REPLAY_ATOM_LINES // n
    log = "".join(("element N, 1\n", "element C, 1\n")[i % 2] for i in range(count))
    started = time.perf_counter()
    ran = replay_log(session, log)
    return {"atoms": n, "lines": ran, "atom_lines": ran * n,
            "seconds": round(time.perf_counter() - started, 1)}


def main() -> int:
    results = {
        "max_undo_atom_steps": MAX_UNDO_ATOM_STEPS,
        "max_replay_atom_lines": MAX_REPLAY_ATOM_LINES,
        "history": [history(2000, ["move all, 0.1 0 0"], 1000),
                    history(2000, ["element N, 1", "element C, 1"], 1000),
                    history(20000, ["move all, 0.1 0 0"], 150),
                    history(20000, ["element N, 1", "element C, 1"], 150)],
        "replay_at_the_limit": [replay(20000), replay(2000)],
        "platform": sys.platform, "python": sys.version.split()[0],
    }
    out = Path(__file__).with_name("result.json")
    out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
