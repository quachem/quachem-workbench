# Plan 5b: 3D editor chemistry, scenes and embedding implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the 3D editor of Plan 5a with fragments, scenes with several structures, the display and view commands, and the chemistry operations (force-field clean-up, hydrogens, chemistry checks, point groups, symmetrisation and symmetric building), all in the one Python command language on the service, and give the browser editor the public interface that Plan 4b embeds.

**Architecture:** Every new command is a `CommandSpec` in `qchem_workbench.editor`, so the window, `qcw edit` and local agents get it through the same session and routes. Fragments and scenes are structure edits. The display and view commands are window commands: the service parses them and resolves their selections, and answers with an `Action` that the browser's viewer carries out. The chemistry commands call RDKit (`chem/rdmol.py`, `chem/editing.py`) and the runner's NumPy symmetry search (`chem/symmetry.py`) in the service's own process, and their log lines record the resulting content hash for replay to check. The service reports RDKit's chemistry problems for every structure in every answer, and the browser shows them without blocking edits.

**Tech Stack:** as Plan 5a: Python 3.12+, RDKit, NumPy (named in the `app` extra), FastAPI and typer; TypeScript 5.9.3, React 19.3.1, three.js 0.187.0 (with `three/addons` CSS2DRenderer for labels), Vite 8.3.8, Playwright 1.65.1. The browser package adds no dependency.

**Roadmap position:** the second half of roadmap plan 5. It starts after Plan 5a ([2026-11-24-plan-5a-3d-editor-core.md](2026-11-24-plan-5a-3d-editor-core.md)) is merged with its tests passing. Plan 4b embeds the editor through `@qcw/editor`.

**Revision of 2026-11-25.** The project lead decided that the editor's command language is implemented once, in Python, on the service (Plan 5a, "Revision of 2026-11-25"). That decision also settles this plan's former open question about how the `qcw` command line reaches the language: it calls the same routes. The chemistry operations are Python commands that this plan builds in full, and the TypeScript `ChemistryService`, its mock and the proposed `/api/v1/chem/*` routes are removed. The cross-language script fixture and the headless TypeScript runner are gone, because there is one implementation. The keyboard-only invariant for every command is now a Python test that enters each command's example on the window's command line, and Plan 5a's one browser test shows the keyboard reaches that command line.

**Verification of this plan:** the Python code and tests of Tasks 1 to 6 and 8 ran on 2026-11-25 in a scratch copy of the repository on top of Plan 5a's code (every test passing, ruff clean); the route change of Task 6 ran against branch `plan-2b` as of 2026-11-24 with the stand-ins Plan 5a describes. The browser changes of Tasks 7 and 8 type-checked with TypeScript 5.9.3, and the display commands, a scene, `clean`, `pointgroup` and the chemistry problems showed correctly in Chromium against the service stand-in. The engine test of Task 5 needs the engine container and was not run.

## Global Constraints

- Everything in Plan 5a's Global Constraints applies.
- Every command, including the chemistry and display commands, is implemented once in `src/qchem_workbench/editor` and reached through the session; the browser holds no command logic.
- A chemistry result becomes a new structure whose `parent_hash` is the content hash of the structure it came from, and its log line records the resulting content hash; replay stops when RDKit or the symmetry code now gives a different structure.
- The point group and symmetry number the editor reports come from the runner's own symmetry search at the thermochemistry's tolerance (0.01 bohr by default), so a frequency job reports the same group.
- RDKit's chemistry problems are shown, never enforced: an edit that RDKit objects to still runs, as spec section 4 requires for edits in progress.
- Each fragment geometry, the formal-charge rule, the force-field choice and the hydrogen placement are provisional until the chemist collaborator reviews them, and `docs/decisions.md` records each source.
- Window commands (view, display, tool, bind, keys) never change a structure or the log, and the command line's token refuses them.

## Decisions this plan makes

| Decision | Reason | Task |
|---|---|---|
| `fragment <group>, <atom>` attaches a group from a built-in list (methyl, trifluoromethyl, hydroxyl, amino, phenyl, carboxyl, nitrile). On a hydrogen with one bond it replaces the hydrogen, as PyMOL's `fuse` does with a picked hydrogen; on any other atom it bonds to that atom, pointing away from its other bonds. The bond to the group has the sum of the two covalent radii, and the group keeps its idealised internal geometry for the clean-up to refine. | Spec section 4 asks for common groups from a fragment list; placing on a hydrogen is the usual way to substitute. | 1 |
| A scene is a list of structures with one active; edits apply to the active one. `scene new`, `duplicate` and `remove` are undoable edits; `scene switch` is logged like a selection and is not an undo step; `scene list` is information. An SD file with several records opens as a scene. The viewer draws the other structures dimmed and unpickable, and `hide scene` turns that off. | Spec section 4 asks for scenes with several molecules; job 2 compares isomers side by side. | 2, 7 |
| Display and view commands (`view`, `zoom`, `center`, `turn`, `style`, `color`, `show`, `hide`) are window commands: the service parses them and resolves their selections, and the browser carries out the `Action` it returns. They are neither undo steps nor lines in the structure's log. | One parser for every line; the log exists to reproduce the structure, and PyMOL's own `undo` covers conformations only. | 3, 7 |
| RDKit reads an editor structure with each atom's bonds exactly as drawn and formal charges assigned by a rule (provisional): N, P, O or S with one bond more than its lowest usual valence is +1, B with four bonds is -1, and the rest of the structure's charge goes, one unit at a time, to atoms with one bond fewer than their lowest usual valence (negative on O, then S, N and C; positive on C). | The editor's model has a total charge only, and RDKit's valence checks and force fields need charges on atoms; the rule covers onium ions, nitro groups, carboxylates, hydroxide and carbocations. | 4 |
| `clean` uses MMFF94 when RDKit has parameters for every atom, otherwise UFF, for at most 2000 steps, with any atoms the researcher names held fixed (provisional). | PyMOL's `clean` uses MMFF94; the SMILES import already uses the same force fields and step limit (`chem/smiles.py`). | 4 |
| `addh` lets RDKit fill each atom's usual valence and places the new hydrogens from the geometry (`AddHs(addCoords=True)`). | RDKit's hydrogen placement follows the atom's existing bonds, which the clean-up then refines. | 4 |
| The service reports RDKit's chemistry problems (`DetectChemistryProblems`, unpaired electrons, and a charge the atoms do not carry) for every structure in every answer, cached by structure, and `validate` prints them. | Spec section 4: RDKit checks each edit's chemistry; reporting it in every answer needs no background request. | 4, 6 |
| `pointgroup` names the group from the runner's symmetry operations (`runner/symmetry.py`, NumPy only) in PySCF's spelling, because the app does not install PySCF; an engine test checks that PySCF's names for the same structures agree. `symmetrize` uses the detected group, or widens the tolerance by doubling up to 1 bohr until the structure has a named group. `replicate <group>, <atoms>` adds the images of atoms under the group's operations about the origin, with the principal axis along z. | The thermochemistry's symmetry number must match the editor's report; a named group is what a researcher building a symmetric structure means. | 5 |
| `chem/symmetry.py` imports the NumPy functions of `runner/symmetry.py`, and NumPy is named in the `app` extra. | One symmetry search for the editor and the engine; NumPy is already installed through RDKit, and its licence is recorded. | 5 |
| The editor's public interface is `web/editor/src/index.ts`, exported as `@qcw/editor` from its TypeScript source. The host passes an `EditorClient` built on its own authenticated fetch and mounts `MoleculeEditor` in any element with a height. | A workspace import needs no build step; the host keeps the browser session's credentials. | 8 |
| The invariant "every 3D editor operation can be completed from the keyboard alone" is a Python test that enters every command's example on the window's command line; Plan 5a's browser test shows that the keyboard reaches that command line and picks atoms for it. | Every command is reached through the one command line, so one Python test covers every command, and a new command cannot be added without passing it. | 8 |

## File structure

```
pyproject.toml                                  (modified) numpy in the app extra
src/qchem_workbench/editor/fragments.py         fragment templates and attach_fragment()
src/qchem_workbench/editor/builtin/fragment.py  fragment
src/qchem_workbench/editor/builtin/scene.py     scene
src/qchem_workbench/editor/builtin/view.py      view, zoom, center, turn, style, color, show, hide
src/qchem_workbench/editor/builtin/chemistry.py clean, addh, validate, pointgroup, symmetrize, replicate
src/qchem_workbench/editor/vocabulary.py        (modified) the full registry
src/qchem_workbench/chem/rdmol.py               editor structures as RDKit molecules; formal charges
src/qchem_workbench/chem/editing.py             clean, add_hydrogens, chemistry_problems
src/qchem_workbench/chem/symmetry.py            point_group, symmetrize, replicate
src/qchem_workbench/api/editor_models.py, api/editor.py   (modified) chemistry problems in StructureOut
docs/api/openapi.json, web/app/src/api/schema.d.ts, web/editor/src/api/schema.d.ts   (regenerated)
tests/editor_symmetry_cases.py                  structures with literal point groups
tests/unit/editor/test_fragments.py, test_scenes.py, test_view_commands.py, test_chemistry.py,
  test_symmetry.py, test_chemistry_commands.py, test_editor_invariants.py (modified)
tests/unit/test_api_editor.py                   (modified)
tests/engine/test_editor_point_groups.py        PySCF names the same groups
web/editor/src/api/types.ts, client.ts          (modified)
web/editor/src/ui/MoleculeEditor.tsx            (modified) actions, scenes, chemistry problems
web/editor/src/index.ts                         the public interface
web/editor/package.json                         (modified) "exports"
```

---

### Task 1: Fragments

**Files:**
- Create: `src/qchem_workbench/editor/fragments.py`, `src/qchem_workbench/editor/builtin/fragment.py`
- Modify: `src/qchem_workbench/editor/vocabulary.py`, `tests/unit/editor/test_editor_invariants.py`
- Test: `tests/unit/editor/test_fragments.py`

**Interfaces:**
- Consumes: `bonded_position`, `check_atom` (Plan 5a `edits.py`); `neighbours` and the vector helpers (`geometry.py`); `COVALENT_RADIUS`.
- Produces: `Fragment(name, label, elements, coordinates, bonds)`, `FRAGMENTS`, `FRAGMENT_NAMES`, `attach_fragment(s, name, atom) -> Structure`; `FRAGMENT` (`fragment <group>, <atom>`, aliases `frag`, `fuse`).

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_fragments.py`:

```python
import pytest

from qchem_workbench.editor.errors import EditError
from qchem_workbench.editor.fragments import FRAGMENTS, attach_fragment
from qchem_workbench.editor.geometry import measure_angle, measure_distance
from qchem_workbench.editor.structure import Bond, Structure


def test_methyl_on_a_hydrogen_of_water_replaces_it_making_methanol(water):
    s = attach_fragment(water, "methyl", 1)
    assert (s.elements, s.electrons) == (("O", "H", "C", "H", "H", "H"), 18)
    # The new C sits along the old O-H bond, at the O-C bond length of 0.63 + 0.75 Å.
    assert measure_distance(s, 0, 2) == pytest.approx(1.38, abs=1e-12)
    assert measure_angle(s, 1, 0, 2) == pytest.approx(104.4802, abs=1e-3)
    assert Bond(0, 2, 1.0) in s.bonds


def test_the_fragments_own_geometry_is_kept_methyl_c_h_stays_1_09_angstrom(water):
    s = attach_fragment(water, "methyl", 1)
    assert [round(measure_distance(s, 2, h), 3) for h in (3, 4, 5)] == [1.09, 1.09, 1.09]


def test_phenyl_on_a_lone_carbon_puts_the_rings_first_carbon_1_5_angstrom_away():
    lone = Structure(elements=("C",), coordinates=((0, 0, 0),))
    s = attach_fragment(lone, "phenyl", 0)
    assert (len(s.elements), round(measure_distance(s, 0, 1), 12)) == (12, 1.5)


def test_nitrile_adds_a_triple_bond(water):
    assert Bond(2, 3, 3.0) in attach_fragment(water, "nitrile", 2).bonds


def test_every_fragments_first_atom_is_at_the_origin_and_the_group_extends_along_x():
    for f in FRAGMENTS:
        assert f.coordinates[0] == (0, 0, 0), f.name
        assert all(c[0] >= 0 for c in f.coordinates[1:]), f.name


def test_an_unknown_fragment_is_refused(water):
    with pytest.raises(EditError, match='there is no fragment "adamantyl"'):
        attach_fragment(water, "adamantyl", 1)


def test_the_atom_a_group_attaches_to_stays_where_it_was(water):
    assert attach_fragment(water, "hydroxyl", 1).coordinates[0] == (0.0, 0.0, 0.1173)
```

In `tests/unit/editor/test_editor_invariants.py`, add `"fragment": "fragment methyl, 9",` to `EDIT_EXAMPLES` after the `move` entry.

Run: `python -m uv run --extra app pytest tests/unit/editor/test_fragments.py tests/unit/editor/test_editor_invariants.py -q`
Expected: FAIL, because `qchem_workbench.editor.fragments` does not exist and `fragment` is not a command.

- [ ] **Step 2: Write the templates, the attachment and the command**

`src/qchem_workbench/editor/fragments.py`:

```python
"""Common groups to attach. Each template has its attachment atom at the origin with the bond to
the rest of the structure pointing along -x, so the group extends along +x. The geometries are
idealised (tetrahedral and trigonal angles, typical bond lengths) and are a starting point for
the force-field clean-up, which refines them (provisional; docs/decisions.md, "Fragments")."""

