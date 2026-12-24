"""clean, addh, validate, pointgroup, symmetrize and replicate: the commands answered by RDKit
(chem/editing.py) and the symmetry code (chem/symmetry.py). An edit among them records its
resulting content hash in the log, and replay stops when a library update changes the answer."""

import re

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
    if pg.name == "C1":
        return (f"point group C1 (symmetry number 1): no symmetry operation other than the "
                f"identity within {pg.tolerance_bohr:g} bohr; try a larger tolerance, for "
                "example pointgroup 0.05")
    return (f"point group {pg.name} (symmetry number {pg.symmetry_number}, tolerance "
            f"{pg.tolerance_bohr:g} bohr; atoms are within {pg.max_deviation_angstrom:.4f} Å of "
            "exact symmetry)")


def _pointgroup(state, values):
    [tolerance] = values
    return RunResult(message=_describe(symmetry.point_group(active_structure(state), tolerance)))


# A larger point group that contains each group, for symmetrize without a group to suggest
# (provisional, from the standard subgroup relations; docs/decisions.md, "Symmetry tools in
# the 3D editor"). The highest groups the editor names (Dnh for n of 4 or more, Oh, Ih, Dooh)
# have none.
_HIGHER = {"C1": "Cs", "Cs": "C2v", "Ci": "C2h", "D2h": "D4h", "D3h": "D6h", "Coov": "Dooh",
           "T": "Td", "Th": "Oh", "Td": "Oh", "O": "Oh", "I": "Ih"}


def higher_group(name: str) -> str | None:
    """A point group that contains the given one, in PySCF's spelling, or None."""
    if name in _HIGHER:
        return _HIGHER[name]
    match = re.fullmatch(r"([CDS])(\d+)([vhd]?)", name)
    if match is None:
        return None
    letter, n, kind = match.group(1), int(match.group(2)), match.group(3)
    if letter == "C" and kind == "":
        return f"C{n}v"
    if letter == "C" or (letter == "D" and kind == ""):
        return f"D{n}h"
    if letter == "D" and kind == "d":
        return f"D{2 * n}h"
    if letter == "S" and n % 2 == 0:
        return f"D{n // 2}d"
    return None


def _moved(angstrom: float) -> str:
    """A largest move for the message: four decimals, or two significant figures below 0.0001 Å,
    so a move from 6-decimal coordinates does not read as 0.0000 Å."""
    return f"{angstrom:.4f}" if angstrom >= 5e-5 or angstrom == 0 else f"{angstrom:.1e}"


def _symmetrize(state, values):
    group, tolerance = values
    before = active_structure(state)
    structure, pg = symmetry.symmetrize(before, group, tolerance)
    moved = (f"symmetrized to {pg.name} at a tolerance of {pg.tolerance_bohr:g} bohr; "
             f"atoms moved by at most {_moved(pg.max_deviation_angstrom)} Å")
    if group is not None:
        return RunResult(with_structure(state, structure), moved)
    # Without a group the structure takes the group it already has, so the answer names that
    # group and one to name for more symmetry. The symmetrised structure is always applied, as
    # in 0.1.0, so a 0.1.0 log that recorded its result hash still replays; the answer says
    # "already" only when the result has the same content (the content hash) as the structure.
    higher = higher_group(pg.name)
    hint = f"; name a higher group to try, for example symmetrize {higher}" if higher else ""
    if structure.content_hash == before.content_hash:
        return RunResult(message=f"already {pg.name}{hint}")
    return RunResult(with_structure(state, structure), moved + hint)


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


def _conformers(state, values):
    """conformers: the NMR sets' conformer search (chem/conformers.py) with its provisional
    defaults, each conformer added to the scene as a structure, lowest force-field energy
    first, with its relative energy in its name."""
    from dataclasses import replace

    from ...chem.conformers import ConformerSettings, search_conformers
    from ...core.errors import InputError
    from ..errors import CommandError
    from ..state import SceneEntry, check_scene_atoms
    from .scene import MAX_STRUCTURE_NAME_CHARS, _next_id

    [count] = values
    count = 20 if count is None else count
    if not 1 <= count <= 50:
        raise CommandError("conformers takes a count from 1 to 50")
    s = active_structure(state)
    if s.lattice is not None:
        raise CommandError("conformers works on molecules; this structure has a lattice")
    try:
        molecule = s.to_molecule()
        search = search_conformers(molecule, ConformerSettings(max_conformers=count))
    except (ValueError, InputError) as exc:
        raise CommandError(str(exc)) from None
    entries = state.entries
    base = s.name or "structure"
    for c in search.conformers:
        name = (f"{base} conformer {c.index}, +{c.relative_energy_kj_mol:.1f} kJ/mol "
                f"({search.force_field})")[:MAX_STRUCTURE_NAME_CHARS]
        added = s.derive(coordinates=c.molecule.coordinates_angstrom).renamed(name, chosen=True)
        entries = entries + (SceneEntry(_next_id(replace(state, entries=entries)), added),)
    check_scene_atoms(entries)
    first = len(state.entries)
    lines = [f"{len(search.conformers)} conformers added as structures {first + 1} to "
             f"{len(entries)}, lowest {search.force_field} energy first"]
    lines += list(search.warnings)
    return RunResult(replace(state, entries=entries, active=first, selection=(),
                             reaction_coordinate=None),
                     "\n".join(lines))


CONFORMERS = CommandSpec(
    "conformers", ("conf",), "edit",
    "Search conformers with RDKit (ETKDG and MMFF94) and add each to the scene, lowest energy "
    "first.", "conformers [<count>]", "conformers 10",
    (ArgSpec("count", "integer", "type how many conformers to keep at most, or press Enter "
             "for 20", optional=True),), _conformers, chemistry=True)
