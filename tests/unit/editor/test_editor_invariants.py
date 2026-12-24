"""The 3D editor's guarantees, one test each, named in plain English (spec section 7)."""

import pytest

from qchem_workbench.editor.commandline import CommandLine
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
    "group": "group hydroxyl, elem O",
    "cell": "cell 10, 10, 10, 90, 90, 90",
    "wrap": "wrap",
    "supercell": "supercell 1 1 2",
    "primitive": "primitive",
    "conventional": "conventional",
    "slab": "slab 0 0 1, layers 1, vacuum 5",
    "qmregion": "qmregion index 1 or (neighbor index 1 and hydrogens)",
    "cluster": "cluster",
    "multiplicity": "multiplicity 3",
    "protonate": "protonate",
    "conformers": "conformers 3",
    "ligand": "ligand O",
    "pivot": "pivot index 1-3, y, 30",
}
# Commands whose example needs a protein: they run on tests/fixtures/structures/hdk.pdb.
NEEDS_PROTEIN = {"protonate"}
_BOX = "cell 10, 11, 12, 90, 90, 90"
SETUP = {"addh": ["delete 9"],  # ethanol has every hydrogen; this one takes the hydroxyl's
         "symmetrize": ["move 4, 0 0 0.003"],  # ethanol is exactly Cs; this takes it off the plane
         "wrap": [_BOX], "supercell": [_BOX], "primitive": [_BOX], "conventional": [_BOX],
         "slab": [_BOX], "cluster": ["qmregion index 1 or (neighbor index 1 and hydrogens)"]}


def edited(ethanol, name: str) -> tuple[Session, object]:
    """A session after the example's setup, and the active structure before the example."""
    if name in NEEDS_PROTEIN:
        from pathlib import Path

        from qchem_workbench.structio.pdb import read_pdb

        fixture = Path(__file__).parents[2] / "fixtures" / "structures" / "hdk.pdb"
        ethanol = read_pdb(fixture.read_text(encoding="utf-8")).structures[0]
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
    assert text.splitlines()[-2] == (
        f"clean  # typed result {active_structure(s.state).content_hash}")
    changed = text.replace(active_structure(s.state).content_hash, "sha256:" + "0" * 64)
    with pytest.raises(ReplayError, match='line 1, "clean": the result is now sha256:'):
        replay_log(Session(REGISTRY, scene_state([water])), changed)


@pytest.mark.parametrize("spec", default_registry().all(), ids=lambda spec: spec.name)
def test_every_editor_operation_can_be_entered_on_the_windows_command_line(ethanol, spec):
    """The window's command line takes every command, and the keyboard reaches the command line
    (e2e/editor.spec.ts), so every editor operation can be completed from the keyboard alone."""
    line = CommandLine(Session(REGISTRY, scene_state([ethanol, ethanol])))
    reply = line.submit(spec.example, route="interface")
    assert reply.command is None and reply.feedback[0].kind == "echo", reply.feedback


def test_every_edit_records_the_route_and_actor_that_made_it(water):
    s = Session(REGISTRY, scene_state([water]))
    s.run("charge 2", "script", route="cli", actor="agent-1")
    assert (s.log[0].route, s.log[0].actor) == ("cli", "agent-1")


BAD_NUMBERS = ["0", "-1", "1e300", "-1e300", "1e-300", "nan", "inf", "-inf", "1e9", "0.0000001",
               "99999999999999999999"]


def _numeric_lines(spec):
    """Every line that puts a bad number in each numeric argument of a command, with the other
    arguments taken from the command's example."""
    head, _, rest = spec.example.partition(" ")
    given = [a.strip() for a in rest.split(",")] if rest.strip() else []
    for k, arg in enumerate(spec.args):
        if arg.kind not in ("number", "integer", "vector"):
            continue
        base = given[:k] + ["Cs" if a.kind == "text" else "1" for a in spec.args[len(given[:k]):k]]
        for bad in BAD_NUMBERS:
            value = " ".join([bad] * 3) if arg.kind == "vector" else bad
            yield f"{head} {', '.join(base + [value] + given[k + 1:])}"


def test_every_numeric_argument_of_every_command_survives_zero_negative_huge_nan_and_inf(ethanol):
    import time

    lines = [line for spec in default_registry().all() for line in _numeric_lines(spec)]
    # scene's structure number is a text argument since scene name takes a name there, so its
    # bad numbers are added by hand.
    lines += [f"scene {action}, {bad}" for action in ("switch", "remove") for bad in BAD_NUMBERS]
    assert len(lines) == 198 and "symmetrize Cs, 0" in lines and "scene switch, nan" in lines
    for line in lines:
        s = Session(REGISTRY, scene_state([ethanol]))
        started = time.perf_counter()
        outcome = s.run(line)  # only an EditorError may leave a command, and run catches it
        assert time.perf_counter() - started < 10, line
        assert outcome.ok or outcome.error, line


def test_every_command_that_records_a_chemistry_result_counts_as_heavy_in_a_replay():
    from qchem_workbench.editor.log import CHEMISTRY_WEIGHT, HEAVY_COMMANDS

    assert {s.name for s in REGISTRY.all() if s.chemistry} <= HEAVY_COMMANDS
    assert CHEMISTRY_WEIGHT == 3600