import math
from dataclasses import dataclass

from .edits import bonded_position, check_atom
from .elements import COVALENT_RADIUS
from .errors import EditError
from .geometry import add, cross, dot, neighbours, norm, rotate_about, scale, sub, unit
from .structure import Bond, Structure, Vec3


@dataclass(frozen=True)
class Fragment:
    name: str
    label: str
    elements: tuple[str, ...]
    coordinates: tuple[Vec3, ...]
    bonds: tuple[Bond, ...]


def _bonds(*pairs) -> tuple[Bond, ...]:
    return tuple(Bond(a, b, order) for a, b, order in pairs)


FRAGMENTS: tuple[Fragment, ...] = (
    Fragment("methyl", "methyl, CH3", ("C", "H", "H", "H"),
             ((0, 0, 0), (0.3633, 1.0277, 0), (0.3633, -0.5138, 0.89), (0.3633, -0.5138, -0.89)),
             _bonds((0, 1, 1), (0, 2, 1), (0, 3, 1))),
    Fragment("trifluoromethyl", "trifluoromethyl, CF3", ("C", "F", "F", "F"),
             ((0, 0, 0), (0.45, 1.2728, 0), (0.45, -0.6364, 1.1023), (0.45, -0.6364, -1.1023)),
             _bonds((0, 1, 1), (0, 2, 1), (0, 3, 1))),
    Fragment("hydroxyl", "hydroxyl, OH", ("O", "H"), ((0, 0, 0), (0.3046, 0.9104, 0)),
             _bonds((0, 1, 1))),
    Fragment("amino", "amino, NH2", ("N", "H", "H"),
             ((0, 0, 0), (0.3367, -0.4761, 0.8246), (0.3367, -0.4761, -0.8246)),
             _bonds((0, 1, 1), (0, 2, 1))),
    Fragment("phenyl", "phenyl, C6H5", ("C",) * 6 + ("H",) * 5,
             ((0, 0, 0), (0.695, 1.2038, 0), (2.085, 1.2038, 0), (2.78, 0, 0),
              (2.085, -1.2038, 0), (0.695, -1.2038, 0), (0.155, 2.1391, 0), (2.625, 2.1391, 0),
              (3.86, 0, 0), (2.625, -2.1391, 0), (0.155, -2.1391, 0)),
             _bonds((0, 1, 2), (1, 2, 1), (2, 3, 2), (3, 4, 1), (4, 5, 2), (0, 5, 1), (1, 6, 1),
                    (2, 7, 1), (3, 8, 1), (4, 9, 1), (5, 10, 1))),
    Fragment("carboxyl", "carboxylic acid, COOH", ("C", "O", "O", "H"),
             ((0, 0, 0), (0.605, 1.0479, 0), (0.67, -1.1605, 0), (1.64, -1.1605, 0)),
             _bonds((0, 1, 2), (0, 2, 1), (2, 3, 1))),
    Fragment("nitrile", "nitrile, CN", ("C", "N"), ((0, 0, 0), (1.16, 0, 0)), _bonds((0, 1, 3))),
)
FRAGMENT_NAMES = tuple(f.name for f in FRAGMENTS)


def _align_x(p: Vec3, d: Vec3) -> Vec3:
    """Rotates +x onto the unit vector d."""
    x = (1.0, 0.0, 0.0)
    axis = cross(x, d)
    if norm(axis) < 1e-12:
        return p if dot(x, d) > 0 else rotate_about(p, (0, 0, 0), (0, 0, 1), math.pi)
    return rotate_about(p, (0, 0, 0), axis, math.acos(max(-1.0, min(1.0, dot(x, d)))))


def attach_fragment(s: Structure, name: str, atom: int) -> Structure:
    """Attaches a fragment at an atom. On a hydrogen with one bond the fragment replaces the
    hydrogen and bonds to its neighbour, as PyMOL's fuse does with a picked hydrogen; on any
    other atom the fragment bonds to that atom, pointing away from its other bonds."""
    fragment = next((f for f in FRAGMENTS if f.name == name.lower()), None)
    if fragment is None:
        raise EditError(f'there is no fragment "{name}"; type help fragment for the list')
    check_atom(s, atom)
    adjacent = neighbours(s)[atom]
    replacing = s.elements[atom] == "H" and len(adjacent) == 1
    parent = adjacent[0] if replacing else atom
    towards = s.coordinates[atom] if replacing else bonded_position(s, atom, fragment.elements[0])
    direction = unit(sub(towards, s.coordinates[parent]))
    length = (COVALENT_RADIUS.get(s.elements[parent], 0.75)
              + COVALENT_RADIUS.get(fragment.elements[0], 0.75))
    origin = add(s.coordinates[parent], scale(direction, length))
    placed = tuple(add(origin, _align_x(p, direction)) for p in fragment.coordinates)

    keep = [not (replacing and i == atom) for i in range(len(s.elements))]
    new_index, kept = {}, 0
    for i, k in enumerate(keep):
        if k:
            new_index[i] = kept
            kept += 1
    offset = kept
    bonds = tuple(Bond(new_index[b.a], new_index[b.b], b.order) for b in s.bonds
                  if keep[b.a] and keep[b.b])
    bonds += tuple(Bond(b.a + offset, b.b + offset, b.order) for b in fragment.bonds)
    bonds += (Bond(new_index[parent], offset, 1.0),)
    return s.derive(
        elements=tuple(e for i, e in enumerate(s.elements) if keep[i]) + fragment.elements,
        coordinates=tuple(c for i, c in enumerate(s.coordinates) if keep[i]) + placed,
        bonds=bonds)
```

`src/qchem_workbench/editor/builtin/fragment.py`:

```python
"""fragment: attach a common group."""

from ..commands import ArgSpec, CommandSpec, RunResult
from ..fragments import FRAGMENT_NAMES, attach_fragment
from ..state import active_structure, with_structure


def _fragment(state, values):
    group, atom = values
    structure = attach_fragment(active_structure(state), group, atom)
    return RunResult(with_structure(state, structure, ()), f"{group} attached")


FRAGMENT = CommandSpec(
    "fragment", ("frag", "fuse"), "edit",
    "Attach a common group at an atom; on a hydrogen it replaces the hydrogen. Groups: "
    + ", ".join(FRAGMENT_NAMES) + ".",
    "fragment <group>, <atom>", "fragment methyl, 5",
    (ArgSpec("group", "choice", "type a group: " + ", ".join(FRAGMENT_NAMES),
             choices=FRAGMENT_NAMES),
     ArgSpec("atom", "atom", "pick the atom to attach to, or a hydrogen to replace")), _fragment)
```

Replace `src/qchem_workbench/editor/vocabulary.py` with:

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.fragment import FRAGMENT
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, ROTATE
from .builtin.interface import interface_commands
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, MOVE, FRAGMENT)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS)
    for spec in interface_commands(lambda: registry):
        registry.add(spec)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor -q`
Expected: PASS (201 passed). Methyl on a hydrogen of water gives methanol's 18 electrons with the C at 1.38 Å from O (0.63 + 0.75 Å), and the H-O-C angle keeps water's 104.48°.

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/fragments.py src/qchem_workbench/editor/builtin/fragment.py src/qchem_workbench/editor/vocabulary.py tests/unit/editor/test_fragments.py tests/unit/editor/test_editor_invariants.py
git commit -m "Add the fragment command, which attaches common groups or replaces a picked hydrogen"
```

---

### Task 2: Scenes with several structures

**Files:**
- Create: `src/qchem_workbench/editor/builtin/scene.py`
- Modify: `src/qchem_workbench/editor/vocabulary.py`, `tests/unit/editor/test_editor_invariants.py`
- Test: `tests/unit/editor/test_scenes.py`

**Interfaces:**
- Consumes: `EditorState`, `SceneEntry`, `scene_state`, `active_structure` (Plan 5a `state.py`).
- Produces: `SCENE` (`scene <list|new|switch|duplicate|remove>[, <structure number>]`, alias `sc`). A session opened on several structures, such as an SD file's records, is already a scene (Plan 5a's `scene_state`).

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_scenes.py`:

```python
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.structure import Structure
from qchem_workbench.editor.vocabulary import default_registry


def session(*structures) -> Session:
    return Session(default_registry(), scene_state(structures))


def test_scene_new_adds_an_empty_structure_and_makes_it_active(water):
    s = session(water)
    s.run("scene new")
    assert ([e.id for e in s.state.entries], s.state.active) == (["m1", "m2"], 1)
    assert active_structure(s.state).elements == ()


def test_edits_apply_to_the_active_structure_only(water):
    s = session(water)
    s.run("scene new")
    s.run("add C")
    assert [e.structure.elements for e in s.state.entries] == [("O", "H", "H"), ("C",)]


def test_scene_switch_changes_the_active_structure_and_is_not_an_undo_step(water):
    s = session(water)
    for line in ("scene duplicate", "charge 2", "scene switch, 1"):
        s.run(line)
    assert (s.state.active, [e.line for e in s.log]) == (
        0, ["scene duplicate", "charge 2", "scene switch, 1"])
    s.run("undo")
    assert s.state.entries[1].structure.charge == 0


def test_scene_duplicate_copies_the_active_structure_as_a_child(water):
    s = session(water)
    s.run("scene duplicate")
    assert active_structure(s.state).parent_hash == water.content_hash


def test_scene_remove_keeps_at_least_one_structure(water):
    assert session(water).run("scene remove, 1").error == "the scene must keep one structure"


def test_scene_list_names_every_structure_and_marks_the_active_one(ethanol):
    s = session(ethanol)
    s.run("scene new")
    assert s.run("scene list").message.split("\n") == [
        f"  1 ethanol: 9 atoms, {ethanol.content_hash}",
        f"* 2 m2: 0 atoms, {Structure().content_hash}"]


def test_a_session_on_several_structures_opens_them_as_a_scene_with_the_first_active(water,
                                                                                    ethanol):
    s = session(water, ethanol)
    assert ([e.id for e in s.state.entries], active_structure(s.state)) == (["m1", "m2"], water)
```

In `tests/unit/editor/test_editor_invariants.py`, add `"scene": "scene duplicate",` to `EDIT_EXAMPLES` after the `fragment` entry.

Run: `python -m uv run --extra app pytest tests/unit/editor/test_scenes.py tests/unit/editor/test_editor_invariants.py -q`
Expected: FAIL, because `scene` is not a command.

- [ ] **Step 2: Write the command and register it**

`src/qchem_workbench/editor/builtin/scene.py`:

```python
"""scene: list, add, switch between, duplicate or remove the structures in the scene."""

from dataclasses import replace

from ..commands import ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..state import SceneEntry, active_structure
from ..structure import Structure


def _next_id(state) -> str:
    used = [int(e.id[1:]) for e in state.entries if e.id[1:].isdigit()]
    return f"m{max(used, default=0) + 1}"


def _entry_number(state, value) -> int:
    if value is None:
        raise CommandError("this needs a structure number; type scene list")
    if not 1 <= value <= len(state.entries):
        raise CommandError(f"there is no structure {value}; the scene has {len(state.entries)}")
    return value - 1


def _scene(state, values):
    action, which = values
    count = len(state.entries)
    if action == "list":
        return RunResult(message="\n".join(
            f"{'*' if i == state.active else ' '} {i + 1} {e.structure.name or e.id}: "
            f"{len(e.structure.elements)} atoms, {e.structure.content_hash}"
            for i, e in enumerate(state.entries)))
    if action in ("new", "duplicate"):
        s = active_structure(state)
        added = Structure() if action == "new" else replace(s, parent_hash=s.content_hash)
        entries = state.entries + (SceneEntry(_next_id(state), added),)
        message = (f"structure {count + 1} added and active" if action == "new" else
                   f"structure {state.active + 1} copied as structure {count + 1}")
        return RunResult(replace(state, entries=entries, active=count, selection=()), message)
    if action == "switch":
        index = _entry_number(state, which)
        return RunResult(replace(state, active=index, selection=()),
                         f"structure {index + 1} is active")
    index = _entry_number(state, state.active + 1 if which is None else which)
    if count == 1:
        raise CommandError("the scene must keep one structure")
    entries = tuple(e for i, e in enumerate(state.entries) if i != index)
    active = min(state.active - 1 if state.active > index else state.active, len(entries) - 1)
    return RunResult(replace(state, entries=entries, active=active, selection=()),
                     f"structure {index + 1} removed")


def _scene_kind(values) -> str:
    return {"list": "info", "switch": "select"}.get(values[0], "edit")


SCENE = CommandSpec(
    "scene", ("sc",), "edit",
    "List, add, switch between, duplicate or remove the structures in the scene.",
    "scene <list|new|switch|duplicate|remove>[, <structure number>]", "scene switch, 2",
    (ArgSpec("action", "choice", "type list, new, switch, duplicate or remove",
             choices=("list", "new", "switch", "duplicate", "remove")),
     ArgSpec("structure", "integer", "type the structure number", optional=True)),
    _scene, kind_for=_scene_kind)
```

