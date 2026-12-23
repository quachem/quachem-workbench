"""cell, wrap, supercell, primitive, conventional, slab, spacegroup and kpoints: the commands for
crystals and surfaces (chem/crystal.py). images is a window command that draws the
neighbouring cells."""

import re

from ...chem import crystal
from ...core.cell import cell_parameters, lattice_from_parameters, reciprocal_lengths
from ...core.molecule import hill_formula
from ..commands import Action, ArgSpec, CommandSpec, RunResult
from ..errors import CommandError
from ..state import active_structure, with_structure
from .basic import atom_count

# Avogadro's constant times 1e-24 cm³ per Å³, for a density in g/cm³ from g/mol and Å³.
_AMU_PER_A3_TO_G_PER_CM3 = 1.66053906660


def _numbers(text: str, what: str) -> list[float]:
    try:
        return [float(x) for x in re.split(r"[,\s]+", text.strip()) if x]
    except ValueError:
        raise CommandError(f"{what} takes numbers, not {text.strip()!r}") from None


def describe_cell(s) -> str:
    from rdkit import Chem

    p = cell_parameters(s.lattice)
    table = Chem.GetPeriodicTable()
    mass = sum(table.GetAtomicWeight(e) for e in s.elements)
    density = mass * _AMU_PER_A3_TO_G_PER_CM3 / p.volume
    periodic = "".join("abc"[k] for k in range(3) if s.pbc[k])
    lines = [f"a {p.a:.4f} Å, b {p.b:.4f} Å, c {p.c:.4f} Å; alpha {p.alpha:.3f}°, "
             f"beta {p.beta:.3f}°, gamma {p.gamma:.3f}°",
             f"volume {p.volume:.3f} Å³, density {density:.4f} g/cm³, "
             f"{hill_formula(s.elements) or 'no atoms'} per cell, periodic along {periodic}"]
    if all(s.pbc) and s.elements:
        try:
            group = crystal.space_group(s)
            lines.append(f"space group {group.symbol} ({group.number}) at a tolerance of "
                         f"{group.tolerance_angstrom:g} Å")
        except Exception as exc:  # noqa: BLE001 - the description still helps without it
            lines.append(f"no space group: {exc}")
    return "\n".join(lines)


def _cell(state, values):
    [text] = values
    s = active_structure(state)
    if text is None or not text.strip():
        if s.lattice is None:
            return RunResult(message="the structure has no lattice; set one with cell a, b, c, "
                                     "alpha, beta, gamma")
        return RunResult(message=describe_cell(s))
    words = text.strip().lower()
    if words == "none":
        return RunResult(with_structure(state, crystal.remove_cell(s)),
                         "the lattice is removed; the structure is a molecule")
    scale = False
    parts = [x.strip() for x in text.split(",")] if "," in text else text.split()
    if parts and parts[-1].lower() == "scale":
        scale, parts = True, parts[:-1]
    values6 = _numbers(" ".join(parts), "cell")
    if len(values6) != 6:
        raise CommandError("cell takes a, b, c in Å and alpha, beta, gamma in degrees, then "
                           "scale to keep the atoms' fractional coordinates; or none")
    try:
        lattice = lattice_from_parameters(*values6)
    except ValueError as exc:
        raise CommandError(str(exc)) from None
    structure = crystal.set_cell(s, lattice, scale and s.lattice is not None)
    how = "atoms scaled with the cell" if scale and s.lattice is not None else \
        "atoms kept in place"
    return RunResult(with_structure(state, structure), f"lattice set; {how}")


def _cell_kind(values) -> str:
    return "info" if values[0] is None or not values[0].strip() else "edit"


def _wrap(state, values):
    return RunResult(with_structure(state, crystal.wrap(active_structure(state))),
                     "atoms wrapped into the cell")


def _supercell(state, values):
    [text] = values
    numbers = _numbers(text, "supercell")
    if len(numbers) not in (3, 9) or any(n != int(n) for n in numbers):
        raise CommandError("supercell takes three whole repeats, such as 2 2 1, or nine whole "
                           "numbers for a matrix, row by row")
    spec = [int(n) for n in numbers]
    if len(spec) == 9:
        spec = [spec[0:3], spec[3:6], spec[6:9]]
    s = active_structure(state)
    built = crystal.supercell(s, spec)
    return RunResult(with_structure(state, built, ()),
                     f"supercell of {atom_count(len(built.elements))}")


def _standard(primitive: bool):
    def run(state, values):
        s = active_structure(state)
        built = crystal.standard_cell(s, primitive)
        which = "primitive" if primitive else "conventional"
        return RunResult(with_structure(state, built, ()),
                         f"{which} cell of {atom_count(len(built.elements))}")
    return run


_SLAB = re.compile(r"^\s*(-?\d+)[\s,]+(-?\d+)[\s,]+(-?\d+)\s*(?:,\s*layers\s+(\d+))?\s*"
                   r"(?:,\s*vacuum\s+([0-9.]+))?\s*$", re.IGNORECASE)


