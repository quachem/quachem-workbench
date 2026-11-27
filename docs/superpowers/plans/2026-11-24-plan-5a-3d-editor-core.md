# Plan 5a: 3D editor core implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The 3D editor's command language, implemented once in Python on the workbench service, and a browser editor that draws with it: a researcher opens an XYZ, SDF or MOL file, rotates it, selects atoms, and edits atoms, bonds, distances, angles and dihedrals by mouse, hotkey or typed command, and `qcw edit` and local agents run the same commands from the command line. Every edit goes through one undoable, logged command model that the keyboard alone can drive.

**Architecture:** The Python package `qchem_workbench.editor` holds everything about the language: structures, geometry, the selection language, the command registry and its parser, the session with undo, redo and the command log, and the typed command line with its prompts. The service keeps one session for each open editor and reaches it through ten routes under `/api/v1/editor` (`api/editor.py`), which `qcw edit` also uses. The browser package `@qcw/editor` in `web/editor` draws the structures with three.js, picks atoms, previews drags and captures keys, and sends every committed edit, typed line and hotkey to the service as a command line; each answer carries the new state.

**Tech Stack:** Python 3.12+, pydantic 2, RDKit (molfile reading), FastAPI and typer (Plan 2b), pytest; TypeScript 5.9.3, React 19.3.1, three.js 0.187.0, Vite 8.3.8, openapi-typescript 7.13.0, Playwright 1.65.1, in Plan 4a's npm workspace.

**Roadmap position:** the first half of roadmap plan 5. Tasks 1 to 7 need only Plan 1's `core/molecule.py` and `core/elements.py`, so they can start at once. Tasks 8 and 9 add routes and commands to Plan 2b's service and command line, and start after Plan 2b merges. Tasks 10 to 12 add the browser package to Plan 4a's web workspace and use its licence check, theme and session-key reader, and start after Plan 4a merges. Plan 5b ([2026-11-24-plan-5b-3d-editor-chemistry-and-embedding.md](2026-11-24-plan-5b-3d-editor-chemistry-and-embedding.md)) adds fragments, scenes, the display and view commands, the RDKit and symmetry commands and the public interface that Plan 4b embeds.

**Revision of 2026-11-25.** The project lead decided that the editor's command language is implemented once, in Python, on the service: "only install one package, why would we use multiple languages for command line?" This revision moves the parser, the command semantics, undo and redo, the log and validation from the browser to `qchem_workbench.editor`, with their tests in Python. The browser keeps rendering, selection display, picking, drag previews, keyboard capture and sending commands. The browser molecule model, its SHA-256 and Python float formatting, the cross-language agreement fixture and the Vitest suites are gone, because the browser no longer computes structures. The conventions, the commands, their messages and the keyboard behaviour are unchanged.

**Verification of this plan:** the Python code of Tasks 1 to 7 and its tests ran on 2026-11-25 in a scratch copy of the repository (every test passing, ruff clean). The code of Tasks 8 and 9 ran against branch `plan-2b` as of 2026-11-24, whose `api/app.py` declares the contract, with stand-ins for Plan 2b Task 6's `api_env` and Task 12's `cli_client` fixtures. The browser code type-checked with TypeScript 5.9.3 and built with Vite 8.3.8, and the keyboard flow of Task 12's browser test passed in Chromium against that service stand-in. A committed command took a median of 4.5 ms at the service for ethanol and 6.1 ms for hexadecane (50 atoms) over HTTP on localhost, and 25 ms in the browser through Vite's development proxy.

## Global Constraints

- Independent identity (CLAUDE.md): user-facing text describes conventions generically ("as in common molecular-graphics programs"). Program names appear only in `docs/decisions.md`, where they cite the source of a convention, and in command aliases that researchers type from habit (`set_dihedral`, `h_add`, `~bond`).
- One implementation of the command language: its parser, selections, command semantics, undo and redo, log and replay live in `src/qchem_workbench/editor` and nowhere else. The browser sends command lines and draws the state the service returns; `qcw edit` sends the same command lines through the same routes.
- Licences are checked before code: every npm package is read from its repository before it is added and recorded in `docs/decisions.md` with its source, and Plan 4a's `web/scripts/check-licences.ts` checks every installed package, transitive ones included, at build time. No GPL, AGPL or LGPL package may ship.
- Editor structures share `src/qchem_workbench/core/molecule.py`'s element set, version-1 rules and their messages (`v1_problems`), content hash (`content_hash_of`) and XYZ reading and writing. Structures are immutable, and every edit creates a new structure whose `parent_hash` is the content hash of the one it came from.
- Every operation, from the mouse, a hotkey, the window's command line or `qcw edit`, runs as a command line through one `Session`, which makes it undoable and logs it with how it was made (typed, hotkey, mouse or script), the API route of the credential (interface or cli) and the actor label (spec section 4, "Use by local agents"). No command waits for input: a command line missing an argument fails with an error that names it, and only the window's command line turns that into a prompt.
- Latency: drag previews run in the browser at the display's frame rate, and only committed edits go to the service. A committed edit round-trips in about 5 ms at the service on localhost for structures up to 50 atoms; the browser test asserts a median under 50 ms.
- User-facing atom indices are 1-based, as PyMOL's `index` is; the model stores 0-based indices, as `core/molecule.py` does for bonds.
- Tests (CLAUDE.md, spec section 7): Python unit tests with literal expected values for every command, the parser, its aliases and the selection language; an invariants suite whose test names state each guarantee; one Playwright test of keyboard-only use in the browser. Page layout and look are checked by eye.
- Accessibility: every operation, including picking atoms, works from the keyboard alone. The 3D view's palette and element colours reach WCAG 2.2's 3:1 for marks and 4.5:1 for labels against the view's background, checked by a Python test; the editor's panels use Plan 4a's theme, whose `tokens.test.ts` checks its contrast.
- Chemistry defaults are provisional (CLAUDE.md): the bond-perception rule and the placement of new atoms are marked provisional in code and in `docs/decisions.md` with their sources.
- Commits carry the project lead's identity only, with no co-author trailer and no generated-by footer. READMEs keep each paragraph and list item on one line.
- Commands run from the repository root in Git Bash unless a step says otherwise; Python runs with `python -m uv run --extra app`. Windows needs no compiler for anything here.
- Limits and safety (added after the review of Tasks 1 to 7; docs/decisions.md, "Editor limits and review fixes"): at most 20,000 atoms, finite coordinates within 1e6 Å, distances and displacements within 1e4 Å, command lines of at most 4,096 characters without control characters, selections nested at most 64 levels, 1,000 undo steps, and no exception but `EditorError` leaves `Session.run` or `CommandLine.submit`. An edit that changes nothing reports "no change" and is not an undo step or a log line. A log ends with `# end <hash>`, which replay checks. New atoms place trans so chains zigzag (the 1-2-3-4 dihedral of a drawn chain is 180°).

## Decisions this plan makes

| Decision | Reason | Task |
|---|---|---|
| The command language is the Python package `qchem_workbench.editor`, and the service holds the sessions. The browser and `qcw edit` reach it through `/api/v1/editor`. | The project lead's decision of 2026-11-25: researchers install one package, and one parser, one set of semantics and one test suite cannot drift apart. | 1 to 9 |
| `core/molecule.py` exposes `v1_problems`, `content_hash_of`, `parse_xyz` and `format_xyz`, which `Molecule` and the editor's `Structure` both use. A `Structure` may hold states version 1 cannot compute (no atoms while drawing, or an odd electron count halfway through an edit), and `v1_issues()` names them with the Python validator's messages. | One function for each rule keeps the two models identical, and editing passes through states a calculation cannot use. | 1 |
| Molfiles and SD files (V2000 and V3000) are read with RDKit, unsanitised and with hydrogens kept; XYZ files with `core/molecule.py`'s reader. | RDKit is already the app's chemistry library (spec section 4, component `chem`), and it reads both connection-table versions. | 1 |
| Element radii and colours come from the Blue Obelisk Data Repository (CC0-1.0). The service lightens any element colour below 3:1 against the view's background in 5% steps toward white, and sends the colours and the view's palette with the vocabulary. | One openly licensed table on the service, so the browser keeps no element table, and a Python test checks every colour. | 1, 8 |
| Bonds are perceived between atoms closer than the sum of their covalent radii plus 0.45 Å and farther apart than 0.4 Å (provisional). | Open Babel's rule (`ConnectTheDots` in `src/mol.cpp`); marked provisional for the chemist's review. | 1 |
| Setting a distance, angle or dihedral moves the smaller side, and the side of the last atom named when the sides are equal; a bond inside a ring is refused with a reason. Each setter is built from a `Motion`, the rigid motion of one side, which the service also sends to the browser for drag previews. | ChimeraX's `bond length` and `torsion` default to moving the smaller side; one `Motion` keeps the preview and the edit the same motion. | 2, 7 |
| The selection language is the subset of PyMOL's that suits small molecules: `all`, `none`, `sele`, `hydrogens`, `elem`, `index`, `not`, `and`, `or`, `within X of`, `neighbor`, `bymolecule`, parentheses, and bare indices and ranges. Residue, chain and atom-name keywords are refused with a reason. | Spec section 4 chooses PyMOL's language; the molecule model has nothing for residue keywords to match. | 3 |
| History keeps whole immutable states, so undo restores the identical structure object. Selection changes are logged, so replay can repeat edits that use `sele`, and are not undo steps. Info and window commands are neither logged nor undoable. | Identity on undo makes the invariant exact, and the log must hold everything replay needs and nothing else. | 4 |
| A command line separates arguments with commas, as PyMOL's does; a line without commas splits at spaces, and a selection that ends the line takes the rest of it. A `#` followed by a space or the end of the line starts a comment, so `#12ab34` stays a colour. | Commas let selections contain spaces; space-splitting keeps short commands short to type. | 4 |
| Each log line records how it was made (typed, hotkey, mouse or script), the credential's route (interface or cli) and the actor label in its trailing comment, for example `delete 3  # script cli actor agent-1`. | Spec sections 4 and 7: every edit records the route that made it and the actor. | 4 |
| Window commands (`tool`, `bind`, `keys`) are parsed and checked by the service like every command and answered with an `Action` that the browser carries out. The command line's token refuses them, because the command line has no window. | One parser checks every line, including the command line a hotkey binds. | 7 |
| The command line works as follows: a command without its arguments prompts for each one, which typing or picking answers; Enter accepts an optional argument's default or reuses the selection; Escape cancels; Enter on an empty line restarts the last command; Tab completes. The service keeps the prompting state for each session; the browser keeps the typed history for Up and Down. | Spec section 4, "Command line". The prompts need the parser; the history is local keyboard behaviour. | 7, 11 |
| The service keeps editor sessions in memory: at most 32, each ended after a day without use, the least recently used one ending first when a 33rd opens. A restart ends them; the browser then offers to reopen the structures it last showed, without undo history. | One researcher per installation (spec section 4); sessions hold only work in progress, and the structures survive in the browser. | 8, 11 |
| The prompting, cancelling, completion and state routes serve only the window's typed command line, so the command line covers them through `qcw edit run`, which runs whole command lines, and `cli/coverage.py` lists them as `WINDOW_ONLY`. | Spec section 4 asks for a command for every operation; the operations are the edits, which `qcw edit run` performs. | 8 |
| `qcw edit run FILE` opens a session on the file, runs `--command` lines and `--script` files in order, stops at the first failing line with exit code 2, writes `--out` (XYZ) and `--log-out`, and closes the session. `qcw edit commands` lists the vocabulary. | One command for agents that edits a structure file end to end through the same routes as the window. | 9 |
| The browser package uses TypeScript 5.9.3, as the interface does, and generates its API types from `docs/api/openapi.json` with openapi-typescript. The host gives the editor a `Transport` (its own authenticated fetch), so the editor never reads the browser session's key. | openapi-typescript needs TypeScript 5; Plan 4a reads the session key in one file only. | 10 |
| The development demo is served by Vite on port 5174, which forwards `/api`, `/auth` and `/static` to the service, and `npm run demo` signs a Chromium window in through that proxy with a code read from the service's private sign-in file. | The sign-in page stores the session key for the page's own origin, so the page and the API must share one; the code never appears on a command line. | 10, 12 |
| Default hotkeys: Ctrl+Z undo; Ctrl+Y and Ctrl+Shift+Z redo; Ctrl+A select all; Ctrl+Shift+A select none; Delete deletes the selection; Escape cancels; `?` lists hotkeys; `/` moves to the command line. These act on the command line's text while it holds any, and on the structure while it is empty. Browsers reserve Ctrl+1 to Ctrl+9, so tools are switched with `tool draw` and `tool select`, and Escape leaves the Draw tool. | WAI-ARIA's key conventions and common desktop practice; Avogadro's tool keys cannot be used in a browser. | 11 |
| In the Draw tool, typing an element symbol sets the element and 1, 2 or 3 sets the bond order, as in Avogadro's Draw tool; a second letter within one second makes a two-letter symbol. Clicking empty space adds an atom, clicking an atom changes its element or adds a bonded atom, dragging between atoms bonds them, clicking a bond steps its order, and a right-click deletes. | Spec section 4, "Hotkeys". | 11 |
| Keyboard picking: in the 3D view, `]` and `[` move a focus ring through the atoms in index order, Space toggles the focused atom in the selection, and Enter gives it to the command line's prompt. Arrow keys rotate the view and Shift+Up and Shift+Down zoom. Typing a printable key in the 3D view in the Select tool moves it to the command line. | Tab must keep moving between controls for accessibility, so atom focus uses keys that browsers leave free. | 11 |
| Dragging sets values: while the prompt asks for a distance, angle or dihedral value, a vertical drag in empty space previews the change in the browser with the service's `Motion` and sends the value when the drag ends. Dragging an atom in the Select tool moves it, or the whole selection when the atom is selected, and sends one `move` command when the drag ends. | Spec section 4 asks for setting values "by dragging" and for dragging atoms freely; previews at frame rate need no round trip. | 11 |

## Coordination with other plans

- **Plan 2b (service and API):** Task 8 adds `editor_sessions` to `ApiContext`, includes the editor router in `create_app`, regenerates `docs/api/openapi.json` (42 operations), and adds the editor routes to `cli/coverage.py`. Task 9 adds `qcw edit` with two documents, `qcw.edit.v1` and `qcw.edit-commands.v1`, to `cli/documents.py` and `docs/schemas/`.
- **Plan 4a (interface foundation):** the editor is the workspace package `web/editor` in Plan 4a's `web/` workspace and uses Plan 4a's `web/scripts/check-licences.ts`, the theme variables of `web/app/src/styles/tokens.css`, and `readSessionKey` and `SESSION_KEY_HEADER` from `web/app/src/api/http.ts` in its demo only. Task 8 adds the editor routes to Plan 4a's `NOT_USED` table in `web/app/src/api/port.ts` and regenerates `web/app/src/api/schema.d.ts`.
- **Plan 4b (interface services):** embeds the editor through `web/app/src/editor/EditorPanel.tsx` with Plan 5b's public interface. The editor fills the element it is mounted in, so the panel gives it a height in the layout. Storing an edited structure's log with its provenance uses `GET /api/v1/editor/sessions/{id}/export`, which returns the molecule record and the log text.

## File structure

```
src/qchem_workbench/core/molecule.py           (modified) v1_problems, content_hash_of, parse_xyz, format_xyz
src/qchem_workbench/editor/__init__.py
src/qchem_workbench/editor/errors.py           EditorError and its kinds; ReplayError.ran
src/qchem_workbench/editor/elements.py         covalent radii and colours (Blue Obelisk)
src/qchem_workbench/editor/palette.py          the 3D view's colours and WCAG contrast
src/qchem_workbench/editor/structure.py        Structure, Bond, perceive_bonds, from_molecule
src/qchem_workbench/editor/files.py            read_xyz, read_sdf (RDKit), read_structures
src/qchem_workbench/editor/geometry.py         vectors; measure and set distances, angles, dihedrals; Motion
src/qchem_workbench/editor/selection.py        the selection language
src/qchem_workbench/editor/state.py            SceneEntry, EditorState and helpers
src/qchem_workbench/editor/commands.py         ArgSpec, CommandSpec, Action, RunResult, Registry
src/qchem_workbench/editor/parsing.py          reading command lines and their arguments
src/qchem_workbench/editor/session.py          Session: run, undo, redo, log
src/qchem_workbench/editor/log.py              log text, parsing and replay
src/qchem_workbench/editor/edits.py            delete, element, bond, add atom
src/qchem_workbench/editor/vocabulary.py       default_registry()
src/qchem_workbench/editor/builtin/basic.py    select, delete, undo, redo, help
src/qchem_workbench/editor/builtin/atoms.py    add, element, bond, unbond, charge
src/qchem_workbench/editor/builtin/geometry.py distance, angle, dihedral, rotate, move
src/qchem_workbench/editor/builtin/interface.py tool, bind, keys
src/qchem_workbench/editor/commandline.py      CommandLine: prompts and completion
src/qchem_workbench/editor/sessions.py         EditorSessions: the service's open sessions
src/qchem_workbench/api/editor_models.py       request and response models of the editor routes
src/qchem_workbench/api/editor.py              the /api/v1/editor routes
src/qchem_workbench/api/app.py, api/context.py (modified) the router and ApiContext.editor_sessions
src/qchem_workbench/cli/edit_cmds.py           qcw edit run | commands
src/qchem_workbench/cli/documents.py, coverage.py, main.py, guide.md   (modified)
docs/api/openapi.json, docs/schemas/qcw.edit.v1.json, qcw.edit-commands.v1.json   (generated)
tests/unit/editor/conftest.py                  water, ethanol, chain, ring, rounded
tests/unit/editor/test_*.py                    the language's unit tests and its invariants
tests/unit/test_api_editor.py, test_cli_edit.py
web/package.json, web/app/src/api/port.ts, web/app/src/api/schema.d.ts   (modified)
web/editor/package.json, tsconfig.json, vite.config.ts, index.html, playwright.config.ts
web/editor/src/api/schema.d.ts (generated), types.ts, client.ts
web/editor/src/view/viewer.ts                  the three.js viewer and picking
web/editor/src/ui/keymap.ts, drawkeys.ts, preview.ts, MoleculeEditor.tsx, editor.css
web/editor/demo/main.tsx, demo.css, transport.ts
web/editor/e2e/service.ts, global-setup.ts, editor.spec.ts
web/editor/scripts/demo.ts
```

---

### Task 1: Structures, structure files and the 3D view's colours

**Files:**
- Modify: `src/qchem_workbench/core/molecule.py`, `docs/decisions.md`
- Create: `src/qchem_workbench/editor/__init__.py`, `errors.py`, `elements.py`, `palette.py`, `structure.py`, `files.py`
- Test: `tests/unit/editor/conftest.py`, `tests/unit/editor/test_structure.py`

**Interfaces:**
- Consumes: `core/elements.py` (`ELEMENTS`, `ATOMIC_NUMBER`, `EXCLUDED_IN_V1`, `normalise_symbol`); RDKit's `SDMolSupplier`.
- Produces: in `core/molecule.py`: `v1_problems(elements, coordinates, charge, multiplicity) -> list[str]`, `content_hash_of(elements, coordinates, charge, multiplicity) -> str`, `parse_xyz(text) -> (elements, coordinates)`, `format_xyz(name, elements, coordinates) -> str`; `Molecule` uses all four. In `editor/`: `EditorError`, `SelectionError`, `GeometryError`, `EditError`, `CommandError`, `FileError`, `ReplayError(message, ran)`; `COVALENT_RADIUS`, `ELEMENT_COLOUR`; `PALETTE`, `DISPLAY_COLOUR`, `contrast_ratio`, `display_colour`; `Vec3`, `BOND_ORDERS`, `Bond(a, b, order)`, `Structure(elements, coordinates, bonds, name, charge, multiplicity, parent_hash)` with `content_hash`, `electrons`, `v1_issues()`, `derive(**changes)`, `to_molecule()`, `to_xyz()`; `perceive_bonds(elements, coordinates)`, `from_molecule(molecule)`; `read_xyz(text, name)`, `read_sdf(text) -> list[Structure]`, `read_structures(file_name, text)`, `FILE_SUFFIXES`. Test fixtures: `water`, `ethanol`, `chain`, `ring`, `rounded`.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/conftest.py`:

```python
"""Fixtures for the editor's tests: small structures with literal coordinates."""

import pytest

from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.structure import Bond, Structure

ETHANOL_XYZ = """9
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


@pytest.fixture
def water(water_xyz) -> Structure:
    """Water from the shared fixture: 1 O, 2 H, 3 H."""
    return read_xyz(water_xyz, name="water")


@pytest.fixture
def ethanol() -> Structure:
    """Ethanol: 1 C, 2 C, 3 O, 4-8 H on the carbons, 9 H on the oxygen."""
    return read_xyz(ETHANOL_XYZ, name="ethanol")


@pytest.fixture
def chain() -> Structure:
    """Four atoms in a chain, 1-2-3-4, with the dihedral 1-2-3-4 at 0 degrees and the angle
    1-2-3 at 90 degrees: atom 1 (0, 1, 0), atom 2 (0, 0, 0), atom 3 (1.5, 0, 0), atom 4
    (1.5, 1, 0). Atom 5 hangs on atom 4, so the side of atom 3 holds three atoms and the side
    of atom 2 holds two."""
    return Structure(elements=("C", "C", "C", "C", "H"),
                     coordinates=((0, 1, 0), (0, 0, 0), (1.5, 0, 0), (1.5, 1, 0), (1.5, 2, 0)),
                     bonds=(Bond(0, 1), Bond(1, 2), Bond(2, 3), Bond(3, 4)))


@pytest.fixture
def ring() -> Structure:
    """Cyclopropane's carbon ring, for the ring checks."""
    return Structure(elements=("C", "C", "C"),
                     coordinates=((0, 0, 0), (1.5, 0, 0), (0.75, 1.299, 0)),
                     bonds=(Bond(0, 1), Bond(1, 2), Bond(0, 2)))


def _rounded(rows) -> list[list[float]]:
    return [[round(c, 6) + 0.0 for c in row] for row in rows]


@pytest.fixture
def rounded():
    """Rounds every coordinate to 6 decimals, so tests can compare positions literally."""
    return _rounded
```

`tests/unit/editor/test_structure.py`:

```python
import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.editor.errors import EditError, FileError
from qchem_workbench.editor.files import read_structures, read_xyz
from qchem_workbench.editor.palette import DISPLAY_COLOUR, PALETTE, contrast_ratio, display_colour
from qchem_workbench.editor.structure import Bond, Structure, from_molecule, perceive_bonds

# Formaldehyde with explicit hydrogens, written in the V2000 column layout.
FORMALDEHYDE_V2000 = """formaldehyde
  hand-written

  4  3  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.2050    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900    0.9400    0.0000 H   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900   -0.9400    0.0000 H   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  2  0
  1  3  1  0
  1  4  1  0
M  END
"""

AMMONIUM_V2000 = """ammonium


  5  4  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 N   0  0  0  0  0  0  0  0  0  0  0  0
    0.5900    0.5900    0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900   -0.5900    0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
   -0.5900    0.5900   -0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
    0.5900   -0.5900   -0.5900 H   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0
  1  3  1  0
  1  4  1  0
  1  5  1  0
M  CHG  1   1   1
M  END
"""

WATER_V3000 = """water


  0  0  0     0  0            999 V3000
M  V30 BEGIN CTAB
M  V30 COUNTS 3 2 0 0 0
M  V30 BEGIN ATOM
M  V30 1 O 0 0 0.1173 0
M  V30 2 H 0 0.7572 -0.4692 0
M  V30 3 H 0 -0.7572 -0.4692 0
M  V30 END ATOM
M  V30 BEGIN BOND
M  V30 1 1 1 2
M  V30 2 1 1 3
M  V30 END BOND
M  V30 END CTAB
M  END
"""


def test_the_water_structure_has_the_content_hash_of_the_python_molecule(water, water_xyz):
    assert water.content_hash == Molecule.from_xyz(water_xyz).content_hash
    assert water.content_hash == (
        "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac")


def test_derive_records_the_parent_hash(water):
    child = water.derive(charge=2)
    assert (child.charge, child.parent_hash) == (2, water.content_hash)


def test_the_name_bonds_and_parent_do_not_change_the_content_hash(water):
    other = Structure(elements=water.elements, coordinates=water.coordinates, name="other",
                      parent_hash="sha256:x")
    assert other.content_hash == water.content_hash


def test_bonds_are_stored_with_a_before_b_in_sorted_order():
    s = Structure(elements=("O", "H", "H"), coordinates=((0, 0, 0), (1, 0, 0), (0, 1, 0)),
                  bonds=(Bond(2, 0), Bond(1, 0)))
    assert s.bonds == (Bond(0, 1, 1.0), Bond(0, 2, 1.0))


def test_a_bond_to_a_missing_atom_is_refused():
    with pytest.raises(EditError, match="a bond names atom 2, but the structure has 1 atoms"):
        Structure(elements=("H",), coordinates=((0, 0, 0),), bonds=(Bond(0, 1),))


def test_an_empty_structure_is_allowed_while_drawing_and_reported_for_version_1():
    assert Structure().v1_issues() == ["a molecule needs at least one atom"]


def test_every_version_1_problem_is_reported_with_the_python_message():
    s = Structure(elements=("Fe", "H"), coordinates=((0, 0, 0), (1.5, 0, 0)), multiplicity=3)
    assert s.v1_issues() == [
        "Fe: transition metals and lanthanides are outside version 1",
        "open-shell molecules (multiplicity other than 1) are outside version 1",
        "an odd number of electrons (27) cannot be closed-shell; check the charge",
    ]


def test_a_structure_with_an_issue_cannot_become_a_molecule(water):
    with pytest.raises(ValueError, match=r"an odd number of electrons \(9\)"):
        water.derive(charge=1).to_molecule()


def test_a_molecule_without_bonds_gets_its_bonds_perceived(water_xyz):
    molecule = Molecule.from_xyz(water_xyz)
    assert from_molecule(molecule).bonds == (Bond(0, 1, 1.0), Bond(0, 2, 1.0))


def test_bond_perception_joins_the_o_h_pairs_of_water_and_not_h_h(water):
    assert perceive_bonds(water.elements, water.coordinates) == (Bond(0, 1), Bond(0, 2))


def test_xyz_text_is_written_as_the_python_molecule_writes_it(water, water_xyz):
    assert water.to_xyz() == Molecule.from_xyz(water_xyz, name="water").to_xyz()


def test_an_xyz_header_that_disagrees_is_refused_with_the_python_message():
    with pytest.raises(FileError, match="XYZ header says 4 atoms but 2 were found"):
        read_xyz("4\n\nH 0 0 0\nH 0 0 0.74\n")


def test_a_v2000_molfile_gives_elements_coordinates_bond_orders_and_the_name():
    [s] = read_structures("formaldehyde.mol", FORMALDEHYDE_V2000)
    assert (s.name, s.elements, s.charge) == ("formaldehyde", ("C", "O", "H", "H"), 0)
    assert s.coordinates[1] == (1.205, 0.0, 0.0)
    assert s.bonds == (Bond(0, 1, 2.0), Bond(0, 2, 1.0), Bond(0, 3, 1.0))


def test_an_m_chg_line_gives_the_total_charge():
    assert read_structures("ammonium.mol", AMMONIUM_V2000)[0].charge == 1


def test_a_v3000_molfile_reads_the_same_way():
    [s] = read_structures("water.mol", WATER_V3000)
    assert s.elements == ("O", "H", "H")
    assert s.coordinates[2] == (0.0, -0.7572, -0.4692)
    assert s.bonds == (Bond(0, 1, 1.0), Bond(0, 2, 1.0))


def test_an_sd_file_with_two_records_gives_two_structures():
    sdf = f"{FORMALDEHYDE_V2000}> <note>\nfirst\n\n$$$$\n{AMMONIUM_V2000}$$$$\n"
    assert [s.name for s in read_structures("two.sdf", sdf)] == ["formaldehyde", "ammonium"]


def test_a_bond_type_the_editor_cannot_hold_is_refused_with_its_atoms():
    text = FORMALDEHYDE_V2000.replace("  1  2  2  0", "  1  2  8  0")
    with pytest.raises(FileError, match="the bond between atoms 1 and 2 is not single, double, "
                                        "triple or aromatic"):
        read_structures("bad.mol", text)


def test_a_file_that_is_not_a_molfile_is_refused():
    with pytest.raises(FileError, match="record 1 cannot be read as a molfile"):
        read_structures("bad.sdf", "bad\n\n\nnot a counts line\nM  END\n$$$$\n")


def test_a_file_with_another_suffix_is_refused():
    with pytest.raises(FileError, match="the editor opens .xyz, .sdf and .mol files"):
        read_structures("water.pdb", "")


def test_every_element_is_drawn_at_3_to_1_or_more_against_the_viewer_background():
    weak = [s for s, c in DISPLAY_COLOUR.items() if contrast_ratio(c, PALETTE["background"]) < 3]
    assert weak == []


def test_nitrogens_blue_is_lightened_to_4a4aff_and_oxygens_red_is_kept():
    assert (DISPLAY_COLOUR["N"], DISPLAY_COLOUR["O"]) == ("#4a4aff", "#ff0d0d")


def test_the_selection_focus_and_bond_marks_reach_3_to_1_and_labels_4_5_to_1():
    background = PALETTE["background"]
    marks = {k: round(contrast_ratio(PALETTE[k], background), 2)
             for k in ("selection", "focus", "bond")}
    assert all(ratio >= 3 for ratio in marks.values()), marks
    assert contrast_ratio(PALETTE["label"], background) >= 4.5


def test_black_on_white_has_the_wcag_maximum_ratio_of_21():
    assert round(contrast_ratio("#000000", "#ffffff"), 10) == 21
    assert display_colour("#ffffff") == "#ffffff"
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_structure.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.editor'`.

- [ ] **Step 2: Give `core/molecule.py` one function for each rule**

Replace `src/qchem_workbench/core/molecule.py` with the version below. `Molecule` keeps its fields, messages and behaviour; its validator, hash and XYZ methods now call the four module functions, which the editor's `Structure` also calls.

```python
import hashlib
import json
import math
from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from .elements import ATOMIC_NUMBER, EXCLUDED_IN_V1, normalise_symbol

Coordinate = tuple[float, float, float]


def v1_problems(elements: Sequence[str], coordinates: Sequence[Sequence[float]], charge: int,
                multiplicity: int) -> list[str]:
    """Every reason version 1 cannot compute this structure, in the order Molecule checks
    them, or an empty list. The 3D editor shows all of them; Molecule raises the first."""
    if not elements:
        return ["a molecule needs at least one atom"]
    if len(elements) != len(coordinates):
        return [f"{len(elements)} elements but {len(coordinates)} coordinate rows"]
    problems = []
    if not all(math.isfinite(c) for row in coordinates for c in row):
        problems.append("coordinates must be finite numbers")
    for symbol in dict.fromkeys(elements):
        if symbol not in ATOMIC_NUMBER:
            problems.append(f"unknown element {symbol!r}")
        elif symbol in EXCLUDED_IN_V1:
            problems.append(f"{symbol}: transition metals and lanthanides are outside version 1")
    if multiplicity != 1:
        problems.append("open-shell molecules (multiplicity other than 1) are outside version 1")
    if all(symbol in ATOMIC_NUMBER for symbol in elements):
        electrons = sum(ATOMIC_NUMBER[s] for s in elements) - charge
        if electrons % 2 != 0:
            problems.append(f"an odd number of electrons ({electrons}) cannot be closed-shell; "
                            "check the charge")
    return problems


def content_hash_of(elements: Sequence[str], coordinates: Iterable[Sequence[float]], charge: int,
                    multiplicity: int) -> str:
    """SHA-256 of the key-sorted compact JSON of the elements, the coordinates rounded to
    9 decimals, the charge and the multiplicity. Names, bonds and parents are not part of it."""
    payload = {
        "elements": list(elements),
        "coordinates": [[round(c, 9) + 0.0 for c in row] for row in coordinates],
        "charge": charge,
        "multiplicity": multiplicity,
    }
    text = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return "sha256:" + hashlib.sha256(text.encode()).hexdigest()


def parse_xyz(text: str) -> tuple[tuple[str, ...], tuple[Coordinate, ...]]:
    """The elements and coordinates of XYZ text, with or without the count and comment lines."""
    lines = [line.strip() for line in text.strip().splitlines()]
    expected: int | None = None
    if lines and lines[0].isdigit():
        expected = int(lines[0])
        lines = lines[2:]
    elements, coords = [], []
    for line in lines:
        if not line:
            continue
        parts = line.split()
        if len(parts) < 4:
            raise ValueError(f"XYZ line needs an element and three coordinates: {line!r}")
        elements.append(normalise_symbol(parts[0]))
        coords.append(tuple(float(v) for v in parts[1:4]))
    if expected is not None and expected != len(elements):
        raise ValueError(f"XYZ header says {expected} atoms but {len(elements)} were found")
    return tuple(elements), tuple(coords)


def format_xyz(name: str | None, elements: Sequence[str],
               coordinates: Sequence[Sequence[float]]) -> str:
    # The name shares the comment line, so line breaks in it become spaces.
    comment = (name or "").replace("\r", " ").replace("\n", " ")
    lines = [str(len(elements)), comment]
    for symbol, (x, y, z) in zip(elements, coordinates, strict=True):
        lines.append(f"{symbol} {x:.10f} {y:.10f} {z:.10f}")
    return "\n".join(lines) + "\n"


class Molecule(BaseModel):
    """An immutable molecular structure. Editing produces a new Molecule with parent_hash set."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    name: str | None = None
    elements: tuple[str, ...]
    coordinates_angstrom: tuple[Coordinate, ...]
    charge: int = 0
    multiplicity: int = 1
    # (atom index, atom index, bond order); informational only, excluded from the content hash.
    bonds: tuple[tuple[int, int, float], ...] | None = None
    parent_hash: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "Molecule":
        problems = v1_problems(self.elements, self.coordinates_angstrom, self.charge,
                               self.multiplicity)
        if problems:
            raise ValueError(problems[0])
        return self

    @property
    def n_electrons(self) -> int:
        return sum(ATOMIC_NUMBER[s] for s in self.elements) - self.charge

    @property
    def content_hash(self) -> str:
        return content_hash_of(self.elements, self.coordinates_angstrom, self.charge,
                               self.multiplicity)

    def with_coordinates(self, coordinates: Iterable[Sequence[float]]) -> "Molecule":
        rows = tuple(tuple(float(c) for c in row) for row in coordinates)
        return type(self).model_validate(
            {**self.model_dump(), "coordinates_angstrom": rows, "parent_hash": self.content_hash}
        )

    def to_xyz(self) -> str:
        return format_xyz(self.name, self.elements, self.coordinates_angstrom)

    @classmethod
    def from_xyz(
        cls, text: str, *, charge: int = 0, multiplicity: int = 1, name: str | None = None
    ) -> "Molecule":
        elements, coords = parse_xyz(text)
        return cls(
            name=name,
            elements=elements,
            coordinates_angstrom=coords,
            charge=charge,
            multiplicity=multiplicity,
        )
```

Run: `python -m uv run --extra app pytest tests/unit/test_molecule.py -q`
Expected: PASS (19 passed), as before the change.

- [ ] **Step 3: Write the editor's errors, element data and palette**

`src/qchem_workbench/editor/__init__.py`:

```python
"""The 3D editor's command language: structures, geometry, selections, commands, undo and redo,
the command log and the typed command line. The workbench service runs it for the browser
editor (api/editor.py), and `qcw edit` reaches it through the same API (spec section 4,
"Keyboard and commands in the 3D editor")."""
```

`src/qchem_workbench/editor/errors.py`:

```python
class EditorError(ValueError):
    """A command, selection or edit that cannot be carried out; the message says why."""


class SelectionError(EditorError):
    pass


class GeometryError(EditorError):
    pass


class EditError(EditorError):
    pass


class CommandError(EditorError):
    pass


class FileError(EditorError):
    pass


class ReplayError(EditorError):
    def __init__(self, message: str, ran: int = 0):
        super().__init__(message)
        self.ran = ran  # how many of the log's lines ran before the one that stopped the replay
```