Replace `src/qchem_workbench/editor/vocabulary.py` with:

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.fragment import FRAGMENT
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, ROTATE
from .builtin.interface import interface_commands
from .builtin.scene import SCENE
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, MOVE, FRAGMENT, SCENE)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS)
    for spec in interface_commands(lambda: registry):
        registry.add(spec)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor -q`
Expected: PASS (210 passed).

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/builtin/scene.py src/qchem_workbench/editor/vocabulary.py tests/unit/editor/test_scenes.py tests/unit/editor/test_editor_invariants.py
git commit -m "Add scenes with several structures, where edits apply to the active one"
```

---

### Task 3: Display and view commands

**Files:**
- Create: `src/qchem_workbench/editor/builtin/view.py`
- Modify: `src/qchem_workbench/editor/vocabulary.py`
- Test: `tests/unit/editor/test_view_commands.py`

**Interfaces:**
- Consumes: `Action`, `ArgSpec`, `CommandSpec`, `RunResult` (Plan 5a `commands.py`).
- Produces: `NAMED_COLOURS`, `SHOWN`, `colour_value(text)`, `VIEW_COMMANDS`: `view` (`vi`, `orient`), `zoom` (`zo`), `center` (`ce`, `centre`), `turn` (`tu`), `style` (`sty`), `color` (`colour`, `col`), `show` (`sh`), `hide` (`hi`), each of kind `interface`. Their actions, which Task 7's viewer carries out: `fit {atoms: list | null}`, `center {atoms}`, `turn {axis, degrees}`, `style {style}`, `colour {atoms, colour: "#rrggbb" | null}`, `shown {what, shown}`.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_view_commands.py`:

```python
import pytest

from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import scene_state
from qchem_workbench.editor.vocabulary import default_registry


@pytest.fixture
def s(water) -> Session:
    return Session(default_registry(), scene_state([water]))


@pytest.mark.parametrize("line, name, args", [
    ("view", "fit", {"atoms": None}),
    ("zoom elem O", "fit", {"atoms": [0]}),
    ("center 2", "center", {"atoms": [1]}),
    ("turn y, 90", "turn", {"axis": "y", "degrees": 90.0}),
    ("style stick", "style", {"style": "stick"}),
    ("color cyan, hydrogens", "colour", {"atoms": [1, 2], "colour": "#4de1ff"}),
    ("colour element, all", "colour", {"atoms": [0, 1, 2], "colour": None}),
    ("color #12ab34, 1", "colour", {"atoms": [0], "colour": "#12ab34"}),
    ("show labels", "shown", {"what": "labels", "shown": True}),
    ("hide hydrogens", "shown", {"what": "hydrogens", "shown": False}),
])
def test_a_display_command_answers_with_the_action_the_viewer_carries_out(s, line, name, args):
    outcome = s.run(line)
    assert (outcome.ok, outcome.kind, outcome.action.name, outcome.action.args) == (
        True, "interface", name, args)


def test_display_commands_change_neither_the_structure_nor_the_log(s):
    before = s.state
    s.run("style sphere")
    assert (s.state is before, s.log) == (True, [])


def test_an_unknown_colour_is_refused_with_the_choices(s):
    assert s.run("color mauve, 1").error.startswith("mauve is not a colour; use a name (red, ")


def test_zoom_without_atoms_uses_the_selection(s):
    s.run("select hydrogens")
    assert s.run("zoom").action.args == {"atoms": [1, 2]}
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_view_commands.py -q`
Expected: FAIL, because the display commands are unknown.

- [ ] **Step 2: Write the commands and register them**

`src/qchem_workbench/editor/builtin/view.py`:

```python
"""Display and view commands: view, zoom, center, turn, style, color, show and hide. They change
how the structure is drawn and where the camera points, never the structure. The service parses
them and resolves their selections like every command, and answers with an Action that the
browser's viewer carries out. They are neither undo steps nor lines in the structure's log
(docs/decisions.md, "Display commands")."""

import re

from ..commands import Action, ArgSpec, CommandSpec, RunResult
from ..errors import CommandError

# Named colours, plus any #rrggbb.
NAMED_COLOURS = {
    "red": "#ff4d4d", "green": "#4dd970", "blue": "#5b8cff", "yellow": "#ffe14d",
    "orange": "#ff9f40", "magenta": "#ff5cf0", "cyan": "#4de1ff", "white": "#ffffff",
    "grey": "#a0a0a0", "gray": "#a0a0a0",
}
SHOWN = ("labels", "hydrogens", "scene")
_HEX = re.compile(r"^#[0-9a-f]{6}$")


def colour_value(text: str) -> str | None:
    """A #rrggbb colour, or None for "element", which returns atoms to their element colours."""
    t = text.lower()
    if t == "element":
        return None
    if _HEX.match(t):
        return t
    if t not in NAMED_COLOURS:
        raise CommandError(f"{text} is not a colour; use a name ({', '.join(NAMED_COLOURS)}), "
                           "#rrggbb, or element")
    return NAMED_COLOURS[t]


def _action(name, build):
    return lambda state, values: RunResult(action=Action(name, build(values)))


_ATOMS = ArgSpec("atoms", "atoms", "pick atoms or type a selection", selection_default=True)
_WHAT = ArgSpec("what", "choice", "type labels, hydrogens or scene", choices=SHOWN)

VIEW_COMMANDS = (
    CommandSpec("view", ("vi", "orient"), "interface", "Fit the whole structure in the view.",
                "view", "view", (), _action("fit", lambda v: {"atoms": None})),
    CommandSpec("zoom", ("zo",), "interface", "Fit the given atoms in the view.",
                "zoom <atoms>", "zoom elem O", (_ATOMS,),
                _action("fit", lambda v: {"atoms": v[0]})),
    CommandSpec("center", ("ce", "centre"), "interface",
                "Turn the view about the centre of the given atoms.", "center <atoms>",
                "center index 3", (_ATOMS,), _action("center", lambda v: {"atoms": v[0]})),
    CommandSpec("turn", ("tu",), "interface", "Turn the view about a screen axis by an angle.",
                "turn <x|y|z>, <degrees>", "turn y, 90",
                (ArgSpec("axis", "choice", "type x, y or z", choices=("x", "y", "z")),
                 ArgSpec("angle", "number", "type the angle in degrees")),
                _action("turn", lambda v: {"axis": v[0], "degrees": v[1]})),
    CommandSpec("style", ("sty",), "interface",
                "Draw atoms as balls and sticks, sticks, or space-filling spheres.",
                "style <ball|stick|sphere>", "style stick",
                (ArgSpec("style", "choice", "type ball, stick or sphere",
                         choices=("ball", "stick", "sphere")),),
                _action("style", lambda v: {"style": v[0]})),
    CommandSpec("color", ("colour", "col"), "interface",
                "Colour atoms, or return them to element colours with element.",
                "color <colour>, <atoms>", "color cyan, elem C",
                (ArgSpec("colour", "text", "type a colour name, #rrggbb or element"), _ATOMS),
                _action("colour", lambda v: {"atoms": v[1], "colour": colour_value(v[0])})),
    CommandSpec("show", ("sh",), "interface",
                "Show atom labels, hydrogens, or the scene's other structures.",
                "show <labels|hydrogens|scene>", "show labels", (_WHAT,),
                _action("shown", lambda v: {"what": v[0], "shown": True})),
    CommandSpec("hide", ("hi",), "interface",
                "Hide atom labels, hydrogens, or the scene's other structures.",
                "hide <labels|hydrogens|scene>", "hide hydrogens", (_WHAT,),
                _action("shown", lambda v: {"what": v[0], "shown": False})),
)
```

Replace `src/qchem_workbench/editor/vocabulary.py` with:

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.fragment import FRAGMENT
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, ROTATE
from .builtin.interface import interface_commands
from .builtin.scene import SCENE
from .builtin.view import VIEW_COMMANDS
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, MOVE, FRAGMENT, SCENE)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS)
    for spec in interface_commands(lambda: registry) + VIEW_COMMANDS:
        registry.add(spec)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor -q`
Expected: PASS (223 passed).

- [ ] **Step 4: Commit**

```bash
git add src/qchem_workbench/editor/builtin/view.py src/qchem_workbench/editor/vocabulary.py tests/unit/editor/test_view_commands.py
git commit -m "Add the display and view commands, which the service parses and the browser's viewer carries out"
```

---

### Task 4: Force-field clean-up, hydrogens and chemistry checks with RDKit

**Files:**
- Create: `src/qchem_workbench/chem/rdmol.py`, `src/qchem_workbench/chem/editing.py`
- Modify: `docs/decisions.md`
- Test: `tests/unit/editor/test_chemistry.py`

**Interfaces:**
- Consumes: `Structure`, `Bond` (Plan 5a); RDKit.
- Produces: `formal_charges(s) -> list[int]`, `to_rdkit(s, *, implicit_hydrogens=False)`; `CLEAN_MAX_STEPS`, `CleanResult(structure, force_field, converged)`, `Problem(atoms, message)`, `clean(s, fixed=()) -> CleanResult`, `add_hydrogens(s) -> Structure`, `chemistry_problems(s) -> tuple[Problem, ...]` (cached by structure).

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_chemistry.py`:

```python
import pytest

from qchem_workbench.chem.editing import add_hydrogens, chemistry_problems, clean
from qchem_workbench.chem.rdmol import formal_charges
from qchem_workbench.editor.errors import EditError
from qchem_workbench.editor.geometry import measure_angle, measure_distance
from qchem_workbench.editor.structure import Bond, Structure

AMMONIUM = Structure(
    elements=("N", "H", "H", "H", "H"),
    coordinates=((0, 0, 0), (0.59, 0.59, 0.59), (-0.59, -0.59, 0.59), (-0.59, 0.59, -0.59),
                 (0.59, -0.59, -0.59)),
    bonds=tuple(Bond(0, i) for i in range(1, 5)), charge=1)
METHYL = Structure(elements=("C", "H", "H", "H"),
                   coordinates=((0, 0, 0), (1.09, 0, 0), (-0.545, 0.944, 0), (-0.545, -0.944, 0)),
                   bonds=tuple(Bond(0, i) for i in range(1, 4)))
FIVE_BONDED_CARBON = Structure(
    elements=("C", "H", "H", "H", "H", "H"),
    coordinates=((0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)),
    bonds=tuple(Bond(0, i) for i in range(1, 6)))


def test_a_four_bonded_nitrogen_carries_plus_1():
    assert formal_charges(AMMONIUM) == [1, 0, 0, 0, 0]


def test_the_oxygen_of_hydroxide_carries_its_charge_of_minus_1():
    hydroxide = Structure(elements=("O", "H"), coordinates=((0, 0, 0), (0.97, 0, 0)),
                          bonds=(Bond(0, 1),), charge=-1)
    assert formal_charges(hydroxide) == [-1, 0]


def test_a_three_bonded_carbon_of_charge_plus_1_is_a_carbocation():
    assert formal_charges(METHYL.derive(charge=1)) == [1, 0, 0, 0]


def test_clean_uses_mmff94_and_brings_waters_o_h_bonds_to_the_force_fields_length(water):
    result = clean(water)
    assert (result.force_field, result.converged) == ("MMFF94", True)
    assert round(measure_distance(result.structure, 0, 1), 3) == 0.969
    assert round(measure_angle(result.structure, 1, 0, 2), 1) == 104.0
    assert result.structure.parent_hash == water.content_hash


def test_clean_keeps_fixed_atoms_where_they_were(water):
    cleaned = clean(water, fixed=[0, 1]).structure
    assert cleaned.coordinates[:2] == water.coordinates[:2]


def test_clean_of_an_empty_structure_is_refused():
    with pytest.raises(EditError, match="there are no atoms to clean"):
        clean(Structure())


def test_addh_on_a_lone_oxygen_makes_water():
    s = add_hydrogens(Structure(elements=("O",), coordinates=((0, 0, 0),)))
    assert (s.elements, s.bonds) == (("O", "H", "H"), (Bond(0, 1, 1.0), Bond(0, 2, 1.0)))


def test_addh_on_a_methyl_adds_the_fourth_hydrogen():
    assert add_hydrogens(METHYL).elements == ("C", "H", "H", "H", "H")


def test_a_structure_rdkit_accepts_has_no_problems(water):
    assert chemistry_problems(water) == ()


def test_a_carbon_with_five_bonds_is_reported_with_its_valence():
    [problem] = chemistry_problems(FIVE_BONDED_CARBON)
    assert (problem.atoms, problem.message) == ((0,), "atom 1 (C) has a valence of 5, more than "
                                                      "C allows")


def test_a_carbon_with_three_bonds_is_reported_as_missing_a_bond():
    [problem] = chemistry_problems(METHYL)
    assert problem.message == ("atom 1 (C) has fewer bonds than its usual valence; add a bond "
                               "or hydrogens")


def test_a_charge_the_atoms_do_not_carry_is_reported():
    [problem] = chemistry_problems(AMMONIUM.derive(charge=0))
    assert problem.message == "the atoms' charges add up to 1, but the structure's charge is 0"
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_chemistry.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.chem.editing'`.

- [ ] **Step 2: Write the RDKit conversion and the operations**

`src/qchem_workbench/chem/rdmol.py`:

