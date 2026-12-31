"""protonate, qmregion, cluster and multiplicity: add hydrogens and protonation states to a
protein (chem/protonate.py), cut a quantum region from a protein or any structure, make an
active-site cluster model from it, and set the spin multiplicity (chem/qmregion.py)."""

from dataclasses import replace

from ...chem import ligand as ligands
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


def _residue_ranges(numbers) -> str:
    """Residue numbers as the selection language writes them: 5-8+11."""
    parts: list[list[int]] = []
    for n in sorted(set(numbers)):
        if parts and n == parts[-1][1] + 1:
            parts[-1][1] = n
        else:
            parts.append([n, n])
    return "+".join(f"{a}-{b}" if b > a else f"{a}" for a, b in parts)


def _side_chain_command(state, s, atoms) -> str | None:
    """The qmregion command that takes the side chains of the selected protein residues and the
    whole of every other selected residue, when that region has no problem; None otherwise. A
    proline's side chain is bonded to the backbone nitrogen, so prolines are left out."""
    a = s.annotations
    if not a.has_residues:
        return None
    protein = set(evaluate_selection("protein", s, ()))
    chains: dict[tuple[str, bool], set[int]] = {}
    for i in atoms:
        residue = a.residues[a.residue_index[i]]
        if residue.insertion or not residue.chain.isalnum():
            return None  # the selection language names residues by number and chain
        if residue.name != "PRO":
            chains.setdefault((residue.chain, i in protein), set()).add(residue.number)
    terms = [f"(resi {_residue_ranges(numbers)} and chain {chain}"
             f"{' and sidechain' if in_protein else ''})"
             for (chain, in_protein), numbers in chains.items()]
    if not terms:
        return None
    selection = " or ".join(terms) if len(terms) > 1 else terms[0][1:-1]
    try:
        chosen = evaluate_selection(selection, s, ())
        clean = bool(chosen) and not qmregion.qm_region(s, chosen, _system(state)).problems
    except CommandError:
        return None
    return f"qmregion {selection}" if clean else None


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
        instead = _side_chain_command(state, s, atoms)
        raise CommandError("\n".join(region.problems) + (
            f"\nThe side chains of these residues, and any whole ligands, work: type {instead}"
            if instead else ""))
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
               f"is structure {count + 1}; its caps and their bonded atoms are the fixed group. "
               "Jobs do not hold that group still yet, so an optimisation moves every atom")
    if region.has_metal:
        message += "\n" + qmregion.METAL_NOTE
    return RunResult(replace(state, entries=entries, active=count, selection=(),
                             reaction_coordinate=None),
                     message)


def _ligand(state, values):
    [smiles] = values
    s = active_structure(state)
    placement = ligands.add_ligand(s, smiles, tuple(state.selection))
    where = "near the selection" if state.selection else "beside the structure"
    contacts = ligands.describe_contacts(placement.structure, placement.contacts)
    message = (f"added {smiles.strip()} as {len(placement.atoms)} atoms {where}, in the group "
               f"{placement.group}; {contacts}")
    return RunResult(with_structure(state, placement.structure, placement.atoms), message)


def _clashes(state, values):
    [atoms] = values
    s = active_structure(state)
    if atoms is None:
        groups = [n for n, _ in s.annotations.groups if n.lower().startswith("ligand")]
        atoms = list(state.selection) or list(s.annotations.group(groups[-1]) if groups else [])
    if not atoms:
        raise CommandError("clashes needs atoms: select some, or name them, for example "
                           "clashes ligand")
    return RunResult(message=ligands.describe_contacts(s, ligands.close_contacts(s, atoms)))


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
    CommandSpec("ligand", ("lig",), "edit",
                "Add a molecule from SMILES near the selection, where it has the fewest close "
                "contacts, as the group ligand; then move it with move ligand or a drag.",
                "ligand <SMILES>", "ligand c1ccccc1O",
                (ArgSpec("SMILES", "text", "type the ligand's SMILES string"),),
                _ligand, chemistry=True),
    CommandSpec("clashes", ("contacts",), "info",
                "List close contacts between atoms (the selection, or the newest ligand) and the "
                "rest of the structure.", "clashes [<atoms>]", "clashes ligand",
                (ArgSpec("atoms", "atoms", "type a selection, or press Enter for the selection "
                         "or the newest ligand", optional=True),), _clashes),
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
                "qmregion [<atoms>]", "qmregion resi 57 and sidechain",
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