`src/qchem_workbench/editor/elements.py` (the rows were extracted from BODR's `elements.xml` at commit `abff999b6bc6a893252eed7df0fae52ddfeed9dd`, H to Rn, radius from `bo:radiusCovalent` and colour from `bo:elementColor` scaled to 0 to 255):

```python
"""Element data for drawing and for placing atoms: covalent radii and display colours, H to Rn.

Covalent radii (Å, Pyykkö and Atsumi 2009 single-bond radii) and colours come from the Blue
Obelisk Data Repository, elements.xml at commit abff999b6bc6a893252eed7df0fae52ddfeed9dd
(CC0-1.0); docs/decisions.md records the source. The symbols are those of core/elements.py.
"""

from ..core.elements import ELEMENTS

_TABLE = """
H 0.32 #ffffff  He 0.46 #d9ffff  Li 1.33 #cc80ff  Be 1.02 #c2ff00  B 0.85 #ffb5b5
C 0.75 #808080  N 0.71 #0d0dff  O 0.63 #ff0d0d  F 0.64 #b2ffff  Ne 0.67 #b2e3f5
Na 1.55 #ab5cf2  Mg 1.39 #8aff00  Al 1.26 #bfa6a6  Si 1.16 #809999  P 1.11 #ff8000
S 1.03 #ffff30  Cl 0.99 #1ff01f  Ar 0.96 #80d1e3  K 1.96 #8f40d4  Ca 1.71 #3dff00
Sc 1.48 #e6e6e6  Ti 1.36 #bfc2c7  V 1.34 #a6a6ab  Cr 1.22 #8a99c7  Mn 1.19 #9c7ac7
Fe 1.16 #807ac7  Co 1.11 #707ac7  Ni 1.10 #5c7ac2  Cu 1.12 #ff7a61  Zn 1.18 #7d80b0
Ga 1.24 #c28f8f  Ge 1.21 #668f8f  As 1.21 #bd80e3  Se 1.16 #ffa100  Br 1.14 #a62929
Kr 1.17 #5cb8d1  Rb 2.10 #702eb0  Sr 1.85 #00ff00  Y 1.63 #94ffff  Zr 1.54 #94e0e0
Nb 1.47 #73c2c9  Mo 1.38 #54b5b5  Tc 1.28 #3b9e9e  Ru 1.25 #248f8f  Rh 1.25 #0a7d8c
Pd 1.20 #006985  Ag 1.28 #e0e0ff  Cd 1.36 #ffd98f  In 1.42 #a67573  Sn 1.40 #668080
Sb 1.40 #9e63b5  Te 1.36 #d47a00  I 1.33 #940094  Xe 1.31 #429eb0  Cs 2.32 #57178f
Ba 1.96 #00c900  La 1.80 #70d4ff  Ce 1.63 #ffffc7  Pr 1.76 #d9ffc7  Nd 1.74 #c7ffc7
Pm 1.73 #a3ffc7  Sm 1.72 #8fffc7  Eu 1.68 #61ffc7  Gd 1.69 #45ffc7  Tb 1.68 #30ffc7
Dy 1.67 #1fffc7  Ho 1.66 #00ff9c  Er 1.65 #00e675  Tm 1.64 #00d452  Yb 1.70 #00bf38
Lu 1.62 #00ab24  Hf 1.52 #4cc2ff  Ta 1.46 #4ca6ff  W 1.37 #2194d6  Re 1.31 #267dab
Os 1.29 #266696  Ir 1.22 #175487  Pt 1.23 #f5edd1  Au 1.24 #ccd11f  Hg 1.33 #b5b5c2
Tl 1.44 #a6544c  Pb 1.44 #575961  Bi 1.51 #9e4fb5  Po 1.45 #ab5c00  At 1.47 #754f45
Rn 1.42 #428296
"""

_FIELDS = _TABLE.split()
_ROWS = [(_FIELDS[i], float(_FIELDS[i + 1]), _FIELDS[i + 2]) for i in range(0, len(_FIELDS), 3)]
assert [row[0] for row in _ROWS] == list(ELEMENTS), "the table must follow core/elements.py"

COVALENT_RADIUS: dict[str, float] = {symbol: radius for symbol, radius, _ in _ROWS}
ELEMENT_COLOUR: dict[str, str] = {symbol: colour for symbol, _, colour in _ROWS}
```

`src/qchem_workbench/editor/palette.py`:

```python
"""The colours the browser editor draws the 3D view with. The service sends them with the
command vocabulary (api/editor.py), so the browser has no colour table of its own, and
tests/unit/editor/test_palette.py checks each against WCAG 2.2: 3:1 for marks drawn on the
viewer background (success criterion 1.4.11, non-text contrast)."""

from .elements import ELEMENT_COLOUR

VIEWER_BACKGROUND = "#14171c"
SELECTION = "#ffd400"  # the halo on selected atoms
FOCUS = "#4dd0ff"  # the ring on the atom the keyboard is on
BOND = "#9aa3ad"
LABEL = "#e8eaed"  # atom labels, drawn as text on the viewer background (4.5:1)


def relative_luminance(colour: str) -> float:
    """WCAG 2.2 relative luminance of a #rrggbb colour."""
    channels = []
    for i in (1, 3, 5):
        c = int(colour[i:i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: str, b: str) -> float:
    hi, lo = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _mix_with_white(colour: str, amount: float) -> str:
    parts = []
    for i in (1, 3, 5):
        c = int(colour[i:i + 2], 16)
        parts.append(f"{round(c + (255 - c) * amount):02x}")
    return "#" + "".join(parts)


def display_colour(colour: str, background: str = VIEWER_BACKGROUND) -> str:
    """The colour an element is drawn in: its Blue Obelisk colour, lightened toward white in
    steps of 5% until it reaches 3:1 against the viewer background (nitrogen, bromine, iodine
    and a few others need this on a dark background)."""
    step, out = 0, colour
    while contrast_ratio(out, background) < 3 and step < 20:
        step += 1
        out = _mix_with_white(colour, step / 20)
    return out


DISPLAY_COLOUR: dict[str, str] = {s: display_colour(c) for s, c in ELEMENT_COLOUR.items()}

PALETTE: dict[str, str] = {"background": VIEWER_BACKGROUND, "selection": SELECTION,
                           "focus": FOCUS, "bond": BOND, "label": LABEL}
```

- [ ] **Step 4: Write the structure and the file readers**

`src/qchem_workbench/editor/structure.py`:

```python
"""The editor's structure: an immutable molecule that may be in a state version 1 cannot
compute, such as an empty structure while drawing or an odd electron count halfway through an
edit. It shares core/molecule.py's element set, rules, messages and content hash, and
to_molecule() turns a finished structure into a Molecule for a calculation."""

import math
from dataclasses import dataclass, replace
from functools import cached_property

from ..core.elements import ATOMIC_NUMBER
from ..core.molecule import Molecule, content_hash_of, format_xyz, v1_problems
from .elements import COVALENT_RADIUS
from .errors import EditError

Vec3 = tuple[float, float, float]
BOND_ORDERS: tuple[float, ...] = (1.0, 1.5, 2.0, 3.0)

# Bond perception (provisional; docs/decisions.md, "Bond perception"): a single bond joins two
# atoms farther apart than 0.4 Å and closer than the sum of their covalent radii plus 0.45 Å.
BOND_TOLERANCE_ANGSTROM = 0.45
MIN_BOND_ANGSTROM = 0.4


@dataclass(frozen=True)
class Bond:
    """A bond between atoms a < b, 0-based, with order 1, 1.5 (aromatic), 2 or 3."""

    a: int
    b: int
    order: float = 1.0


def _bonds(bonds, atom_count: int) -> tuple[Bond, ...]:
    out = []
    for bond in bonds:
        a, b = sorted((bond.a, bond.b))
        if a < 0 or b >= atom_count:
            raise EditError(f"a bond names atom {b + 1}, but the structure has {atom_count} atoms")
        if a == b:
            raise EditError(f"atom {a + 1} cannot bond to itself")
        if float(bond.order) not in BOND_ORDERS:
            raise EditError(f"bond order {bond.order:g} is not one of 1, 1.5, 2, 3")
        out.append(Bond(a, b, float(bond.order)))
    out.sort(key=lambda x: (x.a, x.b))
    for first, second in zip(out, out[1:], strict=False):
        if (first.a, first.b) == (second.a, second.b):
            raise EditError(f"atoms {first.a + 1} and {first.b + 1} are bonded twice")
    return tuple(out)


@dataclass(frozen=True)
class Structure:
    elements: tuple[str, ...] = ()
    coordinates: tuple[Vec3, ...] = ()
    bonds: tuple[Bond, ...] = ()
    name: str | None = None
    charge: int = 0
    multiplicity: int = 1
    parent_hash: str | None = None

    def __post_init__(self) -> None:
        if len(self.elements) != len(self.coordinates):
            raise EditError(f"{len(self.elements)} elements but {len(self.coordinates)} "
                            "coordinate rows")
        coordinates = tuple((float(x), float(y), float(z)) for x, y, z in self.coordinates)
        object.__setattr__(self, "elements", tuple(self.elements))
        object.__setattr__(self, "coordinates", coordinates)
        object.__setattr__(self, "bonds", _bonds(self.bonds, len(self.elements)))

    @cached_property
    def content_hash(self) -> str:
        return content_hash_of(self.elements, self.coordinates, self.charge, self.multiplicity)

    @property
    def electrons(self) -> int:
        return sum(ATOMIC_NUMBER.get(s, 0) for s in self.elements) - self.charge

    def v1_issues(self) -> list[str]:
        """Why core/molecule.py would refuse this structure, in its own words; empty when a
        calculation can use it."""
        return v1_problems(self.elements, self.coordinates, self.charge, self.multiplicity)

    def derive(self, **changes) -> "Structure":
        """A new structure with some fields replaced, recording this one as its parent."""
        return replace(self, **changes, parent_hash=self.content_hash)

    def to_molecule(self) -> Molecule:
        """The structure as a core Molecule; raises ValueError with the first v1 issue."""
        return Molecule(name=self.name, elements=self.elements,
                        coordinates_angstrom=self.coordinates, charge=self.charge,
                        multiplicity=self.multiplicity,
                        bonds=tuple((b.a, b.b, b.order) for b in self.bonds),
                        parent_hash=self.parent_hash)

    def to_xyz(self) -> str:
        return format_xyz(self.name, self.elements, self.coordinates)


def perceive_bonds(elements, coordinates) -> tuple[Bond, ...]:
    bonds = []
    for i in range(len(elements)):
        for j in range(i + 1, len(elements)):
            limit = (COVALENT_RADIUS.get(elements[i], 0.0) + COVALENT_RADIUS.get(elements[j], 0.0)
                     + BOND_TOLERANCE_ANGSTROM)
            d = math.dist(coordinates[i], coordinates[j])
            if MIN_BOND_ANGSTROM < d < limit:
                bonds.append(Bond(i, j, 1.0))
    return tuple(bonds)


def from_molecule(molecule: Molecule) -> Structure:
    """A Molecule as a structure; a molecule without bonds gets bonds perceived from distances."""
    if molecule.bonds is None:
        bonds = perceive_bonds(molecule.elements, molecule.coordinates_angstrom)
    else:
        bonds = tuple(Bond(int(a), int(b), float(order)) for a, b, order in molecule.bonds)
    return Structure(elements=molecule.elements, coordinates=molecule.coordinates_angstrom,
                     bonds=bonds, name=molecule.name, charge=molecule.charge,
                     multiplicity=molecule.multiplicity, parent_hash=molecule.parent_hash)
```

`src/qchem_workbench/editor/files.py`:

```python
"""Reading structure files into editor structures: XYZ with core/molecule.py's own reader,
and MDL molfiles and SD files (V2000 and V3000) with RDKit. A structure from a file may be
one that version 1 cannot compute, such as a radical; the editor shows why."""

from pathlib import PurePath

from ..core.molecule import parse_xyz
from .errors import FileError
from .structure import Bond, Structure, perceive_bonds

FILE_SUFFIXES = (".xyz", ".sdf", ".mol")

_RDKIT_ORDER = {"SINGLE": 1.0, "DOUBLE": 2.0, "TRIPLE": 3.0, "AROMATIC": 1.5}


def read_xyz(text: str, name: str | None = None) -> Structure:
    try:
        elements, coordinates = parse_xyz(text)
    except ValueError as exc:
        raise FileError(str(exc)) from None
    return Structure(elements=elements, coordinates=coordinates, name=name,
                     bonds=perceive_bonds(elements, coordinates))


def _from_rdkit(mol, record: int) -> Structure:
    elements = tuple(atom.GetSymbol() for atom in mol.GetAtoms())
    if mol.GetNumConformers() == 0:
        coordinates = tuple((0.0, 0.0, 0.0) for _ in elements)
    else:
        conf = mol.GetConformer()
        coordinates = tuple(tuple(conf.GetAtomPosition(i)) for i in range(len(elements)))
    bonds = []
    for bond in mol.GetBonds():
        order = _RDKIT_ORDER.get(str(bond.GetBondType()))
        if order is None:
            raise FileError(f"record {record}: the bond between atoms "
                            f"{bond.GetBeginAtomIdx() + 1} and {bond.GetEndAtomIdx() + 1} is not "
                            "single, double, triple or aromatic")
        bonds.append(Bond(bond.GetBeginAtomIdx(), bond.GetEndAtomIdx(), order))
    name = mol.GetProp("_Name").strip() if mol.HasProp("_Name") else ""
    charge = sum(atom.GetFormalCharge() for atom in mol.GetAtoms())
    return Structure(elements=elements, coordinates=coordinates, bonds=tuple(bonds),
                     name=name or None, charge=charge)


def read_sdf(text: str) -> list[Structure]:
    """Every record of an SD file, or the one record of a molfile."""
    from rdkit import Chem, RDLogger

    if "$$$$" not in text:
        text = text.rstrip("\r\n") + "\n$$$$\n"
    supplier = Chem.SDMolSupplier()
    RDLogger.DisableLog("rdApp.*")
    try:
        supplier.SetData(text, sanitize=False, removeHs=False, strictParsing=True)
        structures = []
        for i in range(len(supplier)):
            mol = supplier[i]
            if mol is None:
                raise FileError(f"record {i + 1} cannot be read as a molfile")
            structures.append(_from_rdkit(mol, i + 1))
    finally:
        RDLogger.EnableLog("rdApp.*")
    if not structures:
        raise FileError("the file holds no structure")
    return structures


def read_structures(file_name: str, text: str) -> list[Structure]:
    """The structures in a file, chosen by its suffix: .xyz, .sdf or .mol."""
    path = PurePath(file_name)
    suffix = path.suffix.lower()
    if suffix == ".xyz":
        return [read_xyz(text, name=path.stem)]
    if suffix in (".sdf", ".mol"):
        return read_sdf(text)
    raise FileError(f"{file_name}: the editor opens .xyz, .sdf and .mol files")
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor/test_structure.py tests/unit/test_molecule.py -q && python -m uv run ruff check src tests`
Expected: PASS (42 passed: 23 and 19), and ruff prints `All checks passed!`. Water's hash is `sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac` in both models, and nitrogen's blue (#0d0dff, 2.15:1) is drawn as #4a4aff.

- [ ] **Step 6: Record the decisions**

Add to `docs/decisions.md`:

```markdown
## Editor structures share core/molecule.py's rules

Decided 2026-11-25 by the project lead, for Plan 5a. The 3D editor's command language runs on the service in `qchem_workbench.editor` (see "The 3D editor's command language runs on the service"). Its `Structure` uses the same four functions as `Molecule` in `core/molecule.py`: `v1_problems` for the version-1 rules and their messages, `content_hash_of` for the content hash (SHA-256 of key-sorted compact JSON of the elements, the coordinates rounded to 9 decimals, the charge and the multiplicity), and `parse_xyz` and `format_xyz` for XYZ text. A `Structure` may be in a state that version 1 cannot compute, such as an empty structure while drawing or an odd electron count halfway through an edit; `v1_issues()` lists every such problem in the validator's words, and `to_molecule()` gives a `Molecule` only when there is none. Bonds are not part of the content hash, as in `Molecule`, so a change of bond order keeps the hash and still creates a new structure with a parent.

Molfiles and SD files (V2000 and V3000) are read with RDKit's `SDMolSupplier`, unsanitised and with hydrogens kept, so a file opens as written. A bond type other than single, double, triple or aromatic is refused with its atoms, and per-atom formal charges are summed into the structure's total charge.

Element data: covalent radii (Pyykkö and Atsumi, Chem. Eur. J. 2009, 15, 186, single-bond radii) and display colours come from the Blue Obelisk Data Repository's `elements.xml` at commit `abff999b6bc6a893252eed7df0fae52ddfeed9dd` ([COPYING](https://github.com/BlueObelisk/bodr/blob/master/bodr/COPYING), CC0-1.0; the file's own header still says "The MIT License", and both permit this use). Citation: Guha et al., J. Chem. Inf. Model. 2006, 46, 991. On the 3D view's dark background (#14171c), BODR's colours for N, Br, Rb, Pd, I, Cs, Os, Ir, Pb and At fall below WCAG 2.2's 3:1 for non-text marks ([1.4.11](https://www.w3.org/TR/WCAG22/#non-text-contrast)), so `editor/palette.py` lightens them toward white in 5% steps until they pass (nitrogen #0d0dff becomes #4a4aff). The service sends these colours and the view's palette with the command vocabulary, and `tests/unit/editor/test_structure.py` checks every one.

Bond perception (provisional until the chemist collaborator reviews it): a single bond joins two atoms farther apart than 0.4 Å and closer than the sum of their covalent radii plus 0.45 Å. This is the rule in Open Babel's `ConnectTheDots` ([src/mol.cpp](https://github.com/openbabel/openbabel/blob/master/src/mol.cpp), read 2026-11-24: `cutoff = SQUARE(rad[j] + rad[k] + 0.45)` and `if (d2 < 0.16) // 0.4 * 0.4`). Open Babel is GPL-2.0, so only the rule was taken and no code was copied; the radii here are BODR's, not Open Babel's.
```

- [ ] **Step 7: Commit**

```bash
git add src/qchem_workbench/core/molecule.py src/qchem_workbench/editor tests/unit/editor/conftest.py tests/unit/editor/test_structure.py docs/decisions.md
git commit -m "Add the editor's structures and structure files, sharing core/molecule.py's rules, hash and XYZ format, with element colours checked for contrast"
```

---

### Task 2: Measuring and setting distances, angles and dihedrals

**Files:**
- Create: `src/qchem_workbench/editor/geometry.py`
- Test: `tests/unit/editor/test_geometry.py`

**Interfaces:**
- Consumes: `Structure`, `Vec3` (Task 1).
- Produces: `add`, `sub`, `scale`, `dot`, `cross`, `norm`, `unit`, `perpendicular`, `rotate_about(p, origin, axis, angle)`, `wrap_degrees`; `neighbours(s)`, `side(s, start, blocked)`, `fragment(s, atom)`, `check_atoms(s, atoms)`; `Motion(kind, current, atoms, origin, axis, sign)` with `apply(s, delta)`; `measure_distance`, `measure_angle`, `measure_dihedral`, `distance_motion(s, i, j)`, `angle_motion(s, i, j, k)`, `bond_rotation(s, j, k, current=0.0)`, `dihedral_motion(s, i, j, k, l)`, `set_distance`, `set_angle`, `set_dihedral`, `rotate_about_bond(s, j, k, angle)`, `translate_atoms(s, atoms, by)`. Indices are 0-based and angles in degrees.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_geometry.py`:

```python
import pytest

from qchem_workbench.editor.errors import GeometryError
from qchem_workbench.editor.geometry import (
    distance_motion,
    measure_angle,
    measure_dihedral,
    measure_distance,
    rotate_about_bond,
    set_angle,
    set_dihedral,
    set_distance,
    side,
    translate_atoms,
)


def test_waters_o_h_distance_is_0_9578_angstrom(water):
    assert f"{measure_distance(water, 0, 1):.4f}" == "0.9578"


def test_waters_h_o_h_angle_is_104_48_degrees(water):
    assert f"{measure_angle(water, 1, 0, 2):.2f}" == "104.48"


def test_the_chains_1_2_3_4_dihedral_is_0_degrees(chain):
    assert measure_dihedral(chain, 0, 1, 2, 3) == 0


def test_a_dihedral_with_atom_4_moved_to_plus_z_is_plus_90_degrees(chain):
    moved = translate_atoms(chain, [3], (0, -1, 1))
    assert measure_dihedral(moved, 0, 1, 2, 3) == pytest.approx(90, abs=1e-12)


def test_a_dihedral_across_three_atoms_in_a_line_is_refused(chain):
    with pytest.raises(GeometryError, match="straight line"):
        measure_dihedral(translate_atoms(chain, [0], (-1, -1, 0)), 0, 1, 2, 3)


def test_the_side_of_atom_3_away_from_atom_2_holds_atoms_3_4_and_5(chain):
    assert sorted(side(chain, 2, 1)) == [2, 3, 4]


def test_setting_waters_o_h_to_1_angstrom_moves_only_that_hydrogen(water):
    s = set_distance(water, 0, 1, 1.0)
    assert measure_distance(s, 0, 1) == pytest.approx(1.0, abs=1e-12)
    assert (s.coordinates[0], s.coordinates[2]) == (water.coordinates[0], water.coordinates[2])


def test_the_smaller_side_moves_when_the_chains_2_3_bond_is_set_to_2_angstrom(chain, rounded):
    s = set_distance(chain, 2, 1, 2.0)
    assert rounded(s.coordinates) == [[-0.5, 1, 0], [-0.5, 0, 0], [1.5, 0, 0], [1.5, 1, 0],
                                      [1.5, 2, 0]]


def test_a_set_distance_records_the_parent(water):
    assert set_distance(water, 0, 1, 1.0).parent_hash == water.content_hash


def test_a_bond_in_a_ring_cannot_be_lengthened(ring):
    with pytest.raises(GeometryError, match="also joined through other atoms"):
        set_distance(ring, 0, 1, 1.6)


def test_a_length_of_zero_is_refused(water):
    with pytest.raises(GeometryError, match="greater than 0"):
        set_distance(water, 0, 1, 0)


def test_setting_the_chains_1_2_3_angle_to_120_turns_atom_1_about_atom_2(chain, rounded):
    s = set_angle(chain, 0, 1, 2, 120)
    assert measure_angle(s, 0, 1, 2) == pytest.approx(120, abs=1e-10)
    assert rounded(s.coordinates) == [[-0.5, 0.866025, 0], [0, 0, 0], [1.5, 0, 0], [1.5, 1, 0],
                                      [1.5, 2, 0]]


def test_setting_waters_angle_to_109_47_keeps_both_o_h_lengths(water):
    s = set_angle(water, 1, 0, 2, 109.47)
    assert measure_angle(s, 1, 0, 2) == pytest.approx(109.47, abs=1e-10)
    assert measure_distance(s, 0, 1) == pytest.approx(0.9578, abs=1e-4)
    assert measure_distance(s, 0, 2) == pytest.approx(0.9578, abs=1e-4)


def test_an_angle_inside_a_ring_is_refused(ring):
    with pytest.raises(GeometryError, match="also joined through other atoms"):
        set_angle(ring, 0, 1, 2, 70)


def test_setting_1_2_3_4_to_180_rotates_atoms_1_and_2_about_bond_2_3(chain, rounded):
    s = set_dihedral(chain, 0, 1, 2, 3, 180)
    assert measure_dihedral(s, 0, 1, 2, 3) == pytest.approx(180, abs=1e-10)
    assert rounded(s.coordinates) == [[0, -1, 0], [0, 0, 0], [1.5, 0, 0], [1.5, 1, 0],
                                      [1.5, 2, 0]]


@pytest.mark.parametrize("value", [90, -60])
def test_setting_a_dihedral_gives_exactly_that_value(chain, value):
    s = set_dihedral(chain, 0, 1, 2, 3, value)
    assert measure_dihedral(s, 0, 1, 2, 3) == pytest.approx(value, abs=1e-10)


def test_rotating_by_360_degrees_returns_every_atom_to_its_place(chain, rounded):
    assert rounded(rotate_about_bond(chain, 1, 2, 360).coordinates) == rounded(chain.coordinates)


def test_a_ring_bond_cannot_be_rotated(ring):
    with pytest.raises(GeometryError, match="also joined through other atoms"):
        rotate_about_bond(ring, 0, 1, 30)


def test_the_distance_motion_names_the_moving_atoms_and_the_direction(chain):
    motion = distance_motion(chain, 2, 1)
    assert (sorted(motion.atoms), motion.axis, motion.sign, motion.current) == (
        [0, 1], (-1.0, 0.0, 0.0), 1.0, 1.5)
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_geometry.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.editor.geometry'`.

- [ ] **Step 2: Write the geometry**

`src/qchem_workbench/editor/geometry.py`:

```python
"""Measuring and setting distances, angles and dihedrals, and the vector arithmetic they use.

Setting a value moves a whole side of the structure: the atoms reachable from one end without
passing through the other. The smaller side moves, and the side of the last atom named moves
when the two are the same size, as ChimeraX's `bond length` and `torsion` do by default
(docs/decisions.md, "Which side moves"). Each setter is built from a Motion, the rigid motion
of one side; the service sends the same Motion to the browser, which previews a drag with it
(api/editor.py, PreviewOut). Indices are 0-based and angles are in degrees.
"""

import math
from dataclasses import dataclass

from .errors import GeometryError
from .structure import Structure, Vec3


def add(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def scale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def norm(a: Vec3) -> float:
    return math.hypot(a[0], a[1], a[2])


def unit(a: Vec3) -> Vec3:
    n = norm(a)
    if n == 0:
        raise GeometryError("cannot take the direction of a zero vector")
    return scale(a, 1 / n)


def perpendicular(a: Vec3) -> Vec3:
    """A unit vector perpendicular to a, chosen the same way every time."""
    trial = (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 * norm(a) else (0.0, 1.0, 0.0)
    return unit(cross(a, trial))


def rotate_about(p: Vec3, origin: Vec3, axis: Vec3, angle: float) -> Vec3:
    """Rotates p by angle (radians, right-hand rule) about the line through origin along axis,
    with Rodrigues' rotation formula."""
    k = unit(axis)
    v = sub(p, origin)
    c, s = math.cos(angle), math.sin(angle)
    rotated = add(add(scale(v, c), scale(cross(k, v), s)), scale(k, dot(k, v) * (1 - c)))
    return add(rotated, origin)


def wrap_degrees(value: float) -> float:
    """An angle in degrees wrapped into (-180, 180]."""
    x = math.fmod(value, 360.0)
    if x <= -180:
        x += 360
    if x > 180:
        x -= 360
    return x


def neighbours(s: Structure) -> list[list[int]]:
    out: list[list[int]] = [[] for _ in s.elements]
    for bond in s.bonds:
        out[bond.a].append(bond.b)
        out[bond.b].append(bond.a)
    return out


def side(s: Structure, start: int, blocked: int) -> set[int]:
    """The atoms reachable from start through bonds without visiting blocked, start included."""
    adjacent = neighbours(s)
    seen, queue = {start}, [start]
    while queue:
        atom = queue.pop()
        for nxt in adjacent[atom]:
            if nxt != blocked and nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def fragment(s: Structure, atom: int) -> set[int]:
    """The atoms bonded, directly or through others, to atom: its molecule within a scene."""
    return side(s, atom, -1)


def check_atoms(s: Structure, atoms) -> None:
    for atom in atoms:
        if not 0 <= atom < len(s.elements):
            raise GeometryError(f"there is no atom {atom + 1}")
    if len(set(atoms)) != len(atoms):
        raise GeometryError("the atoms must be different")


def _moving_side(s: Structure, fixed: int, moving: int, what: str) -> tuple[set[int], bool]:
    """The atoms that move when the bond fixed-moving changes, and whether they are the moving
    end's side (True) or the fixed end's side (False)."""
    moving_set = side(s, moving, fixed)
    fixed_set = side(s, fixed, moving)
    if moving_set & fixed_set:
        raise GeometryError(
            f"atoms {fixed + 1} and {moving + 1} are also joined through other atoms (for example "
            f"in a ring), so one side cannot move alone to change the {what}")
    return (moving_set, True) if len(moving_set) <= len(fixed_set) else (fixed_set, False)


@dataclass(frozen=True)
class Motion:
    """How one side moves when a measured value changes by delta. For a distance the atoms
    translate by axis * sign * delta (Å); for an angle or dihedral they rotate by
    sign * delta degrees about the line through origin along axis."""

    kind: str  # "distance", "angle" or "dihedral"
    current: float
    atoms: frozenset[int]
    origin: Vec3
    axis: Vec3
    sign: float

    def apply(self, s: Structure, delta: float) -> Structure:
        if self.kind == "distance":
            shift = scale(self.axis, self.sign * delta)
            move = lambda p: add(p, shift)  # noqa: E731
        else:
            angle = math.radians(self.sign * delta)
            move = lambda p: rotate_about(p, self.origin, self.axis, angle)  # noqa: E731
        return s.derive(coordinates=tuple(move(p) if i in self.atoms else p
                                          for i, p in enumerate(s.coordinates)))


def measure_distance(s: Structure, i: int, j: int) -> float:
    check_atoms(s, [i, j])
    return math.dist(s.coordinates[i], s.coordinates[j])


def measure_angle(s: Structure, i: int, j: int, k: int) -> float:
    """The angle i-j-k in degrees, with j at the vertex."""
    check_atoms(s, [i, j, k])
    u = sub(s.coordinates[i], s.coordinates[j])
    w = sub(s.coordinates[k], s.coordinates[j])
    if norm(u) == 0 or norm(w) == 0:
        raise GeometryError("two of the atoms are at the same place")
    return math.degrees(math.atan2(norm(cross(u, w)), dot(u, w)))


def measure_dihedral(s: Structure, i: int, j: int, k: int, l: int) -> float:  # noqa: E741
    """The dihedral i-j-k-l in degrees, in (-180, 180], with the IUPAC sign convention."""
    check_atoms(s, [i, j, k, l])
    a, b, c, d = (s.coordinates[n] for n in (i, j, k, l))
    b1, b2, b3 = sub(b, a), sub(c, b), sub(d, c)
    n1, n2 = cross(b1, b2), cross(b2, b3)
    if norm(n1) < 1e-12 or norm(n2) < 1e-12:
        raise GeometryError("three of the atoms are in a straight line, so the dihedral is "
                            "undefined")
    return wrap_degrees(math.degrees(math.atan2(norm(b2) * dot(b1, n2), dot(n1, n2))))


def distance_motion(s: Structure, i: int, j: int) -> Motion:
    current = measure_distance(s, i, j)
    if current == 0:
        raise GeometryError("the two atoms are at the same place")
    atoms, moves_j = _moving_side(s, i, j, "distance")
    axis = unit(sub(s.coordinates[j], s.coordinates[i]))
    return Motion("distance", current, frozenset(atoms), s.coordinates[i], axis,
                  1.0 if moves_j else -1.0)


def angle_motion(s: Structure, i: int, j: int, k: int) -> Motion:
    current = measure_angle(s, i, j, k)
    # The side of k, or everything else (which holds i), turns rigidly about the vertex j.
    atoms, moves_k = _moving_side(s, j, k, "angle")
    u = sub(s.coordinates[i], s.coordinates[j])
    w = sub(s.coordinates[k], s.coordinates[j])
    axis = cross(u, w)
    axis = unit(axis) if norm(axis) >= 1e-12 else perpendicular(u)
    return Motion("angle", current, frozenset(atoms), s.coordinates[j], axis,
                  1.0 if moves_k else -1.0)


def bond_rotation(s: Structure, j: int, k: int, current: float = 0.0) -> Motion:
    """The rotation of the side of k about the bond j-k (or of the side of j the other way)."""
    check_atoms(s, [j, k])
    axis = sub(s.coordinates[k], s.coordinates[j])
    if norm(axis) == 0:
        raise GeometryError("the two atoms are at the same place")
    atoms, moves_k = _moving_side(s, j, k, "dihedral")
    return Motion("dihedral", current, frozenset(atoms), s.coordinates[j], unit(axis),
                  1.0 if moves_k else -1.0)


def dihedral_motion(s: Structure, i: int, j: int, k: int, l: int) -> Motion:  # noqa: E741
    return bond_rotation(s, j, k, measure_dihedral(s, i, j, k, l))


def set_distance(s: Structure, i: int, j: int, value: float) -> Structure:
    check_atoms(s, [i, j])
    if not value > 0:
        raise GeometryError("a distance must be greater than 0 Å")
    motion = distance_motion(s, i, j)
    return motion.apply(s, value - motion.current)


def set_angle(s: Structure, i: int, j: int, k: int, value: float) -> Structure:
    check_atoms(s, [i, j, k])
    if not 0 < value <= 180:
        raise GeometryError("an angle must be greater than 0° and at most 180°")
    motion = angle_motion(s, i, j, k)
    return motion.apply(s, value - motion.current)


def set_dihedral(s: Structure, i: int, j: int, k: int, l: int, value: float) -> Structure:  # noqa: E741
    motion = dihedral_motion(s, i, j, k, l)
    return motion.apply(s, wrap_degrees(value - motion.current))


def rotate_about_bond(s: Structure, j: int, k: int, angle: float) -> Structure:
    return bond_rotation(s, j, k).apply(s, angle)


def translate_atoms(s: Structure, atoms, by: Vec3) -> Structure:
    """Moves the given atoms by a displacement in Å."""
    check_atoms(s, list(atoms))
    moved = set(atoms)
    return s.derive(coordinates=tuple(add(p, by) if i in moved else p
                                      for i, p in enumerate(s.coordinates)))
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor/test_geometry.py -q`
Expected: PASS (20 passed). Water's O-H distance is 0.9578 Å and its angle 104.48°, which are √(0.7572² + 0.5865²) and 2·atan(0.7572/0.5865) for the fixture's coordinates.

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/geometry.py tests/unit/editor/test_geometry.py
git commit -m "Measure and set distances, angles and dihedrals by moving the smaller side, refusing ring bonds"
```

---

### Task 3: The selection language

**Files:**
- Create: `src/qchem_workbench/editor/selection.py`
- Test: `tests/unit/editor/test_selection.py`

**Interfaces:**
- Consumes: `neighbours`, `fragment` (Task 2); `ATOMIC_NUMBER`, `normalise_symbol` (`core/elements.py`).
- Produces: `parse_selection(text) -> Node`, `evaluate_selection(text, structure, current=()) -> list[int]` (sorted, 0-based), `index_selection(atoms) -> str` (for example `"index 1-3+7"`), `SELECTION_KEYWORDS`.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_selection.py`:

```python
import pytest

from qchem_workbench.editor.errors import SelectionError
from qchem_workbench.editor.selection import evaluate_selection, index_selection


def select(structure, text, current=()):
    """The 1-based atoms a selection names, as researchers write them."""
    return [i + 1 for i in evaluate_selection(text, structure, current)]


@pytest.mark.parametrize("text, expected", [
    ("all", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
    ("*", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
    ("none", []),
    ("elem O", [3]),
    ("e. c", [1, 2]),
    ("elem C+O", [1, 2, 3]),
    ("symbol O", [3]),
    ("hydrogens", [4, 5, 6, 7, 8, 9]),
    ("h.", [4, 5, 6, 7, 8, 9]),
    ("index 1-3+9", [1, 2, 3, 9]),
    ("idx. 2", [2]),
    ("4", [4]),
    ("1-2+5", [1, 2, 5]),
])
def test_a_selection_keyword_selects_the_atoms_it_names(ethanol, text, expected):
    assert select(ethanol, text) == expected


@pytest.mark.parametrize("text, expected", [
    ("not hydrogen", [1, 2, 3]),
    ("! h.", [1, 2, 3]),
    ("elem C and index 2-9", [2]),
    ("elem C & index 2-9", [2]),
    ("elem O or index 1", [1, 3]),
    ("elem O | index 1", [1, 3]),
    ("not elem H and not elem O", [1, 2]),
    ("not (elem H or elem O)", [1, 2]),
    ("elem H or elem O and index 3", [3, 4, 5, 6, 7, 8, 9]),
    ("hydrogens within 1.2 of elem O", [9]),
    ("within 1.2 of elem O", [3, 9]),
    ("w. 1.2 of elem O", [3, 9]),
    ("neighbor elem O", [2, 9]),
    ("nbr. index 1", [2, 4, 5, 6]),
    ("bymolecule index 9", [1, 2, 3, 4, 5, 6, 7, 8, 9]),
])
def test_a_selection_operator_combines_the_atoms_as_pymol_does(ethanol, text, expected):
    assert select(ethanol, text) == expected


def test_sele_is_the_current_selection(ethanol):
    assert select(ethanol, "sele and elem C", current=(0, 2, 3)) == [1]


@pytest.mark.parametrize("text, message", [
    ("index 12", "there is no atom 12; the structure has 9 atoms"),
    ("elem Xq", "Xq is not an element symbol"),
    ("resn ALA", "resn needs residue, chain or atom-name information"),
    ("chain A", "chain needs residue, chain or atom-name information"),
    ("(elem O", 'a "(" has no matching ")"'),
    ("elem O banana", 'did not expect "banana" here'),
    ("carbon", '"carbon" is not a selection keyword'),
    ("", "the selection is empty"),
    ("within 3 elem O", 'within needs "of"'),
])
def test_a_selection_that_cannot_be_read_is_refused_with_a_reason(ethanol, text, message):
    with pytest.raises(SelectionError) as caught:
        select(ethanol, text)
    assert message in str(caught.value)


def test_atoms_0_1_2_6_and_8_are_written_as_index_1_3_7_9():
    assert index_selection([8, 0, 2, 1, 6]) == "index 1-3+7+9"


def test_no_atoms_are_written_as_none():
    assert index_selection([]) == "none"
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_selection.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.editor.selection'`.

- [ ] **Step 2: Write the selection language**

`src/qchem_workbench/editor/selection.py`:

```python
"""The selection language: a subset of PyMOL's word-based selection algebra (spec section 4,
"Selections"; docs/decisions.md, "Selection language"). Atom indices are 1-based, as PyMOL's
`index` is. Bare indices and ranges ("3", "1-5+7") work anywhere a selection is expected.
"""

import math
import re
from dataclasses import dataclass

from ..core.elements import ATOMIC_NUMBER, normalise_symbol
from .errors import SelectionError
from .geometry import fragment, neighbours
from .structure import Structure

# Keywords and their short forms, for completion and help.
SELECTION_KEYWORDS: tuple[str, ...] = (
    "all", "none", "sele", "hydrogens", "hydrogen", "h.", "elem", "e.", "symbol", "index", "idx.",
    "not", "and", "or", "within", "w.", "of", "neighbor", "nbr.", "bymolecule", "bm.",
)

_RESIDUE_KEYWORDS = {"resn", "r.", "resi", "i.", "chain", "c.", "name", "n.", "segi", "s.",
                     "model", "m.", "byres", "br."}
_TOKEN = re.compile(r"[()!&|]|[^\s()!&|]+")
_RANGE_LIST = re.compile(r"^\d+(-\d+)?(\+\d+(-\d+)?)*$")


@dataclass(frozen=True)
class Node:
    kind: str
    left: "Node | None" = None
    right: "Node | None" = None
    symbols: tuple[str, ...] = ()
    ranges: tuple[tuple[int, int], ...] = ()
    distance: float = 0.0


def _ranges(token: str) -> tuple[tuple[int, int], ...]:
    if not _RANGE_LIST.match(token):
        raise SelectionError(f'"{token}" is not an index list such as 1-5+7')
    out = []
    for part in token.split("+"):
        first, _, last = part.partition("-")
        lo, hi = int(first), int(last or first)
        if lo < 1 or hi < lo:
            raise SelectionError(f'"{part}" is not a range of atom indices')
        out.append((lo, hi))
    return tuple(out)


class _Parser:
    def __init__(self, tokens: list[str]):
        self.tokens, self.position = tokens, 0

    def parse(self) -> Node:
        if not self.tokens:
            raise SelectionError("the selection is empty")
        node = self.disjunction()
        if self.position < len(self.tokens):
            raise SelectionError(f'did not expect "{self.tokens[self.position]}" here')
        return node

    def peek(self) -> str | None:
        return self.tokens[self.position].lower() if self.position < len(self.tokens) else None

    def next(self, what: str) -> str:
        if self.position >= len(self.tokens):
            raise SelectionError(f"the selection ends where {what} was expected")
        self.position += 1
        return self.tokens[self.position - 1]

    def disjunction(self) -> Node:
        left = self.conjunction()
        while self.peek() in ("or", "|"):
            self.position += 1
            left = Node("or", left, self.conjunction())
        return left

    def conjunction(self) -> Node:
        left = self.unary()
        while self.peek() in ("and", "&"):
            self.position += 1
            left = Node("and", left, self.unary())
        return left

    def unary(self) -> Node:
        word = self.peek()
        if word in ("not", "!"):
            self.position += 1
            return Node("not", self.unary())
        if word in ("neighbor", "nbr."):
            self.position += 1
            return Node("neighbor", self.unary())
        if word in ("bymolecule", "bm."):
            # PyMOL gives "by" operators weak priority: `bm. a or b` means `bm. (a or b)`.
            self.position += 1
            return Node("bymolecule", self.disjunction())
        subject = self.primary()
        while self.peek() in ("within", "w."):
            self.position += 1
            subject = self.within(subject)
        return subject

    def within(self, subject: Node) -> Node:
        text = self.next("a distance in Å")
        try:
            distance = float(text)
        except ValueError:
            distance = math.nan
        if not distance >= 0:
            raise SelectionError("within needs a distance in Å, for example within 3 of sele")
        if self.next('"of"').lower() != "of":
            raise SelectionError('within needs "of", for example within 3 of sele')
        return Node("within", subject, self.unary(), distance=distance)

    def primary(self) -> Node:
        raw = self.next("an atom selection")
        word = raw.lower()
        if word == "(":
            inner = self.disjunction()
            if self.peek() != ")":
                raise SelectionError('a "(" has no matching ")"')
            self.position += 1
            return inner
        if word in ("all", "*"):
            return Node("all")
        if word == "none":
            return Node("none")
        if word == "sele":
            return Node("current")
        if word in ("hydrogens", "hydrogen", "h."):
            return Node("hydrogens")
        if word in ("elem", "e.", "symbol"):
            symbols = tuple(normalise_symbol(s) for s in self.next("an element symbol").split("+"))
            for symbol in symbols:
                if symbol not in ATOMIC_NUMBER:
                    raise SelectionError(f"{symbol} is not an element symbol")
            return Node("elements", symbols=symbols)
        if word in ("index", "idx."):
            return Node("indices", ranges=_ranges(self.next("atom indices")))
        if word in ("within", "w."):
            return self.within(Node("all"))
        if word in _RESIDUE_KEYWORDS:
            raise SelectionError(f"{raw} needs residue, chain or atom-name information, which "
                                 "this structure does not carry")
        if _RANGE_LIST.match(raw):
            return Node("indices", ranges=_ranges(raw))
        raise SelectionError(f'"{raw}" is not a selection keyword; type help select for the list')


def parse_selection(text: str) -> Node:
    return _Parser(_TOKEN.findall(text)).parse()


def _evaluate(node: Node, s: Structure, current: tuple[int, ...]) -> set[int]:
    every = set(range(len(s.elements)))
    match node.kind:
        case "all":
            return every
        case "none":
            return set()
        case "current":
            return set(current)
        case "hydrogens":
            return {i for i in every if s.elements[i] == "H"}
        case "elements":
            return {i for i in every if s.elements[i] in node.symbols}
        case "indices":
            out = set()
            for lo, hi in node.ranges:
                if hi > len(s.elements):
                    raise SelectionError(f"there is no atom {hi}; the structure has "
                                         f"{len(s.elements)} atoms")
                out.update(range(lo - 1, hi))
            return out
        case "not":
            return every - _evaluate(node.left, s, current)
        case "and":
            return _evaluate(node.left, s, current) & _evaluate(node.right, s, current)
        case "or":
            return _evaluate(node.left, s, current) | _evaluate(node.right, s, current)
        case "within":
            of = _evaluate(node.right, s, current)
            return {i for i in _evaluate(node.left, s, current)
                    if any(math.dist(s.coordinates[i], s.coordinates[j]) <= node.distance
                           for j in of)}
        case "neighbor":
            operand = _evaluate(node.left, s, current)
            adjacent = neighbours(s)
            return {j for i in operand for j in adjacent[i]} - operand
        case "bymolecule":
            return {j for i in _evaluate(node.left, s, current) for j in fragment(s, i)}
    raise SelectionError(f"unknown selection node {node.kind}")


def evaluate_selection(text: str, s: Structure, current=()) -> list[int]:
    """The 0-based indices, in ascending order, of the atoms a selection names."""
    return sorted(_evaluate(parse_selection(text), s, tuple(current)))


def index_selection(atoms) -> str:
    """0-based atom indices as the shortest 1-based index selection, for example "index 1-3+7"."""
    values = sorted({a + 1 for a in atoms})
    if not values:
        return "none"
    parts, start, previous = [], values[0], values[0]
    for value in values[1:] + [None]:
        if value is not None and value == previous + 1:
            previous = value
            continue
        parts.append(str(start) if start == previous else f"{start}-{previous}")
        if value is not None:
            start = previous = value
    return "index " + "+".join(parts)
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor/test_selection.py -q`
Expected: PASS (40 passed).

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/selection.py tests/unit/editor/test_selection.py
git commit -m "Add the selection language: a PyMOL-style subset for small molecules, with 1-based indices"
```

---

### Task 4: The command model: session, undo and redo, log and replay

**Files:**
- Create: `src/qchem_workbench/editor/state.py`, `commands.py`, `parsing.py`, `session.py`, `log.py`, `edits.py`, `vocabulary.py`, `builtin/__init__.py`, `builtin/basic.py`
- Test: `tests/unit/editor/test_session.py`, `tests/unit/editor/test_log.py`, `tests/unit/editor/test_editor_invariants.py`

**Interfaces:**
- Consumes: Tasks 1 to 3.
- Produces:
  - `state.py`: `SceneEntry(id, structure)`, `EditorState(entries, active=0, selection=())`, `scene_state(structures=())` (entry ids `m1`, `m2` and so on; one empty structure when none is given), `active_structure(state)`, `with_structure(state, structure, selection=None)`, `with_selection(state, selection)`.
  - `commands.py`: `ArgKind`, `CommandKind = "edit" | "select" | "history" | "info" | "interface"`, `ArgSpec(name, kind, prompt, optional=False, selection_default=False, choices=())`, `AtomAnchor(atom)`, `PointAnchor(point)`, `Action(name, args)`, `RunResult(state=None, message=None, action=None)`, `CommandSpec(name, aliases, kind, summary, usage, example, args, run, kind_for=None, chemistry=False)`, `Registry` with `add`, `get`, `all`, `words`.
  - `parsing.py`: `ParsedLine(spec, texts)`, `strip_comment(line)`, `split_arguments(spec, rest)`, `parse_line(registry, line)`, `format_line(spec, texts)`, `resolve_argument(arg, text, state, registry=None)`, `ResolvedLine(values, texts)`, `resolve_arguments(spec, texts, state, registry=None)`.
  - `session.py`: `Source = "typed" | "hotkey" | "mouse" | "script"`, `Route = "cli" | "interface"`, `LogEntry(line, source, kind, hash, chemistry, route=None, actor=None)`, `Outcome(ok, line, kind=None, message=None, error=None, action=None)`, `Session(registry, initial)` with `state`, `initial`, `log`, `revision`, `can_undo`, `can_redo`, `run(line, source="typed", *, route=None, actor=None) -> Outcome`.
  - `log.py`: `LOG_HEADER`, `format_log(initial, entries)`, `LogLine(line, result)`, `ParsedLog(start_hash, lines)`, `parse_log(text)`, `replay_log(session, text, *, route=None, actor=None) -> int`.
  - `edits.py`: `check_atom`, `delete_atoms`, `set_element`, `find_bond`, `set_bond`, `remove_bond`, `bonded_position`, `add_atom(s, element, position, bond_to=None)`.
  - `builtin/basic.py`: `SELECT`, `DELETE`, `UNDO`, `REDO`, `help_command(registry)`, `atom_count(n)`; `vocabulary.py`: `STRUCTURE_COMMANDS`, `default_registry()`.

`CommandSpec.chemistry` and `LogEntry.chemistry` mark commands whose result comes from RDKit or the symmetry code; Plan 5b's chemistry commands set them, and the log then records each such command's resulting hash for replay to check.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_session.py`:

```python
import pytest

from qchem_workbench.editor.errors import CommandError
from qchem_workbench.editor.parsing import parse_line, split_arguments, strip_comment
from qchem_workbench.editor.session import LogEntry, Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.structure import Bond
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()


def session(structure=None) -> Session:
    return Session(REGISTRY, scene_state([structure] if structure else []))


@pytest.mark.parametrize("word, name", [("del 1", "delete"), ("remove 1", "delete"),
                                        ("sel 1", "select"), ("DELETE 1", "delete")])
def test_an_alias_or_any_letter_case_names_the_same_command(word, name):
    assert parse_line(REGISTRY, word).spec.name == name


def test_a_selection_that_is_the_last_argument_takes_the_rest_of_the_line():
    assert split_arguments(REGISTRY.get("delete"), "not hydrogen and elem C") == [
        "not hydrogen and elem C"]


def test_a_comment_after_a_hash_and_a_space_is_ignored():
    assert parse_line(REGISTRY, "delete 1  # mouse").texts == ("1",)


def test_a_hash_inside_a_word_is_not_a_comment():
    assert strip_comment("color #12ab34, 1  # typed") == "color #12ab34, 1"


def test_an_unknown_command_is_refused():
    with pytest.raises(CommandError, match='unknown command "frobnicate"'):
        parse_line(REGISTRY, "frobnicate 1")


def test_every_command_has_a_full_name_an_alias_a_usage_and_an_example():
    for spec in REGISTRY.all():
        assert spec.aliases, spec.name
        assert spec.usage.startswith(spec.name), spec.name
        assert spec.example.split(" ")[0] == spec.name, spec.name


def test_select_sets_the_selection_and_reports_the_count(ethanol):
    s = session(ethanol)
    outcome = s.run("select elem C")
    assert (outcome.ok, outcome.message, s.state.selection) == (True, "2 atoms selected", (0, 1))


def test_delete_removes_atoms_and_renumbers_the_bonds(water):
    s = session(water)
    s.run("delete 2")
    structure = active_structure(s.state)
    assert (structure.elements, structure.bonds) == (("O", "H"), (Bond(0, 1, 1.0),))


def test_delete_without_atoms_uses_the_selection_and_logs_it_as_sele(water):
    s = session(water)
    s.run("select hydrogens")
    outcome = s.run("delete")
    assert (outcome.ok, outcome.line) == (True, "delete sele")
    assert active_structure(s.state).elements == ("O",)


def test_delete_without_atoms_or_a_selection_fails_and_names_what_is_missing(water):
    outcome = session(water).run("delete")
    assert not outcome.ok and outcome.error.startswith("delete needs atoms")


def test_help_delete_shows_the_syntax_aliases_and_an_example():
    outcome = session().run("help delete")
    assert (outcome.kind, outcome.message) == (
        "info", "delete: Delete atoms and their bonds.\nusage: delete <atoms>\n"
                "aliases: del, remove\nexample: delete hydrogens")


def test_help_through_an_alias_shows_the_full_command():
    assert session().run("h sel").message.split("\n")[0] == "select: Select atoms."


def test_each_edit_records_the_hash_of_the_structure_before_it_as_the_parent(water):
    s = session(water)
    s.run("delete 3")
    assert active_structure(s.state).parent_hash == water.content_hash


def test_undo_with_nothing_to_undo_is_refused():
    outcome = session().run("undo")
    assert (outcome.ok, outcome.error) == (False, "nothing to undo")


def test_undo_does_not_step_through_selections(water):
    s = session(water)
    for line in ("delete 3", "select 1", "undo"):
        s.run(line)
    assert active_structure(s.state).elements == ("O", "H", "H")


def test_a_new_edit_after_undo_clears_redo(water):
    s = session(water)
    for line in ("delete 3", "undo", "delete 2"):
        s.run(line)
    assert s.run("redo").error == "nothing to redo"


def test_a_failed_command_changes_nothing_and_is_not_logged(water):
    s = session(water)
    before = s.state
    outcome = s.run("delete 12")
    assert outcome.error == "there is no atom 12; the structure has 3 atoms"
    assert (s.state is before, s.log, s.revision) == (True, [], 0)


def test_the_log_records_the_canonical_line_the_source_the_route_the_actor_and_the_hash(water):
    s = session(water)
    s.run("del 3", "hotkey", route="interface", actor="Ada")
    assert s.log == [LogEntry("delete 3", "hotkey", "edit",
                              active_structure(s.state).content_hash, False, "interface",
                              "Ada")]


def test_every_change_of_state_raises_the_revision(water):
    s = session(water)
    for line in ("select 1", "delete 3", "undo", "help"):
        s.run(line)
    assert s.revision == 3
```

`tests/unit/editor/test_log.py`:

```python
import pytest

from qchem_workbench.editor.errors import ReplayError
from qchem_workbench.editor.log import format_log, parse_log, replay_log
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()
WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


def session(structure) -> Session:
    return Session(REGISTRY, scene_state([structure]))


def test_a_log_names_its_starting_structure_one_command_per_line_and_how_each_was_made(water):
    s = session(water)
    s.run("delete 3", "mouse", route="interface")
    s.run("delete 2", "script", route="cli", actor="agent-1")
    assert format_log(s.initial, s.log) == (
        f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3  # mouse interface\n"
        "delete 2  # script cli actor agent-1\n")


def test_a_parsed_log_keeps_the_start_and_each_line_without_its_comment():
    parsed = parse_log(f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3  # typed\n\n")
    assert (parsed.start_hash, [line.line for line in parsed.lines]) == (WATER_HASH, ["delete 3"])


def test_a_log_refuses_to_replay_onto_a_different_structure(chain):
    text = f"# qcw editor log 1\n# start {WATER_HASH}\ndelete 3\n"
    with pytest.raises(ReplayError, match="the log starts from sha256:cc6cb0c4"):
        replay_log(session(chain), text)


def test_replay_stops_at_the_first_failing_line_and_names_it(water):
    with pytest.raises(ReplayError) as caught:
        replay_log(session(water), "delete 3\ndelete 3\n")
    assert (str(caught.value), caught.value.ran) == (
        'line 2, "delete 3": there is no atom 3; the structure has 2 atoms', 1)


def test_replayed_lines_stay_in_the_session_and_undo_takes_them_back(water):
    s = session(water)
    assert replay_log(s, "delete 3\ndelete 2\n") == 2
    s.run("undo")
    s.run("undo")
    assert active_structure(s.state) is water
```

`tests/unit/editor/test_editor_invariants.py` (Tasks 5 and 6 extend it):

```python
"""The 3D editor's guarantees, one test each, named in plain English (spec section 7)."""

import pytest

from qchem_workbench.editor.log import format_log, replay_log
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()

# One example line for every edit command, each valid on ethanol. Later tasks add to it.
EDIT_EXAMPLES = {
    "delete": "delete 9",
}


def test_every_edit_command_has_an_example_in_this_suite():
    edits = sorted(s.name for s in REGISTRY.all() if s.kind == "edit")
    assert sorted(EDIT_EXAMPLES) == edits


@pytest.mark.parametrize("line", EDIT_EXAMPLES.values(), ids=EDIT_EXAMPLES.keys())
def test_every_edit_can_be_undone_and_redone_to_the_identical_structure(ethanol, line):
    s = Session(REGISTRY, scene_state([ethanol]))
    assert s.run(line).ok
    after = active_structure(s.state)
    assert after != ethanol
    s.run("undo")
    assert active_structure(s.state) is ethanol
    s.run("redo")
    assert active_structure(s.state) is after


@pytest.mark.parametrize("line", EDIT_EXAMPLES.values(), ids=EDIT_EXAMPLES.keys())
def test_every_edit_creates_a_new_structure_that_records_its_parent(ethanol, line):
    s = Session(REGISTRY, scene_state([ethanol]))
    s.run(line)
    assert active_structure(s.state).parent_hash == ethanol.content_hash


def test_replaying_a_structures_command_log_reproduces_the_same_structure(chain):
    s = Session(REGISTRY, scene_state([chain]))
    for line in ("select 5", "delete sele", "select 1", "delete", "undo", "redo", "delete 2"):
        assert s.run(line).ok, line
    replayed = Session(REGISTRY, scene_state([chain]))
    replay_log(replayed, format_log(s.initial, s.log))
    assert active_structure(replayed.state) == active_structure(s.state)


def test_every_edit_made_with_the_mouse_a_hotkey_or_a_typed_command_appears_in_the_log(ethanol):
    s = Session(REGISTRY, scene_state([ethanol]))
    s.run("delete 9", "typed")
    s.run("delete 8", "hotkey")
    s.run("delete 7", "mouse")
    assert [(e.line, e.source) for e in s.log] == [
        ("delete 9", "typed"), ("delete 8", "hotkey"), ("delete 7", "mouse")]


def test_no_command_waits_for_input_a_missing_argument_fails_and_names_it(water):
    s = Session(REGISTRY, scene_state([water]))
    for spec in REGISTRY.all():
        required = [a for a in spec.args if not a.optional and not a.selection_default]
        if required:
            outcome = s.run(spec.name)
            assert not outcome.ok and outcome.error.startswith(
                f"{spec.name} needs {required[0].name}"), spec.name


def test_every_edit_records_the_route_and_actor_that_made_it(water):
    s = Session(REGISTRY, scene_state([water]))
    s.run("delete 3", "script", route="cli", actor="agent-1")
    assert (s.log[0].route, s.log[0].actor) == ("cli", "agent-1")
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_session.py tests/unit/editor/test_log.py tests/unit/editor/test_editor_invariants.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.editor.parsing'`.

- [ ] **Step 2: Write the state, the command types and the parser**

`src/qchem_workbench/editor/state.py`:

```python
"""The editor's state: the structures of the scene, the active one, and the selection. It is
immutable; a command returns a new state, and undo returns to the identical earlier one."""

from dataclasses import dataclass, replace

from .structure import Structure


@dataclass(frozen=True)
class SceneEntry:
    """One structure in the scene. Its id stays the same across edits."""

    id: str
    structure: Structure


@dataclass(frozen=True)
class EditorState:
    entries: tuple[SceneEntry, ...]
    active: int = 0
    # 0-based indices into the active structure, ascending.
    selection: tuple[int, ...] = ()


def scene_state(structures=()) -> EditorState:
    """A scene holding the given structures, the first one active; an empty structure when
    none is given. Entry ids are m1, m2 and so on."""
    structures = list(structures) or [Structure()]
    return EditorState(entries=tuple(SceneEntry(f"m{i + 1}", s) for i, s in enumerate(structures)))


def active_structure(state: EditorState) -> Structure:
    return state.entries[state.active].structure


def with_structure(state: EditorState, structure: Structure, selection=None) -> EditorState:
    """The state with the active structure replaced. Selected atoms that no longer exist are
    dropped."""
    entries = tuple(SceneEntry(e.id, structure) if i == state.active else e
                    for i, e in enumerate(state.entries))
    kept = tuple(i for i in (state.selection if selection is None else selection)
                 if i < len(structure.elements))
    return replace(state, entries=entries, selection=tuple(sorted(set(kept))))


def with_selection(state: EditorState, selection) -> EditorState:
    return replace(state, selection=tuple(sorted(set(selection))))
```

`src/qchem_workbench/editor/commands.py`:

```python
"""What a command is: its names, its arguments with their prompts, what it changes, and the
function that applies it. The registry holds the vocabulary by full name and every alias."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from .state import EditorState

ArgKind = Literal[
    "atom",  # a selection that names exactly one atom
    "atoms",  # any selection
    "number",
    "integer",
    "element",
    "choice",
    "vector",  # three numbers, x y z in Å
    "anchor",  # one atom, or a point written as x y z in Å
    "text",  # free text; as the last argument it takes the rest of the line, commas included
    "command",  # a command name, for help
]

# What a command does to the session:
# - "edit" changes a structure; it is undoable and logged.
# - "select" changes only the selection or the active structure; it is logged so a replay can
#   repeat later edits, and undo does not step through it.
# - "history" is undo and redo; logged, and handled by the session.
# - "info" reports something (measurements, help); not logged.
# - "interface" acts on the editor window (tools, hotkeys, the view); not logged, and refused on
#   the command line, which has no window.
CommandKind = Literal["edit", "select", "history", "info", "interface"]


@dataclass(frozen=True)
class ArgSpec:
    name: str
    kind: ArgKind
    # The command line's prompt, for example "pick the first atom or type its index".
    prompt: str
    optional: bool = False
    # For "atoms": use the current selection when it is not empty and the argument is missing.
    selection_default: bool = False
    choices: tuple[str, ...] = ()


@dataclass(frozen=True)
class AtomAnchor:
    atom: int


@dataclass(frozen=True)
class PointAnchor:
    point: tuple[float, float, float]


@dataclass(frozen=True)
class Action:
    """Something the editor window does for an interface command, such as switching tool or
    turning the view. The browser carries it out; the structure does not change."""

    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RunResult:
    state: EditorState | None = None
    message: str | None = None
    action: Action | None = None


@dataclass(frozen=True)
class CommandSpec:
    name: str
    aliases: tuple[str, ...]
    kind: CommandKind
    summary: str
    usage: str
    example: str
    args: tuple[ArgSpec, ...]
    run: Callable[[EditorState, list[Any]], RunResult]
    # Some commands are an edit only with certain arguments: `distance 1, 2` measures and
    # `distance 1, 2, 1.5` sets. This gives the kind for the resolved argument values.
    kind_for: Callable[[list[Any]], CommandKind] | None = None
    # True for commands whose result comes from RDKit or the symmetry code (Plan 5b). Their log
    # lines record the resulting content hash, and replay checks it, because a library update
    # can change the answer.
    chemistry: bool = False


class Registry:
    """The command vocabulary: each command by its full name and by every alias."""

    def __init__(self, specs=()):
        self._by_word: dict[str, CommandSpec] = {}
        self._specs: list[CommandSpec] = []
        for spec in specs:
            self.add(spec)

    def add(self, spec: CommandSpec) -> None:
        for word in (spec.name, *spec.aliases):
            existing = self._by_word.get(word.lower())
            if existing is not None:
                raise ValueError(f'"{word}" names both {existing.name} and {spec.name}')
            self._by_word[word.lower()] = spec
        self._specs.append(spec)

    def get(self, word: str) -> CommandSpec | None:
        return self._by_word.get(word.lower())

    def all(self) -> list[CommandSpec]:
        return list(self._specs)

    def words(self) -> list[str]:
        """Every full name and alias, for completion."""
        return sorted(self._by_word)
```

`src/qchem_workbench/editor/parsing.py`:

```python
"""Reading a command line. Arguments are separated by commas, as in PyMOL
(`dihedral 1, 2, 3, 4, 180`). A line without commas is split at spaces instead, and then a
selection that is the last argument takes the rest of the line (`delete not hydrogen`)."""

import math
import re
from dataclasses import dataclass

from ..core.elements import ATOMIC_NUMBER, normalise_symbol
from .commands import ArgSpec, AtomAnchor, CommandSpec, PointAnchor, Registry
from .errors import CommandError, SelectionError
from .selection import evaluate_selection
from .state import EditorState, active_structure

_COMMENT = re.compile(r"(^|\s)#(\s|$)")


@dataclass(frozen=True)
class ParsedLine:
    spec: CommandSpec
    # The text typed for each argument, in order; shorter than spec.args when some are missing.
    texts: tuple[str, ...]


def strip_comment(line: str) -> str:
    """The line without a trailing comment: a "#" at the start or after a space, followed by a
    space or the end of the line. "#12ab34" stays, so colours can be written in hex."""
    match = _COMMENT.search(line)
    return (line[:match.start()] if match else line).strip()


def _usage_error(spec: CommandSpec) -> CommandError:
    return CommandError(f"{spec.name} takes {len(spec.args)} arguments; usage: {spec.usage}")


def split_arguments(spec: CommandSpec, rest: str) -> list[str]:
    text = rest.strip()
    if not text:
        return []
    count = len(spec.args)
    if "," in text:
        texts = [part.strip() for part in text.split(",")]
        if count and spec.args[-1].kind == "text" and len(texts) > count:
            texts = texts[:count - 1] + [", ".join(texts[count - 1:])]
        if any(part == "" for part in texts):
            raise CommandError(f'an argument is empty in "{text}"')
    else:
        tokens, texts, position = text.split(), [], 0
        for i, arg in enumerate(spec.args):
            if position >= len(tokens):
                break
            if arg.kind == "vector":
                texts.append(" ".join(tokens[position:position + 3]))
                position += 3
            elif arg.kind in ("atoms", "text") and i == count - 1:
                texts.append(" ".join(tokens[position:]))
                position = len(tokens)
            else:
                texts.append(tokens[position])
                position += 1
        if position < len(tokens):
            raise _usage_error(spec)
    if len(texts) > count:
        raise _usage_error(spec)
    return texts


def parse_line(registry: Registry, line: str) -> ParsedLine:
    text = strip_comment(line)
    if not text:
        raise CommandError("type a command, or help for the list")
    word, rest = (text.split(None, 1) + [""])[:2]
    spec = registry.get(word)
    if spec is None:
        raise CommandError(f'unknown command "{word}"; type help for the list')
    return ParsedLine(spec, tuple(split_arguments(spec, rest)))


def format_line(spec: CommandSpec, texts) -> str:
    """The canonical form of a command line, as the log records it: full name, comma-separated."""
    return spec.name if not texts else f"{spec.name} {', '.join(texts)}"


def _number(text: str, arg: ArgSpec) -> float:
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise CommandError(f'{arg.name} must be a number, not "{text}"')
    return value


def resolve_argument(arg: ArgSpec, text: str, state: EditorState, registry: Registry | None = None):
    structure = active_structure(state)
    try:
        match arg.kind:
            case "atom":
                atoms = evaluate_selection(text, structure, state.selection)
                if len(atoms) != 1:
                    raise CommandError(f'{arg.name} must be one atom, but "{text}" names '
                                       f"{len(atoms)}")
                return atoms[0]
            case "atoms":
                return evaluate_selection(text, structure, state.selection)
            case "number":
                return _number(text, arg)
            case "integer":
                value = _number(text, arg)
                if not value.is_integer():
                    raise CommandError(f'{arg.name} must be a whole number, not "{text}"')
                return int(value)
            case "element":
                symbol = normalise_symbol(text)
                if symbol not in ATOMIC_NUMBER:
                    raise CommandError(f"{text} is not an element symbol")
                return symbol
            case "choice":
                if text.lower() not in arg.choices:
                    raise CommandError(f"{arg.name} must be one of {', '.join(arg.choices)}, "
                                       f'not "{text}"')
                return text.lower()
            case "vector":
                parts = text.split()
                if len(parts) != 3:
                    raise CommandError(f"{arg.name} needs three numbers, x y z in Å")
                return tuple(_number(part, arg) for part in parts)
            case "anchor":
                parts = text.split()
                try:
                    point = tuple(float(p) for p in parts)
                except ValueError:
                    point = ()
                if len(point) == 3 and all(math.isfinite(c) for c in point):
                    return PointAnchor(point)
                atoms = evaluate_selection(text, structure, state.selection)
                if len(atoms) != 1:
                    raise CommandError(f'{arg.name} must be one atom or x y z, but "{text}" names '
                                       f"{len(atoms)} atoms")
                return AtomAnchor(atoms[0])
            case "text":
                return text
            case "command":
                spec = registry.get(text) if registry else None
                if spec is None:
                    raise CommandError(f'unknown command "{text}"')
                return spec.name
    except SelectionError as exc:
        raise CommandError(str(exc)) from None
    raise CommandError(f"unknown argument kind {arg.kind}")


@dataclass(frozen=True)
class ResolvedLine:
    values: list
    # The argument texts as the log records them, with "sele" where the selection filled in.
    texts: tuple[str, ...]


def resolve_arguments(spec: CommandSpec, texts, state: EditorState,
                      registry: Registry | None = None) -> ResolvedLine:
    """Argument texts as values. A missing optional argument becomes None; a missing selection
    argument becomes the current selection when one exists; any other missing argument is an
    error that names it, so no caller ever waits for input."""
    values, logged = [], []
    for i, arg in enumerate(spec.args):
        if i < len(texts):
            values.append(resolve_argument(arg, texts[i], state, registry))
            logged.append(texts[i])
        elif arg.selection_default and state.selection:
            values.append(list(state.selection))
            logged.append("sele")
        elif arg.optional:
            values.append(None)
        else:
            raise CommandError(f"{spec.name} needs {arg.name} ({arg.prompt}); usage: {spec.usage}")
    return ResolvedLine(values, tuple(logged))
```

- [ ] **Step 3: Write the session and the log**

`src/qchem_workbench/editor/session.py`:

```python
"""The one command model. Typed lines, hotkeys, the mouse, `qcw edit` and replayed logs all
call Session.run(), so every operation is parsed, applied, made undoable and logged in the same
way (spec section 4, "Keyboard and commands in the 3D editor")."""

from dataclasses import dataclass
from typing import Literal

from .commands import Action, CommandKind, Registry
from .errors import CommandError, EditorError
from .parsing import format_line, parse_line, resolve_arguments
from .state import EditorState, active_structure

# How a command reached the session: typed on the command line, from a hotkey, from the mouse,
# or from a script (`qcw edit` and replayed logs). Every log entry records it.
Source = Literal["typed", "hotkey", "mouse", "script"]
# The API route of the caller, from its credential: the browser session gives "interface" and
# the command line's token gives "cli" (Plan 2b, Provenance.route). None outside the service.
Route = Literal["cli", "interface"]


@dataclass(frozen=True)
class LogEntry:
    line: str  # the canonical command line, which replay runs again
    source: Source
    kind: CommandKind
    hash: str  # the content hash of the active structure after the command
    chemistry: bool  # the result came from RDKit or the symmetry code; the log records the hash
    route: Route | None = None
    actor: str | None = None


@dataclass(frozen=True)
class Outcome:
    ok: bool
    line: str
    kind: CommandKind | None = None
    message: str | None = None
    error: str | None = None
    action: Action | None = None


class Session:
    def __init__(self, registry: Registry, initial: EditorState):
        self.registry = registry
        self.initial = initial
        self.state = initial
        self.log: list[LogEntry] = []
        self.revision = 0  # counts every change of state, for clients that cache it
        self._undo: list[EditorState] = []
        self._redo: list[EditorState] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def run(self, line: str, source: Source = "typed", *, route: Route | None = None,
            actor: str | None = None) -> Outcome:
        """Runs one command line. A command that fails changes nothing and is not logged."""
        canonical = line.strip()
        try:
            parsed = parse_line(self.registry, line)
            spec, texts = parsed.spec, parsed.texts
            if spec.kind == "history":
                return self._history(spec.name, source, route, actor)
            if spec.kind == "interface" and route == "cli":
                raise CommandError(f"{spec.name} acts on the editor window, which the command "
                                   "line does not have")
            resolved = resolve_arguments(spec, texts, self.state, self.registry)
            canonical = format_line(spec, resolved.texts)
            kind = spec.kind_for(resolved.values) if spec.kind_for else spec.kind
            result = spec.run(self.state, resolved.values)
            if kind == "edit" and result.state is not None and result.state != self.state:
                self._undo.append(self.state)
                self._redo.clear()
                self._change(result.state)
                self._record(canonical, source, kind, spec.chemistry, route, actor)
            elif kind == "select" and result.state is not None:
                self._change(result.state)
                self._record(canonical, source, kind, False, route, actor)
            return Outcome(True, canonical, kind, result.message, action=result.action)
        except EditorError as exc:
            return Outcome(False, canonical, error=str(exc))

    def _change(self, state: EditorState) -> None:
        self.state = state
        self.revision += 1

    def _history(self, name: str, source: Source, route, actor) -> Outcome:
        source_stack, target = (self._undo, self._redo) if name == "undo" else (self._redo,
                                                                                self._undo)
        if not source_stack:
            raise CommandError(f"nothing to {name}")
        target.append(self.state)
        self._change(source_stack.pop())
        self._record(name, source, "history", False, route, actor)
        return Outcome(True, name, "history")

    def _record(self, line, source, kind, chemistry, route, actor) -> None:
        self.log.append(LogEntry(line, source, kind, active_structure(self.state).content_hash,
                                 chemistry, route, actor))
```

`src/qchem_workbench/editor/log.py`:

```python
"""The command log as text: one canonical command per line, which a person can read and the
editor can replay. Each line keeps how it was made (typed, hotkey, mouse or script), the API
route and the actor label as a trailing comment, and a line whose result came from RDKit or the
symmetry code also records the resulting content hash."""

import re
from dataclasses import dataclass

from .errors import ReplayError
from .parsing import strip_comment
from .session import LogEntry, Route, Session
from .state import EditorState, active_structure

LOG_HEADER = "# qcw editor log 1"
_START = re.compile(r"^#\s*start\s+(sha256:[0-9a-f]{64})\s*$")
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
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class LogLine:
    line: str
    result: str | None  # the recorded result hash of a chemistry command


@dataclass(frozen=True)
class ParsedLog:
    start_hash: str | None
    lines: tuple[LogLine, ...]


def parse_log(text: str) -> ParsedLog:
    start, lines = None, []
    for raw in text.splitlines():
        match = _START.match(raw.strip())
        if match:
            start = match.group(1)
        line = strip_comment(raw)
        if line:
            result = _RESULT.search(raw)
            lines.append(LogLine(line, result.group(1) if result else None))
    return ParsedLog(start, tuple(lines))


def replay_log(session: Session, text: str, *, route: Route | None = None,
               actor: str | None = None) -> int:
    """Runs a log's lines on the session and returns how many ran. It refuses a log that
    started from a structure other than the session's active one, stops at the first line that
    fails, and stops when a chemistry command now gives a different structure from the one
    recorded. The lines that ran stay in the session, where undo can take them back."""
    parsed = parse_log(text)
    actual = active_structure(session.state).content_hash
    if parsed.start_hash is not None and parsed.start_hash != actual:
        raise ReplayError(f"the log starts from {parsed.start_hash}, but this structure is "
                          f"{actual}", ran=0)
    for number, entry in enumerate(parsed.lines, start=1):
        outcome = session.run(entry.line, "script", route=route, actor=actor)
        if not outcome.ok:
            raise ReplayError(f'line {number}, "{entry.line}": {outcome.error}', ran=number - 1)
        now = active_structure(session.state).content_hash
        if entry.result is not None and entry.result != now:
            raise ReplayError(f'line {number}, "{entry.line}": the result is now {now}, but the '
                              f"log recorded {entry.result}", ran=number)
    return len(parsed.lines)
```

- [ ] **Step 4: Write the structure edits and the first commands**

`src/qchem_workbench/editor/edits.py`:

```python
"""Edits that change atoms and bonds. Each returns a new structure whose parent is the one it
was given."""

import math

from .elements import COVALENT_RADIUS
from .errors import EditError
from .geometry import add, cross, neighbours, norm, perpendicular, rotate_about, scale, sub, unit
from .structure import Bond, Structure, Vec3

TETRAHEDRAL = math.radians(109.4712206)


def check_atom(s: Structure, atom: int) -> None:
    if not 0 <= atom < len(s.elements):
        raise EditError(f"there is no atom {atom + 1}")


def delete_atoms(s: Structure, atoms) -> Structure:
    if not atoms:
        raise EditError("the selection names no atoms")
    for atom in atoms:
        check_atom(s, atom)
    removed = set(atoms)
    new_index, kept = {}, 0
    for i in range(len(s.elements)):
        if i not in removed:
            new_index[i] = kept
            kept += 1
    return s.derive(
        elements=tuple(e for i, e in enumerate(s.elements) if i not in removed),
        coordinates=tuple(c for i, c in enumerate(s.coordinates) if i not in removed),
        bonds=tuple(Bond(new_index[b.a], new_index[b.b], b.order) for b in s.bonds
                    if b.a not in removed and b.b not in removed))


def set_element(s: Structure, atoms, element: str) -> Structure:
    if not atoms:
        raise EditError("the selection names no atoms")
    for atom in atoms:
        check_atom(s, atom)
    chosen = set(atoms)
    return s.derive(elements=tuple(element if i in chosen else e for i, e in enumerate(s.elements)))


def find_bond(s: Structure, a: int, b: int) -> Bond | None:
    lo, hi = sorted((a, b))
    return next((bond for bond in s.bonds if (bond.a, bond.b) == (lo, hi)), None)


def set_bond(s: Structure, a: int, b: int, order: float) -> Structure:
    """Adds the bond a-b with the given order, or changes the order of an existing bond."""
    check_atom(s, a)
    check_atom(s, b)
    if a == b:
        raise EditError(f"atom {a + 1} cannot bond to itself")
    existing = find_bond(s, a, b)
    return s.derive(bonds=tuple(x for x in s.bonds if x != existing) + (Bond(a, b, order),))


def remove_bond(s: Structure, a: int, b: int) -> Structure:
    check_atom(s, a)
    check_atom(s, b)
    bond = find_bond(s, a, b)
    if bond is None:
        raise EditError(f"atoms {a + 1} and {b + 1} are not bonded")
    return s.derive(bonds=tuple(x for x in s.bonds if x != bond))


def bonded_position(s: Structure, anchor: int, element: str) -> Vec3:
    """Where a new atom bonded to anchor goes (provisional; docs/decisions.md, "New atoms"): at
    the sum of the two covalent radii, pointing away from the anchor's other bonds. With one
    existing bond it makes a tetrahedral angle, in the plane that puts it trans to a second
    neighbour when there is one, so chains grow in a zigzag. The force-field clean-up refines
    the geometry afterwards."""
    check_atom(s, anchor)
    length = COVALENT_RADIUS.get(s.elements[anchor], 0.75) + COVALENT_RADIUS.get(element, 0.75)
    origin = s.coordinates[anchor]
    adjacent = neighbours(s)
    near = adjacent[anchor]
    if not near:
        direction: Vec3 = (1.0, 0.0, 0.0)
    elif len(near) == 1:
        to_neighbour = unit(sub(s.coordinates[near[0]], origin))
        further = [x for x in adjacent[near[0]] if x != anchor]
        axis = perpendicular(to_neighbour)
        if further:
            normal = cross(to_neighbour, sub(s.coordinates[further[0]], s.coordinates[near[0]]))
            if norm(normal) > 1e-9:
                axis = normal
        direction = rotate_about(to_neighbour, (0.0, 0.0, 0.0), axis, -TETRAHEDRAL)
    else:
        total: Vec3 = (0.0, 0.0, 0.0)
        for n in near:
            total = add(total, unit(sub(s.coordinates[n], origin)))
        direction = (scale(unit(total), -1) if norm(total) > 1e-6
                     else perpendicular(sub(s.coordinates[near[0]], origin)))
    return add(origin, scale(unit(direction), length))


def add_atom(s: Structure, element: str, position: Vec3, bond_to: tuple[int, float] | None = None
             ) -> Structure:
    """Adds an atom at a position, optionally bonded to an existing atom with an order."""
    index = len(s.elements)
    bonds = s.bonds
    if bond_to is not None:
        check_atom(s, bond_to[0])
        bonds = bonds + (Bond(bond_to[0], index, bond_to[1]),)
    return s.derive(elements=s.elements + (element,), coordinates=s.coordinates + (position,),
                    bonds=bonds)
```

`src/qchem_workbench/editor/builtin/__init__.py`:

```python
"""The editor's commands, grouped by what they change."""
```

`src/qchem_workbench/editor/builtin/basic.py`:

```python
"""select, delete, undo, redo and help."""

from collections.abc import Callable

from ..commands import ArgSpec, CommandSpec, Registry, RunResult
from ..edits import delete_atoms
from ..errors import CommandError
from ..state import active_structure, with_selection, with_structure


def atom_count(n: int) -> str:
    return f"{n} atom{'' if n == 1 else 's'}"


def _select(state, values):
    [atoms] = values
    return RunResult(with_selection(state, atoms), f"{atom_count(len(atoms))} selected")


def _delete(state, values):
    [atoms] = values
    structure = delete_atoms(active_structure(state), atoms)
    return RunResult(with_structure(state, structure, ()), f"{atom_count(len(atoms))} deleted")


def _handled_by_session(state, values):
    raise CommandError("undo and redo are handled by the session")


SELECT = CommandSpec(
    "select", ("sel",), "select", "Select atoms.", "select <atoms>",
    "select elem O or within 1.2 of index 1",
    (ArgSpec("atoms", "atoms", "pick atoms or type a selection"),), _select)

DELETE = CommandSpec(
    "delete", ("del", "remove"), "edit", "Delete atoms and their bonds.", "delete <atoms>",
    "delete hydrogens",
    (ArgSpec("atoms", "atoms", "pick atoms to delete or type a selection",
             selection_default=True),), _delete)

UNDO = CommandSpec("undo", ("u",), "history", "Undo the last edit.", "undo", "undo", (),
                   _handled_by_session)

REDO = CommandSpec("redo", ("re",), "history", "Redo the last edit that was undone.", "redo",
                   "redo", (), _handled_by_session)


def help_command(registry: Callable[[], Registry]) -> CommandSpec:
    """help needs the registry it describes, so it is made for one."""

    def run(state, values):
        [name] = values
        specs = registry().all()
        if name is None:
            return RunResult(message="\n".join(f"{s.name} ({', '.join(s.aliases)}): {s.summary}"
                                               for s in specs))
        spec = registry().get(name)
        return RunResult(message="\n".join([
            f"{spec.name}: {spec.summary}", f"usage: {spec.usage}",
            f"aliases: {', '.join(spec.aliases) or 'none'}", f"example: {spec.example}"]))

    return CommandSpec(
        "help", ("h",), "info", "List the commands, or show one command's syntax and an example.",
        "help [command]", "help distance",
        (ArgSpec("command", "command", "type a command name", optional=True),), run)
```

`src/qchem_workbench/editor/vocabulary.py` (Tasks 5, 6 and 7 extend it):

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor -q && python -m uv run ruff check src tests`
Expected: PASS (117 passed: 23, 20, 40, 22, 5 and 7), and `All checks passed!`.

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/editor tests/unit/editor
git commit -m "Add the editor's command model: one session that parses, applies, undoes and logs every command, with replayable logs"
```

---

### Task 5: Atom and bond commands

**Files:**
- Create: `src/qchem_workbench/editor/builtin/atoms.py`
- Modify: `src/qchem_workbench/editor/vocabulary.py`, `tests/unit/editor/test_editor_invariants.py`
- Test: `tests/unit/editor/test_atom_commands.py`

**Interfaces:**
- Consumes: `add_atom`, `bonded_position`, `set_bond`, `remove_bond`, `set_element` (Task 4).
- Produces: `ADD` (`add <element>[, <atom> or <x y z>][, <bond order>]`, alias `ad`), `ELEMENT` (`element`, `el`), `BOND` (`bond`, `bo`), `UNBOND` (`unbond`, `ub`, `~bond`), `CHARGE` (`charge`, `chg`), `bond_order(value)`.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_atom_commands.py`:

```python
import pytest

from qchem_workbench.editor.errors import CommandError
from qchem_workbench.editor.geometry import measure_angle
from qchem_workbench.editor.parsing import parse_line, split_arguments
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.structure import Bond
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()


def session(structure=None) -> Session:
    return Session(REGISTRY, scene_state([structure] if structure else []))


def structure(s: Session):
    return active_structure(s.state)


def test_tilde_bond_is_an_alias_of_unbond():
    assert parse_line(REGISTRY, "~bond 1, 2").spec.name == "unbond"


@pytest.mark.parametrize("rest", ["1, 2, 2", "1 2 2"])
def test_commas_or_spaces_separate_arguments(rest):
    assert split_arguments(REGISTRY.get("bond"), rest) == ["1", "2", "2"]


def test_too_many_arguments_are_refused_with_the_usage():
    with pytest.raises(CommandError, match="usage: unbond <atom>, <atom>"):
        parse_line(REGISTRY, "unbond 1 2 3")


def test_add_c_to_an_empty_structure_puts_it_at_the_origin():
    s = session()
    s.run("add C")
    assert structure(s).coordinates == ((0.0, 0.0, 0.0),)


def test_add_h_bonded_to_a_lone_carbon_puts_it_1_07_angstrom_along_x(rounded):
    s = session()
    s.run("add C")
    s.run("add H, 1")
    assert rounded(structure(s).coordinates) == [[0, 0, 0], [1.07, 0, 0]]
    assert structure(s).bonds == (Bond(0, 1, 1.0),)


def test_a_third_carbon_on_a_chain_makes_the_tetrahedral_angle():
    s = session()
    for line in ("add C", "add C, 1", "add C, 2"):
        s.run(line)
    assert measure_angle(structure(s), 0, 1, 2) == pytest.approx(109.4712206, abs=1e-6)


def test_add_with_a_point_places_a_free_atom_there(water):
    s = session(water)
    s.run("add Cl, 3 0 0")
    assert (structure(s).coordinates[3], len(structure(s).bonds)) == ((3.0, 0.0, 0.0), 2)


def test_add_selects_the_new_atom(water):
    s = session(water)
    s.run("add H, 1")
    assert s.state.selection == (3,)


def test_element_changes_the_element_of_the_named_atoms(water):
    s = session(water)
    s.run("element S, 1")
    assert structure(s).elements == ("S", "H", "H")


def test_bond_with_an_order_changes_an_existing_bonds_order(water):
    s = session(water)
    s.run("bond 1, 2, 2")
    assert structure(s).bonds == (Bond(0, 1, 2.0), Bond(0, 2, 1.0))


def test_a_bond_order_of_4_is_refused(water):
    assert session(water).run("bond 1, 2, 4").error == (
        "a bond order must be one of 1, 1.5, 2, 3, not 4")


def test_unbond_removes_a_bond(water):
    s = session(water)
    s.run("unbond 1, 3")
    assert structure(s).bonds == (Bond(0, 1, 1.0),)


def test_unbond_of_atoms_that_are_not_bonded_is_refused(water):
    assert session(water).run("unbond 2, 3").error == "atoms 2 and 3 are not bonded"


def test_charge_sets_the_total_charge(water):
    s = session(water)
    s.run("charge -2")
    assert structure(s).charge == -2


def test_a_charge_that_is_not_a_whole_number_is_refused(water):
    assert session(water).run("charge 0.5").error == 'charge must be a whole number, not "0.5"'
```

In `tests/unit/editor/test_editor_invariants.py`, replace the `EDIT_EXAMPLES` constant with:

```python
# One example line for every edit command, each valid on ethanol. Later tasks add to it.
EDIT_EXAMPLES = {
    "delete": "delete 9",
    "add": "add C, 3",
    "element": "element S, 3",
    "bond": "bond 1, 3",
    "unbond": "unbond 2, 3",
    "charge": "charge 2",
}
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_atom_commands.py tests/unit/editor/test_editor_invariants.py -q`
Expected: FAIL: the atom commands are unknown, and "every edit command has an example in this suite" fails.

- [ ] **Step 2: Write the commands and register them**

`src/qchem_workbench/editor/builtin/atoms.py`:

```python
"""add, element, bond, unbond and charge."""

from ..commands import ArgSpec, AtomAnchor, CommandSpec, RunResult
from ..edits import add_atom, bonded_position, remove_bond, set_bond, set_element
from ..errors import CommandError
from ..state import active_structure, with_structure
from ..structure import BOND_ORDERS

_ORDER_PROMPT = "type 1, 1.5, 2 or 3, or press Enter for 1"


def bond_order(value) -> float:
    order = 1.0 if value is None else float(value)
    if order not in BOND_ORDERS:
        raise CommandError(f"a bond order must be one of 1, 1.5, 2, 3, not {order:g}")
    return order


def _add(state, values):
    element, where, order = values
    s = active_structure(state)
    if isinstance(where, AtomAnchor):
        position = bonded_position(s, where.atom, element)
        structure = add_atom(s, element, position, (where.atom, bond_order(order)))
    else:
        if order is not None:
            raise CommandError("a bond order needs an atom to bond to")
        structure = add_atom(s, element, where.point if where else (0.0, 0.0, 0.0))
    index = len(structure.elements) - 1
    return RunResult(with_structure(state, structure, (index,)),
                     f"added {element} as atom {index + 1}")


def _element(state, values):
    element, atoms = values
    return RunResult(with_structure(state, set_element(active_structure(state), atoms, element)))


def _bond(state, values):
    a, b, order = values
    return RunResult(with_structure(state, set_bond(active_structure(state), a, b,
                                                    bond_order(order))))


def _unbond(state, values):
    a, b = values
    return RunResult(with_structure(state, remove_bond(active_structure(state), a, b)))


def _charge(state, values):
    [charge] = values
    return RunResult(with_structure(state, active_structure(state).derive(charge=charge)))


_FIRST = ArgSpec("first atom", "atom", "pick the first atom or type its index")
_SECOND = ArgSpec("second atom", "atom", "pick the second atom or type its index")

ADD = CommandSpec(
    "add", ("ad",), "edit", "Add an atom, bonded to an existing atom or at a point.",
    "add <element>[, <atom> or <x y z>][, <bond order>]", "add C, 3, 2",
    (ArgSpec("element", "element", "type an element symbol"),
     ArgSpec("where", "anchor", "pick the atom to bond to, type its index, or type x y z",
             optional=True),
     ArgSpec("bond order", "number", _ORDER_PROMPT, optional=True)), _add)

ELEMENT = CommandSpec(
    "element", ("el",), "edit", "Change the element of atoms.", "element <element>[, <atoms>]",
    "element N, index 3",
    (ArgSpec("element", "element", "type an element symbol"),
     ArgSpec("atoms", "atoms", "pick atoms or type a selection", selection_default=True)),
    _element)

BOND = CommandSpec(
    "bond", ("bo",), "edit", "Add a bond, or change a bond's order.",
    "bond <atom>, <atom>[, <order>]", "bond 1, 2, 2",
    (_FIRST, _SECOND, ArgSpec("order", "number", _ORDER_PROMPT, optional=True)), _bond)

UNBOND = CommandSpec(
    "unbond", ("ub", "~bond"), "edit", "Remove a bond.", "unbond <atom>, <atom>", "unbond 1, 2",
    (_FIRST, _SECOND), _unbond)

CHARGE = CommandSpec(
    "charge", ("chg",), "edit", "Set the structure's total charge.", "charge <integer>",
    "charge 1", (ArgSpec("charge", "integer", "type the total charge, for example -1"),), _charge)
```

Replace `src/qchem_workbench/editor/vocabulary.py` with:

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor -q`
Expected: PASS (143 passed). The service places a hydrogen added to a lone carbon 1.07 Å along +x (0.75 + 0.32 Å), and a third carbon makes 109.4712206° with the first two.

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/builtin/atoms.py src/qchem_workbench/editor/vocabulary.py tests/unit/editor/test_atom_commands.py tests/unit/editor/test_editor_invariants.py
git commit -m "Add the add, element, bond, unbond and charge commands"
```

---

### Task 6: Geometry commands

**Files:**
- Create: `src/qchem_workbench/editor/builtin/geometry.py`
- Modify: `src/qchem_workbench/editor/vocabulary.py`, `tests/unit/editor/test_editor_invariants.py`
- Test: `tests/unit/editor/test_geometry_commands.py`

**Interfaces:**
- Consumes: the measure and set functions of Task 2.
- Produces: `DISTANCE` (`distance`, `dist`), `ANGLE` (`angle`, `ang`), `DIHEDRAL` (`dihedral`, `dihe`, `torsion`, `set_dihedral`), `ROTATE` (`rotate`, `ro`), `MOVE` (`move`, `mv`). `distance`, `angle` and `dihedral` measure when the value is left out (an info command) and set it when it is given (an edit).

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_geometry_commands.py`:

```python
import pytest

from qchem_workbench.editor.geometry import measure_distance
from qchem_workbench.editor.parsing import parse_line, split_arguments
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()


def session(structure) -> Session:
    return Session(REGISTRY, scene_state([structure]))


@pytest.mark.parametrize("line, name", [("ro 2, 3, 120", "rotate"),
                                        ("set_dihedral 1, 2, 3, 4, 180", "dihedral"),
                                        ("torsion 1, 2, 3, 4", "dihedral")])
def test_the_names_researchers_know_are_aliases(line, name):
    assert parse_line(REGISTRY, line).spec.name == name


def test_a_vector_takes_three_numbers():
    assert split_arguments(REGISTRY.get("move"), "3 0 0 0.5") == ["3", "0 0 0.5"]


def test_distance_without_a_length_measures_and_changes_nothing(water):
    s = session(water)
    outcome = s.run("distance 1, 2")
    assert (outcome.kind, outcome.message, s.log) == ("info", "distance 1-2: 0.9578 Å", [])


def test_distance_with_a_length_sets_it(water):
    s = session(water)
    s.run("dist 1 2 1.1")
    assert measure_distance(active_structure(s.state), 0, 1) == pytest.approx(1.1, abs=1e-12)


def test_a_negative_length_is_refused(water):
    assert session(water).run("distance 1, 2, -1").error == "a distance must be greater than 0 Å"


def test_angle_measures_at_the_middle_atom(water):
    assert session(water).run("angle 2, 1, 3").message == "angle 2-1-3: 104.48°"


def test_dihedral_sets_the_chain_to_anti(chain):
    s = session(chain)
    assert s.run("dihedral 1, 2, 3, 4, 180").message == "dihedral 1-2-3-4 set to 180.00°"
    assert s.run("torsion 1, 2, 3, 4").message == "dihedral 1-2-3-4: 180.00°"


def test_rotate_turns_the_smaller_side_about_the_bond(chain, rounded):
    s = session(chain)
    s.run("rotate 2, 3, 180")
    assert rounded(active_structure(s.state).coordinates) == [[0, -1, 0], [0, 0, 0], [1.5, 0, 0],
                                                              [1.5, 1, 0], [1.5, 2, 0]]


def test_move_displaces_atoms(water):
    s = session(water)
    s.run("move 1, 0 0 1")
    assert active_structure(s.state).coordinates[0] == (0.0, 0.0, 1.1173)


def test_a_displacement_that_is_not_a_finite_number_is_refused(water):
    assert session(water).run("move 1, 0 0 nan").error == (
        'displacement must be a number, not "nan"')


def test_an_atom_argument_that_names_two_atoms_is_refused(water):
    assert session(water).run("distance hydrogens, 1").error == (
        'first atom must be one atom, but "hydrogens" names 2')


def test_help_distance_shows_the_syntax_aliases_and_an_example(water):
    assert session(water).run("help distance").message == (
        "distance: Measure the distance between two atoms, or set it by moving the smaller "
        "side.\nusage: distance <atom>, <atom>[, <length in Å>]\naliases: dist\n"
        "example: distance 1, 2, 1.09")
```

Replace `tests/unit/editor/test_editor_invariants.py` with its complete form for this plan:

```python
"""The 3D editor's guarantees, one test each, named in plain English (spec section 7)."""

import pytest

from qchem_workbench.editor.log import format_log, replay_log
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()

# One example line for every edit command, each valid on ethanol.
EDIT_EXAMPLES = {
    "delete": "delete 9",
    "add": "add C, 3",
    "element": "element S, 3",
    "bond": "bond 1, 3",
    "unbond": "unbond 2, 3",
    "charge": "charge 2",
    "distance": "distance 2, 3, 1.5",
    "angle": "angle 1, 2, 3, 115",
    "dihedral": "dihedral 4, 1, 2, 3, 60",
    "rotate": "rotate 1, 2, 30",
    "move": "move 3, 0.1 0 0",
}


def test_every_edit_command_has_an_example_in_this_suite():
    edits = sorted(s.name for s in REGISTRY.all() if s.kind == "edit")
    assert sorted(EDIT_EXAMPLES) == edits


@pytest.mark.parametrize("line", EDIT_EXAMPLES.values(), ids=EDIT_EXAMPLES.keys())
def test_every_edit_can_be_undone_and_redone_to_the_identical_structure(ethanol, line):
    s = Session(REGISTRY, scene_state([ethanol]))
    assert s.run(line).ok
    after = active_structure(s.state)
    assert after != ethanol
    s.run("undo")
    assert active_structure(s.state) is ethanol
    s.run("redo")
    assert active_structure(s.state) is after


@pytest.mark.parametrize("line", EDIT_EXAMPLES.values(), ids=EDIT_EXAMPLES.keys())
def test_every_edit_creates_a_new_structure_that_records_its_parent(ethanol, line):
    s = Session(REGISTRY, scene_state([ethanol]))
    s.run(line)
    assert active_structure(s.state).parent_hash == ethanol.content_hash


def test_replaying_a_structures_command_log_reproduces_the_same_structure(chain):
    s = Session(REGISTRY, scene_state([chain]))
    for line in ("select 5", "element Cl", "dihedral 1, 2, 3, 4, 63.5", "add O, 1", "undo",
                 "redo", "dist 3 4 1.54"):
        assert s.run(line).ok, line
    replayed = Session(REGISTRY, scene_state([chain]))
    replay_log(replayed, format_log(s.initial, s.log))
    assert active_structure(replayed.state) == active_structure(s.state)


def test_every_edit_made_with_the_mouse_a_hotkey_or_a_typed_command_appears_in_the_log(water):
    s = Session(REGISTRY, scene_state([water]))
    s.run("charge 2", "typed")
    s.run("delete 3", "hotkey")
    s.run("move 2, 0 0 0.1", "mouse")
    assert [(e.line, e.source) for e in s.log] == [
        ("charge 2", "typed"), ("delete 3", "hotkey"), ("move 2, 0 0 0.1", "mouse")]


def test_no_command_waits_for_input_a_missing_argument_fails_and_names_it(water):
    s = Session(REGISTRY, scene_state([water]))
    for spec in REGISTRY.all():
        required = [a for a in spec.args if not a.optional and not a.selection_default]
        if required:
            outcome = s.run(spec.name)
            assert not outcome.ok and outcome.error.startswith(
                f"{spec.name} needs {required[0].name}"), spec.name


def test_every_edit_records_the_route_and_actor_that_made_it(water):
    s = Session(REGISTRY, scene_state([water]))
    s.run("charge 2", "script", route="cli", actor="agent-1")
    assert (s.log[0].route, s.log[0].actor) == ("cli", "agent-1")
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_geometry_commands.py tests/unit/editor/test_editor_invariants.py -q`
Expected: FAIL: the geometry commands are unknown.

- [ ] **Step 2: Write the commands and register them**

`src/qchem_workbench/editor/builtin/geometry.py`:

```python
"""distance, angle, dihedral, rotate and move. distance, angle and dihedral measure when the
value is left out (an info command) and set it when it is given (an edit)."""

from .. import geometry as g
from ..commands import ArgSpec, CommandSpec, RunResult
from ..state import active_structure, with_structure


def _edit_when_value_given(values) -> str:
    return "info" if values[-1] is None else "edit"


def _label(atoms) -> str:
    return "-".join(str(a + 1) for a in atoms)


def _distance(state, values):
    i, j, value = values
    s = active_structure(state)
    if value is None:
        return RunResult(message=f"distance {_label([i, j])}: {g.measure_distance(s, i, j):.4f} Å")
    return RunResult(with_structure(state, g.set_distance(s, i, j, value)),
                     f"distance {_label([i, j])} set to {value:.4f} Å")


def _angle(state, values):
    i, j, k, value = values
    s = active_structure(state)
    if value is None:
        return RunResult(message=f"angle {_label([i, j, k])}: {g.measure_angle(s, i, j, k):.2f}°")
    return RunResult(with_structure(state, g.set_angle(s, i, j, k, value)),
                     f"angle {_label([i, j, k])} set to {value:.2f}°")


def _dihedral(state, values):
    i, j, k, l, value = values  # noqa: E741
    s = active_structure(state)
    if value is None:
        return RunResult(message=f"dihedral {_label([i, j, k, l])}: "
                                 f"{g.measure_dihedral(s, i, j, k, l):.2f}°")
    return RunResult(with_structure(state, g.set_dihedral(s, i, j, k, l, value)),
                     f"dihedral {_label([i, j, k, l])} set to {value:.2f}°")


def _rotate(state, values):
    j, k, angle = values
    return RunResult(with_structure(state, g.rotate_about_bond(active_structure(state), j, k,
                                                               angle)))


def _move(state, values):
    atoms, by = values
    return RunResult(with_structure(state, g.translate_atoms(active_structure(state), atoms, by)))


def _atom(ordinal: str, what: str = "atom") -> ArgSpec:
    return ArgSpec(f"{ordinal} {what}", "atom", f"pick the {ordinal} {what} or type its index")


_FIRST, _SECOND, _THIRD, _FOURTH = (_atom(o) for o in ("first", "second", "third", "fourth"))
_ANGLE_VALUE = ArgSpec("angle", "number", "type an angle in degrees, or press Enter to measure",
                       optional=True)

DISTANCE = CommandSpec(
    "distance", ("dist",), "edit",
    "Measure the distance between two atoms, or set it by moving the smaller side.",
    "distance <atom>, <atom>[, <length in Å>]", "distance 1, 2, 1.09",
    (_FIRST, _SECOND, ArgSpec("length", "number", "type a length in Å, or press Enter to measure",
                              optional=True)),
    _distance, kind_for=_edit_when_value_given)

ANGLE = CommandSpec(
    "angle", ("ang",), "edit",
    "Measure the angle at the middle atom, or set it by turning the smaller side.",
    "angle <atom>, <vertex atom>, <atom>[, <degrees>]", "angle 2, 1, 3, 104.5",
    (_FIRST, ArgSpec("vertex atom", "atom", "pick the middle atom or type its index"), _THIRD,
     _ANGLE_VALUE),
    _angle, kind_for=_edit_when_value_given)

DIHEDRAL = CommandSpec(
    "dihedral", ("dihe", "torsion", "set_dihedral"), "edit",
    "Measure a dihedral angle, or set it by rotating the smaller side about the middle bond.",
    "dihedral <atom>, <atom>, <atom>, <atom>[, <degrees>]", "dihedral 1, 2, 3, 4, 180",
    (_FIRST, _SECOND, _THIRD, _FOURTH, _ANGLE_VALUE),
    _dihedral, kind_for=_edit_when_value_given)

ROTATE = CommandSpec(
    "rotate", ("ro",), "edit",
    "Rotate part of the structure about a bond by an angle, for building conformers.",
    "rotate <atom>, <atom>, <degrees>", "rotate 2, 3, 120",
    (_atom("first", "bond atom"), _atom("second", "bond atom"),
     ArgSpec("angle", "number", "type the rotation in degrees")), _rotate)

MOVE = CommandSpec(
    "move", ("mv",), "edit", "Move atoms by a displacement in Å.", "move <atoms>, <dx dy dz>",
    "move sele, 0 0 0.5",
    (ArgSpec("atoms", "atoms", "pick atoms or type a selection"),
     ArgSpec("displacement", "vector", "type dx dy dz in Å")), _move)
```

Replace `src/qchem_workbench/editor/vocabulary.py` with:

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, ROTATE
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, MOVE)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor -q`
Expected: PASS (167 passed), including "replaying a structure's command log reproduces the same structure" with a dihedral, an added atom, undo, redo and a distance.

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/builtin/geometry.py src/qchem_workbench/editor/vocabulary.py tests/unit/editor/test_geometry_commands.py tests/unit/editor/test_editor_invariants.py
git commit -m "Add the distance, angle, dihedral, rotate and move commands"
```

---

### Task 7: The typed command line and the window commands

**Files:**
- Create: `src/qchem_workbench/editor/commandline.py`, `src/qchem_workbench/editor/builtin/interface.py`
- Modify: `src/qchem_workbench/editor/vocabulary.py`
- Test: `tests/unit/editor/test_commandline.py`

**Interfaces:**
- Consumes: `Session`, `format_line`, `resolve_argument`, `split_arguments`, `strip_comment` (Task 4); `SELECTION_KEYWORDS` (Task 3); `distance_motion`, `angle_motion`, `dihedral_motion` (Task 2).
- Produces:
  - `commandline.py`: `COMMAND_PROMPT = "Command"`, `Feedback(kind, text)` with kind `prompt`, `message`, `error` or `echo`; `Reply(feedback, prompt, expects, command, collected, preview=None, action=None)`; `CommandLine(session)` with `prompt`, `expects`, `submit(text, source="typed", *, route=None, actor=None) -> Reply`, `cancel() -> Reply`, `completions(text) -> list[str]`. `Reply.preview` is the `Motion` a drag previews while the prompt asks for a distance, angle or dihedral value.
  - `builtin/interface.py`: `normalise_chord(text)`, `interface_commands(registry)`: `tool` (`t`), `bind` (`bi`), `keys` (`k`), each of kind `interface`, answering with `Action("tool", {"tool"})`, `Action("bind", {"chord", "line"})` and `Action("keys")`.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_commandline.py`:

```python
import pytest

from qchem_workbench.editor.commandline import CommandLine, Feedback
from qchem_workbench.editor.geometry import measure_distance
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry


@pytest.fixture
def line(water) -> CommandLine:
    return CommandLine(Session(default_registry(), scene_state([water])))


def test_a_command_typed_without_arguments_prompts_for_the_first_one(line):
    assert line.submit("distance").feedback == (
        Feedback("prompt", "distance: pick the first atom or type its index"),)


def test_each_answer_moves_to_the_next_prompt_and_enter_at_an_optional_prompt_runs(line):
    line.submit("dist")
    assert line.submit("1").feedback == (
        Feedback("echo", "1"),
        Feedback("prompt", "distance: pick the second atom or type its index"))
    line.submit("2")
    assert line.prompt == "distance: type a length in Å, or press Enter to measure"
    reply = line.submit("")
    assert reply.feedback == (Feedback("echo", "distance 1, 2"),
                              Feedback("message", "distance 1-2: 0.9578 Å"))
    assert (reply.command, reply.prompt) == (None, "Command")


def test_a_wrong_answer_is_reported_and_the_same_prompt_stays(line):
    line.submit("distance")
    assert line.submit("12").feedback == (
        Feedback("error", "there is no atom 12; the structure has 3 atoms"),
        Feedback("prompt", "distance: pick the first atom or type its index"))


def test_enter_at_a_required_prompt_asks_again(line):
    line.submit("bond")
    assert line.submit("").feedback == (Feedback(
        "error", "first atom is needed; pick the first atom or type its index, or press Escape "
                 "to cancel"),)


def test_a_complete_line_runs_at_once(line):
    line.submit("distance 1, 2, 1.0")
    assert measure_distance(active_structure(line.session.state), 0, 1) == pytest.approx(1.0)


def test_a_selection_argument_with_no_answer_uses_the_current_selection(line):
    line.submit("select hydrogens")
    assert line.submit("delete").feedback == (Feedback("echo", "delete sele"),
                                              Feedback("message", "2 atoms deleted"))


def test_escape_cancels_the_command_being_collected(line):
    line.submit("angle")
    reply = line.cancel()
    assert (reply.feedback, reply.prompt) == ((Feedback("message", "angle cancelled"),), "Command")


def test_enter_on_an_empty_line_repeats_the_last_command_prompting_again(line):
    line.submit("distance 1, 2")
    assert line.submit("").feedback == (
        Feedback("prompt", "distance: pick the first atom or type its index"),)


def test_the_value_prompt_of_a_distance_carries_the_motion_a_drag_previews(chain):
    line = CommandLine(Session(default_registry(), scene_state([chain])))
    line.submit("distance")
    line.submit("3")
    reply = line.submit("2")
    assert (sorted(reply.preview.atoms), reply.preview.axis, reply.preview.sign) == (
        [0, 1], (-1.0, 0.0, 0.0), 1.0)


def test_a_ring_bond_gives_no_drag_preview(ring):
    line = CommandLine(Session(default_registry(), scene_state([ring])))
    for text in ("distance", "1"):
        line.submit(text)
    reply = line.submit("2")
    assert (reply.expects.name, reply.preview) == ("length", None)


def test_a_partial_command_name_completes_to_the_commands_and_aliases_that_start_with_it(line):
    assert line.completions("di") == ["dihe", "dihedral", "dist", "distance"]


def test_a_selection_word_completes_to_selection_keywords(line):
    assert line.completions("select hyd") == ["select hydrogens", "select hydrogen"]


def test_an_element_prompt_completes_element_symbols(line):
    line.submit("element")
    assert line.completions("C") == ["Cl", "Ca", "Cr", "Co", "Cu", "Cd", "Cs", "Ce"]


def test_tool_draw_answers_with_an_action_for_the_window(line):
    reply = line.submit("tool draw")
    assert (reply.action.name, reply.action.args) == ("tool", {"tool": "draw"})
    assert reply.feedback[1].text.startswith("Draw tool: typing sets the element")


def test_bind_checks_the_chord_and_the_command_and_answers_with_an_action(line):
    reply = line.submit("bind ctrl+k, dihedral 1, 2, 3, 4")
    assert (reply.action.name, reply.action.args) == (
        "bind", {"chord": "ctrl+k", "line": "dihedral 1, 2, 3, 4"})


def test_bind_with_none_removes_a_binding(line):
    assert line.submit("bind ctrl+y, none").action.args == {"chord": "ctrl+y", "line": None}


def test_bind_with_an_unknown_command_is_refused(line):
    assert line.submit("bind f2, frobnicate").feedback[1] == Feedback(
        "error", 'unknown command "frobnicate"; type help for the list')


def test_bind_with_a_chord_that_cannot_be_read_is_refused(line):
    assert line.submit("bind ctrl k, view").feedback[1] == Feedback(
        "error", '"ctrl k" is not a key chord such as ctrl+k or f2')


def test_window_commands_are_not_logged(line):
    line.submit("tool draw")
    line.submit("keys")
    assert line.session.log == []


def test_a_window_command_from_the_command_line_route_is_refused(water):
    outcome = Session(default_registry(), scene_state([water])).run("tool draw", route="cli")
    assert outcome.error == ("tool acts on the editor window, which the command line does not "
                             "have")
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_commandline.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.editor.commandline'`.

- [ ] **Step 2: Write the command line and the window commands**

`src/qchem_workbench/editor/commandline.py`:

```python
"""The typed command line's behaviour (spec section 4, "Command line"):
typing a command name starts it; each missing argument gets a prompt, answered by typing or by
picking in the viewer; Enter accepts an optional argument's default; Escape cancels; Enter on
an empty line repeats the last command. The service keeps one CommandLine for each editor
session, and the browser sends it each line the researcher enters (api/editor.py). History
browsing with the arrow keys stays in the browser, which keeps the lines typed in it."""

from dataclasses import dataclass, field

from ..core.elements import ELEMENTS
from . import geometry
from .commands import Action, ArgSpec, CommandSpec
from .errors import EditorError
from .parsing import format_line, resolve_argument, split_arguments, strip_comment
from .selection import SELECTION_KEYWORDS
from .session import Outcome, Route, Session, Source
from .state import active_structure

COMMAND_PROMPT = "Command"
_MEASURED = {"distance": geometry.distance_motion, "angle": geometry.angle_motion,
             "dihedral": geometry.dihedral_motion}


@dataclass(frozen=True)
class Feedback:
    kind: str  # "prompt", "message", "error" or "echo"
    text: str


@dataclass(frozen=True)
class Reply:
    feedback: tuple[Feedback, ...]
    prompt: str
    expects: ArgSpec | None  # the argument the prompt asks for; the browser picks atoms for it
    command: str | None  # the command being collected
    collected: tuple[str, ...]
    # How a drag would move atoms while the prompt asks for a distance, angle or dihedral value.
    preview: geometry.Motion | None = None
    action: Action | None = None


@dataclass
class _Pending:
    spec: CommandSpec
    texts: list[str] = field(default_factory=list)


class CommandLine:
    def __init__(self, session: Session):
        self.session = session
        self._pending: _Pending | None = None
        self._last: str | None = None
        self._source: Source = "typed"
        self._route: Route | None = None
        self._actor: str | None = None

    @property
    def expects(self) -> ArgSpec | None:
        p = self._pending
        return p.spec.args[len(p.texts)] if p and len(p.texts) < len(p.spec.args) else None

    @property
    def prompt(self) -> str:
        arg = self.expects
        return f"{self._pending.spec.name}: {arg.prompt}" if arg else COMMAND_PROMPT

    def _reply(self, *feedback: Feedback, action: Action | None = None) -> Reply:
        p = self._pending
        return Reply(tuple(feedback), self.prompt, self.expects, p.spec.name if p else None,
                     tuple(p.texts) if p else (), self._preview(), action)

    def _preview(self) -> geometry.Motion | None:
        p = self._pending
        motion = _MEASURED.get(p.spec.name) if p else None
        if motion is None or self.expects is None or self.expects.kind != "number":
            return None
        try:
            atoms = [resolve_argument(p.spec.args[0], t, self.session.state) for t in p.texts]
            return motion(active_structure(self.session.state), *atoms)
        except EditorError:
            return None  # a ring bond, for example: no drag preview, and the edit is refused

    def cancel(self) -> Reply:
        name = self._pending.spec.name if self._pending else None
        self._pending = None
        return self._reply(Feedback("message", f"{name} cancelled" if name else
                                    "nothing to cancel"))

    def submit(self, text: str, source: Source = "typed", *, route: Route | None = None,
               actor: str | None = None) -> Reply:
        """Enter: answers the current prompt, or starts a command."""
        self._route, self._actor, self._source = route, actor, source
        text = strip_comment(text)
        if self._pending:
            return self._answer(text)
        if not text:
            if self._last is None:
                return self._reply(Feedback("prompt", COMMAND_PROMPT))
            return self._start(self.session.registry.get(self._last), [])
        word, rest = (text.split(None, 1) + [""])[:2]
        spec = self.session.registry.get(word)
        if spec is None:
            return self._reply(Feedback("error", f'unknown command "{word}"; type help for the '
                                                 "list"))
        try:
            texts = split_arguments(spec, rest)
        except EditorError as exc:
            return self._reply(Feedback("error", str(exc)))
        return self._start(spec, texts)

    def _needs_prompt(self, spec: CommandSpec, texts) -> bool:
        selection = bool(self.session.state.selection)
        return any(not a.optional and not (a.selection_default and selection)
                   for a in spec.args[len(texts):])

    def _start(self, spec: CommandSpec, texts: list[str]) -> Reply:
        self._last = spec.name
        if spec.kind == "history" or not self._needs_prompt(spec, texts):
            return self._finish(self._run(format_line(spec, texts)))
        self._pending = _Pending(spec, list(texts))
        return self._reply(Feedback("prompt", self.prompt))

    def _answer(self, text: str) -> Reply:
        p = self._pending
        arg = p.spec.args[len(p.texts)]
        if not text:
            if arg.selection_default and self.session.state.selection:
                p.texts.append("sele")
            elif arg.optional:
                return self._complete()
            else:
                return self._reply(Feedback("error", f"{arg.name} is needed; {arg.prompt}, or "
                                                     "press Escape to cancel"))
        else:
            try:
                resolve_argument(arg, text, self.session.state, self.session.registry)
            except EditorError as exc:
                return self._reply(Feedback("error", str(exc)), Feedback("prompt", self.prompt))
            p.texts.append(text)
        if len(p.texts) == len(p.spec.args):
            return self._complete()
        return self._reply(Feedback("echo", text), Feedback("prompt", self.prompt))

    def _complete(self) -> Reply:
        p, self._pending = self._pending, None
        return self._finish(self._run(format_line(p.spec, p.texts)))

    def _run(self, line: str) -> Outcome:
        return self.session.run(line, self._source, route=self._route, actor=self._actor)

    def _finish(self, outcome: Outcome) -> Reply:
        feedback = [Feedback("echo", outcome.line)]
        if not outcome.ok:
            feedback.append(Feedback("error", outcome.error))
        elif outcome.message:
            feedback.append(Feedback("message", outcome.message))
        return self._reply(*feedback, action=outcome.action)

    def completions(self, text: str) -> list[str]:
        """Completions for the word being typed, as whole replacement lines."""
        head = text[:len(text) - len(text.split(" ")[-1])] if text else ""
        word = text[len(head):].lower()
        arg = self.expects
        registry = self.session.registry
        if self._pending is None and not head.strip():
            candidates = registry.words()
        elif self._pending is None:
            # Arguments are separated by commas, so the commas typed so far tell which one this
            # word belongs to.
            command, _, rest = head.strip().partition(" ")
            spec = registry.get(command)
            index = min(rest.count(","), len(spec.args) - 1) if spec and spec.args else -1
            candidates = self._candidates(spec.args[index] if index >= 0 else None, registry)
        else:
            candidates = self._candidates(arg, registry)
        return [head + c for c in candidates if c.lower().startswith(word) and c.lower() != word]

    @staticmethod
    def _candidates(arg: ArgSpec | None, registry) -> list[str]:
        if arg is None:
            return []
        if arg.kind == "element":
            return list(ELEMENTS)
        if arg.kind == "choice":
            return list(arg.choices)
        if arg.kind == "command":
            return registry.words()
        if arg.kind in ("atom", "atoms", "anchor"):
            return list(SELECTION_KEYWORDS)
        return []
```

`src/qchem_workbench/editor/builtin/interface.py`:

```python
"""tool, bind and keys: commands for the editor window's own settings. The service parses and
checks them like every command and answers with an Action, which the browser carries out
(web/editor/src/ui/MoleculeEditor.tsx). They change no structure and are not logged."""

import re

from ..commands import Action, ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..parsing import parse_line

# A key chord as the browser writes it (web/editor/src/ui/keymap.ts, chordOf): modifiers in the
# order ctrl, alt, shift, then one key name, for example "ctrl+shift+z", "f2" or "?".
_CHORD = re.compile(r"^(ctrl\+)?(alt\+)?(shift\+)?([^+\s]+|\+)$")


def normalise_chord(text: str) -> str:
    chord = text.strip().lower()
    if not _CHORD.match(chord):
        raise CommandError(f'"{text}" is not a key chord such as ctrl+k or f2')
    return chord


def interface_commands(registry) -> tuple[CommandSpec, ...]:
    """The window commands. bind checks that its command line names a command, so it needs the
    registry it belongs to."""

    def tool(state, values):
        [name] = values
        message = ("Draw tool: typing sets the element and 1, 2 or 3 the bond order; press / to "
                   "type a command" if name == "draw" else "Select tool: typing goes to the "
                   "command line")
        return RunResult(message=message, action=Action("tool", {"tool": name}))

    def bind(state, values):
        chord_text, line = values
        chord = normalise_chord(chord_text)
        text = line.strip()
        if text.lower() == "none":
            return RunResult(message=f"{chord} is no longer bound",
                             action=Action("bind", {"chord": chord, "line": None}))
        if not text.startswith(":"):
            parse_line(registry(), text)  # the bound line must name a command
        return RunResult(message=f"{chord} runs {text}",
                         action=Action("bind", {"chord": chord, "line": text}))

    def keys(state, values):
        return RunResult(action=Action("keys"))

    return (
        CommandSpec(
            "tool", ("t",), "interface", "Switch between the Select tool and the Draw tool.",
            "tool <select|draw>", "tool draw",
            (ArgSpec("tool", "choice", "type select or draw", choices=("select", "draw")),),
            tool),
        CommandSpec(
            "bind", ("bi",), "interface",
            "Bind a key chord to a command line, or remove a binding with none.",
            "bind <chord>, <command line or none>", "bind ctrl+k, dihedral",
            (ArgSpec("chord", "text", "type a chord such as ctrl+k or f2"),
             ArgSpec("command line", "text", "type the command line, or none")), bind),
        CommandSpec(
            "keys", ("k",), "interface", "List every hotkey and the command it runs.", "keys",
            "keys", (), keys),
    )
```

Replace `src/qchem_workbench/editor/vocabulary.py` with:

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, ROTATE
from .builtin.interface import interface_commands
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, MOVE)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS)
    for spec in interface_commands(lambda: registry):
        registry.add(spec)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor -q && python -m uv run ruff check src tests`
Expected: PASS (187 passed), and `All checks passed!`.

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/commandline.py src/qchem_workbench/editor/builtin/interface.py src/qchem_workbench/editor/vocabulary.py tests/unit/editor/test_commandline.py
git commit -m "Add the typed command line's prompts and completion, and the tool, bind and keys window commands"
```