```python
"""Editor structures as RDKit molecules, for the force-field clean-up, adding hydrogens and the
chemistry checks.

An editor structure has bonds and a total charge but no charges on single atoms, and RDKit's
valence model and force fields need those. formal_charges() assigns them by a rule
(provisional until the chemist collaborator reviews it; docs/decisions.md, "Formal charges in
the editor"): an N, P, O or S atom with one bond more than its lowest usual valence carries +1
and a B atom with four bonds carries -1, as in ammonium, hydronium, a nitro group or
tetrafluoroborate. Any charge of the structure those do not account for is placed, one unit at
a time, on atoms with one bond fewer than their lowest usual valence: negative charges on O,
then S, N and C, and positive charges on C, as in hydroxide, a carboxylate, a nitro group's
oxygen or a carbocation.
"""

from ..editor.structure import Structure

_RDKIT_BOND = {1.0: "SINGLE", 1.5: "AROMATIC", 2.0: "DOUBLE", 3.0: "TRIPLE"}
_ONIUM = {"N", "P", "O", "S"}
_NEGATIVE_ORDER = ("O", "S", "N", "C")


def _skeleton(s: Structure):
    """The atoms and bonds as an RWMol without hydrogens added, charges or a conformer."""
    from rdkit import Chem

    mol = Chem.RWMol()
    for symbol in s.elements:
        atom = Chem.Atom(symbol)
        atom.SetNoImplicit(True)
        mol.AddAtom(atom)
    for bond in s.bonds:
        mol.AddBond(bond.a, bond.b, getattr(Chem.BondType, _RDKIT_BOND[bond.order]))
        if bond.order == 1.5:
            mol.GetBondBetweenAtoms(bond.a, bond.b).SetIsAromatic(True)
            mol.GetAtomWithIdx(bond.a).SetIsAromatic(True)
            mol.GetAtomWithIdx(bond.b).SetIsAromatic(True)
    mol.UpdatePropertyCache(strict=False)
    return mol


def _valence(atom) -> int:
    return round(sum(b.GetBondTypeAsDouble() for b in atom.GetBonds()))


def formal_charges(s: Structure) -> list[int]:
    """The charge of each atom by the rule in the module's description; their sum equals the
    structure's charge when the rule can place it."""
    from rdkit import Chem

    table = Chem.GetPeriodicTable()
    mol = _skeleton(s)
    charges = [0] * len(s.elements)
    deficient = []
    for atom in mol.GetAtoms():
        symbol, i = atom.GetSymbol(), atom.GetIdx()
        valences = [v for v in table.GetValenceList(atom.GetAtomicNum()) if v >= 0]
        if not valences:
            continue
        lowest, v = min(valences), _valence(atom)
        if symbol in _ONIUM and v == lowest + 1:
            charges[i] = 1
        elif symbol == "B" and v == 4:
            charges[i] = -1
        elif v == lowest - 1:
            deficient.append(i)
    residual = s.charge - sum(charges)
    if residual < 0:
        order = sorted(deficient, key=lambda i: (_NEGATIVE_ORDER.index(s.elements[i])
                                                 if s.elements[i] in _NEGATIVE_ORDER else 9, i))
        for i in order[:-residual]:
            if s.elements[i] in _NEGATIVE_ORDER:
                charges[i] = -1
    elif residual > 0:
        for i in [i for i in deficient if s.elements[i] == "C"][:residual]:
            charges[i] = 1
    return charges


def to_rdkit(s: Structure, *, implicit_hydrogens: bool = False):
    """The structure as an RDKit Mol with its coordinates as a conformer and the formal charges
    above. With implicit_hydrogens, RDKit may fill each atom's valence with hydrogens it adds
    itself (for adding hydrogens); otherwise every atom has exactly the bonds the structure
    gives it, and RDKit reports missing ones as unpaired electrons."""
    from rdkit import Chem
    from rdkit.Geometry import Point3D

    mol = _skeleton(s)
    for atom, charge in zip(mol.GetAtoms(), formal_charges(s), strict=True):
        atom.SetFormalCharge(charge)
        atom.SetNoImplicit(not implicit_hydrogens)
    conformer = Chem.Conformer(len(s.elements))
    for i, (x, y, z) in enumerate(s.coordinates):
        conformer.SetAtomPosition(i, Point3D(x, y, z))
    mol.AddConformer(conformer, assignId=True)
    return mol
```

`src/qchem_workbench/chem/editing.py`:

```python
"""RDKit operations for the 3D editor: the force-field clean-up, adding hydrogens and the
chemistry checks the editor shows after each edit (spec section 4: "RDKit on the server checks
each edit's chemistry (for example valence)"; "a fast force-field clean-up of the geometry")."""

import re
from dataclasses import dataclass
from functools import lru_cache

from ..editor.errors import EditError
from ..editor.structure import Bond, Structure
from .rdmol import formal_charges, to_rdkit

# Force-field clean-up: MMFF94 when RDKit has parameters for every atom, otherwise UFF, with at
# most 2000 steps, as the SMILES import uses (chem/smiles.py). Workbench choice, provisional
# until the chemist collaborator's review.
CLEAN_MAX_STEPS = 2000


@dataclass(frozen=True)
class CleanResult:
    structure: Structure
    force_field: str
    converged: bool


@dataclass(frozen=True)
class Problem:
    atoms: tuple[int, ...]  # 0-based
    message: str


def clean(s: Structure, fixed=()) -> CleanResult:
    """Optimises the geometry with a force field, keeping the fixed atoms in place."""
    from rdkit import Chem
    from rdkit.Chem import AllChem

    if not s.elements:
        raise EditError("there are no atoms to clean")
    mol = to_rdkit(s)
    try:
        Chem.SanitizeMol(mol)
    except Exception as exc:  # noqa: BLE001 - RDKit raises several exception types here
        raise EditError(f"RDKit cannot read the bonds and charges for a clean-up: {exc}; run "
                        "validate to see which atoms") from None
    if AllChem.MMFFHasAllMoleculeParams(mol):
        force_field = "MMFF94"
        field = AllChem.MMFFGetMoleculeForceField(mol, AllChem.MMFFGetMoleculeProperties(mol))
    elif AllChem.UFFHasAllMoleculeParams(mol):
        force_field, field = "UFF", AllChem.UFFGetMoleculeForceField(mol)
    else:
        raise EditError("neither MMFF94 nor UFF has parameters for every atom of this structure")
    for atom in fixed:
        field.AddFixedPoint(atom)
    field.Initialize()
    converged = field.Minimize(maxIts=CLEAN_MAX_STEPS) == 0
    positions = field.Positions()
    coordinates = tuple(tuple(positions[3 * i:3 * i + 3]) for i in range(len(s.elements)))
    return CleanResult(s.derive(coordinates=coordinates), force_field, converged)


def add_hydrogens(s: Structure) -> Structure:
    """Adds hydrogens so each atom has its usual valence, placed by RDKit from the geometry."""
    from rdkit import Chem

    mol = to_rdkit(s, implicit_hydrogens=True)
    try:
        Chem.SanitizeMol(mol)
    except Exception as exc:  # noqa: BLE001
        raise EditError(f"RDKit cannot work out where hydrogens go: {exc}") from None
    full = Chem.AddHs(mol, addCoords=True)
    conformer = full.GetConformer()
    added = range(len(s.elements), full.GetNumAtoms())
    bonds = tuple(Bond(b.GetBeginAtomIdx(), b.GetEndAtomIdx(), 1.0) for b in full.GetBonds()
                  if b.GetBeginAtomIdx() in added or b.GetEndAtomIdx() in added)
    return s.derive(elements=s.elements + tuple("H" for _ in added),
                    coordinates=s.coordinates + tuple(tuple(conformer.GetAtomPosition(i))
                                                      for i in added),
                    bonds=s.bonds + bonds)


@lru_cache(maxsize=1024)
def chemistry_problems(s: Structure) -> tuple[Problem, ...]:
    """What RDKit finds wrong with the structure's valences, rings and charges. An empty result
    means RDKit accepts it; it never stops an edit. Results are cached by structure, because the
    service reports them for every structure after every command."""
    from rdkit import Chem, RDLogger

    if not s.elements:
        return ()
    mol = to_rdkit(s)
    problems = []
    RDLogger.DisableLog("rdApp.*")
    try:
        found_problems = Chem.DetectChemistryProblems(mol)
    finally:
        RDLogger.EnableLog("rdApp.*")
    for found in found_problems:
        if found.GetType() == "AtomValenceException":
            atoms = (found.GetAtomIdx(),)
        else:
            atoms = tuple(found.GetAtomIndices()) if hasattr(found, "GetAtomIndices") else ()
        problems.append(Problem(atoms, _plain(found.Message(), atoms, s)))
    if problems:
        return tuple(problems)
    Chem.SanitizeMol(mol)
    for atom in mol.GetAtoms():
        if atom.GetNumRadicalElectrons():
            i = atom.GetIdx()
            problems.append(Problem((i,), f"atom {i + 1} ({s.elements[i]}) has fewer bonds than "
                                          "its usual valence; add a bond or hydrogens"))
    total = sum(formal_charges(s))
    if total != s.charge:
        problems.append(Problem((), f"the atoms' charges add up to {total}, but the "
                                    f"structure's charge is {s.charge}"))
    return tuple(problems)


_VALENCE = re.compile(r"Explicit valence for atom # \d+ \w+, (\d+), is greater than permitted")


def _plain(message: str, atoms, s: Structure) -> str:
    match = _VALENCE.search(message)
    if match and atoms:
        i = atoms[0]
        return (f"atom {i + 1} ({s.elements[i]}) has a valence of {match.group(1)}, more than "
                f"{s.elements[i]} allows")
    return message
```

- [ ] **Step 3: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor/test_chemistry.py -q`
Expected: PASS (12 passed). MMFF94 brings water's O-H bonds to 0.969 Å and its angle to 104.0° from the fixture's 0.9578 Å and 104.48°.

- [ ] **Step 4: Record the decisions**

Add to `docs/decisions.md`:

```markdown
## Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks

Decided 2026-11-25 by the project lead, for Plan 5b; each rule is provisional until the chemist collaborator reviews it.

