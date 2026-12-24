"""protonate, qmregion, cluster and multiplicity: add hydrogens and protonation states to a
protein (chem/protonate.py), cut a quantum region from a protein or any structure, make an
active-site cluster model from it, and set the spin multiplicity (chem/qmregion.py)."""

from dataclasses import replace

from ...chem import protonate as protonation
from ...chem import qmregion
from ..commands import ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..selection import evaluate_selection
from ..state import SceneEntry, active_structure, check_scene_atoms, with_structure
from .scene import _next_id


def _system(state):
    return state.entries[state.active].system


def _protonate(state, values):
    [text] = values
    s = active_structure(state)
    words = (text or "").strip()
    if not words:
        ph, overrides = protonation.DEFAULT_PH, None
    else:
        try:
            ph, overrides = float(words), None
        except ValueError:
            ph = None
            selection, _, state_name = words.rpartition(",")
            state_name = state_name.strip().upper()
            if not selection.strip():
                raise CommandError("protonate takes a pH, or a residue and its state, for "
                                   "example protonate resi 57, HIE") from None
            atoms = evaluate_selection(selection, s, state.selection)
            a = s.annotations
            if not a.has_residues:
                raise CommandError("protonate needs residues") from None
            chosen = {a.residue_index[i] for i in atoms}
            if len(chosen) != 1:
                raise CommandError(f"the selection names {len(chosen)} residues; name one, for "
                                   "example resi 57 and chain A") from None
            residue = a.residues[chosen.pop()]
            base = protonation._BASE.get(residue.name)
            if base is None or state_name not in protonation.STATES[base]:
                choices = ", ".join(protonation.STATES.get(base or "", ())) or "none"
                raise CommandError(f"{residue.label()} has no state {state_name}; its states are "
                                   f"{choices}") from None
            overrides = {(residue.chain, residue.number, residue.insertion): state_name}
    result = protonation.protonate(s, ph, overrides)
    return RunResult(with_structure(state, result.structure, ()),
                     protonation.describe(result, ph))


def _qmregion(state, values):
    [atoms] = values
    s = active_structure(state)
    if atoms is None:
        current = s.annotations.group(qmregion.QM_GROUP)
        if not current:
            return RunResult(message="the structure has no quantum region; select one with "
                                     "qmregion <atoms>")
        return RunResult(message=qmregion.describe(qmregion.qm_region(s, current,
                                                                      _system(state))))
    region = qmregion.qm_region(s, atoms, _system(state))
    if region.problems:
        raise CommandError("\n".join(region.problems))
    structure = s.with_annotations(s.annotations.with_group(qmregion.QM_GROUP, region.atoms))
    return RunResult(with_structure(state, structure), qmregion.describe(region))


def _qmregion_kind(values) -> str:
    return "info" if values[0] is None else "edit"


def _cluster(state, values):
    s = active_structure(state)
    atoms = s.annotations.group(qmregion.QM_GROUP)
    if not atoms:
        raise CommandError("cluster needs a quantum region; select one with qmregion")
    region = qmregion.qm_region(s, atoms, _system(state))
    if region.problems:
        raise CommandError("\n".join(region.problems))
    model = qmregion.cluster_model(s, region)
    entries = state.entries + (SceneEntry(_next_id(state), model),)
    check_scene_atoms(entries)
    count = len(state.entries)
    message = (f"the active-site model, {len(model.elements)} atoms with charge {model.charge}, "
               f"is structure {count + 1}; its caps and their bonded atoms are the fixed group")
    if region.has_metal:
        message += "\n" + qmregion.METAL_NOTE
    return RunResult(replace(state, entries=entries, active=count, selection=()), message)


def _multiplicity(state, values):
    [value] = values
    if not 1 <= value <= 20:
        raise CommandError("the multiplicity is 1 to 20")
    s = active_structure(state)
    message = f"multiplicity {value}"
    if (s.electrons - (value - 1)) % 2:
        message += (f"; {s.electrons} electrons cannot have it, so change the charge or the "
                    "multiplicity")
    return RunResult(with_structure(state, s.derive(multiplicity=value)), message)


BIOCHEM_COMMANDS = (
    CommandSpec("protonate", ("prot",), "edit",
                "Add every hydrogen to the protein with PDB2PQR and choose each titratable "
                "residue's state from PROPKA at a pH (7.0 when none is given), or set one "
                "residue's state by hand.",
                "protonate [<pH>] or protonate <residue>, <state>", "protonate resi 57, HIE",
                (ArgSpec("pH or residue", "text", "type a pH, or a residue and its state, or "
                         "press Enter for pH 7.0", optional=True),),
                _protonate, chemistry=True),
    CommandSpec("qmregion", ("qm",), "edit",
                "Make atoms the quantum region (the qm group) and list its boundary bonds, caps, "
                "charge and electrons; without atoms, describe the current one.",
                "qmregion [<atoms>]", "qmregion byres within 4 of resn HEM",
                (ArgSpec("atoms", "atoms", "pick atoms or type a selection, or press Enter to "
                         "describe the current quantum region", optional=True),),
                _qmregion, kind_for=_qmregion_kind),
    CommandSpec("cluster", ("clu",), "edit",
                "Add the quantum region with hydrogen caps to the scene as an active-site model, "
                "with the caps and their bonded atoms in the fixed group.", "cluster", "cluster",
                (), _cluster),
    CommandSpec("multiplicity", ("mult", "spin"), "edit",
                "Set the spin multiplicity of the structure (1 singlet, 2 doublet, 3 triplet).",
                "multiplicity <integer>", "multiplicity 3",
                (ArgSpec("multiplicity", "integer", "type the multiplicity, for example 2"),),
                _multiplicity),
)