---

### Task 8: Editor sessions on the service and their routes

Starts after Plan 2b merges (its `api/app.py` handlers, `api/context.py`, `cli/coverage.py` and the `api_env` fixture) and after Plan 4a merges (its `web/app/src/api/port.ts`).

**Files:**
- Create: `src/qchem_workbench/editor/sessions.py`, `src/qchem_workbench/api/editor_models.py`, `src/qchem_workbench/api/editor.py`
- Modify: `src/qchem_workbench/api/context.py`, `src/qchem_workbench/api/app.py`, `src/qchem_workbench/cli/coverage.py`, `tests/invariants/test_invariants.py`, `docs/api/openapi.json` (regenerated), `web/app/src/api/port.ts`, `web/app/src/api/schema.d.ts` (regenerated), `docs/decisions.md`
- Test: `tests/unit/editor/test_sessions.py`, `tests/unit/test_api_editor.py`

**Interfaces:**
- Consumes: Plan 2b's `Ctx`, `Who` and `errors()` in `api/app.py`, `Caller.route` and `Caller.actor`, `MAX_FILE_CHARS`, `MAX_INPUT_CHARS`, `MAX_NAME_CHARS` in `api/models.py`; `CommandLine`, `Session`, `scene_state`, `default_registry`, `read_structures`, `format_log`, `replay_log` (Tasks 1 to 7).
- Produces:
  - `editor/sessions.py`: `MAX_SESSIONS = 32`, `IDLE_SECONDS = 86400`, `SessionNotFound`, `EditorHandle(session_id, session, line, last_used, lock)`, `EditorSessions(*, limit, idle_seconds, clock, registry)` with `registry`, `create(structures=()) -> EditorHandle`, `get(session_id)`, `close(session_id)`, `len()`.
  - `api/editor_models.py`: `StructureIn`, `StructureOut`, `EditorFileIn`, `EditorSessionIn`, `EditorStateOut`, `ArgOut`, `ActionOut`, `CommandIn`, `CommandOut`, `InputIn`, `FeedbackOut`, `PreviewOut`, `InputOut`, `CompleteIn`, `CompleteOut`, `ReplayIn`, `ReplayOut`, `ExportOut`, `CommandInfo`, `ElementOut`, `VocabularyOut`.
  - `api/editor.py`: `router` (`APIRouter(prefix="/api/v1/editor")`), `structure_from(record)`, `structure_out(s)`, `state_out(handle)`, and the routes, each with a credential (`Who`):