- **Formal charges.** An editor structure has bonds and a total charge, while RDKit's valence model and force fields need a charge on each atom. `chem/rdmol.py` assigns them by a rule: an N, P, O or S atom with one bond more than its lowest usual valence carries +1, and a B atom with four bonds carries -1 (ammonium, hydronium, a nitro group's nitrogen, tetrafluoroborate). Any charge of the structure those do not account for goes, one unit at a time, to atoms with one bond fewer than their lowest usual valence: negative charges on O, then S, N and C, and positive charges on C (hydroxide, a carboxylate, a nitro group's oxygen, a carbocation). Valences are RDKit's periodic-table valence lists. A structure the rule cannot explain is reported by the chemistry check.
- **Clean-up.** `clean` uses MMFF94 when RDKit has parameters for every atom, otherwise UFF, for at most 2000 steps, as the SMILES import does (`chem/smiles.py`), with any atoms the researcher names held fixed. PyMOL's `clean` also uses MMFF94 ([PyMOL wiki, clean](https://pymolwiki.org/index.php/Clean), read 2026-11-25).
- **Hydrogens.** `addh` lets RDKit fill each atom's usual valence, given the formal charges above, and places the new hydrogens from the existing geometry (`Chem.AddHs(mol, addCoords=True)`).
- **Checks.** After every command the service reports, for every structure, what RDKit's `DetectChemistryProblems` finds (for example an atom with more bonds than its valence allows), atoms with unpaired electrons, and a structure charge that the atoms' charges do not add up to. The editor shows them and never refuses an edit because of them, because edits pass through such states (spec section 4). Results are cached by structure.
```

- [ ] **Step 5: Commit**

```bash
git add src/qchem_workbench/chem/rdmol.py src/qchem_workbench/chem/editing.py tests/unit/editor/test_chemistry.py docs/decisions.md
git commit -m "Add the editor's RDKit operations: force-field clean-up, hydrogens and chemistry checks, with a provisional formal-charge rule"
```

---

### Task 5: Point groups, symmetrisation and symmetric building

**Files:**
- Create: `src/qchem_workbench/chem/symmetry.py`, `tests/editor_symmetry_cases.py`, `tests/engine/test_editor_point_groups.py`
- Modify: `pyproject.toml`, `uv.lock`, `docs/decisions.md`
- Test: `tests/unit/editor/test_symmetry.py`

**Interfaces:**
- Consumes: `symmetry_operations`, `symmetrise`, `_centred`, `_is_linear`, `_match`, `_sigma_of_group`, `SymmetryUndetermined`, `BOHR_IN_ANGSTROM` (`runner/symmetry.py`, NumPy only); `DEFAULTS["symmetry_tolerance_bohr"]` (`core/defaults.py`); RDKit's atomic weights.
- Produces: `DEFAULT_TOLERANCE_BOHR`, `MAX_SYMMETRIZE_TOLERANCE_BOHR`, `PointGroup(name, symmetry_number, tolerance_bohr, max_deviation_angstrom)`, `point_group(s, tolerance_bohr=None)`, `symmetrize(s, group=None, tolerance_bohr=None) -> (Structure, PointGroup)`, `generators(group)`, `group_matrices(group)`, `replicate(s, group, atoms) -> Structure`; in `tests/editor_symmetry_cases.py`: `AMMONIA`, `NOISY_METHANE`, `BENZENE`, `STRUCTURES`, `GROUPS`.

- [ ] **Step 1: Name NumPy in the app extra**

In `pyproject.toml`, add `"numpy>=2.2"` to the `app` extra, then run `python -m uv lock`. NumPy is already installed through RDKit (2.5.5 on the host, recorded in `docs/decisions.md`'s installed-packages table); naming it states the direct dependency of `chem/symmetry.py`. In that table's numpy row, change "through rdkit" to "the app extra, and through rdkit".

- [ ] **Step 2: Write the failing tests**

`tests/editor_symmetry_cases.py`:

```python
"""Structures with literal point groups, shared by the editor's symmetry tests
(tests/unit/editor/test_symmetry.py) and the engine test that checks PySCF names each one the
same way (tests/engine/test_editor_point_groups.py)."""

import math

AMMONIA = "N 0 0 0.1\nH 0.94 0 -0.27\nH -0.47 0.814 -0.27\nH -0.47 -0.814 -0.27"
# Methane with each coordinate moved by up to 4.5e-5 Å, the rounding noise of a file written
# with four decimals (the same fixture as tests/engine/test_engine_symmetry.py).
NOISY_METHANE = ("C 0.000000 0.000000 0.000000\nH 0.627603 0.627561 0.627589\n"
                 "H -0.627571 -0.627612 0.627566\nH -0.627595 0.627574 -0.627551\n"
                 "H 0.627560 -0.627598 -0.627625")
BENZENE = "\n".join(
    [f"C {1.39 * math.cos(k * math.pi / 3):.6f} {1.39 * math.sin(k * math.pi / 3):.6f} 0"
     for k in range(6)]
    + [f"H {2.47 * math.cos(k * math.pi / 3):.6f} {2.47 * math.sin(k * math.pi / 3):.6f} 0"
       for k in range(6)])
STRUCTURES = {
    "water": "O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692",
    "ammonia": AMMONIA,
    "noisy methane": NOISY_METHANE,
    "carbon dioxide": "C 0 0 0\nO 0 0 1.16\nO 0 0 -1.16",
    "hydrogen cyanide": "H 0 0 -1.06\nC 0 0 0\nN 0 0 1.15",
    "ethylene": "C 0 0 0.667\nC 0 0 -0.667\nH 0 0.923 1.238\nH 0 -0.923 1.238\n"
                "H 0 0.923 -1.238\nH 0 -0.923 -1.238",
    "sulfur hexafluoride": "S 0 0 0\nF 1.56 0 0\nF -1.56 0 0\nF 0 1.56 0\nF 0 -1.56 0\n"
                           "F 0 0 1.56\nF 0 0 -1.56",
    "hydrogen peroxide": "O 0.7 0 0\nO -0.7 0 0\nH 0.9 0.9 0.3\nH -0.9 -0.9 0.3",
    "bromochlorofluoromethane": "C 0 0 0\nH 0.63 0.63 0.63\nF -0.78 -0.78 0.78\n"
                                "Cl -1.02 1.02 -1.02\nBr 1.11 -1.11 -1.11",
    "benzene": BENZENE,
}

# The point group and rotational symmetry number of each structure within 0.01 bohr.
GROUPS = {
    "water": ("C2v", 2), "ammonia": ("C3v", 3), "noisy methane": ("Td", 12),
    "carbon dioxide": ("Dooh", 2), "hydrogen cyanide": ("Coov", 1), "ethylene": ("D2h", 4),
    "sulfur hexafluoride": ("Oh", 24), "hydrogen peroxide": ("C2", 2),
    "bromochlorofluoromethane": ("C1", 1), "benzene": ("D6h", 12),
}
```

`tests/unit/editor/test_symmetry.py`:

```python
import pytest
from editor_symmetry_cases import AMMONIA, GROUPS, NOISY_METHANE, STRUCTURES

from qchem_workbench.chem.symmetry import group_matrices, point_group, replicate, symmetrize
from qchem_workbench.editor.errors import EditError
from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.structure import Bond, Structure


@pytest.mark.parametrize("name", GROUPS)
def test_the_point_group_and_symmetry_number_are_found_within_the_default_tolerance(name):
    found = point_group(read_xyz(STRUCTURES[name]))
    assert (found.name, found.symmetry_number, found.tolerance_bohr) == (*GROUPS[name], 0.01)


def test_ammonia_with_one_n_h_bond_0_01_angstrom_longer_is_only_cs_at_the_default_tolerance():
    assert point_group(read_xyz(AMMONIA.replace("0.94", "0.95"))).name == "Cs"


def test_symmetrize_to_a_named_group_widens_the_tolerance_until_the_structure_has_it():
    structure, found = symmetrize(read_xyz(AMMONIA.replace("0.94", "0.95")), "C3v")
    assert (found.name, found.tolerance_bohr, round(found.max_deviation_angstrom, 4)) == (
        "C3v", 0.02, 0.0058)
    assert point_group(structure).name == "C3v"


def test_symmetrize_without_a_group_makes_the_noisy_methane_exactly_tetrahedral():
    structure, found = symmetrize(read_xyz(NOISY_METHANE))
    assert (found.name, point_group(structure, 1e-6).name) == ("Td", "Td")


def test_a_group_that_no_tolerance_reaches_is_refused_with_what_was_found(water):
    with pytest.raises(EditError, match="no tolerance up to 1 bohr gives this structure D3h"):
        symmetrize(water, "D3h")


@pytest.mark.parametrize("group, count", [("C1", 1), ("Ci", 2), ("C3v", 6), ("D3h", 12),
                                          ("D2d", 8), ("S4", 4), ("Td", 24), ("Oh", 48),
                                          ("Ih", 120)])
def test_a_named_group_has_its_number_of_operations(group, count):
    assert len(group_matrices(group)) == count


def test_replicating_one_hydrogen_of_ammonia_under_c3v_gives_three_bonded_hydrogens(rounded):
    nh = Structure(elements=("N", "H"), coordinates=((0, 0, 0.1), (0.94, 0, -0.27)),
                   bonds=(Bond(0, 1),))
    built = replicate(nh, "C3v", [1])
    assert built.elements == ("N", "H", "H", "H")
    assert rounded(built.coordinates) == [[0, 0, 0.1], [0.94, 0, -0.27],
                                          [-0.47, 0.814064, -0.27], [-0.47, -0.814064, -0.27]]
    assert built.bonds == (Bond(0, 1), Bond(0, 2), Bond(0, 3))


def test_replicating_a_carbon_on_the_x_axis_under_d6h_gives_a_six_membered_ring():
    built = replicate(Structure(elements=("C",), coordinates=((1.39, 0, 0),)), "D6h", [0])
    assert len(built.elements) == 6


def test_a_name_that_is_not_a_point_group_is_refused(water):
    with pytest.raises(EditError, match="D3v is not a point group; D groups take h or d"):
        replicate(water, "D3v", [1])
```

`tests/engine/test_editor_point_groups.py`:

```python
"""The editor names point groups without PySCF (chem/symmetry.py), and the thermochemistry
names them with PySCF (runner/symmetry.py). Both are pinned to the same literal groups in
tests/editor_symmetry_cases.py: tests/unit/editor/test_symmetry.py checks the editor's names,
and this test checks that the runner, inside the engine container, gives each structure the
same group and symmetry number."""

import pytest
from editor_symmetry_cases import GROUPS, STRUCTURES

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import _mole
from qchem_workbench.runner.symmetry import BOHR_IN_ANGSTROM, point_group_of

pytestmark = pytest.mark.engine


@pytest.mark.parametrize("name", GROUPS)
def test_the_runner_gives_each_editor_test_structure_the_editors_point_group(name):
    molecule = Molecule.from_xyz(STRUCTURES[name], name=name)
    mol = _mole(molecule, "sto-3g")
    found = point_group_of(list(molecule.elements), mol.atom_coords(unit="Angstrom"),
                           mol.atom_mass_list(isotope_avg=True), 0.01 * BOHR_IN_ANGSTROM)
    assert (found.point_group, found.symmetry_number) == GROUPS[name]
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_symmetry.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.chem.symmetry'`.

- [ ] **Step 3: Write the symmetry tools**

`src/qchem_workbench/chem/symmetry.py`:

```python
"""Symmetry tools for the 3D editor: the point group of a structure, symmetrising it, and
building symmetric structures (spec section 4).

The operations come from the runner's own search (runner/symmetry.py, NumPy only), at the
tolerance the thermochemistry uses, so the editor reports the same group and symmetry number
as a frequency job. The runner names a group with PySCF, which the app does not install, so
this module names it from the operations themselves, in PySCF's spelling ("C2v", "Td",
"Dooh"); tests/engine/test_editor_point_groups.py checks that the two names agree.
"""

import math
import re
from dataclasses import dataclass

import numpy as np

from ..core.defaults import DEFAULTS
from ..editor.errors import EditError
from ..editor.structure import Bond, Structure
from ..runner.symmetry import (
    BOHR_IN_ANGSTROM,
    SymmetryUndetermined,
    _centred,
    _is_linear,
    _match,
    _sigma_of_group,
    symmetrise,
    symmetry_operations,
)

DEFAULT_TOLERANCE_BOHR: float = DEFAULTS["symmetry_tolerance_bohr"].value
# Operations of an exactly symmetrised structure are recounted at this tolerance (as the
# runner does), and images closer than this are one atom when a structure is replicated.
_EXACT_ANGSTROM = 1e-6
_MERGE_ANGSTROM = 1e-3
# Named symmetrisation tries tolerances up to this before it gives up.
MAX_SYMMETRIZE_TOLERANCE_BOHR = 1.0


@dataclass(frozen=True)
class PointGroup:
    name: str  # in PySCF's spelling
    symmetry_number: int
    tolerance_bohr: float
    max_deviation_angstrom: float  # how far the structure is from exact symmetry


def _masses(elements) -> np.ndarray:
    from rdkit import Chem

    table = Chem.GetPeriodicTable()
    return np.array([table.GetAtomicWeight(e) for e in elements])


def _axis_and_angle(m: np.ndarray) -> tuple[np.ndarray, float]:
    """The axis and angle of a proper rotation matrix."""
    angle = math.acos(max(-1.0, min(1.0, (np.trace(m) - 1) / 2)))
    values, vectors = np.linalg.eig(m)
    axis = np.real(vectors[:, np.argmin(np.abs(values - 1))])
    return axis / np.linalg.norm(axis), angle


def _classify(matrices: list[np.ndarray]) -> str:
    """The Schoenflies symbol, in PySCF's spelling, of a nonlinear structure's group."""
    tol = 1e-4
    eye = np.eye(3)
    inversion = any(np.allclose(m, -eye, atol=tol) for m in matrices)
    axes: list[tuple[np.ndarray, int]] = []  # each rotation axis with its highest order
    mirrors: list[np.ndarray] = []  # mirror-plane normals
    impropers = []
    for m in matrices:
        det = np.linalg.det(m)
        if det > 0 and not np.allclose(m, eye, atol=tol):
            axis, angle = _axis_and_angle(m)
            order = round(2 * math.pi / angle)
            for k, (known, n) in enumerate(axes):
                if abs(abs(known @ axis) - 1) < tol:
                    axes[k] = (known, max(n, order))
                    break
            else:
                axes.append((axis, order))
        elif det < 0:
            impropers.append(m)
            if abs(np.trace(m) - 1) < tol:
                values, vectors = np.linalg.eig(m)
                normal = np.real(vectors[:, np.argmin(np.abs(values + 1))])
                mirrors.append(normal / np.linalg.norm(normal))
    count = {n: sum(1 for _, k in axes if k == n) for n in (2, 3, 4, 5)}
    if count[3] >= 2:
        if count[5]:
            return "Ih" if inversion else "I"
        if count[4]:
            return "Oh" if inversion else "O"
        return "Th" if inversion else "Td" if mirrors else "T"
    if not axes:
        return "Cs" if mirrors else "Ci" if inversion else "C1"
    principal, n = max(axes, key=lambda a: a[1])
    perpendicular_c2 = sum(1 for axis, k in axes if k >= 2 and abs(axis @ principal) < tol)
    horizontal = any(abs(abs(normal @ principal) - 1) < tol for normal in mirrors)
    vertical = sum(1 for normal in mirrors if abs(normal @ principal) < tol)
    if perpendicular_c2 >= n:
        return f"D{n}h" if horizontal else f"D{n}d" if vertical else f"D{n}"
    if horizontal:
        return f"C{n}h"
    if vertical:
        return f"C{n}v"
    if impropers:
        return f"S{2 * n}"
    return f"C{n}"


def _group_of(elements, coords, masses, tol_angstrom: float) -> tuple[str, np.ndarray]:
    """The group's name and the symmetrised coordinates."""
    if len(elements) == 1:
        return "SO3", coords.copy()
    sym = symmetrise(list(elements), coords, masses, tol_angstrom)
    x, _ = _centred(sym, masses)
    if _is_linear(x, _EXACT_ANGSTROM) is not None:
        return ("Dooh" if _match(x, -x, list(elements), _EXACT_ANGSTROM) is not None
                else "Coov"), sym
    ops = symmetry_operations(list(elements), sym, masses, _EXACT_ANGSTROM)
    return _classify([op.matrix for op in ops]), sym


def point_group(s: Structure, tolerance_bohr: float | None = None) -> PointGroup:
    """The point group and rotational symmetry number within the tolerance (the
    thermochemistry's default when it is None)."""
    tol_bohr = DEFAULT_TOLERANCE_BOHR if tolerance_bohr is None else tolerance_bohr
    if not s.elements:
        raise EditError("there are no atoms")
    if not tol_bohr > 0:
        raise EditError("the tolerance must be greater than 0 bohr")
    coords = np.array(s.coordinates, dtype=float)
    try:
        name, sym = _group_of(s.elements, coords, _masses(s.elements),
                              tol_bohr * BOHR_IN_ANGSTROM)
    except SymmetryUndetermined as exc:
        raise EditError(str(exc)) from None
    deviation = float(np.linalg.norm(sym - coords, axis=1).max())
    return PointGroup(name, _sigma_of_group(name), tol_bohr, deviation)


def symmetrize(s: Structure, group: str | None = None,
               tolerance_bohr: float | None = None) -> tuple[Structure, PointGroup]:
    """Moves the atoms onto exact symmetry. Without a group, the structure takes the symmetry
    found within the tolerance. With a group, the tolerance grows from the default, doubling
    each time up to 1 bohr, until the structure has that group."""
    if group is None:
        found = point_group(s, tolerance_bohr)
        tolerances = [found.tolerance_bohr]
    else:
        tol = DEFAULT_TOLERANCE_BOHR if tolerance_bohr is None else tolerance_bohr
        tolerances = []
        while tol <= MAX_SYMMETRIZE_TOLERANCE_BOHR:
            tolerances.append(tol)
            tol *= 2
    coords = np.array(s.coordinates, dtype=float)
    masses = _masses(s.elements)
    seen = []
    for tol in tolerances:
        try:
            name, sym = _group_of(s.elements, coords, masses, tol * BOHR_IN_ANGSTROM)
        except SymmetryUndetermined:
            continue
        seen.append(name)
        if group is None or name.lower() == group.lower():
            deviation = float(np.linalg.norm(sym - coords, axis=1).max())
            result = s.derive(coordinates=tuple(tuple(float(c) for c in row) for row in sym))
            return result, PointGroup(name, _sigma_of_group(name), tol, deviation)
    raise EditError(f"no tolerance up to {MAX_SYMMETRIZE_TOLERANCE_BOHR:g} bohr gives this "
                    f"structure {group} symmetry; it was found to have "
                    f"{', '.join(dict.fromkeys(seen)) or 'no definite'} symmetry")


def _rotation(axis, angle: float) -> np.ndarray:
    k = np.asarray(axis, dtype=float)
    k = k / np.linalg.norm(k)
    c, s = math.cos(angle), math.sin(angle)
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return c * np.eye(3) + s * kx + (1 - c) * np.outer(k, k)


def _reflection(normal) -> np.ndarray:
    n = np.asarray(normal, dtype=float)
    n = n / np.linalg.norm(n)
    return np.eye(3) - 2 * np.outer(n, n)


def generators(group: str) -> list[np.ndarray]:
    """Generators of a point group in the standard orientation: the principal axis along z, a
    C2 axis of the D groups along x, the vertical mirror planes of the Cnv groups containing x,
    and for the cubic groups the C2 axes along x, y and z."""
    g = group.strip()
    z, x = (0, 0, 1), (1, 0, 0)
    inversion = -np.eye(3)
    fixed = {
        "C1": [], "Ci": [inversion], "Cs": [_reflection(z)],
        "T": [_rotation(z, math.pi), _rotation((1, 1, 1), 2 * math.pi / 3)],
        "O": [_rotation(z, math.pi / 2), _rotation((1, 1, 1), 2 * math.pi / 3)],
        "I": [_rotation(z, 2 * math.pi / 5), _rotation((0, 1, 1.618033988749895), math.pi)],
    }
    fixed["Td"] = fixed["T"] + [_reflection((1, -1, 0))]
    fixed["Th"] = fixed["T"] + [inversion]
    fixed["Oh"] = fixed["O"] + [inversion]
    fixed["Ih"] = fixed["I"] + [inversion]
    if g in fixed:
        return fixed[g]
    match = re.fullmatch(r"([CDS])(\d+)([hvd]?)", g)
    if not match or int(match.group(2)) < 1:
        raise EditError(f"{group} is not a point group the editor can build; use Cn, Cnv, Cnh, "
                        "Dn, Dnh, Dnd, S2n, Ci, Cs, T, Td, Th, O, Oh, I or Ih")
    kind, n, suffix = match.group(1), int(match.group(2)), match.group(3)
    cn = _rotation(z, 2 * math.pi / n)
    if kind == "S":
        if n % 2 or suffix:
            raise EditError(f"{group}: an S group has an even order, for example S4")
        return [_reflection(z) @ _rotation(z, 2 * math.pi / n)]
    out = [cn]
    if kind == "D":
        out.append(_rotation(x, math.pi))
    if suffix == "h":
        out.append(_reflection(z))
    elif suffix == "v":
        if kind == "D":
            raise EditError(f"{group} is not a point group; D groups take h or d")
        out.append(_reflection((0, 1, 0)))
    elif suffix == "d":
        if kind != "D":
            raise EditError(f"{group} is not a point group; only D groups take d")
        out.append(_reflection((math.sin(math.pi / (2 * n)), -math.cos(math.pi / (2 * n)), 0)))
    return out


def group_matrices(group: str) -> list[np.ndarray]:
    """Every operation of the group, closed from its generators."""
    found = [np.eye(3)]
    frontier = list(found)
    gens = generators(group)
    while frontier:
        new = []
        for a in frontier:
            for g in gens:
                m = g @ a
                if not any(np.allclose(m, b, atol=1e-8) for b in found):
                    found.append(m)
                    new.append(m)
        frontier = new
        if len(found) > 240:
            raise EditError(f"{group} has too many operations to build")
    return found


def replicate(s: Structure, group: str, atoms) -> Structure:
    """Adds the images of the given atoms under every operation of the group, about the
    origin in the standard orientation (generators()). An image that falls on an existing atom
    of the same element is not added. A bond of a replicated atom is copied to its images when
    the atom at its other end has an image too, such as an atom on the axis."""
    if not atoms:
        raise EditError("the selection names no atoms")
    matrices = group_matrices(group)
    elements, coords = list(s.elements), [np.array(c) for c in s.coordinates]
    bonds = list(s.bonds)
    chosen = set(atoms)

    def existing(symbol: str, p: np.ndarray) -> int | None:
        return next((j for j, q in enumerate(coords)
                     if elements[j] == symbol and np.linalg.norm(q - p) < _MERGE_ANGSTROM), None)

    for m in matrices[1:]:
        image_of = {}
        for i in range(len(s.elements)):
            p = m @ np.array(s.coordinates[i])
            match = existing(s.elements[i], p)
            if match is None and i in chosen:
                elements.append(s.elements[i])
                coords.append(p)
                match = len(elements) - 1
            if match is not None:
                image_of[i] = match
        for bond in s.bonds:
            if (bond.a in chosen or bond.b in chosen) and bond.a in image_of and bond.b in image_of:
                a, b = sorted((image_of[bond.a], image_of[bond.b]))
                if a != b and not any((x.a, x.b) == (a, b) for x in bonds):
                    bonds.append(Bond(a, b, bond.order))
    return s.derive(elements=tuple(elements),
                    coordinates=tuple(tuple(float(c) for c in p) for p in coords),
                    bonds=tuple(bonds))
```

- [ ] **Step 4: Run the tests, and the engine test in the container**

Run: `python -m uv run --extra app pytest tests/unit/editor/test_symmetry.py -q`
Expected: PASS (26 passed). Ammonia with one N-H bond 0.01 Å longer is Cs at 0.01 bohr and C3v from 0.02 bohr, where `symmetrize C3v` moves its atoms by at most 0.0058 Å.

Run: `bash scripts/engine-tests.sh tests/engine/test_editor_point_groups.py`
Expected: PASS (10 passed): PySCF, through the runner, names every structure in `tests/editor_symmetry_cases.py` with the editor's group and symmetry number. If a name differs, the editor's classifier is wrong for that group; fix `_classify` and record the case.

- [ ] **Step 5: Record the decision**

Add to `docs/decisions.md`:

```markdown
## Symmetry tools in the 3D editor

Decided 2026-11-25 by the project lead, for Plan 5b. `pointgroup`, `symmetrize` and `replicate` use the runner's symmetry search (`runner/symmetry.py`, "Rotational symmetry number found within 0.01 bohr"), which needs only NumPy, so the editor finds the same operations as the thermochemistry at the same default tolerance. The runner names the group with PySCF, which the app does not install, so `chem/symmetry.py` names it from the operations themselves in PySCF's spelling: two or more C3 axes give T, Td, Th, O, Oh, I or Ih; otherwise the principal axis of order n with n perpendicular C2 axes gives Dnh, Dnd or Dn by its mirror planes, and without them Cnh, Cnv, S2n or Cn; with no rotation the group is Cs, Ci or C1; and linear structures are Dooh or Coov. `tests/engine/test_editor_point_groups.py` checks inside the engine container that PySCF gives the same names to the structures in `tests/editor_symmetry_cases.py`, which `tests/unit/editor/test_symmetry.py` checks the editor against. Masses for the centre of mass come from RDKit's periodic table; they differ from PySCF's isotope averages in the last digits, which moves the centre of an asymmetric structure only.

`symmetrize` without a group symmetrises to the group found within the tolerance. With a named group it tries the default tolerance, then doubles it up to 1 bohr, and stops at the first tolerance where the structure has that group; it reports the tolerance and the largest atom displacement. `replicate <group>, <atoms>` builds a symmetric structure from atoms placed by the researcher: the group's operations act about the origin with the principal axis along z, a C2 axis of a D group along x, the vertical mirror of a Cnv group containing x, and the cubic groups' C2 axes along x, y and z. An image within 0.001 Å of an atom of the same element is not added, and a bond of a replicated atom is copied to its images when the atom at its other end has an image too, such as an atom on the axis.
```

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock src/qchem_workbench/chem/symmetry.py tests/editor_symmetry_cases.py tests/unit/editor/test_symmetry.py tests/engine/test_editor_point_groups.py docs/decisions.md
git commit -m "Add the editor's symmetry tools on the runner's symmetry search: point groups, symmetrisation and symmetric building"
```

---

### Task 6: The chemistry commands, and chemistry problems in every answer

**Files:**
- Create: `src/qchem_workbench/editor/builtin/chemistry.py`
- Modify: `src/qchem_workbench/editor/vocabulary.py`, `tests/unit/editor/test_editor_invariants.py`, `src/qchem_workbench/api/editor_models.py`, `src/qchem_workbench/api/editor.py`, `tests/unit/test_api_editor.py`, `docs/api/openapi.json`, `web/app/src/api/schema.d.ts`, `web/editor/src/api/schema.d.ts` (regenerated)
- Test: `tests/unit/editor/test_chemistry_commands.py`

**Interfaces:**
- Consumes: Tasks 4 and 5; `atom_count` (Plan 5a `builtin/basic.py`).
- Produces: `CHEMISTRY_COMMANDS`: `clean [<atoms to keep fixed>]` (`cl`, `minimize`), `addh` (`h_add`), `validate` (`check`, info), `pointgroup [<tolerance in bohr>]` (`pg`, info), `symmetrize [<point group>][, <tolerance in bohr>]` (`sym`, `symmetrise`), `replicate <point group>, <atoms>` (`rep`); the edits among them carry `chemistry=True`. `ProblemOut(atoms, message)` and `StructureOut.chemistry_problems: list[ProblemOut]`.

- [ ] **Step 1: Write the failing tests**

`tests/unit/editor/test_chemistry_commands.py`:

```python
import pytest

from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry


@pytest.fixture
def s(water) -> Session:
    return Session(default_registry(), scene_state([water]))


def test_clean_replaces_the_structure_and_keeps_its_name_and_parent(s, water):
    assert s.run("clean").message == "MMFF94: converged"
    cleaned = active_structure(s.state)
    assert (cleaned.name, cleaned.parent_hash) == ("water", water.content_hash)
    assert cleaned.coordinates != water.coordinates


def test_clean_can_be_undone_to_the_identical_structure(s, water):
    s.run("clean")
    s.run("undo")
    assert active_structure(s.state) is water


def test_pointgroup_reports_the_group_symmetry_number_and_tolerance_and_changes_nothing(s):
    outcome = s.run("pg")
    assert (outcome.kind, outcome.message, s.log) == (
        "info", "point group C2v (symmetry number 2, tolerance 0.01 bohr; atoms are within "
                "0.0000 Å of exact symmetry)", [])


def test_validate_with_no_problems_says_so(s):
    assert s.run("check").message == "no problems found"


def test_validate_names_an_over_bonded_atom(s):
    s.run("add H, 1")
    s.run("add H, 1")
    assert s.run("validate").message == "atom 1 (O) has a valence of 4, more than O allows"


def test_addh_fills_a_bare_oxygen_with_two_hydrogens(s):
    s.run("delete hydrogens")
    assert s.run("addh").message == "2 hydrogens added"
    assert active_structure(s.state).elements == ("O", "H", "H")


def test_symmetrize_names_the_group_and_the_largest_move(s):
    assert s.run("symmetrize C2v").message == (
        "symmetrized to C2v at a tolerance of 0.01 bohr; atoms moved by at most 0.0000 Å")


def test_replicate_adds_the_images_of_the_selected_atoms(s):
    s.run("delete 3")
    assert s.run("replicate C2v, 2").message == "1 atom added"
    assert active_structure(s.state).elements == ("O", "H", "H")


def test_a_chemistry_command_that_cannot_run_changes_nothing_and_says_why(s):
    s.run("scene new")
    before = s.state
    outcome = s.run("clean")
    assert (outcome.ok, outcome.error, s.state is before) == (
        False, "there are no atoms to clean", True)
```

Replace `tests/unit/editor/test_editor_invariants.py` with:

```python
"""The 3D editor's guarantees, one test each, named in plain English (spec section 7)."""

import pytest

from qchem_workbench.editor.errors import ReplayError
from qchem_workbench.editor.log import format_log, replay_log
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry

REGISTRY = default_registry()

# One example line for every edit command, each valid on ethanol after the lines in SETUP.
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
    "fragment": "fragment methyl, 9",
    "scene": "scene duplicate",
    "clean": "clean",
    "addh": "addh",
    "symmetrize": "symmetrize",
    "replicate": "replicate Ci, 9",
}
SETUP = {"addh": ["delete 9"]}  # ethanol has every hydrogen; this one takes the hydroxyl's