def _slab(state, values):
    [text] = values
    match = _SLAB.match(text)
    if match is None:
        raise CommandError("slab takes Miller indices, then layers and vacuum, for example "
                           "slab 1 1 1, layers 4, vacuum 15")
    h, k, l = (int(match.group(i)) for i in (1, 2, 3))  # noqa: E741
    layers = int(match.group(4) or 4)
    vacuum = float(match.group(5) or 15.0)
    s = active_structure(state)
    built = crystal.slab(s, (h, k, l), layers, vacuum)
    return RunResult(with_structure(state, built, ()),
                     f"slab ({h} {k} {l}) of {layers} layers, {atom_count(len(built.elements))}, "
                     f"surface cell {crystal.surface_area(built):.3f} Å², {vacuum:g} Å of vacuum")


def _spacegroup(state, values):
    [tolerance] = values
    group = crystal.space_group(active_structure(state),
                                crystal.SYMPREC_ANGSTROM if tolerance is None else tolerance)
    return RunResult(message=f"space group {group.symbol} ({group.number}) at a tolerance of "
                             f"{group.tolerance_angstrom:g} Å")


def _kpoints(state, values):
    [spacing] = values
    s = active_structure(state)
    mesh = crystal.kpoint_mesh(s, spacing)
    lengths = reciprocal_lengths(s.lattice)
    return RunResult(message=(f"reciprocal lengths {lengths[0]:.4f}, {lengths[1]:.4f}, "
                              f"{lengths[2]:.4f} 1/Å (2π included); a spacing of {spacing:g} "
                              f"1/Å gives a {mesh[0]}×{mesh[1]}×{mesh[2]} Monkhorst-Pack mesh"))


def _images(state, values):
    [text] = values
    numbers = _numbers(text or "0 0 0", "images")
    if len(numbers) != 3 or any(n != int(n) or not 0 <= n <= 3 for n in numbers):
        raise CommandError("images takes three whole numbers from 0 to 3, such as 1 1 0")
    na, nb, nc = (int(n) for n in numbers)
    return RunResult(message=f"drawing {na} {nb} {nc} neighbouring cells each way",
                     action=Action("images", {"counts": [na, nb, nc]}))


_TEXT = "text"

CRYSTAL_COMMANDS = (
    CommandSpec("cell", ("lattice",), "edit",
                "Show the lattice, set it from a, b, c, alpha, beta and gamma (add scale to "
                "keep fractional coordinates), or remove it with none.",
                "cell [<a>, <b>, <c>, <alpha>, <beta>, <gamma>[, scale] or none]",
                "cell 5.43, 5.43, 5.43, 90, 90, 90",
                (ArgSpec("lattice", _TEXT, "type a, b, c, alpha, beta, gamma, or none, or press "
                         "Enter to show the lattice", optional=True),),
                _cell, kind_for=_cell_kind),
    CommandSpec("wrap", ("wr",), "edit", "Move every atom into the cell along the periodic "
                "directions.", "wrap", "wrap", (), _wrap),
    CommandSpec("supercell", ("super",), "edit",
                "Repeat the cell: three repeats such as 2 2 1, or a 3x3 integer matrix.",
                "supercell <na nb nc> or supercell <9 integers>", "supercell 2 2 1",
                (ArgSpec("repeats", _TEXT, "type the repeats along a, b and c"),), _supercell),
    CommandSpec("primitive", ("prim",), "edit",
                "Replace the cell with spglib's standard primitive cell.", "primitive",
                "primitive", (), _standard(True), chemistry=True),
    CommandSpec("conventional", ("conv",), "edit",
                "Replace the cell with spglib's standard conventional cell.", "conventional",
                "conventional", (), _standard(False), chemistry=True),
    CommandSpec("slab", ("surface",), "edit",
                "Cut a slab along Miller indices of the conventional cell, with a number of "
                "layers and Å of vacuum between the slab and its next image.",
                "slab <h k l>[, layers <n>][, vacuum <Å>]", "slab 1 1 1, layers 4, vacuum 15",
                (ArgSpec("miller", _TEXT, "type h k l, then layers and vacuum"),), _slab,
                chemistry=True),
    CommandSpec("spacegroup", ("sg",), "info",
                "Find the space group with spglib within a tolerance in Å.",
                "spacegroup [<tolerance in Å>]", "spacegroup 0.01",
                (ArgSpec("tolerance", "number", "type a tolerance in Å, or press Enter for "
                         "0.001", optional=True),), _spacegroup),
    CommandSpec("kpoints", ("kp",), "info",
                "Show the reciprocal lengths and the Monkhorst-Pack mesh a k-point spacing "
                "gives.", "kpoints <spacing in 1/Å>", "kpoints 0.2",
                (ArgSpec("spacing", "number", "type a k-point spacing in 1/Å, 2π included"),),
                _kpoints),
    CommandSpec("images", ("img",), "interface",
                "Draw the neighbouring periodic images dimmed: how many cells each way along "
                "a, b and c.", "images <na nb nc>", "images 1 1 1",
                (ArgSpec("counts", _TEXT, "type three numbers from 0 to 3", optional=True),),
                _images),
)