| Route | Body | Answer | Errors |
|---|---|---|---|
| `GET /api/v1/editor/vocabulary` | | `VocabularyOut` | 400, 401, 422, 503 |
| `POST /api/v1/editor/sessions` | `EditorSessionIn` | 201 `EditorStateOut` | adds 403, 413; 422 for a file that cannot be read |
| `GET /api/v1/editor/sessions/{session_id}` | | `EditorStateOut` | adds 404 |
| `DELETE /api/v1/editor/sessions/{session_id}` | | 204 | adds 403, 404 |
| `POST /api/v1/editor/sessions/{session_id}/commands` | `CommandIn` | `CommandOut` | adds 403, 404, 413 |
| `POST /api/v1/editor/sessions/{session_id}/input` | `InputIn` | `InputOut` | adds 403, 404, 413 |
| `POST /api/v1/editor/sessions/{session_id}/cancel` | | `InputOut` | adds 403, 404 |
| `POST /api/v1/editor/sessions/{session_id}/complete` | `CompleteIn` | `CompleteOut` | adds 403, 404, 413 |
| `POST /api/v1/editor/sessions/{session_id}/replay` | `ReplayIn` | `ReplayOut` | adds 403, 404, 413 |
| `GET /api/v1/editor/sessions/{session_id}/export` | | `ExportOut` | adds 404 |

  A command that fails is not an HTTP error: `CommandOut.ok` is false and `error` gives the reason, and the state is unchanged. `session_id` is 32 lowercase hexadecimal characters.
  - `ApiContext.editor_sessions: EditorSessions` (a new session store for each service run).

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_sessions.py`:

```python
import pytest