def edited(ethanol, name: str) -> tuple[Session, object]:
    """A session after the example's setup, and the active structure before the example."""
    s = Session(REGISTRY, scene_state([ethanol]))
    for line in SETUP.get(name, []):
        assert s.run(line).ok, line
    return s, active_structure(s.state)


def test_every_edit_command_has_an_example_in_this_suite():
    edits = sorted(s.name for s in REGISTRY.all() if s.kind == "edit")
    assert sorted(EDIT_EXAMPLES) == edits


@pytest.mark.parametrize("name", EDIT_EXAMPLES)
def test_every_edit_can_be_undone_and_redone_to_the_identical_structure(ethanol, name):
    s, before = edited(ethanol, name)
    assert s.run(EDIT_EXAMPLES[name]).ok
    after = active_structure(s.state)
    assert after != before
    s.run("undo")
    assert active_structure(s.state) is before
    s.run("redo")
    assert active_structure(s.state) is after


@pytest.mark.parametrize("name", EDIT_EXAMPLES)
def test_every_edit_creates_a_new_structure_that_records_its_parent(ethanol, name):
    s, before = edited(ethanol, name)
    s.run(EDIT_EXAMPLES[name])
    assert active_structure(s.state).parent_hash == before.content_hash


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


def test_a_chemistry_result_is_logged_with_its_hash_and_replay_stops_when_it_changes(water):
    s = Session(REGISTRY, scene_state([water]))
    s.run("clean")
    text = format_log(s.initial, s.log)
    assert text.splitlines()[-1] == (
        f"clean  # typed result {active_structure(s.state).content_hash}")
    changed = text.replace(active_structure(s.state).content_hash, "sha256:" + "0" * 64)
    with pytest.raises(ReplayError, match='line 1, "clean": the result is now sha256:'):
        replay_log(Session(REGISTRY, scene_state([water])), changed)


def test_every_edit_records_the_route_and_actor_that_made_it(water):
    s = Session(REGISTRY, scene_state([water]))
    s.run("charge 2", "script", route="cli", actor="agent-1")
    assert (s.log[0].route, s.log[0].actor) == ("cli", "agent-1")
```

Append to `tests/unit/test_api_editor.py`:

```python


def test_every_structure_in_the_state_carries_rdkits_chemistry_problems(api_env):
    sid = open_water(api_env)["session_id"]
    body = api_env.client.post(f"/api/v1/editor/sessions/{sid}/commands",
                               json={"line": "bond 2, 3"}, headers=api_env.auth()).json()
    problems = body["state"]["structures"][0]["chemistry_problems"]
    assert problems == [
        {"atoms": [1], "message": "atom 2 (H) has a valence of 2, more than H allows"},
        {"atoms": [2], "message": "atom 3 (H) has a valence of 2, more than H allows"}]
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_chemistry_commands.py tests/unit/editor/test_editor_invariants.py tests/unit/test_api_editor.py -q`
Expected: FAIL: the chemistry commands are unknown, and the state has no `chemistry_problems`.

- [ ] **Step 2: Write the commands and the full registry**

`src/qchem_workbench/editor/builtin/chemistry.py`:

```python
"""clean, addh, validate, pointgroup, symmetrize and replicate: the commands answered by RDKit
(chem/editing.py) and the symmetry code (chem/symmetry.py). An edit among them records its
resulting content hash in the log, and replay stops when a library update changes the answer."""

from ...chem import editing, symmetry
from ..commands import ArgSpec, CommandSpec, RunResult
from ..state import active_structure, with_structure
from .basic import atom_count


def _clean(state, values):
    [fixed] = values
    result = editing.clean(active_structure(state), fixed or ())
    note = "converged" if result.converged else "stopped after the step limit; run clean again"
    return RunResult(with_structure(state, result.structure), f"{result.force_field}: {note}")


def _addh(state, values):
    s = active_structure(state)
    added = editing.add_hydrogens(s)
    count = len(added.elements) - len(s.elements)
    return RunResult(with_structure(state, added, ()),
                     f"{count} hydrogen{'' if count == 1 else 's'} added")


def _validate(state, values):
    problems = editing.chemistry_problems(active_structure(state))
    if not problems:
        return RunResult(message="no problems found")
    return RunResult(message="\n".join(p.message for p in problems))


def _describe(pg: symmetry.PointGroup) -> str:
    return (f"point group {pg.name} (symmetry number {pg.symmetry_number}, tolerance "
            f"{pg.tolerance_bohr:g} bohr; atoms are within {pg.max_deviation_angstrom:.4f} Å of "
            "exact symmetry)")


def _pointgroup(state, values):
    [tolerance] = values
    return RunResult(message=_describe(symmetry.point_group(active_structure(state), tolerance)))


def _symmetrize(state, values):
    group, tolerance = values
    structure, pg = symmetry.symmetrize(active_structure(state), group, tolerance)
    return RunResult(with_structure(state, structure),
                     f"symmetrized to {pg.name} at a tolerance of {pg.tolerance_bohr:g} bohr; "
                     f"atoms moved by at most {pg.max_deviation_angstrom:.4f} Å")


def _replicate(state, values):
    group, atoms = values
    s = active_structure(state)
    built = symmetry.replicate(s, group, atoms)
    return RunResult(with_structure(state, built, ()),
                     f"{atom_count(len(built.elements) - len(s.elements))} added")


_TOLERANCE = ArgSpec("tolerance", "number",
                     "type a tolerance in bohr, or press Enter for the default of 0.01",
                     optional=True)

CHEMISTRY_COMMANDS = (
    CommandSpec("clean", ("cl", "minimize"), "edit",
                "Tidy the geometry with a fast force-field optimisation (MMFF94, or UFF).",
                "clean [<atoms to keep fixed>]", "clean index 1-3",
                (ArgSpec("fixed atoms", "atoms",
                         "type atoms to keep fixed, or press Enter for none", optional=True),),
                _clean, chemistry=True),
    CommandSpec("addh", ("h_add",), "edit", "Add hydrogens to fill each atom's usual valence.",
                "addh", "addh", (), _addh, chemistry=True),
    CommandSpec("validate", ("check",), "info",
                "Check valences, rings and charges of the structure with RDKit.", "validate",
                "validate", (), _validate),
    CommandSpec("pointgroup", ("pg",), "info",
                "Detect the point group within a tolerance in bohr, as the thermochemistry "
                "does.", "pointgroup [<tolerance in bohr>]", "pointgroup 0.05", (_TOLERANCE,),
                _pointgroup),
    CommandSpec("symmetrize", ("sym", "symmetrise"), "edit",
                "Move atoms onto exact symmetry: the detected point group, or a named one.",
                "symmetrize [<point group>][, <tolerance in bohr>]", "symmetrize Cs",
                (ArgSpec("point group", "text",
                         "type a point group, or press Enter to use the detected one",
                         optional=True), _TOLERANCE),
                _symmetrize, chemistry=True),
    CommandSpec("replicate", ("rep",), "edit",
                "Build a symmetric structure: add the images of atoms under a point group "
                "about the origin, with the principal axis along z.",
                "replicate <point group>, <atoms>", "replicate D3h, index 2",
                (ArgSpec("point group", "text", "type a point group, for example C3v"),
                 ArgSpec("atoms", "atoms", "pick the atoms to replicate",
                         selection_default=True)),
                _replicate, chemistry=True),
)
```

Replace `src/qchem_workbench/editor/vocabulary.py` with:

```python
"""The editor's command vocabulary: every command, in the order help lists them."""

from .builtin.atoms import ADD, BOND, CHARGE, ELEMENT, UNBOND
from .builtin.basic import DELETE, REDO, SELECT, UNDO, help_command
from .builtin.chemistry import CHEMISTRY_COMMANDS
from .builtin.fragment import FRAGMENT
from .builtin.geometry import ANGLE, DIHEDRAL, DISTANCE, MOVE, ROTATE
from .builtin.interface import interface_commands
from .builtin.scene import SCENE
from .builtin.view import VIEW_COMMANDS
from .commands import Registry

STRUCTURE_COMMANDS = (SELECT, DELETE, UNDO, REDO, ADD, ELEMENT, BOND, UNBOND, CHARGE, DISTANCE,
                      ANGLE, DIHEDRAL, ROTATE, MOVE, FRAGMENT, SCENE)


def default_registry() -> Registry:
    registry = Registry(STRUCTURE_COMMANDS + CHEMISTRY_COMMANDS)
    for spec in interface_commands(lambda: registry) + VIEW_COMMANDS:
        registry.add(spec)
    registry.add(help_command(lambda: registry))
    return registry
```

- [ ] **Step 3: Report the chemistry problems in every answer**

In `src/qchem_workbench/api/editor_models.py`, add this model before `StructureOut`:

```python
class ProblemOut(BaseModel):
    """What RDKit finds wrong with a structure (chem/editing.py); it never stops an edit."""

    atoms: list[int]  # 0-based
    message: str
```

and this field at the end of `StructureOut`, after `v1_issues`:

```python
    # What RDKit's valence and charge checks find (spec section 4: RDKit checks each edit).
    chemistry_problems: list[ProblemOut]
```

In `src/qchem_workbench/api/editor.py`, add `from ..chem.editing import chemistry_problems`, add `ProblemOut` to the import from `.editor_models`, and replace `structure_out` with:

```python
def structure_out(s: Structure) -> StructureOut:
    return StructureOut(name=s.name, elements=list(s.elements),
                        coordinates_angstrom=list(s.coordinates),
                        charge=s.charge, multiplicity=s.multiplicity,
                        bonds=[(b.a, b.b, b.order) for b in s.bonds], parent_hash=s.parent_hash,
                        content_hash=s.content_hash, electrons=s.electrons,
                        v1_issues=s.v1_issues(),
                        chemistry_problems=[ProblemOut(atoms=list(p.atoms), message=p.message)
                                            for p in chemistry_problems(s)])
```

- [ ] **Step 4: Regenerate the contract and both browser copies of its types**

Run:

```bash
python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json
cd web/app && npm run gen:api && npm test && cd ../editor && npm run gen:api && cd ../..
```

Expected: `StructureOut` gains `chemistry_problems` in `docs/api/openapi.json` and in both `schema.d.ts` files; the interface's tests pass.

- [ ] **Step 5: Run the tests**

Run: `python -m uv run --extra app pytest tests/unit/editor tests/unit/test_api_editor.py tests/unit/test_api.py tests/unit/test_cli_edit.py -q`
Expected: PASS (279 in `tests/unit/editor`, 18 in `test_api_editor.py`), including "a chemistry result is logged with its hash and replay stops when it changes".

- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/editor src/qchem_workbench/api docs/api/openapi.json web/app/src/api/schema.d.ts web/editor/src/api/schema.d.ts tests/unit/editor tests/unit/test_api_editor.py
git commit -m "Add clean, addh, validate, pointgroup, symmetrize and replicate, checked on replay, and report RDKit's chemistry problems in every answer"
```

---

### Task 7: The editor component with scenes, display commands and chemistry problems

**Files:**
- Modify: `web/editor/src/api/types.ts`, `web/editor/src/api/client.ts`, `web/editor/src/ui/MoleculeEditor.tsx`

**Interfaces:**
- Consumes: the actions of Task 3; `StructureOut.chemistry_problems` (Task 6); `MoleculeViewer.display`, `fit`, `center` and `turn` (Plan 5a).
- Produces: the status line's `data-testid="problems"`; `structure N of M` in the status line for a scene; `ProblemOut` in `types.ts`.

- [ ] **Step 1: Carry the new fields**

In `web/editor/src/api/types.ts`, add after the `ElementOut` line:

```ts
export type ProblemOut = Schemas["ProblemOut"];
```