from qchem_workbench.editor.sessions import EditorSessions, SessionNotFound
from qchem_workbench.editor.state import active_structure


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_a_new_session_holds_the_structures_it_was_given(water):
    handle = EditorSessions().create([water])
    assert active_structure(handle.session.state) is water


def test_a_session_without_structures_starts_with_one_empty_structure():
    handle = EditorSessions().create()
    assert active_structure(handle.session.state).elements == ()


def test_a_closed_session_cannot_be_found_again():
    sessions = EditorSessions()
    handle = sessions.create()
    sessions.close(handle.session_id)
    with pytest.raises(SessionNotFound, match="there is no editor session"):
        sessions.get(handle.session_id)


def test_a_session_idle_for_longer_than_a_day_ends():
    clock = Clock()
    sessions = EditorSessions(clock=clock)
    handle = sessions.create()
    clock.now += 24 * 3600 + 1
    with pytest.raises(SessionNotFound):
        sessions.get(handle.session_id)


def test_at_the_limit_the_session_used_longest_ago_ends_to_make_room():
    clock = Clock()
    sessions = EditorSessions(limit=2, clock=clock)
    first = sessions.create()
    clock.now += 1
    second = sessions.create()
    clock.now += 1
    sessions.get(first.session_id)  # first is now the more recently used
    clock.now += 1
    sessions.create()
    assert len(sessions) == 2
    sessions.get(first.session_id)
    with pytest.raises(SessionNotFound):
        sessions.get(second.session_id)
```

`tests/unit/test_api_editor.py`:

```python
WATER_XYZ = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


def open_water(api_env, client=None, headers=None) -> dict:
    client = client or api_env.client
    r = client.post("/api/v1/editor/sessions",
                    json={"file": {"name": "water.xyz", "text": WATER_XYZ}},
                    headers=api_env.auth() if headers is None else headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_an_editor_session_opens_a_structure_file_and_reports_its_state(api_env):
    state = open_water(api_env)
    [water] = state["structures"]
    assert (water["name"], water["elements"], water["content_hash"]) == (
        "water", ["O", "H", "H"], WATER_HASH)
    assert water["bonds"] == [[0, 1, 1.0], [0, 2, 1.0]]
    assert (state["active"], state["selection"], state["can_undo"]) == (0, [], False)


def test_a_session_without_a_file_opens_one_empty_structure_and_reports_why_it_cannot_run(
        api_env):
    r = api_env.client.post("/api/v1/editor/sessions", json={}, headers=api_env.auth())
    [empty] = r.json()["structures"]
    assert empty["v1_issues"] == ["a molecule needs at least one atom"]


def test_a_file_that_cannot_be_read_is_refused_with_422_and_the_reason(api_env):
    r = api_env.client.post("/api/v1/editor/sessions",
                            json={"file": {"name": "bad.xyz", "text": "4\n\nH 0 0 0\n"}},
                            headers=api_env.auth())
    assert (r.status_code, r.json()["detail"]) == (422, "XYZ header says 4 atoms but 1 were found")


def test_a_command_changes_the_structure_and_the_answer_carries_the_new_state(api_env):
    sid = open_water(api_env)["session_id"]
    r = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                            json={"line": "del 3", "source": "hotkey"}, headers=api_env.auth())
    body = r.json()
    assert (body["ok"], body["line"], body["kind"], body["message"]) == (
        True, "delete 3", "edit", "1 atom deleted")
    assert body["state"]["structures"][0]["elements"] == ["O", "H"]
    assert body["state"]["can_undo"] is True


def test_a_failed_command_is_answered_with_its_reason_and_changes_nothing(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                               json={"line": "unbond 2, 3"}, headers=api_env.auth()).json()
    assert (body["ok"], body["error"], body["state"]["revision"]) == (
        False, "atoms 2 and 3 are not bonded", 0)


def test_a_command_missing_an_argument_on_the_input_route_prompts_for_it(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/input",
                               json={"text": "distance"}, headers=api_env.auth()).json()
    assert body["prompt"] == "distance: pick the first atom or type its index"
    assert (body["expects"]["kind"], body["command"]) == ("atom", "distance")


def test_the_value_prompt_carries_the_drag_preview_and_the_answer_sets_the_value(api_env):
    sid = open_water(api_env)["session_id"]
    for text in ("distance", "1"):
        api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": text},
                            headers=api_env.auth())
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": "2"},
                               headers=api_env.auth()).json()
    preview = body["preview"]
    assert (preview["kind"], preview["atoms"], preview["sign"]) == ("distance", [1], 1.0)
    assert round(preview["current"], 4) == 0.9578
    done = api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": "1.0"},
                               headers=api_env.auth()).json()
    assert [f["text"] for f in done["feedback"]] == ["distance 1, 2, 1.0",
                                                     "distance 1-2 set to 1.0000 Å"]


def test_escape_on_the_cancel_route_ends_the_command_being_collected(api_env):
    sid = open_water(api_env)["session_id"]
    api_env.client.post(f"/api/v1/editor/sessions/{sid}/input", json={"text": "angle"},
                        headers=api_env.auth())
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/cancel",
                               headers=api_env.auth()).json()
    assert (body["prompt"], body["feedback"][0]["text"]) == ("Command", "angle cancelled")


def test_tab_on_the_complete_route_lists_whole_replacement_lines(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/complete",
                               json={"text": "select hyd"}, headers=api_env.auth()).json()
    assert body == {"completions": ["select hydrogens", "select hydrogen"]}


def test_a_window_command_from_the_browser_answers_with_an_action(api_env):
    browser = api_env.browser()
    sid = open_water(api_env, browser, headers={})["session_id"]
    body = browser.post(f"/api/v1/editor/sessions/{sid}/commands",
                        json={"line": "tool draw"}).json()
    assert body["action"] == {"name": "tool", "args": {"tool": "draw"}}


def test_a_window_command_from_the_command_line_token_is_refused(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                               json={"line": "tool draw"}, headers=api_env.auth()).json()
    assert body["error"] == "tool acts on the editor window, which the command line does not have"


def test_the_log_records_the_route_and_actor_of_the_credential(api_env):
    sid = open_water(api_env)["session_id"]
    api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                        json={"line": "charge 2", "source": "script"},
                        headers=api_env.auth("agent-1"))
    log = api_env.client.get(f"/api/v1/editor/sessions/{sid}/export",
                             headers=api_env.auth()).json()["log"]
    assert log == (f"# qcw editor log 1\n# start {WATER_HASH}\n"
                   "charge 2  # script cli actor agent-1\n")


def test_export_gives_the_molecule_record_and_xyz_only_for_a_structure_a_calculation_can_use(
        api_env):
    sid = open_water(api_env)["session_id"]
    ready = api_env.client.get(f"/api/v1/editor/sessions/{sid}/export",
                               headers=api_env.auth()).json()
    assert ready["molecule"]["elements"] == ["O", "H", "H"]
    assert ready["xyz"].startswith("3\nwater\nO 0.0000000000 0.0000000000 0.1173000000\n")
    api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands", json={"line": "charge 1"},
                        headers=api_env.auth())
    odd = api_env.client.get(f"/api/v1/editor/sessions/{sid}/export",
                             headers=api_env.auth()).json()
    assert odd["molecule"] is None
    assert odd["structures"][0]["v1_issues"] == [
        "an odd number of electrons (9) cannot be closed-shell; check the charge"]


def test_a_replayed_log_runs_its_lines_on_the_structure_it_started_from(api_env):
    sid = open_water(api_env)["session_id"]
    log = f"# qcw editor log 1\n# start {WATER_HASH}\ncharge 2  # typed\ndelete 3  # typed\n"
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/replay", json={"log": log},
                               headers=api_env.auth()).json()
    assert (body["ok"], body["ran"], body["state"]["structures"][0]["elements"]) == (
        True, 2, ["O", "H"])


def test_a_replay_that_stops_names_the_line_and_keeps_the_lines_before_it(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/replay",
                               json={"log": "charge 2\nunbond 2, 3\n"},
                               headers=api_env.auth()).json()
    assert (body["ok"], body["ran"]) == (False, 1)
    assert body["error"] == 'line 2, "unbond 2, 3": atoms 2 and 3 are not bonded'


def test_a_closed_session_answers_404(api_env):
    sid = open_water(api_env)["session_id"]
    assert api_env.client.delete(f"/api/v1/editor/sessions/{sid}",
                                 headers=api_env.auth()).status_code == 204
    r = api_env.client.get(f"/api/v1/editor/sessions/{sid}", headers=api_env.auth())
    assert r.status_code == 404 and "there is no editor session" in r.json()["detail"]


def test_the_vocabulary_lists_every_command_with_its_prompts_and_the_drawing_colours(api_env):
    body = api_env.client.get("/api/v1/editor/vocabulary", headers=api_env.auth()).json()
    distance = next(c for c in body["commands"] if c["name"] == "distance")
    assert [a["prompt"] for a in distance["args"]] == [
        "pick the first atom or type its index", "pick the second atom or type its index",
        "type a length in Å, or press Enter to measure"]
    nitrogen = next(e for e in body["elements"] if e["symbol"] == "N")
    assert (nitrogen["covalent_radius_angstrom"], nitrogen["colour"]) == (0.71, "#4a4aff")
    assert body["palette"]["background"] == "#14171c"
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_sessions.py tests/unit/test_api_editor.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.editor.sessions'`.

- [ ] **Step 2: Write the session store**

`src/qchem_workbench/editor/sessions.py`:

```python
"""The editor sessions the service holds: one for each open editor, each with its session, its
typed command line and a lock, so requests for one session run one at a time in the order they
arrive. Sessions are kept in memory. A restart of the service ends them, and the browser then
offers to reopen the structures it last showed (docs/decisions.md, "Editor sessions")."""

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .commandline import CommandLine
from .errors import EditorError
from .session import Session
from .state import scene_state
from .vocabulary import default_registry

MAX_SESSIONS = 32
IDLE_SECONDS = 24 * 3600


class SessionNotFound(EditorError):
    pass


@dataclass
class EditorHandle:
    session_id: str
    session: Session
    line: CommandLine
    last_used: float
    lock: threading.Lock = field(default_factory=threading.Lock)


class EditorSessions:
    def __init__(self, *, limit: int = MAX_SESSIONS, idle_seconds: float = IDLE_SECONDS,
                 clock: Callable[[], float] = time.monotonic, registry=None):
        self.limit, self.idle_seconds, self._clock = limit, idle_seconds, clock
        self.registry = registry or default_registry()
        self._handles: dict[str, EditorHandle] = {}
        self._lock = threading.Lock()

    def create(self, structures=()) -> EditorHandle:
        """A new session on the given structures, or on one empty structure. When the limit is
        reached, the session used longest ago ends to make room."""
        session = Session(self.registry, scene_state(structures))
        with self._lock:
            now = self._clock()
            self._expire(now)
            while len(self._handles) >= self.limit:
                oldest = min(self._handles.values(), key=lambda h: h.last_used)
                del self._handles[oldest.session_id]
            handle = EditorHandle(secrets.token_hex(16), session, CommandLine(session), now)
            self._handles[handle.session_id] = handle
            return handle

    def get(self, session_id: str) -> EditorHandle:
        with self._lock:
            now = self._clock()
            self._expire(now)
            handle = self._handles.get(session_id)
            if handle is None:
                raise SessionNotFound(f"there is no editor session {session_id}; it was closed, "
                                      "it expired, or the service restarted")
            handle.last_used = now
            return handle

    def close(self, session_id: str) -> None:
        with self._lock:
            if self._handles.pop(session_id, None) is None:
                raise SessionNotFound(f"there is no editor session {session_id}")

    def __len__(self) -> int:
        return len(self._handles)

    def _expire(self, now: float) -> None:
        for session_id in [h.session_id for h in self._handles.values()
                           if now - h.last_used > self.idle_seconds]:
            del self._handles[session_id]
```

- [ ] **Step 3: Write the models and the routes**

`src/qchem_workbench/api/editor_models.py`:

```python
"""Request and response models of the 3D editor's routes (api/editor.py). The browser editor's
TypeScript types are generated from the OpenAPI document built from these."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.molecule import Molecule
from .models import MAX_FILE_CHARS, MAX_INPUT_CHARS, MAX_NAME_CHARS

MAX_ATOMS = 10_000
MAX_STRUCTURES = 1_000
MAX_LINE_CHARS = 10_000

Vector = tuple[float, float, float]
Source = Literal["typed", "hotkey", "mouse", "script"]


class StructureIn(BaseModel):
    """A structure as core/molecule.py records it (schema_version 1), which may also be in a
    state version 1 cannot compute, such as an empty structure or an odd electron count. A
    molecule record from a result is a valid StructureIn. Bonds are (atom, atom, order) with
    0-based atoms; without bonds the service perceives them from the distances."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    name: str | None = Field(default=None, max_length=MAX_NAME_CHARS)
    elements: list[str] = Field(default_factory=list, max_length=MAX_ATOMS)
    coordinates_angstrom: list[Vector] = Field(default_factory=list, max_length=MAX_ATOMS)
    charge: int = Field(default=0, ge=-1000, le=1000)
    multiplicity: int = Field(default=1, ge=1, le=1000)
    bonds: list[tuple[int, int, float]] | None = Field(default=None, max_length=4 * MAX_ATOMS)
    parent_hash: str | None = Field(default=None, max_length=100)


class StructureOut(BaseModel):
    schema_version: Literal[1] = 1
    name: str | None
    elements: list[str]
    coordinates_angstrom: list[Vector]
    charge: int
    multiplicity: int
    bonds: list[tuple[int, int, float]]
    parent_hash: str | None
    content_hash: str
    electrons: int
    # Why a calculation cannot use the structure yet, in core/molecule.py's words.
    v1_issues: list[str]


class EditorFileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255, pattern=r"(?i)^[^/\\]+\.(xyz|sdf|mol)$",
                      description="The file's name; its suffix (.xyz, .sdf or .mol) says how to "
                                  "read it.")
    text: str = Field(max_length=MAX_FILE_CHARS)


class EditorSessionIn(BaseModel):
    """What a new editor session opens: a structure file, structure records, or neither, for
    one empty structure."""

    model_config = ConfigDict(extra="forbid")

    file: EditorFileIn | None = None
    structures: list[StructureIn] = Field(default_factory=list, max_length=MAX_STRUCTURES)

    @model_validator(mode="after")
    def _one_source(self) -> "EditorSessionIn":
        if self.file is not None and self.structures:
            raise ValueError("send a file or structures, not both")
        return self


class EditorStateOut(BaseModel):
    session_id: str
    revision: int
    structures: list[StructureOut]
    active: int  # 0-based index into structures
    selection: list[int]  # 0-based atoms of the active structure
    can_undo: bool
    can_redo: bool
    log_lines: int


class ArgOut(BaseModel):
    name: str
    kind: str
    prompt: str
    optional: bool
    selection_default: bool
    choices: list[str]


class ActionOut(BaseModel):
    """What the editor window does for a window command, such as switching tool."""

    name: str
    args: dict[str, Any]


class CommandIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line: str = Field(min_length=1, max_length=MAX_LINE_CHARS)
    source: Source = "typed"


class CommandOut(BaseModel):
    """The outcome of one command line. A command that fails is answered with ok false and the
    reason, and changes nothing."""

    ok: bool
    line: str
    kind: str | None
    message: str | None
    error: str | None
    action: ActionOut | None
    state: EditorStateOut


class InputIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(default="", max_length=MAX_LINE_CHARS)
    source: Source = "typed"


class FeedbackOut(BaseModel):
    kind: Literal["prompt", "message", "error", "echo"]
    text: str


class PreviewOut(BaseModel):
    """How a drag moves atoms while the prompt asks for a distance, angle or dihedral value.
    For a distance the atoms translate by axis * sign * (value - current) Å; for an angle or a
    dihedral they rotate by sign * (value - current) degrees about the line through origin
    along axis. The browser draws the preview; the edit runs on the service when the drag
    ends."""

    kind: Literal["distance", "angle", "dihedral"]
    current: float
    atoms: list[int]
    origin: Vector
    axis: Vector
    sign: float


class InputOut(BaseModel):
    feedback: list[FeedbackOut]
    prompt: str
    expects: ArgOut | None
    command: str | None
    collected: list[str]
    preview: PreviewOut | None
    action: ActionOut | None
    state: EditorStateOut


class CompleteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=MAX_LINE_CHARS)


class CompleteOut(BaseModel):
    completions: list[str]


class ReplayIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    log: str = Field(min_length=1, max_length=MAX_INPUT_CHARS)


class ReplayOut(BaseModel):
    """ok is false when the log started from another structure or a line failed; the lines
    before it stay applied, and error names the line."""

    ok: bool
    ran: int
    error: str | None
    state: EditorStateOut


class ExportOut(BaseModel):
    structures: list[StructureOut]
    active: int
    # The active structure as a molecule record for a calculation, or null when it has v1
    # issues; xyz is its XYZ text, or null when it has no atoms.
    molecule: Molecule | None
    xyz: str | None
    log: str


class CommandInfo(BaseModel):
    name: str
    aliases: list[str]
    kind: str
    summary: str
    usage: str
    example: str
    args: list[ArgOut]


class ElementOut(BaseModel):
    symbol: str
    covalent_radius_angstrom: float
    colour: str  # #rrggbb, already lightened to 3:1 against the viewer background


class VocabularyOut(BaseModel):
    commands: list[CommandInfo]
    selection_keywords: list[str]
    elements: list[ElementOut]
    # The 3D view's colours: background, selection, focus, bond and label.
    palette: dict[str, str]
```

`src/qchem_workbench/api/editor.py`:

```python
"""The 3D editor's routes (spec section 4, "Keyboard and commands in the 3D editor").

The service holds each open editor's session (editor/sessions.py). The browser draws the
structures, picks atoms and previews drags; every committed edit, typed line and hotkey comes
here as a command line, and the answer carries the new state. `qcw edit` uses the same routes.
Each route needs a credential like every other, and every logged line records the caller's
route and actor.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from ..editor import commandline
from ..editor.commands import Action, ArgSpec
from ..editor.elements import COVALENT_RADIUS
from ..editor.errors import EditorError, ReplayError
from ..editor.files import read_structures
from ..editor.log import format_log, replay_log
from ..editor.palette import DISPLAY_COLOUR, PALETTE
from ..editor.selection import SELECTION_KEYWORDS
from ..editor.sessions import EditorHandle, SessionNotFound
from ..editor.state import active_structure
from ..editor.structure import Bond, Structure, perceive_bonds
from .app import Ctx, Who, errors
from .editor_models import (
    ActionOut,
    ArgOut,
    CommandIn,
    CommandInfo,
    CommandOut,
    CompleteIn,
    CompleteOut,
    EditorSessionIn,
    EditorStateOut,
    ElementOut,
    ExportOut,
    FeedbackOut,
    InputIn,
    InputOut,
    PreviewOut,
    ReplayIn,
    ReplayOut,
    StructureIn,
    StructureOut,
    VocabularyOut,
)

router = APIRouter(prefix="/api/v1/editor")

SessionId = Annotated[str, Path(min_length=32, max_length=32, pattern=r"^[0-9a-f]{32}$")]


def structure_from(record: StructureIn) -> Structure:
    coordinates = tuple(tuple(c) for c in record.coordinates_angstrom)
    bonds = (perceive_bonds(record.elements, coordinates) if record.bonds is None
             else tuple(Bond(int(a), int(b), float(order)) for a, b, order in record.bonds))
    return Structure(elements=tuple(record.elements), coordinates=coordinates, bonds=bonds,
                     name=record.name, charge=record.charge, multiplicity=record.multiplicity,
                     parent_hash=record.parent_hash)


def structure_out(s: Structure) -> StructureOut:
    return StructureOut(name=s.name, elements=list(s.elements),
                        coordinates_angstrom=list(s.coordinates),
                        charge=s.charge, multiplicity=s.multiplicity,
                        bonds=[(b.a, b.b, b.order) for b in s.bonds], parent_hash=s.parent_hash,
                        content_hash=s.content_hash, electrons=s.electrons,
                        v1_issues=s.v1_issues())


def state_out(handle: EditorHandle) -> EditorStateOut:
    session = handle.session
    state = session.state
    return EditorStateOut(session_id=handle.session_id, revision=session.revision,
                          structures=[structure_out(e.structure) for e in state.entries],
                          active=state.active, selection=list(state.selection),
                          can_undo=session.can_undo, can_redo=session.can_redo,
                          log_lines=len(session.log))


def arg_out(arg: ArgSpec) -> ArgOut:
    return ArgOut(name=arg.name, kind=arg.kind, prompt=arg.prompt, optional=arg.optional,
                  selection_default=arg.selection_default, choices=list(arg.choices))


def action_out(action: Action | None) -> ActionOut | None:
    return None if action is None else ActionOut(name=action.name, args=action.args)


def input_out(handle: EditorHandle, reply: commandline.Reply) -> InputOut:
    motion = reply.preview
    preview = None if motion is None else PreviewOut(
        kind=motion.kind, current=motion.current, atoms=sorted(motion.atoms),
        origin=motion.origin, axis=motion.axis, sign=motion.sign)
    return InputOut(feedback=[FeedbackOut(kind=f.kind, text=f.text) for f in reply.feedback],
                    prompt=reply.prompt, expects=arg_out(reply.expects) if reply.expects else None,
                    command=reply.command, collected=list(reply.collected), preview=preview,
                    action=action_out(reply.action), state=state_out(handle))


def _handle(ctx, session_id: str) -> EditorHandle:
    try:
        return ctx.editor_sessions.get(session_id)
    except SessionNotFound as exc:
        raise HTTPException(404, str(exc)) from None


@router.get("/vocabulary", response_model=VocabularyOut, responses=errors())
def editor_vocabulary(ctx: Ctx, who: Who) -> VocabularyOut:
    """Every command with its arguments and prompts, the selection keywords, and what the 3D
    view draws with: each element's covalent radius and colour, and the view's palette."""
    specs = ctx.editor_sessions.registry.all()
    return VocabularyOut(
        commands=[CommandInfo(name=s.name, aliases=list(s.aliases), kind=s.kind,
                              summary=s.summary, usage=s.usage, example=s.example,
                              args=[arg_out(a) for a in s.args]) for s in specs],
        selection_keywords=list(SELECTION_KEYWORDS),
        elements=[ElementOut(symbol=symbol, covalent_radius_angstrom=radius,
                             colour=DISPLAY_COLOUR[symbol])
                  for symbol, radius in COVALENT_RADIUS.items()],
        palette=dict(PALETTE))


@router.post("/sessions", response_model=EditorStateOut, status_code=201,
             responses=errors(403, 413))
def create_editor_session(body: EditorSessionIn, ctx: Ctx, who: Who) -> EditorStateOut:
    try:
        if body.file is not None:
            structures = read_structures(body.file.name, body.file.text)
        else:
            structures = [structure_from(r) for r in body.structures]
    except EditorError as exc:
        raise HTTPException(422, str(exc)) from None
    return state_out(ctx.editor_sessions.create(structures))


@router.get("/sessions/{session_id}", response_model=EditorStateOut, responses=errors(404))
def show_editor_session(session_id: SessionId, ctx: Ctx, who: Who) -> EditorStateOut:
    return state_out(_handle(ctx, session_id))


@router.delete("/sessions/{session_id}", status_code=204, responses=errors(403, 404))
def close_editor_session(session_id: SessionId, ctx: Ctx, who: Who) -> Response:
    try:
        ctx.editor_sessions.close(session_id)
    except SessionNotFound as exc:
        raise HTTPException(404, str(exc)) from None
    return Response(status_code=204)


@router.post("/sessions/{session_id}/commands", response_model=CommandOut,
             responses=errors(403, 404, 413))
def run_editor_command(session_id: SessionId, body: CommandIn, ctx: Ctx, who: Who) -> CommandOut:
    """Runs one whole command line, as a hotkey, the mouse or `qcw edit` sends it."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        outcome = handle.session.run(body.line, body.source, route=who.route, actor=who.actor)
        return CommandOut(ok=outcome.ok, line=outcome.line, kind=outcome.kind,
                          message=outcome.message, error=outcome.error,
                          action=action_out(outcome.action), state=state_out(handle))


@router.post("/sessions/{session_id}/input", response_model=InputOut,
             responses=errors(403, 404, 413))
def enter_editor_input(session_id: SessionId, body: InputIn, ctx: Ctx, who: Who) -> InputOut:
    """One line entered on the window's command line: a new command, or the answer to the
    current prompt. A command missing arguments prompts for each one."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        reply = handle.line.submit(body.text, body.source, route=who.route, actor=who.actor)
        return input_out(handle, reply)


@router.post("/sessions/{session_id}/cancel", response_model=InputOut,
             responses=errors(403, 404))
def cancel_editor_input(session_id: SessionId, ctx: Ctx, who: Who) -> InputOut:
    """Escape: cancels the command being collected."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        return input_out(handle, handle.line.cancel())


@router.post("/sessions/{session_id}/complete", response_model=CompleteOut,
             responses=errors(403, 404, 413))
def complete_editor_input(session_id: SessionId, body: CompleteIn, ctx: Ctx,
                          who: Who) -> CompleteOut:
    """Tab: the completions of the word being typed, as whole replacement lines."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        return CompleteOut(completions=handle.line.completions(body.text))


@router.post("/sessions/{session_id}/replay", response_model=ReplayOut,
             responses=errors(403, 404, 413))
def replay_editor_log(session_id: SessionId, body: ReplayIn, ctx: Ctx, who: Who) -> ReplayOut:
    """Runs a saved command log on the active structure, which must be the one the log
    started from."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        try:
            ran, error = replay_log(handle.session, body.log, route=who.route,
                                    actor=who.actor), None
        except ReplayError as exc:
            ran, error = exc.ran, str(exc)
        return ReplayOut(ok=error is None, ran=ran, error=error, state=state_out(handle))


@router.get("/sessions/{session_id}/export", response_model=ExportOut, responses=errors(404))
def export_editor_session(session_id: SessionId, ctx: Ctx, who: Who) -> ExportOut:
    """The structures, the active one as a molecule record and XYZ text, and the command log,
    for a calculation, a file or the structure's provenance."""
    handle = _handle(ctx, session_id)
    with handle.lock:
        session = handle.session
        active = active_structure(session.state)
        return ExportOut(
            structures=[structure_out(e.structure) for e in session.state.entries],
            active=session.state.active,
            molecule=None if active.v1_issues() else active.to_molecule(),
            xyz=active.to_xyz() if active.elements else None,
            log=format_log(session.initial, session.log))
```