In `web/editor/src/api/client.ts`, replace the body of `structureRecord` with:

```ts
  const { content_hash: _hash, electrons: _electrons, v1_issues: _issues, chemistry_problems: _problems, ...record } = s;
  return record;
```

- [ ] **Step 2: Replace the component**

Replace `web/editor/src/ui/MoleculeEditor.tsx` with:

```tsx
// The embeddable editor: the 3D view, the status line, the command output and the docked command
// line. The browser draws, picks atoms, previews drags and captures keys; every committed edit,
// typed line and hotkey goes to the workbench service as a command line (api/client.ts), and the
// service's answer carries the new state.
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { EditorApiError, structureRecord, type EditorClient } from "../api/client";
import type { ActionOut, CommandOut, EditorSessionIn, EditorStateOut, FeedbackOut, InputOut, PreviewOut, Source, StructureOut } from "../api/types";
import { drawingFrom, MoleculeViewer, type DisplayStyle, type Drawing, type Pick, type Vec3 } from "../view/viewer";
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
/** What show and hide turn on and off. */
type Shown = "labels" | "hydrogens" | "scene";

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
    const viewer = viewerRef.current;
    switch (action.name) {
      case "tool":
        setTool(args.tool as Tool);
        break;
      case "bind":
        keymap.bind(args.chord as string, args.line as string | null);
        break;
      case "keys":
        setShowKeys(true);
        break;
      case "fit":
        viewer?.fit(args.atoms as number[] | null);
        break;
      case "center":
        viewer?.center(args.atoms as number[]);
        break;
      case "turn":
        viewer?.turn(args.axis as "x" | "y" | "z", args.degrees as number);
        break;
      case "style":
        if (viewer) viewer.display.style = args.style as DisplayStyle;
        break;
      case "colour":
        // Colours are kept by atom index, so deleting atoms shifts them (a documented limit).
        for (const atom of args.atoms as number[]) {
          if (args.colour === null) viewer?.display.colours.delete(atom);
          else viewer?.display.colours.set(atom, args.colour as string);
        }
        break;
      case "shown":
        if (viewer) viewer.display[args.what as Shown] = args.shown as boolean;
        break;
    }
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
        {state && state.structures.length > 1 && <span>structure {state.active + 1} of {state.structures.length}</span>}
        {active && <span>{active.elements.length} atoms</span>}
        {active && <span>charge {active.charge}</span>}
        {active && <span>{active.electrons} electrons</span>}
        {state && <span>{state.selection.length} selected</span>}
        {focused !== null && active && <span data-testid="focused-atom">atom {focused + 1}: {active.elements[focused]}</span>}
        {active && active.v1_issues.length > 0 && <span className="qcw-issue">{active.v1_issues.join("; ")}</span>}
        {active && active.chemistry_problems.length > 0 && (
          <span className="qcw-issue" data-testid="problems">chemistry check: {active.chemistry_problems.map((p) => p.message).join("; ")}</span>
        )}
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

- [ ] **Step 3: Type-check and check by eye**

Run (in `web/editor`): `npm run typecheck && npm run demo`
Expected: no type errors; the demo window opens on ethanol.

Check by eye in that window:

- `show labels` puts element-and-index labels on the atoms; `hide labels` removes them; `hide hydrogens` hides hydrogens and their bonds.
- `style stick`, `style sphere` and `style ball` change the drawing; `color cyan, elem C` colours the carbons, and `color element, all` restores them.
- `turn y, 90` turns the view; `zoom elem O` fills the view with the oxygen; `view` fits the whole structure again.
- Water, then `clean`, shows `MMFF94: converged` and moves the atoms; `pointgroup` reports `point group C2v`; `bond 2, 3` shows a chemistry check in the status line, and `undo` clears it.
- `scene duplicate` shows `structure 2 of 2` and the first structure dimmed; `hide scene` hides it; `scene switch, 1` returns.
- Opening an SD file with two records shows `structure 1 of 2`.

- [ ] **Step 4: Run the browser test**

Run (in `web/editor`): `npm run e2e`
Expected: `1 passed` (Plan 5a's keyboard-only test still passes).

- [ ] **Step 5: Commit**

```bash
git add web/editor/src/api/types.ts web/editor/src/api/client.ts web/editor/src/ui/MoleculeEditor.tsx
git commit -m "Show scenes and RDKit's chemistry problems in the editor, and carry out the display and view commands in its viewer"
```

---

### Task 8: The public interface, the keyboard invariant for every command, and close-out

**Files:**
- Create: `web/editor/src/index.ts`
- Modify: `web/editor/package.json`, `tests/unit/editor/test_editor_invariants.py`, `docs/decisions.md`, `docs/superpowers/plans/2026-11-23-roadmap.md`, `README.md`

**Interfaces:**
- Consumes: everything above.
- Produces: the package entry `@qcw/editor` (`web/editor/src/index.ts`): `MoleculeEditor`, `MoleculeEditorProps`, `EditorClient`, `EditorApiError`, `structureRecord`, `Timing`, `Transport`, the API type names, `Keymap`, `DEFAULT_BINDINGS`.

- [ ] **Step 1: Write the keyboard invariant for every command**

In `tests/unit/editor/test_editor_invariants.py`, add `from qchem_workbench.editor.commandline import CommandLine` to the imports and this test before `test_every_edit_records_the_route_and_actor_that_made_it`:

```python
@pytest.mark.parametrize("spec", default_registry().all(), ids=lambda spec: spec.name)
def test_every_editor_operation_can_be_entered_on_the_windows_command_line(ethanol, spec):
    """The window's command line takes every command, and the keyboard reaches the command line
    (e2e/editor.spec.ts), so every editor operation can be completed from the keyboard alone."""
    line = CommandLine(Session(REGISTRY, scene_state([ethanol, ethanol])))
    reply = line.submit(spec.example, route="interface")
    assert reply.command is None and reply.feedback[0].kind == "echo", reply.feedback
```

Run: `python -m uv run --extra app pytest tests/unit/editor/test_editor_invariants.py -q`
Expected: PASS (74 passed): each of the 34 commands' examples reaches the session from the window's command line, whether the command then succeeds or answers with its own reason (for example `undo` with "nothing to undo").

- [ ] **Step 2: Write the public interface**

`web/editor/src/index.ts`:

```ts
// The editor package's public interface, which the interface (Plan 4b) imports as "@qcw/editor".
// The host gives the editor an EditorClient built on its own authenticated fetch, and mounts
// MoleculeEditor in any element with a height; the editor fills it.
export { MoleculeEditor, type MoleculeEditorProps } from "./ui/MoleculeEditor";
export { EditorApiError, EditorClient, structureRecord, type Timing, type Transport } from "./api/client";
export type {
  ActionOut,
  CommandOut,
  EditorSessionIn,
  EditorStateOut,
  ExportOut,
  InputOut,
  ProblemOut,
  ReplayOut,
  Source,
  StructureIn,
  StructureOut,
  VocabularyOut,
} from "./api/types";
export { DEFAULT_BINDINGS, Keymap } from "./ui/keymap";
```

In `web/editor/package.json`, add after `"type": "module",`:

```json
  "exports": {
    ".": "./src/index.ts"
  },
```

Run (in `web/editor`): `npm run typecheck`
Expected: no output.

- [ ] **Step 3: Record the remaining decisions**

Add to `docs/decisions.md`:

```markdown
## 3D editor fragments, scenes, display commands and embedding

Decided 2026-11-24 by the project lead, for Plan 5b, and revised 2026-11-25 when the command language moved to the service.

- **Fragments** (provisional until the chemist collaborator reviews them): methyl, trifluoromethyl, hydroxyl, amino, phenyl (Kekulé bonds), carboxylic acid and nitrile, built with idealised geometry: tetrahedral angles of 109.47° with C-H 1.09 Å, C-F 1.35 Å and N-H 1.01 Å; O-H 0.96 Å at 108.5° from the attaching bond; a regular hexagon with C-C 1.39 Å and C-H 1.08 Å; C=O 1.21 Å and C-O 1.34 Å at 120°; and C≡N 1.16 Å. These are typical textbook bond lengths and angles, not optimised values, and the force-field clean-up refines them. Placing a fragment on a picked hydrogen replaces it, as PyMOL's `fuse` does ([PyMOL command reference](https://pymol.org/pymol-command-ref.html)).
- **Scenes:** a list of structures with one active; the viewer draws the others dimmed, which `hide scene` turns off. `scene switch` is logged and is not an undo step, as a selection is. An SD file with several records opens as a scene.
- **Display commands:** `view`, `zoom`, `center`, `turn`, `style`, `color`, `show` and `hide` are window commands. The service parses them and resolves their selections, and the browser's viewer carries out the action it returns; they are neither undo steps nor structure-log lines, because the log replays the structure and PyMOL's own `undo` covers conformations only. Command names follow PyMOL (`zoom`, `center`, `orient`, `color`, `show`, `hide`) and ChimeraX (`view`, `turn`, `style`). Colours set with `color` are kept by atom index in the browser, so deleting atoms shifts them, and display settings last until the editor closes.
- **Embedding:** the interface imports `@qcw/editor` from the workspace (`web/editor/src/index.ts`) and gives `MoleculeEditor` an `EditorClient` built on its own authenticated fetch, so the editor never reads the browser session's key. The editor fills the element it is mounted in. The host saves an edited structure and its log from `GET /api/v1/editor/sessions/{id}/export`.
- **Keyboard-only use:** every command is entered through the window's command line, so `tests/unit/editor/test_editor_invariants.py` enters every command's example there, and Plan 5a's browser test shows that the keyboard alone reaches the command line and picks atoms for its prompts.
```

In `docs/superpowers/plans/2026-11-23-roadmap.md`, change row 5's "Depends on" cell from `4` to `1, 2 (the service runs the command language) and 4a (the web workspace)`, and add this line under the table: "Plan 5 is split into 5a (the command language on the service, `qcw edit` and the browser editor) and 5b (chemistry, scenes, display commands and embedding). The editor's command language is implemented once, in Python, on the service (the project lead, 2026-11-25)."

- [ ] **Step 4: Update the README**

In `README.md`'s section "The 3D molecule editor", add this paragraph after the first one, on one line:

```markdown
The editor's chemistry commands run on the service with RDKit and the runner's symmetry search: `clean` (MMFF94, or UFF), `addh`, `validate`, `pointgroup`, `symmetrize` and `replicate`, alongside `fragment` and `scene`. The status line shows RDKit's chemistry checks after every command, and `qcw edit commands` lists every command.
```

- [ ] **Step 5: Run everything**

Run:

```bash
python -m uv run --extra app pytest tests/unit tests/invariants -q
python -m uv run ruff check src tests
bash scripts/engine-tests.sh tests/engine/test_editor_point_groups.py
cd web && npm run check-licences && cd editor && npm run gen:api && git diff --exit-code src/api/schema.d.ts && npm run typecheck && npm run e2e; cd ../..
```

Expected: every Python test passes (313 in `tests/unit/editor`, 18 in `test_api_editor.py`, 7 in `test_cli_edit.py`, and the invariants); `All checks passed!`; the engine test passes (10); the licence check ends with `0 problems`; the generated types match the contract; no type errors; `1 passed` from Playwright.

- [ ] **Step 6: Commit**

```bash
git add web/editor/src/index.ts web/editor/package.json tests/unit/editor/test_editor_invariants.py docs/decisions.md docs/superpowers/plans/2026-11-23-roadmap.md README.md
git commit -m "Export the editor as @qcw/editor, check that every command can be entered from the keyboard, and record the fragment, scene, display and embedding decisions"
```

---

## Self-review notes

**Spec coverage for plan 5b.**

| Spec requirement | Task |
|---|---|
| Attaching common groups from a fragment list (section 4) | 1 |
| Scenes with several molecules (section 4) | 2, 7 |
| `show`, `hide`, `style`, `color`, `view`, `zoom`, `center`, `turn` (section 4, command vocabulary) | 3, 7 |
| A fast force-field clean-up; adding hydrogens (`clean`, `addh`) (section 4) | 4, 6 |
| RDKit on the server checks each edit's chemistry (section 4) | 4, 6 (every answer and `validate`), 7 (status line) |
| Symmetry tools: point group, symmetrise, build symmetric structures (section 4) | 5, 6 |
| `chem` holds clean-up, validation, point groups and symmetrisation (section 4, components) | 4, 5 |
| Every interface operation has a command-line equivalent through the editor's language (section 4, agents) | 6 (the commands run through `qcw edit` like every other) |
| Every 3D editor operation can be completed from the keyboard alone (section 7) | 8, with Plan 5a's browser test |
| Replaying a structure's command log reproduces the same structure (section 7) | 6 (chemistry results checked on replay) |

**Left to other plans:** embedding the editor in the interface, storing each structure's log with its provenance, and saving the researcher's hotkey changes (Plan 4b).

**Documented limits introduced here:** fragment geometries are idealised; the formal-charge rule covers common ions only, and the chemistry check reports a structure it cannot explain; per-atom colours are kept by atom index, so deleting atoms shifts them; display settings are not saved between sessions; the editor's point-group names are checked against PySCF's for the structures in `tests/editor_symmetry_cases.py`, and a group outside them is named by the classifier alone.