In `src/qchem_workbench/api/context.py`, add the import `from ..editor.sessions import EditorSessions` and this field at the end of `ApiContext`, after `startup_report`:

```python
    # The 3D editor's open sessions (api/editor.py); a restart starts with none.
    editor_sessions: EditorSessions = field(default_factory=EditorSessions)
```

In `src/qchem_workbench/api/app.py`, in `create_app()`, after `app.include_router(router)`:

```python
    from .editor import router as editor_router  # imported here: api/editor.py imports this module

    app.include_router(editor_router)
```

- [ ] **Step 4: Map the routes to the command line**

In `src/qchem_workbench/cli/coverage.py`, add these entries to `CLI_FOR`:

```python
    "GET /api/v1/editor/vocabulary": "qcw edit commands",
    "POST /api/v1/editor/sessions": "qcw edit run",
    "DELETE /api/v1/editor/sessions/{session_id}": "qcw edit run",
    "POST /api/v1/editor/sessions/{session_id}/commands": "qcw edit run",
    "POST /api/v1/editor/sessions/{session_id}/replay": "qcw edit run",
    "GET /api/v1/editor/sessions/{session_id}/export": "qcw edit run",
```

and add after `BROWSER_ONLY`:

```python
# The window's typed command line prompts for missing arguments, completes words, cancels with
# Escape and reloads its state; the command line runs whole command lines with qcw edit run.
WINDOW_ONLY = {
    "GET /api/v1/editor/sessions/{session_id}",
    "POST /api/v1/editor/sessions/{session_id}/input",
    "POST /api/v1/editor/sessions/{session_id}/cancel",
    "POST /api/v1/editor/sessions/{session_id}/complete",
}
```

In `tests/invariants/test_invariants.py`, in `test_every_api_operation_except_browser_approval_has_a_command_line_equivalent`, import `WINDOW_ONLY` with the other two names and change the assertion to:

```python
    assert operations == set(CLI_FOR) | BROWSER_ONLY | WINDOW_ONLY
```

`qcw edit` itself arrives in Task 9, so this invariant fails until then; run it at the end of Task 9.

- [ ] **Step 5: Regenerate the contract and keep the interface's copy in step**

Run: `python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`
Expected: the file's `paths` gain the ten `/api/v1/editor` routes (42 operations in all), and each declares the `X-QCW-Session-Key` header.

In `web/app/src/api/port.ts`, add to `NOT_USED`:

```ts
  "get /api/v1/editor/vocabulary": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "get /api/v1/editor/sessions/{session_id}": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "delete /api/v1/editor/sessions/{session_id}": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/commands": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/input": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/cancel": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/complete": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "post /api/v1/editor/sessions/{session_id}/replay": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
  "get /api/v1/editor/sessions/{session_id}/export": "the 3D editor (@qcw/editor) calls the editor routes through its own client",
```

Run (in `web/app`): `npm run gen:api && npm test`
Expected: `src/api/schema.d.ts` gains the editor schemas, and every interface test passes, including the contract test "has no operation the interface neither calls nor explains".

- [ ] **Step 6: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor/test_sessions.py tests/unit/test_api_editor.py tests/unit/test_api.py -q`
Expected: PASS (5 and 17 for the new files), and `test_the_openapi_document_matches_the_published_copy` in `test_api.py` passes with the regenerated document.

- [ ] **Step 7: Record the decision**

Add to `docs/decisions.md`:

```markdown
## The 3D editor's command language runs on the service

Decided 2026-11-25 by the project lead: "only install one package, why would we use multiple languages for command line?" The editor's command language (its parser, selections, command semantics, undo and redo, log, replay and validation) is the Python package `qchem_workbench.editor`, and its tests are Python unit tests. The service keeps one session for each open editor and reaches it through the routes under `/api/v1/editor` (`api/editor.py`). The browser editor (`web/editor`) draws the structures, picks atoms, previews drags and captures keys, and sends every committed edit, typed line and hotkey to the service as a command line; the answer carries the new state. `qcw edit` sends the same command lines through the same routes, so the window, the command line and local agents share one parser and one set of edits.

Latency: a drag previews in the browser at the display's frame rate, with the rigid motion the service sent with the value prompt, and only the committed edit goes to the service. Measured on 2026-11-25 on the development machine (Windows 11, uvicorn and httpx over localhost), a committed command took a median of 4.5 ms for ethanol and 6.1 ms for hexadecane (50 atoms, the spec's molecule-size target), 95th percentile 7.3 ms. The browser test (`web/editor/e2e/editor.spec.ts`) measures the round trip again through the browser and fails when its median exceeds 50 ms.

Sessions: the service keeps at most 32 editor sessions in memory and ends one after a day without use; when a 33rd opens, the one used longest ago ends. A restart of the service ends every session, and the editor then offers to reopen the structures it last showed, without their undo history. Requests for one session run one at a time, under the session's lock.

Routes and the command line: `qcw edit run` covers creating a session, running and replaying commands, exporting and closing; `qcw edit commands` covers the vocabulary. The prompting, cancelling, completion and state routes serve only the window's typed command line, and `cli/coverage.py` lists them as `WINDOW_ONLY`. Window commands (`tool`, `bind`, `keys`, and Plan 5b's view and display commands) are refused on the command line's token, because the command line has no window.
```

- [ ] **Step 8: Commit**

```bash
git add src/qchem_workbench/editor/sessions.py src/qchem_workbench/api docs/api/openapi.json src/qchem_workbench/cli/coverage.py tests/invariants/test_invariants.py tests/unit/editor/test_sessions.py tests/unit/test_api_editor.py web/app/src/api/port.ts web/app/src/api/schema.d.ts docs/decisions.md
git commit -m "Hold editor sessions on the service and add the /api/v1/editor routes that run the command language for the browser and the command line"
```

---

### Task 9: `qcw edit`

**Files:**
- Create: `src/qchem_workbench/cli/edit_cmds.py`
- Modify: `src/qchem_workbench/cli/documents.py`, `src/qchem_workbench/cli/main.py`, `src/qchem_workbench/cli/guide.md`, `docs/schemas/` (regenerated)
- Test: `tests/unit/test_cli_edit.py`

**Interfaces:**
- Consumes: Plan 2b's `cli.common` (`service`, `api`, `emit`, `fail`, `EXIT_HELP`, `EXIT_INPUT`, `ActorOption`, `JsonOption`) and `cli.documents` (`_document`, `DOCUMENTS`, `document`); `StructureOut`, `CommandInfo` (Task 8).
- Produces: `qcw edit run FILE [--command LINE ...] [--script FILE] [--replay LOG] [--out FILE] [--log-out FILE] [--actor] [--json]` and `qcw edit commands [--json]`; the documents `qcw.edit.v1` (`structures`, `active`, `molecule`, `log`, `lines`, `written`, `error`) and `qcw.edit-commands.v1` (`commands`, `selection_keywords`); `EditLine(line, ok, message, error)` in `cli/documents.py`.

- [ ] **Step 1: Write the failing tests**

`tests/unit/test_cli_edit.py`:

```python
import json

import pytest
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli

WATER_XYZ = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n"
WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


@pytest.fixture
def water_file(tmp_path):
    path = tmp_path / "water.xyz"
    path.write_text(WATER_XYZ, encoding="utf-8")
    return path


def _invoke(*args):
    result = CliRunner().invoke(cli.app, ["edit", *args])
    return result.exit_code, result.output


def test_edit_run_applies_each_command_and_writes_the_structure_and_its_log(cli_client,
                                                                           water_file, tmp_path):
    out, log = tmp_path / "edited.xyz", tmp_path / "edited.log"
    code, output = _invoke("run", str(water_file), "-c", "delete 3", "-c", "charge -1",
                           "--out", str(out), "--log-out", str(log), "--json")
    body = json.loads(output)
    assert (code, body["schema"], body["error"]) == (0, "qcw.edit.v1", None)
    assert [line["line"] for line in body["lines"]] == ["delete 3", "charge -1"]
    assert body["molecule"]["elements"] == ["O", "H"] and body["molecule"]["charge"] == -1
    assert out.read_text(encoding="utf-8").startswith("2\nwater\nO ")
    assert log.read_text(encoding="utf-8") == (
        f"# qcw editor log 1\n# start {WATER_HASH}\n"
        "delete 3  # script cli\ncharge -1  # script cli\n")


def test_edit_run_reads_a_script_and_skips_its_comments(cli_client, water_file, tmp_path):
    script = tmp_path / "edits.txt"
    script.write_text("# shorten one bond\ndistance 1, 2, 0.9\n\n", encoding="utf-8")
    code, output = _invoke("run", str(water_file), "--script", str(script), "--json")
    assert (code, [line["message"] for line in json.loads(output)["lines"]]) == (
        0, ["distance 1-2 set to 0.9000 Å"])


def test_a_failing_line_stops_the_run_exits_2_and_writes_nothing(cli_client, water_file,
                                                                 tmp_path):
    out = tmp_path / "edited.xyz"
    code, output = _invoke("run", str(water_file), "-c", "unbond 2, 3", "-c", "charge 2",
                           "--out", str(out), "--json")
    body = json.loads(output)
    assert (code, body["error"], len(body["lines"])) == (
        2, '"unbond 2, 3": atoms 2 and 3 are not bonded', 1)
    assert not out.exists()


def test_a_window_command_is_refused_on_the_command_line(cli_client, water_file):
    code, output = _invoke("run", str(water_file), "-c", "tool draw", "--json")
    assert (code, json.loads(output)["error"]) == (
        2, '"tool draw": tool acts on the editor window, which the command line does not have')


def test_a_structure_that_a_calculation_cannot_use_is_reported_in_the_document(cli_client,
                                                                              water_file):
    code, output = _invoke("run", str(water_file), "-c", "charge 1", "--json")
    body = json.loads(output)
    assert (code, body["molecule"]) == (0, None)
    assert body["structures"][0]["v1_issues"] == [
        "an odd number of electrons (9) cannot be closed-shell; check the charge"]


def test_edit_run_closes_the_session_it_opened(cli_client, water_file):
    _invoke("run", str(water_file), "-c", "charge 2")
    assert len(cli_client.ctx.editor_sessions) == 0


def test_edit_commands_lists_every_command_with_its_usage(cli_client):
    code, output = _invoke("commands", "--json")
    body = json.loads(output)
    assert (code, body["schema"]) == (0, "qcw.edit-commands.v1")
    assert "distance <atom>, <atom>[, <length in Å>]" in [c["usage"] for c in body["commands"]]
    assert "within" in body["selection_keywords"]
```

Run: `python -m uv run --extra app pytest tests/unit/test_cli_edit.py -q`
Expected: FAIL: `qcw` has no `edit` command (exit code 2, "No such command 'edit'").

- [ ] **Step 2: Add the documents**

In `src/qchem_workbench/cli/documents.py`, add the import `from ..api.editor_models import CommandInfo, StructureOut`, add this model before `DOCUMENTS`:

```python
class EditLine(BaseModel):
    """One command line of `qcw edit run` and how it went."""

    model_config = ConfigDict(extra="forbid")

    line: str
    ok: bool
    message: str | None
    error: str | None
```

and add these two entries to the `DOCUMENTS` list, after `qcw.schemas.v1`:

```python
    _document("qcw.edit.v1", structures=(list[StructureOut], ...), active=(int, ...),
              molecule=(Molecule | None, ...), log=(str, ...), lines=(list[EditLine], ...),
              written=(list[str], ...), error=(str | None, None)),
    _document("qcw.edit-commands.v1", commands=(list[CommandInfo], ...),
              selection_keywords=(list[str], ...)),
```

- [ ] **Step 3: Write the commands and register them**

`src/qchem_workbench/cli/edit_cmds.py`:

```python
"""qcw edit ...: edit structures with the 3D editor's command language through the service, so
the command line, local agents and the editor window share one parser and one set of edits
(spec section 4, "Use by local agents")."""

from pathlib import Path
from typing import Annotated

import typer

from . import common
from .common import EXIT_HELP, EXIT_INPUT, ActorOption, JsonOption, api, emit, fail
from .documents import document

edit_app = typer.Typer(no_args_is_help=True, help=(
    "Edit structures with the 3D editor's command language: the same commands, selections "
    "and log as the editor window. " + EXIT_HELP))

FileArgument = Annotated[Path, typer.Argument(
    exists=True, dir_okay=False, help="The structure to edit: an .xyz, .sdf or .mol file")]


def _script_lines(path: Path) -> list[str]:
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def _write_outputs(export: dict, out: Path | None, log_out: Path | None) -> list[str]:
    written = []
    if out is not None:
        if export["xyz"] is None:
            raise ValueError("the active structure has no atoms, so there is no XYZ file to write")
        out.write_text(export["xyz"], encoding="utf-8", newline="\n")
        written.append(str(out))
    if log_out is not None:
        log_out.write_text(export["log"], encoding="utf-8", newline="\n")
        written.append(str(log_out))
    return written


def _print_result(doc: dict) -> None:
    for entry in doc["lines"]:
        status = entry["message"] or "" if entry["ok"] else f"error: {entry['error']}"
        typer.echo(f"> {entry['line']}" + (f"\n{status}" if status else ""))
    active = doc["structures"][doc["active"]]
    typer.echo(f"{len(active['elements'])} atoms, charge {active['charge']}, "
               f"{active['content_hash']}")
    for issue in active["v1_issues"]:
        typer.echo(f"not ready for a calculation: {issue}")
    for path in doc["written"]:
        typer.echo(f"wrote {path}")
    if doc["error"]:
        typer.echo(f"error: {doc['error']}", err=True)


@edit_app.command("run", help=(
    "Open a structure file, run command lines on it in order, and print the result. Each "
    "--command is one line of the editor's language; --script reads one line per row (rows "
    "starting with # are comments); --replay runs a saved editor log, which must start from "
    "this structure. The run stops at the first line that fails and exits 2 without writing "
    "files. Window commands (tool, bind, keys, and the view and display commands) are refused, "
    "because the command line has no window. Example: qcw edit run water.xyz -c \"distance 1, "
    "2, 0.96\" -c \"angle 2, 1, 3, 104.5\" --out water-edited.xyz --json"))
def run(file: FileArgument,
        commands: Annotated[list[str] | None, typer.Option(
            "--command", "-c", help="One command line; repeat for more")] = None,
        script: Annotated[Path | None, typer.Option(
            exists=True, dir_okay=False, help="A file of command lines, one per row")] = None,
        replay: Annotated[Path | None, typer.Option(
            exists=True, dir_okay=False, help="An editor log to replay first")] = None,
        out: Annotated[Path | None, typer.Option(
            help="Write the active structure here as XYZ")] = None,
        log_out: Annotated[Path | None, typer.Option(
            "--log-out", help="Write the command log here")] = None,
        actor: ActorOption = None, as_json: JsonOption = False) -> None:
    lines = list(commands or []) + (_script_lines(script) if script else [])
    client = common.service(actor, as_json)
    text = file.read_text(encoding="utf-8")
    state = api(as_json, lambda: client.post("/editor/sessions",
                                             {"file": {"name": file.name, "text": text}}))
    session = f"/editor/sessions/{state['session_id']}"
    results, error = [], None
    try:
        if replay is not None:
            replayed = api(as_json, lambda: client.post(
                f"{session}/replay", {"log": replay.read_text(encoding="utf-8")}))
            if not replayed["ok"]:
                error = f"{replay.name}: {replayed['error']}"
        for line in lines if error is None else []:
            r = api(as_json, lambda line=line: client.post(f"{session}/commands",
                                                           {"line": line, "source": "script"}))
            results.append({"line": r["line"], "ok": r["ok"], "message": r["message"],
                            "error": r["error"]})
            if not r["ok"]:
                error = f'"{r["line"]}": {r["error"]}'
                break
        export = api(as_json, lambda: client.get(f"{session}/export"))
    finally:
        try:
            client.request("DELETE", session)
        except Exception:  # noqa: BLE001 - the session also ends when it has been idle a day
            pass
    written = []
    if error is None:
        try:
            written = _write_outputs(export, out, log_out)
        except ValueError as exc:
            fail(str(exc), EXIT_INPUT, as_json)
    doc = document("qcw.edit.v1", structures=export["structures"], active=export["active"],
                   molecule=export["molecule"], log=export["log"], lines=results,
                   written=written, error=error)
    emit(doc, as_json, lambda: _print_result(doc))
    if error is not None:
        raise typer.Exit(EXIT_INPUT)


@edit_app.command("commands", help="List the editor's commands with their aliases, usage and an "
                  "example, and the selection keywords. Example: qcw edit commands --json")
def list_commands(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    vocabulary = api(as_json, lambda: client.get("/editor/vocabulary"))
    doc = document("qcw.edit-commands.v1", commands=vocabulary["commands"],
                   selection_keywords=vocabulary["selection_keywords"])
    emit(doc, as_json, lambda: [typer.echo(f"{c['usage']}  ({', '.join(c['aliases'])}): "
                                           f"{c['summary']}") for c in doc["commands"]])


def register(app: typer.Typer) -> None:
    app.add_typer(edit_app, name="edit")
```

In `src/qchem_workbench/cli/main.py`, add `edit_cmds` to the `from . import ...` line and `edit_cmds.register(app)` after `admin_cmds.register(app)`.

Append to `src/qchem_workbench/cli/guide.md`:

````markdown
## Edit a structure

The 3D editor's command language also runs from the command line: the same commands, selections and log as the editor window. `qcw edit commands --json` lists every command with its usage and an example.

```
qcw edit run water.xyz -c "distance 1, 2, 0.96" -c "angle 2, 1, 3, 104.5" --out water-edited.xyz --log-out water-edits.log --json
```

The run stops at the first line that fails and exits 2, naming the line, and writes no files. The document's `molecule` is null when the structure is not ready for a calculation, and each structure's `v1_issues` says why. A saved log replays with `--replay`, which must start from the same structure. Window commands such as `tool`, `view` and `color` are refused, because the command line has no window.
````

- [ ] **Step 4: Publish the schemas and run the tests**

Run: `python -m uv run --extra app python -c "from qchem_workbench.cli.documents import write_schemas; write_schemas('docs/schemas')"`, then `python -m uv run --extra app pytest tests/unit/test_cli_edit.py tests/unit/test_schemas.py tests/invariants -q`
Expected: `docs/schemas/qcw.edit.v1.json` and `docs/schemas/qcw.edit-commands.v1.json` are written; PASS (7 in `test_cli_edit.py`), with the schema tests and the invariants, including "every API operation except browser approval has a command-line equivalent".

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/cli docs/schemas tests/unit/test_cli_edit.py
git commit -m "Add qcw edit, which runs the editor's command language on a structure file through the service"
```

---

### Task 10: The browser package, its API client and the viewer

Starts after Plan 4a merges.

**Files:**
- Modify: `web/package.json`, `web/package-lock.json` (by npm), `web/.gitignore`, `docs/decisions.md`
- Create: `web/editor/package.json`, `web/editor/tsconfig.json`, `web/editor/vite.config.ts`, `web/editor/index.html`, `web/editor/src/api/schema.d.ts` (generated), `web/editor/src/api/types.ts`, `web/editor/src/api/client.ts`, `web/editor/src/view/viewer.ts`, `web/editor/demo/main.tsx`, `web/editor/demo/demo.css`, `web/editor/demo/transport.ts`, `web/editor/e2e/service.ts`, `web/editor/scripts/demo.ts`

**Interfaces:**
- Consumes: the editor routes (Task 8) through `docs/api/openapi.json`; Plan 4a's `readSessionKey` and `SESSION_KEY_HEADER` (`web/app/src/api/http.ts`, demo only) and `web/app/src/styles/tokens.css`; `qcw open --print-url --json` and `python -m qchem_workbench.service run --home DIR` (Plan 2b).
- Produces: `Transport`, `EditorClient(transport)` with `vocabulary()`, `open(body)`, `state(id)`, `close(id)`, `command(id, line, source)`, `input(id, text, source)`, `cancel(id)`, `complete(id, text)`, `replay(id, log)`, `exportSession(id)` and `timings`; `EditorApiError(status, message)`; `structureRecord(s)`; the type names of `src/api/types.ts`; `Vec3`, `ViewStructure`, `ViewState`, `ViewHighlights`, `DisplayStyle`, `DisplaySettings`, `Pick`, `Drawing`, `drawingFrom(vocabulary)`, `MoleculeViewer(container, drawing)` with `show`, `pick`, `pointOnViewPlane`, `fit`, `center`, `turn`, `orbit`, `zoom`, `rotationEnabled`, `display`, `canvas`, `dispose`; in `e2e/service.ts`: `REPO`, `DEV_PORT`, `DEV_ORIGIN`, `qcw(home, ...args)`, `startServiceAndDevServer()`, `signInCode(home)`, `signInUrl(code)`; `npm run dev`, `npm run demo`, `npm run typecheck`, `npm run gen:api` in `web/editor`.

- [ ] **Step 1: Read each new direct dependency's licence from its repository**

Open each file below and confirm the licence. If any differs from the table, stop and report it before adding the package. The other packages the editor uses (react, react-dom, vite, @vitejs/plugin-react, typescript, openapi-typescript, @playwright/test, @types/react, @types/react-dom, @types/node) are already in the workspace at the same versions and are recorded in Plan 4a's table.

| Package | Version | Licence file | Expected |
|---|---|---|---|
| three | 0.187.0 | `https://github.com/mrdoob/three.js/blob/dev/LICENSE` | MIT |
| @types/three | 0.187.0 | `https://github.com/DefinitelyTyped/DefinitelyTyped/blob/master/LICENSE` | MIT |

- [ ] **Step 2: Create the package in the workspace**

In `web/package.json`, change `"workspaces": ["app"]` to `"workspaces": ["app", "editor"]`. Append to `web/.gitignore`:

```
editor/dist/
editor/test-results/
editor/playwright-report/
```

`web/editor/package.json` (npm adds the dependency lists in Step 3):

```json
{
  "name": "@qcw/editor",
  "version": "0.1.0",
  "private": true,
  "license": "Apache-2.0",
  "type": "module",
  "scripts": {
    "gen:api": "openapi-typescript ../../docs/api/openapi.json -o src/api/schema.d.ts",
    "dev": "vite",
    "build": "vite build",
    "typecheck": "tsc -p .",
    "demo": "node scripts/demo.ts",
    "e2e": "playwright test"
  }
}
```

`web/editor/tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2023",
    "lib": ["ES2023", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noFallthroughCasesInSwitch": true,
    "isolatedModules": true,
    "allowImportingTsExtensions": true,
    "resolveJsonModule": true,
    "skipLibCheck": true,
    "noEmit": true,
    "types": ["vite/client", "node"]
  },
  "include": ["src", "demo", "e2e", "scripts", "vite.config.ts", "playwright.config.ts"]
}
```

`web/editor/vite.config.ts`:

```ts
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `npm run dev` serves the demo page (index.html) at http://localhost:5174/ and forwards the
// API, the sign-in page and its script to the workbench service at QCW_SERVICE_URL, so the page
// and the service share one origin as they do when the service serves the interface (Plan 4b).
const service = process.env.QCW_SERVICE_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      "/api": {
        target: service,
        changeOrigin: true,
        configure: (proxy) => {
          // The service refuses a change whose Origin is not its own address.
          proxy.on("proxyReq", (req) => req.setHeader("origin", service));
        },
      },
      "/auth": { target: service, changeOrigin: true },
      "/static": { target: service, changeOrigin: true },
    },
  },
});
```

`web/editor/index.html` (the page has no inline script or style, as the service's Content-Security-Policy requires):

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Molecule editor demo</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/demo/main.tsx"></script>
  </body>
</html>
```

- [ ] **Step 3: Install the dependencies at exact versions**

Run:

```bash
cd web
npm install --workspace editor --save-exact three@0.187.0 react@19.3.1 react-dom@19.3.1
npm install --workspace editor --save-dev --save-exact @types/three@0.187.0 @types/react@19.3.1 @types/react-dom@19.3.0 @types/node@26.6.7 @vitejs/plugin-react@6.3.0 openapi-typescript@7.13.0 typescript@5.9.3 vite@8.3.8 @playwright/test@1.65.1
npm run check-licences
cd ..
```

Expected: `web/package-lock.json` gains `three` and `@types/three` (the other packages are already installed at these versions), and the check ends with `0 problems`; its shipped count rises by one, for three (MIT).

- [ ] **Step 4: Generate the API types and write the client**

Run (in `web/editor`): `npm run gen:api`
Expected: `openapi-typescript` writes `src/api/schema.d.ts` with the editor schemas.

`web/editor/src/api/types.ts`:

```ts
// Names for the editor's schemas in docs/api/openapi.json. schema.d.ts is generated from that
// file (npm run gen:api) and never edited by hand.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type StructureIn = Schemas["StructureIn"];
export type StructureOut = Schemas["StructureOut"];
export type EditorSessionIn = Schemas["EditorSessionIn"];
export type EditorStateOut = Schemas["EditorStateOut"];
export type ArgOut = Schemas["ArgOut"];
export type ActionOut = Schemas["ActionOut"];
export type CommandOut = Schemas["CommandOut"];
export type FeedbackOut = Schemas["FeedbackOut"];
export type PreviewOut = Schemas["PreviewOut"];
export type InputOut = Schemas["InputOut"];
export type CompleteOut = Schemas["CompleteOut"];
export type ReplayOut = Schemas["ReplayOut"];
export type ExportOut = Schemas["ExportOut"];
export type VocabularyOut = Schemas["VocabularyOut"];
export type ElementOut = Schemas["ElementOut"];
/** How a command reached the editor: typed, from a hotkey, from the mouse, or from a script. */
export type Source = Schemas["CommandIn"]["source"];
```

`web/editor/src/api/client.ts`:

```ts
// The editor's client for the workbench service's editor routes (src/qchem_workbench/api/
// editor.py). The browser keeps no command language of its own: every typed line, hotkey and
// committed mouse edit goes to the service, which parses and applies it and answers with the
// new state. Previews while dragging stay in the browser (ui/preview.ts).
//
// The host supplies the Transport, so this package never handles the browser session's
// credentials: the interface (Plan 4) passes its own authenticated fetch, and the demo builds
// one from the interface's http.ts.
import type {
  CommandOut,
  CompleteOut,
  EditorSessionIn,
  EditorStateOut,
  ExportOut,
  InputOut,
  ReplayOut,
  Source,
  StructureIn,
  StructureOut,
  VocabularyOut,
} from "./types";

/** A structure from the service's state as a record to open again, without the fields the
 * service computes. */
export function structureRecord(s: StructureOut): StructureIn {
  const { content_hash: _hash, electrons: _electrons, v1_issues: _issues, ...record } = s;
  return record;
}

/** Sends one request to the service. path starts with /api/v1/. */
export type Transport = (path: string, init: RequestInit) => Promise<Response>;

export class EditorApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** One request's round trip, for the latency check in e2e/editor.spec.ts. */
export interface Timing {
  readonly route: string;
  readonly ms: number;
}

const BASE = "/api/v1/editor";

export class EditorClient {
  /** The round trips of committed commands and command-line input, newest last. */
  readonly timings: Timing[] = [];
  private queue: Promise<unknown> = Promise.resolve();

  constructor(private readonly transport: Transport) {}

  /**
   * Sends requests one at a time in the order they are made, so a hotkey pressed while a typed
   * command is on its way reaches the service after it.
   */
  private send<T>(method: string, path: string, body?: unknown): Promise<T> {
    const run = async (): Promise<T> => {
      const started = performance.now();
      const response = await this.transport(BASE + path, {
        method,
        headers: body === undefined ? {} : { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      const text = await response.text();
      const data = text === "" ? undefined : JSON.parse(text);
      if (!response.ok) {
        const detail = (data as { detail?: unknown } | undefined)?.detail;
        throw new EditorApiError(response.status, typeof detail === "string" ? detail : `the service answered with HTTP ${response.status}`);
      }
      const route = path.replace(/^\/sessions\/[0-9a-f]{32}/, "");
      if (route === "/commands" || route === "/input") this.timings.push({ route, ms: performance.now() - started });
      return data as T;
    };
    const result = this.queue.then(run, run);
    this.queue = result.catch(() => undefined);
    return result;
  }

  vocabulary(): Promise<VocabularyOut> {
    return this.send("GET", "/vocabulary");
  }

  open(body: EditorSessionIn): Promise<EditorStateOut> {
    return this.send("POST", "/sessions", body);
  }

  state(session: string): Promise<EditorStateOut> {
    return this.send("GET", `/sessions/${session}`);
  }

  close(session: string): Promise<void> {
    return this.send("DELETE", `/sessions/${session}`);
  }

  /** Runs one whole command line, as a hotkey or the mouse sends it. */
  command(session: string, line: string, source: Source): Promise<CommandOut> {
    return this.send("POST", `/sessions/${session}/commands`, { line, source });
  }

  /** One line entered on the command line: a new command or the answer to the prompt. */
  input(session: string, text: string, source: Source = "typed"): Promise<InputOut> {
    return this.send("POST", `/sessions/${session}/input`, { text, source });
  }

  cancel(session: string): Promise<InputOut> {
    return this.send("POST", `/sessions/${session}/cancel`);
  }

  complete(session: string, text: string): Promise<CompleteOut> {
    return this.send("POST", `/sessions/${session}/complete`, { text });
  }

  replay(session: string, log: string): Promise<ReplayOut> {
    return this.send("POST", `/sessions/${session}/replay`, { log });
  }

  exportSession(session: string): Promise<ExportOut> {
    return this.send("GET", `/sessions/${session}/export`);
  }
}
```

- [ ] **Step 5: Write the viewer**

`web/editor/src/view/viewer.ts`:

```ts
// The three.js view of the editor's structures. It draws; it never changes a structure. Picking
// returns what is under the pointer, and the editor turns that into commands for the service.
// Radii and colours come from the service's vocabulary (GET /api/v1/editor/vocabulary), so the
// browser keeps no element table of its own.
import * as THREE from "three";
import { TrackballControls } from "three/addons/controls/TrackballControls.js";
import { CSS2DObject, CSS2DRenderer } from "three/addons/renderers/CSS2DRenderer.js";
import type { VocabularyOut } from "../api/types";

export type Vec3 = readonly [number, number, number];

/** The parts of a structure the viewer draws; StructureOut has this shape. */
export interface ViewStructure {
  readonly elements: readonly string[];
  readonly coordinates_angstrom: readonly Vec3[];
  readonly bonds: readonly (readonly [number, number, number])[];
}

export interface ViewState {
  readonly structures: readonly ViewStructure[];
  readonly active: number;
  readonly selection: readonly number[];
}

export interface ViewHighlights {
  /** The atom the keyboard cursor is on, drawn with a ring. */
  readonly focus: number | null;
  /** Coordinates of the active structure while a value or atoms are being dragged. */
  readonly preview?: readonly Vec3[] | null;
}

/** How atoms are drawn: balls and sticks, sticks only, or space-filling spheres. */
export type DisplayStyle = "ball" | "stick" | "sphere";

/** How the structure is drawn, set by the display commands (Plan 5b). */
export interface DisplaySettings {
  style: DisplayStyle;
  /** Colours for atoms of the active structure, by 0-based index. */
  colours: Map<number, string>;
  labels: boolean;
  hydrogens: boolean;
  /** Draw the scene's other structures, dimmed, beside the active one. */
  scene: boolean;
}

export type Pick =
  | { readonly kind: "atom"; readonly atom: number }
  | { readonly kind: "bond"; readonly a: number; readonly b: number }
  | { readonly kind: "empty"; readonly point: Vec3 };

/** What the viewer draws with, read once from the vocabulary. */
export interface Drawing {
  readonly radius: ReadonlyMap<string, number>;
  readonly colour: ReadonlyMap<string, string>;
  readonly palette: Readonly<Record<"background" | "selection" | "focus" | "bond" | "label", string>>;
}

export function drawingFrom(vocabulary: VocabularyOut): Drawing {
  const p = vocabulary.palette;
  return {
    radius: new Map(vocabulary.elements.map((e) => [e.symbol, e.covalent_radius_angstrom])),
    colour: new Map(vocabulary.elements.map((e) => [e.symbol, e.colour])),
    palette: { background: p.background!, selection: p.selection!, focus: p.focus!, bond: p.bond!, label: p.label! },
  };
}

const ATOM_SCALE: Record<DisplayStyle, (radius: number) => number> = {
  ball: (r) => r * 0.35 + 0.1,
  stick: () => 0.12,
  sphere: (r) => r * 1.6,
};
const BOND_RADIUS = 0.09;
const MULTIPLE_BOND_OFFSET = 0.14;
const DIMMED_OPACITY = 0.3;

export class MoleculeViewer {
  readonly renderer: THREE.WebGLRenderer;
  readonly display: DisplaySettings = { style: "ball", colours: new Map(), labels: false, hydrogens: true, scene: true };
  private readonly labelRenderer = new CSS2DRenderer();
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controls: TrackballControls;
  private readonly content = new THREE.Group();
  private readonly raycaster = new THREE.Raycaster();
  private readonly sphere = new THREE.SphereGeometry(1, 32, 16);
  private readonly cylinder = new THREE.CylinderGeometry(BOND_RADIUS, BOND_RADIUS, 1, 16, 1);
  private readonly materials = new Map<string, THREE.MeshStandardMaterial>();
  private coordinates: readonly Vec3[] = [];
  private frame = 0;
  private readonly resizeObserver: ResizeObserver;

  constructor(
    private readonly container: HTMLElement,
    private readonly drawing: Drawing,
  ) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.renderer.setClearColor(drawing.palette.background);
    container.appendChild(this.renderer.domElement);
    Object.assign(this.labelRenderer.domElement.style, { position: "absolute", inset: "0", pointerEvents: "none" });
    container.appendChild(this.labelRenderer.domElement);
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.1, 1000);
    this.camera.position.set(0, 0, 12);
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.9));
    const light = new THREE.DirectionalLight(0xffffff, 2.2);
    light.position.set(5, 8, 10);
    this.camera.add(light);
    this.scene.add(this.camera);
    this.scene.add(this.content);
    this.controls = new TrackballControls(this.camera, this.renderer.domElement);
    this.controls.rotateSpeed = 3;
    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(container);
    this.resize();
    const loop = () => {
      this.controls.update();
      this.renderer.render(this.scene, this.camera);
      this.labelRenderer.render(this.scene, this.camera);
      this.frame = requestAnimationFrame(loop);
    };
    loop();
  }

  get canvas(): HTMLCanvasElement {
    return this.renderer.domElement;
  }

  /** Turns mouse rotation off while atoms or a value are being dragged. */
  set rotationEnabled(enabled: boolean) {
    this.controls.enabled = enabled;
  }

  private resize(): void {
    const width = Math.max(1, this.container.clientWidth);
    const height = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(width, height, false);
    this.labelRenderer.setSize(width, height);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.controls.handleResize();
  }

  private material(colour: string, opacity = 1): THREE.MeshStandardMaterial {
    const key = `${colour}/${opacity}`;
    let material = this.materials.get(key);
    if (!material) {
      material = new THREE.MeshStandardMaterial({ color: colour, roughness: 0.45, metalness: 0.05, transparent: opacity < 1, opacity, depthWrite: opacity === 1 });
      this.materials.set(key, material);
    }
    return material;
  }

  /** Redraws every atom and bond. Structures in this editor are small, so a full redraw is fast. */
  show(state: ViewState, highlights: ViewHighlights): void {
    const active = state.structures[state.active];
    const coordinates = highlights.preview ?? active.coordinates_angstrom;
    const fresh = this.coordinates.length === 0;
    this.coordinates = coordinates;
    this.content.clear();
    if (this.display.scene) {
      state.structures.forEach((s, i) => {
        if (i !== state.active) this.drawStructure(s, s.coordinates_angstrom, { opacity: DIMMED_OPACITY, pickable: false });
      });
    }
    this.drawStructure(active, coordinates, { opacity: 1, pickable: true, selection: new Set(state.selection), focus: highlights.focus });
    if (fresh && coordinates.length > 0) this.fit();
  }

  private drawStructure(
    s: ViewStructure,
    coordinates: readonly Vec3[],
    options: { opacity: number; pickable: boolean; selection?: Set<number>; focus?: number | null },
  ): void {
    const hidden = (i: number) => !this.display.hydrogens && s.elements[i] === "H";
    s.elements.forEach((symbol, i) => {
      if (hidden(i)) return;
      const radius = ATOM_SCALE[this.display.style](this.drawing.radius.get(symbol) ?? 0.75);
      const colour = (options.pickable && this.display.colours.get(i)) || (this.drawing.colour.get(symbol) ?? "#ff1493");
      const mesh = new THREE.Mesh(this.sphere, this.material(colour, options.opacity));
      mesh.position.set(...coordinates[i]);
      mesh.scale.setScalar(radius);
      if (options.pickable) mesh.userData = { atom: i };
      else mesh.raycast = () => undefined;
      this.content.add(mesh);
      if (options.selection?.has(i)) this.content.add(this.halo(coordinates[i], Math.max(radius, 0.25) * 1.45));
      if (options.focus === i) this.content.add(this.ring(coordinates[i], Math.max(radius, 0.25) * 1.8));
      if (options.pickable && this.display.labels) {
        const label = document.createElement("span");
        label.textContent = `${symbol}${i + 1}`;
        Object.assign(label.style, { color: this.drawing.palette.label, font: "12px system-ui, sans-serif", textShadow: "0 0 3px #000" });
        const object = new CSS2DObject(label);
        object.position.set(...coordinates[i]);
        this.content.add(object);
      }
    });
    if (this.display.style === "sphere") return;
    for (const [a, b, order] of s.bonds) {
      if (!hidden(a) && !hidden(b)) this.addBond(coordinates, a, b, order, options.opacity, options.pickable);
    }
  }

  private halo(at: Vec3, radius: number): THREE.Mesh {
    const mesh = new THREE.Mesh(this.sphere, new THREE.MeshBasicMaterial({ color: this.drawing.palette.selection, transparent: true, opacity: 0.45, depthWrite: false }));
    mesh.position.set(...at);
    mesh.scale.setScalar(radius);
    mesh.raycast = () => undefined;
    return mesh;
  }

  private ring(at: Vec3, radius: number): THREE.Mesh {
    const mesh = new THREE.Mesh(new THREE.TorusGeometry(radius, 0.04, 8, 48), new THREE.MeshBasicMaterial({ color: this.drawing.palette.focus }));
    mesh.position.set(...at);
    mesh.quaternion.copy(this.camera.quaternion);
    mesh.raycast = () => undefined;
    return mesh;
  }

  private addBond(coordinates: readonly Vec3[], a: number, b: number, order: number, opacity: number, pickable: boolean): void {
    const start = new THREE.Vector3(...coordinates[a]);
    const end = new THREE.Vector3(...coordinates[b]);
    const axis = end.clone().sub(start);
    const length = axis.length();
    if (length === 0) return;
    // Offset multiple bonds sideways, across the line of sight.
    const view = new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion);
    let side = axis.clone().cross(view);
    if (side.lengthSq() < 1e-9) side = axis.clone().cross(new THREE.Vector3(1, 0, 0));
    side.normalize();
    const lines = order === 1 ? [0] : order === 1.5 ? [0, 1] : order === 2 ? [-0.5, 0.5] : [-1, 0, 1];
    lines.forEach((offset, n) => {
      const shift = side.clone().multiplyScalar(offset * MULTIPLE_BOND_OFFSET);
      const mesh = new THREE.Mesh(this.cylinder, this.material(this.drawing.palette.bond, opacity));
      mesh.position.copy(start.clone().add(end).multiplyScalar(0.5).add(shift));
      mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), axis.clone().normalize());
      // An aromatic bond is drawn as one full line and one thin line.
      const thin = order === 1.5 && n === 1 ? 0.5 : 1;
      mesh.scale.set(thin, length, thin);
      if (pickable) mesh.userData = { bond: [a, b] };
      else mesh.raycast = () => undefined;
      this.content.add(mesh);
    });
  }

  private points(atoms?: readonly number[] | null): THREE.Vector3[] {
    const indices = atoms ?? this.coordinates.map((_, i) => i);
    return indices.filter((i) => i < this.coordinates.length).map((i) => new THREE.Vector3(...this.coordinates[i]));
  }

  /** Points the camera at the given atoms, or at the whole active structure. */
  fit(atoms?: readonly number[] | null): void {
    const points = this.points(atoms);
    if (points.length === 0) return;
    const box = new THREE.Box3().setFromPoints(points);
    const centre = box.getCenter(new THREE.Vector3());
    const size = Math.max(box.getSize(new THREE.Vector3()).length(), 2);
    const direction = this.camera.position.clone().sub(this.controls.target).normalize();
    this.controls.target.copy(centre);
    this.camera.position.copy(centre.clone().add(direction.multiplyScalar(size * 1.6 + 2)));
  }

  /** Turns about the centre of the given atoms without changing the distance. */
  center(atoms: readonly number[]): void {
    const points = this.points(atoms);
    if (points.length === 0) return;
    const centre = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
    this.camera.position.add(centre.clone().sub(this.controls.target));
    this.controls.target.copy(centre);
  }

  /** Turns the view about a screen axis (x right, y up, z towards the viewer) by degrees. */
  turn(axis: "x" | "y" | "z", degrees: number): void {
    const screen = { x: new THREE.Vector3(1, 0, 0), y: new THREE.Vector3(0, 1, 0), z: new THREE.Vector3(0, 0, 1) }[axis];
    const world = screen.applyQuaternion(this.camera.quaternion).normalize();
    const q = new THREE.Quaternion().setFromAxisAngle(world, THREE.MathUtils.degToRad(-degrees));
    const offset = this.camera.position.clone().sub(this.controls.target).applyQuaternion(q);
    this.camera.up.applyQuaternion(q);
    this.camera.position.copy(this.controls.target.clone().add(offset));
    this.camera.lookAt(this.controls.target);
  }

  /** Rotates the camera about the target by angles in degrees, for the arrow keys. */
  orbit(right: number, up: number): void {
    if (right !== 0) this.turn("y", right);
    if (up !== 0) this.turn("x", -up);
  }

  zoom(factor: number): void {
    const offset = this.camera.position.clone().sub(this.controls.target).multiplyScalar(factor);
    this.camera.position.copy(this.controls.target.clone().add(offset));
  }

  private ndc(clientX: number, clientY: number): THREE.Vector2 {
    const rect = this.canvas.getBoundingClientRect();
    return new THREE.Vector2(((clientX - rect.left) / rect.width) * 2 - 1, -((clientY - rect.top) / rect.height) * 2 + 1);
  }

  /** What is under a pointer position: an atom, a bond, or empty space at the target's depth. */
  pick(clientX: number, clientY: number): Pick {
    this.raycaster.setFromCamera(this.ndc(clientX, clientY), this.camera);
    for (const hit of this.raycaster.intersectObjects(this.content.children, false)) {
      const data = hit.object.userData as { atom?: number; bond?: [number, number] };
      if (data.atom !== undefined) return { kind: "atom", atom: data.atom };
      if (data.bond) return { kind: "bond", a: data.bond[0], b: data.bond[1] };
    }
    return { kind: "empty", point: this.pointOnViewPlane(clientX, clientY, this.controls.target) };
  }

  /** The point under the pointer on the plane through `through` that faces the camera. */
  pointOnViewPlane(clientX: number, clientY: number, through: THREE.Vector3 | Vec3): Vec3 {
    const anchor = through instanceof THREE.Vector3 ? through : new THREE.Vector3(...through);
    this.raycaster.setFromCamera(this.ndc(clientX, clientY), this.camera);
    const normal = new THREE.Vector3(0, 0, 1).applyQuaternion(this.camera.quaternion);
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, anchor);
    const point = new THREE.Vector3();
    this.raycaster.ray.intersectPlane(plane, point);
    return [point.x, point.y, point.z];
  }

  dispose(): void {
    cancelAnimationFrame(this.frame);
    this.resizeObserver.disconnect();
    this.controls.dispose();
    this.renderer.dispose();
    this.canvas.remove();
    this.labelRenderer.domElement.remove();
  }
}
```

- [ ] **Step 6: Write the service helper, the demo's transport and the first demo page**

`web/editor/e2e/service.ts` (Task 12's browser test and `npm run demo` both use it):

```ts
// A workbench service and the editor's development server for the browser test and the demo.
// The service runs on a data folder of its own (QCW_HOME), so the test never touches the
// researcher's projects or settings.
import { execFileSync, spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

export const REPO = fileURLToPath(new URL("../../../", import.meta.url));
export const DEV_PORT = 5174;
export const DEV_ORIGIN = `http://localhost:${DEV_PORT}`;

/** Runs a qcw command from the repository's environment and returns its standard output. */
export function qcw(home: string, ...args: string[]): string {
  return execFileSync("python", ["-m", "uv", "run", "--extra", "app", "qcw", ...args], {
    cwd: REPO,
    env: { ...process.env, QCW_HOME: home },
    encoding: "utf-8",
  });
}

async function waitFor(check: () => Promise<boolean> | boolean, what: string, ms = 60_000) {
  const until = Date.now() + ms;
  while (Date.now() < until) {
    if (await check()) return;
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`timed out waiting for ${what}`);
}

export interface Running {
  readonly home: string;
  readonly serviceUrl: string;
  stop(): void;
}

/** Starts the service on a new data folder, then Vite with its proxy pointed at the service. */
export async function startServiceAndDevServer(): Promise<Running> {
  const home = mkdtempSync(join(tmpdir(), "qcw-editor-e2e-"));
  const service: ChildProcess = spawn("python", ["-m", "uv", "run", "--extra", "app", "python", "-m", "qchem_workbench.service", "run", "--home", home], { cwd: REPO, stdio: "ignore" });
  const serviceFile = join(home, "service.json");
  await waitFor(() => existsSync(serviceFile), "the workbench service");
  const serviceUrl = JSON.parse(readFileSync(serviceFile, "utf-8")).url as string;
  await waitFor(async () => (await fetch(`${serviceUrl}/api/v1/health`).catch(() => null))?.ok === true, "the service's health check");
  const vite: ChildProcess = spawn("npx", ["vite", "--port", String(DEV_PORT), "--strictPort"], {
    cwd: fileURLToPath(new URL("../", import.meta.url)),
    env: { ...process.env, QCW_SERVICE_URL: serviceUrl },
    stdio: "ignore",
    shell: process.platform === "win32",
  });
  await waitFor(async () => (await fetch(DEV_ORIGIN).catch(() => null))?.ok === true, "the development server");
  return {
    home,
    serviceUrl,
    stop() {
      try {
        qcw(home, "service", "stop");
      } catch {
        service.kill();
      }
      if (process.platform === "win32" && vite.pid) execFileSync("taskkill", ["/pid", String(vite.pid), "/T", "/F"]);
      else vite.kill();
    },
  };
}

/**
 * A fresh one-time sign-in code. `qcw open --print-url` makes the service write its private
 * sign-in file and prints that file's URL; the code is read from the file, so it never appears
 * on a command line. It is valid once, for 60 seconds.
 */
export function signInCode(home: string): string {
  const { url } = JSON.parse(qcw(home, "open", "--print-url", "--json")) as { url: string };
  const page = readFileSync(fileURLToPath(url), "utf-8");
  const code = /code=([^&"]+)/.exec(page)?.[1];
  if (!code) throw new Error("the sign-in file holds no code");
  return decodeURIComponent(code);
}

/** The development server's sign-in address: the proxy passes it to the service, which sets the
 * session cookie and stores the session key for this origin, then loads the demo. */
export const signInUrl = (code: string) => `${DEV_ORIGIN}/auth/browser?code=${encodeURIComponent(code)}&next=/`;
```

`web/editor/scripts/demo.ts`:

```ts
// npm run demo: starts a workbench service on a data folder of its own and the development
// server, and opens a signed-in Chromium window on the demo. Close the window to stop both.
// The sign-in code goes to the browser through Playwright, never on a command line.
import { chromium } from "@playwright/test";
import { signInCode, signInUrl, startServiceAndDevServer } from "../e2e/service.ts";

const running = await startServiceAndDevServer();
const browser = await chromium.launch({ headless: false });
const page = await browser.newPage({ viewport: null });
await page.goto(signInUrl(signInCode(running.home)));
console.log(`The demo is open. The service's data folder is ${running.home}.`);
await new Promise<void>((resolve) => browser.on("disconnected", () => resolve()));
running.stop();
```

`web/editor/demo/transport.ts`:

```ts
// The demo's Transport: same-origin requests with the browser session's cookie and session key.
// The key is read by the interface's http.ts, which is the only code that reads it (Plan 4a,
// "The session key is read in one place"); the Vite development server forwards /api, /auth and
// /static to the running service (vite.config.ts).
import { readSessionKey, SESSION_KEY_HEADER } from "../../app/src/api/http";
import type { Transport } from "../src/api/client";

export const signedIn = (): boolean => readSessionKey() !== null;

export const demoTransport: Transport = (path, init) => {
  const headers = new Headers(init.headers);
  const key = readSessionKey();
  if (key !== null) headers.set(SESSION_KEY_HEADER, key);
  return fetch(path, { ...init, headers, credentials: "same-origin" });
};
```

`web/editor/demo/demo.css`:

```css
html,
body,
#root {
  height: 100%;
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: system-ui, sans-serif;
}
.demo {
  display: grid;
  grid-template-rows: auto 1fr auto;
  height: 100%;
}
.demo header {
  display: flex;
  gap: 8px;
  padding: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.demo details {
  padding: 4px 10px;
}
.demo-error {
  color: var(--error);
}
.demo-message {
  padding: 16px;
}
```

`web/editor/demo/main.tsx` (the first version: open a sample or a file on the service, rotate it, and select atoms by clicking; Task 11 replaces it):

```tsx
// The editor's development demo, first version: the service opens a sample or a file, the page
// draws it, and a click on an atom selects it through a select command. Task 11 replaces this
// page with the full editor. Run `npm run demo` in web/editor.
import { StrictMode, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "../../app/src/styles/tokens.css";
import { EditorClient } from "../src/api/client";
import type { EditorSessionIn, EditorStateOut } from "../src/api/types";
import { drawingFrom, MoleculeViewer } from "../src/view/viewer";
import "./demo.css";
import { demoTransport, signedIn } from "./transport";

const ETHANOL = "9\nethanol\nC -0.0012 -0.0042 0\nC 1.5131 -0.0042 0\nO 1.9922 1.3436 0\nH -0.3785 1.0247 0\nH -0.3785 -0.5191 0.8909\nH -0.3785 -0.5191 -0.8909\nH 1.8902 -0.5191 0.8909\nH 1.8902 -0.5191 -0.8909\nH 2.9622 1.3133 0\n";

function Demo() {
  const client = useMemo(() => new EditorClient(demoTransport), []);
  const [state, setState] = useState<EditorStateOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const viewer = useRef<MoleculeViewer | null>(null);

  const open = (body: EditorSessionIn) => client.open(body).then(setState, (e: Error) => setError(e.message));

  useEffect(() => {
    let current = true;
    client.vocabulary().then((v) => {
      if (current && host.current) viewer.current = new MoleculeViewer(host.current, drawingFrom(v));
      void open({ file: { name: "ethanol.xyz", text: ETHANOL } });
    }, (e: Error) => setError(e.message));
    return () => {
      current = false;
      viewer.current?.dispose();
    };
  }, [client]);

  useEffect(() => {
    if (state) viewer.current?.show({ structures: state.structures, active: state.active, selection: state.selection }, { focus: null });
  }, [state]);

  // A click on an atom selects it; Shift adds to the selection. Dragging rotates the view.
  const click = async (event: React.MouseEvent) => {
    const pick = viewer.current?.pick(event.clientX, event.clientY);
    if (!state || !pick) return;
    const line = pick.kind !== "atom" ? "select none" : event.shiftKey ? `select sele or index ${pick.atom + 1}` : `select index ${pick.atom + 1}`;
    setState((await client.command(state.session_id, line, "mouse")).state);
  };

  if (!signedIn()) return <p className="demo-message">This tab is not signed in to the workbench service. Run <code>npm run demo</code> in web/editor.</p>;
  const active = state?.structures[state.active];
  return (
    <div className="demo">
      <header>
        <strong>Molecule editor demo</strong>
        <label>Open XYZ, SDF or MOL: <input type="file" accept=".xyz,.sdf,.mol" onChange={async (e) => { const f = e.target.files?.[0]; if (f) await open({ file: { name: f.name, text: await f.text() } }); }} /></label>
        {error && <span role="alert" className="demo-error">{error}</span>}
      </header>
      <div ref={host} style={{ position: "relative" }} onClick={(e) => void click(e)} />
      <footer>
        {active ? `${active.elements.length} atoms; selected: ${state!.selection.map((i) => `${active.elements[i]}${i + 1}`).join(", ") || "none"}` : "opening"}
      </footer>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Demo />
  </StrictMode>,
);
```

- [ ] **Step 7: Type-check, build and look at the page**

Run (in `web/editor`): `npx playwright install chromium && npm run typecheck && npx vite build && npm run demo`
Expected: Chromium is downloaded, or reported as already installed; no type errors; the build prints `✓ built` (a chunk-size warning for three.js is expected); `npm run demo` starts a service on a new data folder and the development server, and opens a signed-in Chromium window.

Check by eye in that window: ethanol appears with grey carbons, a red oxygen and white hydrogens; dragging rotates it; the mouse wheel zooms; clicking an atom puts a yellow halo on it and names it in the footer; Shift-click adds atoms; opening an `.xyz`, `.sdf` or `.mol` file shows it, and a malformed file shows the service's reason in red. Close the window to stop the service and the server.

- [ ] **Step 8: Record the licences**

In `docs/decisions.md`, add these rows to the table in "Interface dependencies and the licence check":

```markdown
| three (0.187.0) | yes | MIT | [LICENSE](https://github.com/mrdoob/three.js/blob/dev/LICENSE), read 2026-11-25 | The 3D editor's renderer; `three/addons` (TrackballControls, CSS2DRenderer) ships in the same package under the same licence. |
| @types/three (0.187.0) | no | MIT | [DefinitelyTyped LICENSE](https://github.com/DefinitelyTyped/DefinitelyTyped/blob/master/LICENSE), read 2026-11-25 | Type declarations. |
```

- [ ] **Step 9: Commit**

```bash
git add web/package.json web/package-lock.json web/.gitignore web/editor docs/decisions.md
git commit -m "Add the browser editor package with its client for the editor routes, the three.js viewer, and a demo that the service signs in"
```

---

### Task 11: The editor component, its keys and its drag previews

**Files:**
- Create: `web/editor/src/ui/keymap.ts`, `web/editor/src/ui/drawkeys.ts`, `web/editor/src/ui/preview.ts`, `web/editor/src/ui/MoleculeEditor.tsx`, `web/editor/src/ui/editor.css`
- Modify: `web/editor/demo/main.tsx`

**Interfaces:**
- Consumes: Task 10's client and viewer; the window commands' actions (Task 7).
- Produces: `DEFAULT_BINDINGS`, `chordOf(event)`, `Keymap(overrides)` with `lookup`, `bind`, `entries`, `overrides`; `DrawKeys(elements, now)` with `current` and `key(key)`, `TWO_LETTER_WINDOW_MS`; `previewValue(coordinates, motion, value)`, `valueFromDrag(motion, dy)`, `previewMove(coordinates, atoms, by)`; `MoleculeEditor({ client, open, keymapOverrides?, onChange? })`. Test hooks used by the browser test: `data-testid` values `viewer`, `status`, `focused-atom`, `output`, `prompt`, `command-input`, `mode`, `keys`, and in the demo `log` and `open-file`; `window.qcwEditorClient` in the demo.

- [ ] **Step 1: Write the keymap, the Draw keys and the previews**

`web/editor/src/ui/keymap.ts`:

```ts
// Hotkeys. Each binding maps a key chord to a command line, so a hotkey sends the service the
// same command as typing it. Lines that start with ":" are actions of the window itself.
// Defaults follow common desktop conventions (docs/decisions.md, "Hotkeys"): Ctrl+Z undo,
// Ctrl+Y and Ctrl+Shift+Z redo, Ctrl+A select all, Delete deletes the selection, Escape cancels.
// The service checks a chord typed in `bind` (editor/builtin/interface.py, normalise_chord), and
// chordOf() writes chords in the same form.

export const DEFAULT_BINDINGS: Readonly<Record<string, string>> = {
  "ctrl+z": "undo",
  "ctrl+y": "redo",
  "ctrl+shift+z": "redo",
  "ctrl+a": "select all",
  "ctrl+shift+a": "select none",
  delete: "delete sele",
  escape: ":cancel",
  "?": ":keys",
  "/": ":focus-command-line",
};

export interface KeyLike {
  readonly key: string;
  readonly ctrlKey: boolean;
  readonly metaKey: boolean;
  readonly altKey: boolean;
  readonly shiftKey: boolean;
}

const NAMED: Record<string, string> = {
  " ": "space",
  ArrowUp: "up",
  ArrowDown: "down",
  ArrowLeft: "left",
  ArrowRight: "right",
  Delete: "delete",
  Backspace: "backspace",
  Escape: "escape",
  Enter: "enter",
  Tab: "tab",
};

/**
 * The chord for a key event, for example "ctrl+shift+z". Command (macOS) counts as Ctrl. Shift
 * is named only for letters and named keys, because for symbols it is part of the key ("?").
 */
export function chordOf(event: KeyLike): string {
  const named = NAMED[event.key];
  const key = named ?? event.key.toLowerCase();
  const shiftCounts = named !== undefined || /^[a-z]$/.test(key) || key.length > 1;
  const parts: string[] = [];
  if (event.ctrlKey || event.metaKey) parts.push("ctrl");
  if (event.altKey) parts.push("alt");
  if (event.shiftKey && shiftCounts) parts.push("shift");
  parts.push(key);
  return parts.join("+");
}

export class Keymap {
  private readonly bindings = new Map<string, string>();

  constructor(overrides: Readonly<Record<string, string | null>> = {}) {
    for (const [chord, line] of Object.entries(DEFAULT_BINDINGS)) this.bindings.set(chord, line);
    for (const [chord, line] of Object.entries(overrides)) this.bind(chord, line);
  }

  lookup(chord: string): string | undefined {
    return this.bindings.get(chord);
  }

  /** Binds a chord the service has checked; null removes the binding. */
  bind(chord: string, line: string | null): void {
    if (line === null) this.bindings.delete(chord);
    else this.bindings.set(chord, line);
  }

  entries(): [string, string][] {
    return [...this.bindings.entries()].sort(([a], [b]) => a.localeCompare(b));
  }

  /** The changes from the defaults, which an embedding application can store. */
  overrides(): Record<string, string | null> {
    const out: Record<string, string | null> = {};
    for (const [chord, line] of this.bindings) if (DEFAULT_BINDINGS[chord] !== line) out[chord] = line;
    for (const chord of Object.keys(DEFAULT_BINDINGS)) if (!this.bindings.has(chord)) out[chord] = null;
    return out;
  }
}
```

`web/editor/src/ui/drawkeys.ts`:

```ts
// Keys in the Draw tool, as in Avogadro's Draw tool: typing an element symbol sets the element
// that new atoms get, and 1, 2 and 3 set the bond order. A second letter typed within a second
// of the first makes a two-letter symbol when one exists ("C" then "l" gives Cl). The element
// symbols come from the service's vocabulary. The keys only choose what the next click draws;
// the click itself sends a command such as `add N, 1 0 0` to the service.

export const TWO_LETTER_WINDOW_MS = 1000;

export interface DrawSettings {
  readonly element: string;
  readonly bondOrder: number;
}

const symbol = (text: string) => text.slice(0, 1).toUpperCase() + text.slice(1).toLowerCase();

export class DrawKeys {
  private settings: DrawSettings = { element: "C", bondOrder: 1 };
  private lastLetter: { symbol: string; at: number } | null = null;

  constructor(
    private readonly elements: ReadonlySet<string>,
    private readonly now: () => number = () => Date.now(),
  ) {}

  get current(): DrawSettings {
    return this.settings;
  }

  /** Handles one key; returns true when the key changed a setting. */
  key(key: string): boolean {
    const time = this.now();
    if (key === "1" || key === "2" || key === "3") {
      this.settings = { ...this.settings, bondOrder: Number(key) };
      this.lastLetter = null;
      return true;
    }
    if (!/^[a-zA-Z]$/.test(key)) return false;
    if (this.lastLetter && time - this.lastLetter.at <= TWO_LETTER_WINDOW_MS) {
      const pair = symbol(this.lastLetter.symbol + key);
      if (this.elements.has(pair)) {
        this.settings = { ...this.settings, element: pair };
        this.lastLetter = null;
        return true;
      }
    }
    const single = symbol(key);
    this.lastLetter = { symbol: single, at: time };
    if (this.elements.has(single)) {
      this.settings = { ...this.settings, element: single };
      return true;
    }
    return false;
  }
}
```

`web/editor/src/ui/preview.ts`:

```ts
// Drag previews. While a drag is in progress the browser moves atoms on screen by itself, so the
// view follows the pointer at the display's frame rate; only the committed edit goes to the
// service when the drag ends. A value drag applies the rigid motion the service sent with the
// value prompt (PreviewOut, from editor/geometry.py's Motion); an atom drag translates the
// dragged atoms. Neither changes a structure.
import type { PreviewOut } from "../api/types";
import type { Vec3 } from "../view/viewer";

const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const scale = (a: Vec3, s: number): Vec3 => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: Vec3, b: Vec3): Vec3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

/** Rodrigues' rotation of p about the line through origin along the unit vector k. */
function rotate(p: Vec3, origin: Vec3, k: Vec3, radians: number): Vec3 {
  const v = sub(p, origin);
  const c = Math.cos(radians);
  const s = Math.sin(radians);
  return add(origin, add(add(scale(v, c), scale(cross(k, v), s)), scale(k, dot(k, v) * (1 - c))));
}

/** Wraps an angle in degrees into (-180, 180], as the service does for dihedrals. */
function wrap(degrees: number): number {
  let x = degrees % 360;
  if (x <= -180) x += 360;
  if (x > 180) x -= 360;
  return x;
}

/** The coordinates a value drag shows for a new distance (Å), angle or dihedral (degrees). */
export function previewValue(coordinates: readonly Vec3[], motion: PreviewOut, value: number): Vec3[] {
  const delta = motion.kind === "dihedral" ? wrap(value - motion.current) : value - motion.current;
  const moving = new Set(motion.atoms);
  return coordinates.map((p, i) => {
    if (!moving.has(i)) return p;
    if (motion.kind === "distance") return add(p, scale(motion.axis, motion.sign * delta));
    return rotate(p, motion.origin, motion.axis, (motion.sign * delta * Math.PI) / 180);
  });
}

/** The value a vertical drag of dy pixels gives, starting from the measured value. */
export function valueFromDrag(motion: PreviewOut, dy: number): string {
  if (motion.kind === "distance") return Math.max(0.3, motion.current - dy * 0.01).toFixed(3);
  if (motion.kind === "angle") return Math.min(180, Math.max(1, motion.current - dy * 0.5)).toFixed(1);
  return (motion.current - dy * 0.5).toFixed(1);
}

/** The coordinates an atom drag shows: the dragged atoms moved by a displacement. */
export function previewMove(coordinates: readonly Vec3[], atoms: readonly number[], by: Vec3): Vec3[] {
  const moving = new Set(atoms);
  return coordinates.map((p, i) => (moving.has(i) ? add(p, by) : p));
}
```

- [ ] **Step 2: Write the component and its styles**

`web/editor/src/ui/MoleculeEditor.tsx`:

```tsx
// The embeddable editor: the 3D view, the status line, the command output and the docked command
// line. The browser draws, picks atoms, previews drags and captures keys; every committed edit,
// typed line and hotkey goes to the workbench service as a command line (api/client.ts), and the
// service's answer carries the new state.
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { EditorApiError, structureRecord, type EditorClient } from "../api/client";
import type { ActionOut, CommandOut, EditorSessionIn, EditorStateOut, FeedbackOut, InputOut, PreviewOut, Source, StructureOut } from "../api/types";
import { drawingFrom, MoleculeViewer, type Drawing, type Pick, type Vec3 } from "../view/viewer";
import { DrawKeys } from "./drawkeys";
import { chordOf, Keymap } from "./keymap";
import { previewMove, previewValue, valueFromDrag } from "./preview";
import "./editor.css";

export interface MoleculeEditorProps {
  /** The client for the service's editor routes, built on the host's authenticated fetch. */
  readonly client: EditorClient;
  /** What the editor opens. A new value opens a new editing session. */
  readonly open: EditorSessionIn;
  /** Hotkey changes from the defaults, as Keymap.overrides() returns them. */
  readonly keymapOverrides?: Readonly<Record<string, string | null>>;
  /** Called after every answer from the service with the session's state. */
  readonly onChange?: (state: EditorStateOut) => void;
}

type Tool = "select" | "draw";

interface Prompting {
  readonly prompt: string;
  readonly expects: InputOut["expects"];
  readonly command: string | null;
  readonly preview: PreviewOut | null;
}

const IDLE: Prompting = { prompt: "Command", expects: null, command: null, preview: null };
const DRAG_THRESHOLD_PX = 4;

interface DragStart {
  readonly x: number;
  readonly y: number;
  readonly pick: Pick;
  readonly button: number;
  readonly shift: boolean;
  readonly ctrl: boolean;
  moved: boolean;
  /** For an atom drag: the atoms that move and where the drag started on the view plane. */
  atoms?: number[];
  from?: Vec3;
  /** For a value drag: the motion the service sent and the value the drag has reached. */
  motion?: PreviewOut;
  value?: string;
}

const indexList = (atoms: readonly number[]) => `index ${atoms.map((a) => a + 1).join("+")}`;
const round4 = (v: number) => Number(v.toFixed(4));

export function MoleculeEditor({ client, open, keymapOverrides, onChange }: MoleculeEditorProps) {
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [elements, setElements] = useState<ReadonlySet<string>>(new Set());
  const [state, setState] = useState<EditorStateOut | null>(null);
  const [lost, setLost] = useState<string | null>(null);
  const [prompting, setPrompting] = useState<Prompting>(IDLE);
  const [output, setOutput] = useState<FeedbackOut[]>([]);
  const [input, setInput] = useState("");
  const [tool, setTool] = useState<Tool>("select");
  const [focusAtom, setFocusAtom] = useState<number | null>(null);
  const [showKeys, setShowKeys] = useState(false);
  const [preview, setPreview] = useState<Vec3[] | null>(null);
  const [, setDrawTick] = useState(0);
  const history = useRef<string[]>([]);
  const historyIndex = useRef<number | null>(null);
  const viewerHost = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const viewerRef = useRef<MoleculeViewer | null>(null);
  const drag = useRef<DragStart | null>(null);
  const closeReopened = useRef<(() => void) | null>(null);
  const keymap = useMemo(() => new Keymap(keymapOverrides), [keymapOverrides]);
  const drawKeys = useMemo(() => new DrawKeys(elements), [elements]);

  const report = useCallback((feedback: readonly FeedbackOut[]) => setOutput((previous) => [...previous, ...feedback].slice(-200)), []);

  // The host's callback is read through a ref, so a new function on each render of the host does
  // not open a new session.
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  const accept = useCallback((next: EditorStateOut) => {
    setState(next);
    onChangeRef.current?.(next);
  }, []);

  const failed = useCallback((error: unknown) => {
    if (error instanceof EditorApiError && error.status === 404) setLost(error.message);
    else report([{ kind: "error", text: error instanceof Error ? error.message : String(error) }]);
  }, [report]);

  useEffect(() => {
    client.vocabulary().then((v) => {
      setDrawing(drawingFrom(v));
      setElements(new Set(v.elements.map((e) => e.symbol)));
    }, failed);
  }, [client, failed]);

  // Each value of `open` starts a session on the service, which ends when the editor closes.
  const openSession = useCallback((body: EditorSessionIn) => {
    let session: string | null = null;
    let current = true;
    client.open(body).then((s) => {
      session = s.session_id;
      if (current) {
        setLost(null);
        setPrompting(IDLE);
        accept(s);
      } else void client.close(s.session_id).catch(() => undefined);
    }, failed);
    return () => {
      current = false;
      if (session) void client.close(session).catch(() => undefined);
    };
  }, [client, accept, failed]);

  useEffect(() => openSession(open), [open, openSession]);
  useEffect(() => () => closeReopened.current?.(), []);

  useEffect(() => {
    if (!drawing || !viewerHost.current) return;
    const viewer = new MoleculeViewer(viewerHost.current, drawing);
    viewerRef.current = viewer;
    return () => viewer.dispose();
  }, [drawing]);

  const active: StructureOut | null = state ? state.structures[state.active] : null;

  useEffect(() => {
    if (state && viewerRef.current) {
      viewerRef.current.show({ structures: state.structures, active: state.active, selection: state.selection }, { focus: focusAtom, preview });
    }
  });

  /** Carries out what the service asks the window to do for a window command. */
  const perform = (action: ActionOut | null | undefined) => {
    if (!action) return;
    const args = action.args as Record<string, unknown>;
    if (action.name === "tool") setTool(args.tool as Tool);
    else if (action.name === "bind") keymap.bind(args.chord as string, args.line as string | null);
    else if (action.name === "keys") setShowKeys(true);
  };

  const finished = (out: CommandOut) => {
    accept(out.state);
    const feedback: FeedbackOut[] = [{ kind: "echo", text: out.line }];
    if (!out.ok) feedback.push({ kind: "error", text: out.error ?? "" });
    else if (out.message) feedback.push({ kind: "message", text: out.message });
    report(feedback);
    perform(out.action);
  };

  const answered = (out: InputOut) => {
    accept(out.state);
    setPrompting({ prompt: out.prompt, expects: out.expects, command: out.command, preview: out.preview });
    report(out.feedback);
    perform(out.action);
  };

  /** Sends a whole command line, as a hotkey or the mouse does. */
  const run = async (line: string, source: Source) => {
    if (!state) return;
    try {
      finished(await client.command(state.session_id, line, source));
    } catch (error) {
      failed(error);
    }
  };

  /** Enters a line on the command line: a new command or the answer to the prompt. */
  const enter = async (text: string, source: Source = "typed") => {
    if (!state) return;
    try {
      answered(await client.input(state.session_id, text, source));
    } catch (error) {
      failed(error);
    }
  };

  const cancel = async () => {
    if (!state) return;
    try {
      answered(await client.cancel(state.session_id));
    } catch (error) {
      failed(error);
    }
  };

  /** Answers the current prompt with an atom, as a click or Enter on the focused atom does. */
  const answerWithAtom = async (atom: number, source: Source): Promise<boolean> => {
    const kind = prompting.expects?.kind;
    if (kind !== "atom" && kind !== "atoms" && kind !== "anchor") return false;
    setInput("");
    await enter(`${atom + 1}`, source); // a bare index works wherever a command expects atoms
    return true;
  };

  const selectAtom = (atom: number, mode: "replace" | "add" | "toggle", source: Source) => {
    const selected = state?.selection.includes(atom) ?? false;
    const line =
      mode === "replace" ? `select index ${atom + 1}`
      : mode === "toggle" && selected ? `select sele and not index ${atom + 1}`
      : `select sele or index ${atom + 1}`;
    return run(line, source);
  };

  const windowAction = async (line: string) => {
    if (line === ":cancel") {
      // Escape cancels the command being collected; with none, it leaves the Draw tool.
      if (!prompting.command && tool === "draw") setTool("select");
      setPreview(null);
      setShowKeys(false);
      setInput("");
      await cancel();
    } else if (line === ":keys") {
      setShowKeys((shown) => !shown);
    } else if (line === ":focus-command-line") {
      inputRef.current?.focus();
    } else {
      await run(line, "hotkey");
    }
  };

  /** Hotkeys that apply anywhere in the editor. Returns true when the key was used. */
  const hotkey = (event: KeyboardEvent): boolean => {
    const chord = chordOf(event);
    const inLine = event.target === inputRef.current;
    // While the command line holds text, standard editing keys act on that text.
    if (inLine && input !== "" && ["ctrl+z", "ctrl+y", "ctrl+shift+z", "ctrl+a", "delete"].includes(chord)) return false;
    if (inLine && (chord === "?" || chord === "/")) return false;
    const line = keymap.lookup(chord);
    if (line === undefined) return false;
    event.preventDefault();
    void windowAction(line);
    return true;
  };

  const onInputKey = async (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      const text = input;
      setInput("");
      setPreview(null);
      if (text.trim() !== "" && !prompting.command) history.current.push(text);
      historyIndex.current = null;
      await enter(text);
    } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      // Up and Down browse the lines typed in this editor, newest first.
      event.preventDefault();
      const lines = history.current;
      if (lines.length === 0) return;
      let i = historyIndex.current;
      if (event.key === "ArrowUp") i = i === null ? lines.length - 1 : Math.max(0, i - 1);
      else i = i === null || i + 1 >= lines.length ? null : i + 1;
      historyIndex.current = i;
      setInput(i === null ? "" : lines[i]);
    } else if (event.key === "Tab" && input.trim() !== "" && state) {
      event.preventDefault();
      const { completions } = await client.complete(state.session_id, input).catch(() => ({ completions: [] as string[] }));
      if (completions.length > 0) {
        setInput(completions[0] + (completions.length === 1 ? " " : ""));
        if (completions.length > 1) report([{ kind: "message", text: completions.map((c) => c.split(" ").pop()).join("  ") }]);
      }
    } else {
      hotkey(event);
    }
  };

  const onViewerKey = async (event: KeyboardEvent<HTMLDivElement>) => {
    const viewer = viewerRef.current;
    const count = active?.elements.length ?? 0;
    if (hotkey(event)) return;
    const plain = !event.ctrlKey && !event.metaKey && !event.altKey;
    switch (event.key) {
      case "ArrowLeft":
      case "ArrowRight":
      case "ArrowUp":
      case "ArrowDown": {
        event.preventDefault();
        if (event.shiftKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
          viewer?.zoom(event.key === "ArrowUp" ? 0.85 : 1 / 0.85);
        } else {
          const step = 15;
          viewer?.orbit(event.key === "ArrowLeft" ? -step : event.key === "ArrowRight" ? step : 0, event.key === "ArrowUp" ? step : event.key === "ArrowDown" ? -step : 0);
        }
        return;
      }
      case "]":
      case "[":
        if (count > 0) {
          event.preventDefault();
          const delta = event.key === "]" ? 1 : -1;
          setFocusAtom((atom) => (atom === null ? (delta > 0 ? 0 : count - 1) : (atom + delta + count) % count));
        }
        return;
      case " ":
        if (focusAtom !== null) {
          event.preventDefault();
          await selectAtom(focusAtom, "toggle", "hotkey");
        }
        return;
      case "Enter":
        if (focusAtom !== null) {
          event.preventDefault();
          if (!(await answerWithAtom(focusAtom, "hotkey"))) await selectAtom(focusAtom, "replace", "hotkey");
        }
        return;
    }
    if (tool === "draw" && plain && drawKeys.key(event.key)) {
      event.preventDefault();
      setDrawTick((n) => n + 1);
      return;
    }
    // In the Select tool, typing goes to the command line.
    if (plain && event.key.length === 1) {
      event.preventDefault();
      setInput((text) => text + event.key);
      inputRef.current?.focus();
    }
  };

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    const viewer = viewerRef.current;
    if (!viewer || !active || !state) return;
    const pick = viewer.pick(event.clientX, event.clientY);
    const start: DragStart = { x: event.clientX, y: event.clientY, pick, button: event.button, shift: event.shiftKey, ctrl: event.ctrlKey || event.metaKey, moved: false };
    if (pick.kind === "atom" && tool === "select" && event.button === 0 && !prompting.command) {
      start.atoms = state.selection.includes(pick.atom) ? [...state.selection] : [pick.atom];
      start.from = viewer.pointOnViewPlane(event.clientX, event.clientY, active.coordinates_angstrom[pick.atom]);
      viewer.rotationEnabled = false;
    }
    // While the prompt asks for a distance, angle or dihedral, a drag in empty space sets it.
    if (pick.kind === "empty" && prompting.preview && prompting.expects?.kind === "number") {
      start.motion = prompting.preview;
      viewer.rotationEnabled = false;
    }
    drag.current = start;
  };

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const start = drag.current;
    if (!start || !active) return;
    if (Math.hypot(event.clientX - start.x, event.clientY - start.y) > DRAG_THRESHOLD_PX) start.moved = true;
    if (!start.moved) return;
    if (start.motion) {
      start.value = valueFromDrag(start.motion, event.clientY - start.y);
      setInput(start.value);
      setPreview(previewValue(active.coordinates_angstrom, start.motion, Number(start.value)));
    } else if (start.atoms && start.from) {
      const to = viewerRef.current!.pointOnViewPlane(event.clientX, event.clientY, start.from);
      setPreview(previewMove(active.coordinates_angstrom, start.atoms, [to[0] - start.from[0], to[1] - start.from[1], to[2] - start.from[2]]));
    }
  };

  const onPointerUp = async (event: PointerEvent<HTMLDivElement>) => {
    const viewer = viewerRef.current;
    const start = drag.current;
    drag.current = null;
    if (!viewer || !start || !active) return;
    viewer.rotationEnabled = true;
    if (start.moved && start.motion && start.value !== undefined) {
      // The drag ends: the service sets the value and answers with the new structure.
      setInput("");
      await enter(start.value, "mouse");
      setPreview(null);
      return;
    }
    if (start.moved && start.atoms && start.from) {
      const to = viewer.pointOnViewPlane(event.clientX, event.clientY, start.from);
      const by = [to[0] - start.from[0], to[1] - start.from[1], to[2] - start.from[2]].map(round4);
      await run(`move ${indexList(start.atoms)}, ${by.join(" ")}`, "mouse");
      setPreview(null);
      return;
    }
    if (start.moved) return; // the view was rotated
    const pick = start.pick;
    const { element, bondOrder } = drawKeys.current;
    if (tool === "draw") {
      const end = viewer.pick(event.clientX, event.clientY);
      if (start.button === 2) {
        if (pick.kind === "atom") await run(`delete index ${pick.atom + 1}`, "mouse");
        else if (pick.kind === "bond") await run(`unbond ${pick.a + 1}, ${pick.b + 1}`, "mouse");
      } else if (pick.kind === "empty") {
        await run(`add ${element}, ${pick.point.map(round4).join(" ")}`, "mouse");
      } else if (pick.kind === "atom" && end.kind === "atom" && end.atom !== pick.atom) {
        await run(`bond ${pick.atom + 1}, ${end.atom + 1}, ${bondOrder}`, "mouse");
      } else if (pick.kind === "atom") {
        if (active.elements[pick.atom] !== element) await run(`element ${element}, index ${pick.atom + 1}`, "mouse");
        else await run(`add ${element}, ${pick.atom + 1}, ${bondOrder}`, "mouse");
      } else if (pick.kind === "bond") {
        const current = active.bonds.find(([a, b]) => a === pick.a && b === pick.b)?.[2] ?? 1;
        await run(`bond ${pick.a + 1}, ${pick.b + 1}, ${current >= 3 ? 1 : Math.floor(current) + 1}`, "mouse");
      }
      return;
    }
    if (pick.kind === "atom") {
      if (!(await answerWithAtom(pick.atom, "mouse"))) await selectAtom(pick.atom, start.ctrl ? "toggle" : start.shift ? "add" : "replace", "mouse");
    } else if (pick.kind === "empty" && state && state.selection.length > 0 && !prompting.command) {
      await run("select none", "mouse");
    }
  };

  const reopen = () => {
    if (!state) return;
    // The service lost the session (it restarted, or the session expired): open a new one on the
    // structures this editor last showed. Undo history does not survive.
    closeReopened.current?.();
    closeReopened.current = openSession({ structures: state.structures.map(structureRecord) });
  };

  const drawingMode = tool === "draw";
  const focused = focusAtom !== null && active && focusAtom < active.elements.length ? focusAtom : null;
  const viewerStyle = drawing ? { ["--qcw-viewer" as string]: drawing.palette.background } : undefined;

  return (
    <div className="qcw-editor" style={viewerStyle}>
      <div
        className="qcw-viewer"
        ref={viewerHost}
        tabIndex={0}
        role="region"
        aria-label="3D view. Arrow keys rotate, Shift with Up or Down zooms, ] and [ move between atoms, Space selects the atom, Enter picks it."
        data-testid="viewer"
        onKeyDown={onViewerKey}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onContextMenu={(e) => e.preventDefault()}
      />
      <div className="qcw-status" data-testid="status">
        {lost && (
          <span className="qcw-issue" role="alert">
            {lost} <button onClick={reopen}>Reopen the structure</button>
          </span>
        )}
        {active && <span>{active.elements.length} atoms</span>}
        {active && <span>charge {active.charge}</span>}
        {active && <span>{active.electrons} electrons</span>}
        {state && <span>{state.selection.length} selected</span>}
        {focused !== null && active && <span data-testid="focused-atom">atom {focused + 1}: {active.elements[focused]}</span>}
        {active && active.v1_issues.length > 0 && <span className="qcw-issue">{active.v1_issues.join("; ")}</span>}
      </div>
      <div className="qcw-output" role="log" aria-live="polite" data-testid="output">
        {output.map((f, i) => (
          <div key={i} className={`qcw-${f.kind}`}>{f.kind === "echo" ? `> ${f.text}` : f.text}</div>
        ))}
      </div>
      <div className="qcw-commandline">
        <label htmlFor="qcw-command" className="qcw-prompt" data-testid="prompt">{prompting.prompt}:</label>
        <input
          id="qcw-command"
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onInputKey}
          autoComplete="off"
          spellCheck={false}
          data-testid="command-input"
        />
        <span className={drawingMode ? "qcw-mode qcw-mode-draw" : "qcw-mode"} data-testid="mode">
          {drawingMode ? `Draw: keys set the element (${drawKeys.current.element}) and bond order (${drawKeys.current.bondOrder})` : "Keys type commands"}
        </span>
      </div>
      {showKeys && (
        <div className="qcw-keys" role="dialog" aria-label="Hotkeys" data-testid="keys">
          <h2>Hotkeys</h2>
          <table>
            <tbody>
              {keymap.entries().map(([chord, line]) => (
                <tr key={chord}><td><kbd>{chord}</kbd></td><td>{line}</td></tr>
              ))}
            </tbody>
          </table>
          <p>In the 3D view: arrows rotate, Shift+Up and Shift+Down zoom, ] and [ move between atoms, Space selects, Enter picks the atom for a prompt.</p>
          <p>In the Draw tool: type an element symbol, or 1, 2 or 3 for the bond order. Press / to type a command.</p>
          <p>Change a hotkey with <code>bind ctrl+k, dihedral</code>, or remove one with <code>bind ctrl+k, none</code>. Press Escape to close.</p>
        </div>
      )}
    </div>
  );
}
```

`web/editor/src/ui/editor.css`:

```css
/* The editor's panels use the interface's theme variables (web/app/src/ui/tokens.ts, whose
   tokens.test.ts checks their contrast), so the editor follows the light and dark themes when
   Plan 4 embeds it. The 3D view's own colours come from the service's palette, and
   MoleculeEditor sets --qcw-viewer from it. */
.qcw-editor {
  display: grid;
  grid-template-rows: 1fr auto auto auto;
  height: 100%;
  min-height: 420px;
  background: var(--panel);
  color: var(--text);
  font: 14px/1.4 system-ui, sans-serif;
  position: relative;
}
.qcw-viewer {
  position: relative;
  min-height: 300px;
  background: var(--qcw-viewer);
  outline: none;
}
.qcw-viewer canvas {
  display: block;
  width: 100%;
  height: 100%;
  position: absolute;
  inset: 0;
}
.qcw-viewer:focus-visible {
  box-shadow: inset 0 0 0 3px var(--accent);
}
.qcw-status {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  padding: 4px 10px;
  border-top: 1px solid var(--border);
  color: var(--text-muted);
}
.qcw-issue,
.qcw-error {
  color: var(--error);
}
.qcw-output {
  max-height: 140px;
  overflow-y: auto;
  padding: 4px 10px;
  border-top: 1px solid var(--border);
  font-family: ui-monospace, monospace;
  white-space: pre-wrap;
}
.qcw-echo {
  color: var(--text-muted);
}
.qcw-prompt {
  color: var(--accent);
}
.qcw-commandline {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  border-top: 1px solid var(--border);
  font-family: ui-monospace, monospace;
}
.qcw-commandline input {
  flex: 1;
  min-width: 8ch;
  background: var(--bg);
  color: var(--text);
  border: 1px solid var(--control);
  padding: 4px 6px;
  font: inherit;
}
.qcw-commandline input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}
.qcw-mode {
  color: var(--text-muted);
  font-family: system-ui, sans-serif;
}
.qcw-mode-draw {
  color: var(--warning);
}
.qcw-keys {
  position: absolute;
  top: 16px;
  right: 16px;
  max-width: 420px;
  max-height: 70%;
  overflow-y: auto;
  padding: 12px 16px;
  background: var(--panel);
  border: 1px solid var(--control);
}
.qcw-keys h2 {
  margin: 0 0 8px;
  font-size: 16px;
}
.qcw-keys td {
  padding: 2px 8px 2px 0;
}
```

- [ ] **Step 3: Put the editor in the demo page**

Replace `web/editor/demo/main.tsx` with:

```tsx
// The editor's development demo: open a sample or an XYZ, SDF or MOL file, and edit it. The
// service opens and edits the structure; this page draws it. Start the service and the
// development server, then sign this browser in with `npm run demo` (web/editor/README section
// in the repository README).
import { StrictMode, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "../../app/src/styles/tokens.css";
import { EditorClient } from "../src/api/client";
import type { EditorSessionIn, EditorStateOut } from "../src/api/types";
import { MoleculeEditor } from "../src/ui/MoleculeEditor";
import "./demo.css";
import { demoTransport, signedIn } from "./transport";

const SAMPLES: Record<string, string> = {
  water: "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n",
  ethanol: `9
ethanol
C -0.0012 -0.0042 0.0000
C 1.5131 -0.0042 0.0000
O 1.9922 1.3436 0.0000
H -0.3785 1.0247 0.0000
H -0.3785 -0.5191 0.8909
H -0.3785 -0.5191 -0.8909
H 1.8902 -0.5191 0.8909
H 1.8902 -0.5191 -0.8909
H 2.9622 1.3133 0.0000
`,
};

const sample = (name: string): EditorSessionIn => ({ file: { name: `${name}.xyz`, text: SAMPLES[name] } });

function download(name: string, text: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

function Demo() {
  const client = useMemo(() => new EditorClient(demoTransport), []);
  const [open, setOpen] = useState<EditorSessionIn>(() => sample("ethanol"));
  const [state, setState] = useState<EditorStateOut | null>(null);
  const [log, setLog] = useState("");
  const [error, setError] = useState<string | null>(null);
  // The browser test reads the client's round-trip timings (e2e/editor.spec.ts).
  (window as unknown as { qcwEditorClient: EditorClient }).qcwEditorClient = client;

  const onChange = async (next: EditorStateOut) => {
    setState(next);
    setLog((await client.exportSession(next.session_id)).log);
  };

  const openFile = async (file: File) => setOpen({ file: { name: file.name, text: await file.text() } });

  const save = async (what: "xyz" | "log") => {
    if (!state) return;
    const exported = await client.exportSession(state.session_id);
    if (what === "log") download("edit-log.txt", exported.log);
    else if (exported.xyz) download("edited.xyz", exported.xyz);
    else setError("the structure has no atoms to save");
  };

  const replay = async (file: File) => {
    if (!state) return;
    const result = await client.replay(state.session_id, await file.text());
    setError(result.ok ? null : `${file.name}: ${result.error}`);
    await onChange(result.state);
  };

  if (!signedIn()) {
    return <p className="demo-message">This tab is not signed in to the workbench service. Run <code>npm run demo</code> in web/editor, which opens a signed-in window.</p>;
  }

  return (
    <div className="demo">
      <header>
        <strong>Molecule editor demo</strong>
        <label>Open XYZ, SDF or MOL: <input type="file" accept=".xyz,.sdf,.mol" data-testid="open-file" onChange={(e) => { const f = e.target.files?.[0]; if (f) void openFile(f); }} /></label>
        <button onClick={() => setOpen(sample("water"))}>Water</button>
        <button onClick={() => setOpen(sample("ethanol"))}>Ethanol</button>
        <button onClick={() => setOpen({})}>Empty</button>
        <button disabled={!state} onClick={() => void save("xyz")}>Save XYZ</button>
        <button disabled={!state} onClick={() => void save("log")}>Save log</button>
        <label>Replay a log: <input type="file" accept=".txt,.log" onChange={(e) => { const f = e.target.files?.[0]; if (f) void replay(f); }} /></label>
        {error && <span role="alert" className="demo-error">{error}</span>}
      </header>
      <MoleculeEditor client={client} open={open} onChange={(s) => void onChange(s)} />
      <details>
        <summary>Command log</summary>
        <pre data-testid="log">{log}</pre>
      </details>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Demo />
  </StrictMode>,
);
```

- [ ] **Step 4: Type-check, build and check by eye**

Run (in `web/editor`): `npm run typecheck && npx vite build && npm run demo`
Expected: no type errors and a successful build; the demo window opens on ethanol.

Check by eye in that window:

- Typing `select elem O` and Enter puts a yellow halo on the oxygen; the status line says `1 selected`, and the output says `1 atom selected`.
- Typing `distance` and Enter shows the prompt `distance: pick the first atom or type its index:`; clicking two atoms moves to the length prompt; dragging up or down in empty space changes the bond on screen and the typed value with it, and releasing sends the value, after which the service's structure replaces the preview.
- Ctrl+Z with an empty command line undoes; Ctrl+Y redoes.
- `tool draw` changes the mode text to `Draw: keys set the element (C) and bond order (1)`; in the 3D view, typing `N` then `2` changes it to `(N)` and `(2)`; clicking empty space adds a nitrogen, dragging from it to another atom adds a double bond, clicking a bond steps its order, and a right-click deletes; Escape returns to `Keys type commands`.
- In the Select tool, dragging an atom moves it on screen and, on release, the log under "Command log" shows a `move ... # mouse interface` line.
- Tab from the command line reaches the 3D view, which shows an outline in the accent colour; `]` puts a blue ring on atom 1, and the status line names it.
- `?` shows the hotkey list over the view, and Escape closes it.
- Stopping the service (`qcw service stop` with the data folder the demo printed as `QCW_HOME`) and typing a command shows the reason and a "Reopen the structure" button, which fails while the service is down.
- Text is readable everywhere against its background, in the light and the dark theme.

- [ ] **Step 5: Commit**

```bash
git add web/editor/src/ui web/editor/demo/main.tsx
git commit -m "Add the editor component, which draws, picks and previews in the browser and sends every committed edit, typed line and hotkey to the service"
```

---

### Task 12: The browser test, the conventions record and close-out

**Files:**
- Create: `web/editor/playwright.config.ts`, `web/editor/e2e/global-setup.ts`, `web/editor/e2e/editor.spec.ts`
- Modify: `docs/decisions.md`, `README.md`

**Interfaces:**
- Consumes: the demo and the `data-testid` hooks of Task 11; `startServiceAndDevServer`, `signInCode`, `signInUrl` (Task 10).

- [ ] **Step 1: Install Playwright's Chromium**

Run: `cd web/editor && npx playwright install chromium; cd ../..`
Expected: Chromium is downloaded, or reported as already installed.

- [ ] **Step 2: Write the browser test**

`web/editor/playwright.config.ts`:

```ts
import { defineConfig, devices } from "@playwright/test";

// The editor's browser test. globalSetup starts a workbench service on a data folder of its own
// and the development server; `npm run e2e` runs everything, with no service already running.
export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  reporter: "list",
  timeout: 120_000,
  use: { baseURL: "http://localhost:5174/" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
```

`web/editor/e2e/global-setup.ts`:

```ts
// Starts the workbench service and the development server before the browser test, and stops
// both afterwards. The test reads the service's data folder from QCW_E2E_HOME to sign in.
import { startServiceAndDevServer } from "./service";

export default async function globalSetup() {
  const running = await startServiceAndDevServer();
  process.env.QCW_E2E_HOME = running.home;
  return () => running.stop();
}
```

`web/editor/e2e/editor.spec.ts`:

```ts
// The editor's one browser test: a keyboard-only session in the demo against the real service,
// which opens on ethanol (9 atoms). No step uses the mouse. The language itself is tested in
// Python (tests/unit/editor); this test checks that the browser's keyboard routes reach it and
// that a committed edit's round trip stays short.
import { expect, test, type Page } from "@playwright/test";
import { signInCode, signInUrl } from "./service";

async function command(page: Page, line: string) {
  const input = page.getByTestId("command-input");
  await input.focus();
  await input.fill(line);
  await input.press("Enter");
}

test("the editor can be used from the keyboard alone, and each committed edit round-trips in under 50 ms", async ({ page }) => {
  await page.goto(signInUrl(signInCode(process.env.QCW_E2E_HOME!)));
  const status = page.getByTestId("status");
  const output = page.getByTestId("output");
  const prompt = page.getByTestId("prompt");
  await expect(status).toContainText("9 atoms");

  // A typed selection selects atoms.
  await command(page, "select elem O");
  await expect(status).toContainText("1 selected");

  // A command without arguments prompts for each one; atoms are picked from the keyboard in the
  // 3D view; typing in the view goes to the command line.
  await command(page, "distance");
  await expect(prompt).toHaveText("distance: pick the first atom or type its index:");
  const viewer = page.getByTestId("viewer");
  await viewer.focus();
  await viewer.press("]");
  await expect(page.getByTestId("focused-atom")).toHaveText("atom 1: C");
  await viewer.press("Enter");
  await viewer.press("]");
  await viewer.press("Enter");
  await expect(prompt).toHaveText("distance: type a length in Å, or press Enter to measure:");
  await viewer.press("1");
  await page.keyboard.type(".6");
  await page.keyboard.press("Enter");
  await expect(output).toContainText("distance 1-2 set to 1.6000 Å");

  // Ctrl+Z undoes and Ctrl+Y redoes when the command line is empty; the log records each line
  // with how it was made and the route of the browser session.
  await page.getByTestId("command-input").press("Control+z");
  await expect(output).toContainText("> undo");
  await page.getByTestId("command-input").press("Control+y");
  await expect(page.getByTestId("log")).toContainText("distance 1, 2, 1.6  # typed interface");
  await expect(page.getByTestId("log")).toContainText("undo  # hotkey interface");

  // Escape cancels a command.
  await command(page, "angle");
  await page.getByTestId("command-input").press("Escape");
  await expect(prompt).toHaveText("Command:");
  await expect(output).toContainText("angle cancelled");

  // The Draw tool takes element and bond-order keys and says so; Escape leaves it.
  await command(page, "tool draw");
  await viewer.focus();
  await viewer.press("N");
  await viewer.press("2");
  await expect(page.getByTestId("mode")).toHaveText("Draw: keys set the element (N) and bond order (2)");
  await viewer.press("Escape");
  await expect(page.getByTestId("mode")).toHaveText("Keys type commands");

  // A rebound hotkey runs its command, ? lists the hotkeys, and Escape closes the list.
  await command(page, "bind ctrl+k, select elem C");
  await page.getByTestId("command-input").press("Control+k");
  await expect(status).toContainText("2 selected");
  await viewer.focus();
  await viewer.press("?");
  await expect(page.getByTestId("keys")).toContainText("ctrl+k");
  await viewer.press("Escape");
  await expect(page.getByTestId("keys")).toHaveCount(0);

  // Delete deletes the selection, and twenty committed edits each round-trip quickly.
  await page.getByTestId("command-input").press("Delete");
  await expect(status).toContainText("7 atoms");
  for (let i = 0; i < 20; i++) await command(page, "move 1, 0.001 0 0");
  await expect(page.getByTestId("log")).toContainText("move 1, 0.001 0 0  # typed interface");
  const timings = await page.evaluate(() =>
    (window as unknown as { qcwEditorClient: { timings: { ms: number }[] } }).qcwEditorClient.timings.map((t) => t.ms));
  const median = [...timings].sort((a, b) => a - b)[Math.floor(timings.length / 2)];
  test.info().annotations.push({ type: "median round trip", description: `${median.toFixed(1)} ms over ${timings.length} requests` });
  expect(median).toBeLessThan(50);
});
```

- [ ] **Step 3: Run it**

Run: `cd web/editor && npm run e2e; cd ../..`
Expected: `1 passed`. The test's annotation gives the median round trip, which Step 4 records. (Against the service stand-in this plan was checked with, the median was 25 ms through Vite's development proxy.)

- [ ] **Step 4: Record the editor's conventions and their sources**

Add to `docs/decisions.md`:

```markdown
## 3D editor conventions and their sources

Decided 2026-11-24 by the project lead, for Plan 5a, following spec section 4 ("Keyboard and commands in the 3D editor"): where existing tools agree, the editor uses their convention; where they differ, it accepts both forms. The interface describes these conventions generically, and the sources are recorded here only.

- **Command names and aliases.** Every command has a full name and a short alias. Aliases also accept the names researchers know: `remove` (PyMOL) for `delete`; `torsion` (ChimeraX) and `set_dihedral` (PyMOL) for `dihedral`; `~bond` (ChimeraX) for `unbond`; `fuse` (PyMOL) for `fragment`; `minimize` (ChimeraX) for `clean`; `h_add` (PyMOL) for `addh`; `orient` (PyMOL) for `view`. Sources: the [PyMOL command reference](https://pymol.org/pymol-command-ref.html) and the ChimeraX user guide pages for [bond](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/bond.html), [torsion](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/torsion.html), [delete](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/delete.html), [addh](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/addh.html) and [minimize](https://www.cgl.ucsf.edu/chimerax/docs/user/commands/minimize.html), read 2026-11-24. PyMOL's `set_dihedral` takes four atoms then the angle, the order the editor uses. PyMOL has no command that sets a bond length; ChimeraX's `bond length atom-spec [length] [move large|small]` does, so `distance` follows it.
- **Which side moves.** ChimeraX's `bond length` and `torsion` move the smaller side by default (`move small`). The editor does the same, moves the last-named atom's side when the sides are equal, and refuses a bond inside a ring with a reason.
- **Selections.** PyMOL's selection algebra ([Selection Algebra](https://pymolwiki.org/index.php/Selection_Algebra), [Single-word Selectors](https://pymolwiki.org/index.php/Single-word_Selectors), [Property Selectors](https://pymolwiki.org/index.php/Property_Selectors), read 2026-11-24): `elem`/`e.`/`symbol`, `index`/`idx.`, `hydrogens`/`h.`, `all`/`*`, `none`, `not`/`!`, `and`/`&`, `or`/`|`, `within X of`/`w.`, `neighbor`/`nbr.` and `bymolecule`/`bm.`, with `+` lists and `-` ranges. `index` is 1-based (PyMOL's `layer3/Selector.cpp` compares `atom + 1`). PyMOL gives "by" operators weak priority, so `bm. a or b` means `bm. (a or b)`, and the editor parses it that way. `sele` names the current selection, as PyMOL's default selection is named. Residue, chain and atom-name keywords are refused with a reason, because the molecule model carries no residue information.
- **Command line.** The command line prompts for missing input, answered by typing or picking; Enter accepts a default; Enter after a command repeats it; Up and Down browse recent commands; Escape cancels; aliases are short names for commands. Space does not act as Enter, because selections contain spaces.
- **Hotkeys.** The WAI-ARIA Authoring Practices' [key assignment conventions](https://www.w3.org/WAI/ARIA/apg/practices/keyboard-interface/) and Microsoft's [Windows keyboard shortcuts](https://support.microsoft.com/en-us/windows/keyboard-shortcuts-in-windows-dcc61a57-8ff0-cffe-9796-cb9706c75eec) give Ctrl+Z for undo and Ctrl+Y for redo; Ctrl+Shift+Z is accepted as well, as many applications do. Ctrl+A selects all.
- **Draw tool.** Avogadro's [Draw tool](https://avogadro.cc/docs/tools/draw-tool.html) and [keyboard shortcuts](https://avogadro.cc/docs/tools/keyboard-shortcuts.html) (read 2026-11-24): typing an element symbol sets the element, and 1, 2 and 3 set the bond order; clicking empty space creates an atom, clicking an atom changes its element, dragging from an atom creates a bond, clicking a bond raises its order, and a right-click deletes. Avogadro's arrow keys rotate the view, which the editor's 3D view also does. Avogadro switches tools with Ctrl+1 to Ctrl+9, which browsers reserve for tabs, so the editor uses the `tool` command and Escape instead.
- **Keyboard picking.** `]` and `[` move a focus ring through atoms in index order, Space toggles the focused atom in the selection, and Enter gives it to the current prompt. Tab keeps moving between controls, as WCAG 2.2's keyboard criteria expect, so atom focus uses keys that browsers leave free.
- **Contrast.** WCAG 2.2 success criteria [1.4.3](https://www.w3.org/TR/WCAG22/#contrast-minimum) (4.5:1 for text) and [1.4.11](https://www.w3.org/TR/WCAG22/#non-text-contrast) (3:1 for marks), with the [relative-luminance formula](https://www.w3.org/TR/WCAG22/#dfn-relative-luminance). `tests/unit/editor/test_structure.py` checks the 3D view's palette and every element's display colour against the view's background; the editor's panels use the interface's theme, which `web/app/src/ui/tokens.test.ts` checks.

Browser round trip: on 2026-11-25 the flow of `web/editor/e2e/editor.spec.ts` measured a median of 25 ms for a committed command through Vite's development proxy, against a stand-in for the service; the test fails above 50 ms.
```

If Step 3's annotation gives a median that differs from 25 ms by more than 10 ms, replace the last paragraph's date, median and "against a stand-in for the service" with that run's date, its median and "against the service".

- [ ] **Step 5: Describe the editor in the README**

Add this section to `README.md`, each paragraph on one line:

```markdown
## The 3D molecule editor

The editor's command language is the Python package `qchem_workbench.editor`, which the workbench service runs for the browser editor and for `qcw edit`. Run its tests with `python -m uv run --extra app pytest tests/unit/editor`, and edit a structure file from the command line with `qcw edit run water.xyz -c "distance 1, 2, 0.96" --out edited.xyz`.

The browser editor is the npm workspace package in `web/editor`. To try it, run `npm install` in `web`, then `npm run demo` in `web/editor`, which starts a service on a data folder of its own and the development server, and opens a signed-in Chromium window on ethanol. Run `npm run typecheck` and `npm run e2e` in `web/editor` for the type check and the browser test, and `npm run check-licences` in `web` for the licence check.
```

- [ ] **Step 6: Run everything**

Run:

```bash
python -m uv run --extra app pytest tests/unit tests/invariants -q
python -m uv run ruff check src tests
cd web && npm run check-licences && cd editor && npm run gen:api && git diff --exit-code src/api/schema.d.ts && npm run typecheck && npm run e2e; cd ../..
```

Expected: every Python test passes (192 in `tests/unit/editor`, 17 in `test_api_editor.py`, 7 in `test_cli_edit.py`, and the invariants); `All checks passed!`; the licence check ends with `0 problems`; the generated types match the contract (no diff); no type errors; `1 passed` from Playwright.

- [ ] **Step 7: Commit**

```bash
git add web/editor/playwright.config.ts web/editor/e2e docs/decisions.md README.md
git commit -m "Test keyboard-only editing in the browser against the service, and record the editor's conventions and their sources"
```

---

## Self-review notes

**Spec coverage for plan 5a.**

| Spec requirement | Task |
|---|---|
| Adding, deleting and changing atoms; adding, deleting and changing the order of bonds (section 4) | 4, 5, 11 (Draw tool) |
| Setting a bond length, angle or dihedral to an exact value or by dragging (section 4) | 2, 6, 7 (preview motion), 11 (drag) |
| Rotating part of the molecule around a single bond (section 4) | 2, 6 |
| Dragging atoms freely in 3D (section 4) | 11 |
| Undo and redo (section 4) | 4 |
| Command line: prompts, picking, Escape, Enter repeats, autocomplete, history, aliases, `help <command>` (section 4) | 4, 7, 11 |
| Selections in PyMOL's language, bare indices, the clicked selection (section 4) | 3, 4, 11 |
| Draw-tool hotkeys, standard shortcuts, `?`, rebinding, the mode indicator (section 4) | 7, 11 |
| Command log that records every edit with how it was made, its route and actor, and replays it (sections 4 and 7) | 4, 8, 9 |
| Keyboard-only use, including picking atoms (sections 4 and 7) | 7, 11, 12 |
| Molecule immutable with a content hash; an edit records its parent (section 4, data model) | 1, 4 |
| Every interface operation has a command-line equivalent, with `--json` output, no prompts and recorded actors (section 4, "Use by local agents") | 8, 9 |
| Unit tests for every edit command and the parser; invariants; a browser test (section 7) | 1 to 9, 12 |
| Licences checked, including transitive npm packages (section 8, CLAUDE.md) | 10 |

**Left to Plan 5b:** fragments, scenes, the display and view commands, the force-field clean-up, hydrogens, chemistry checks, point groups, symmetrisation and symmetric building, the public interface that Plan 4b embeds, and the invariant that every command can be entered on the window's command line.

**Documented limits introduced here:** the licence check trusts each package's declared licence; residue, chain and atom-name selection keywords are refused because the molecule model has no residue data; a bond in a ring cannot be lengthened or rotated by moving one side; editor sessions are kept in memory, so a restart of the service ends them and their undo history; the editor's own hotkey changes (`bind`) last until the editor closes unless the host stores `Keymap.overrides()`.
