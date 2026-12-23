"""Files for a transition-state or scan job: the imaginary mode (or any mode) as a multi-frame
XYZ animation, the IRC path as CSV and XYZ, and a scan as CSV.

The animation's largest displacement, 0.3 Å, is a display choice (provisional). IRC energies
are relative to the saddle point, and scan energies to the lowest converged point, in kJ/mol
with HARTREE_TO_KJ_PER_MOL (core/units.py).
"""

import math
from collections.abc import Sequence

from .molecule import Molecule, format_xyz
from .result import Result
from .units import HARTREE_TO_KJ_PER_MOL

MODE_MAX_DISPLACEMENT_ANGSTROM = 0.3


class NoPath(ValueError):
    """The result has no IRC, scan or normal mode to export."""


def mode_frames(molecule: Molecule, mode: Sequence[Sequence[float]], frames: int = 20,
                max_displacement_angstrom: float = MODE_MAX_DISPLACEMENT_ANGSTROM,
                index: int = 0) -> str:
    """Frame k is the structure displaced by sin(2 pi k / frames) * s * mode, with s scaling the
    mode so that its largest atom displacement is max_displacement_angstrom."""
    largest = max(math.sqrt(sum(c * c for c in row)) for row in mode)
    if largest == 0:
        raise NoPath("this mode moves no atom")
    scale = max_displacement_angstrom / largest
    blocks = []
    for k in range(frames):
        amplitude = math.sin(2 * math.pi * k / frames) * scale
        coords = [tuple(c + amplitude * d for c, d in zip(row, disp, strict=True))
                  for row, disp in zip(molecule.coordinates_angstrom, mode, strict=True)]
        blocks.append(format_xyz(f"mode {index}, frame {k + 1} of {frames}", molecule.elements,
                                 coords, decimals=6))
    return "".join(blocks)


def _irc_rows(result: Result):
    """(direction, signed path, energy, coordinates) from the backward end to the forward end,
    the backward path with negative path lengths and the saddle point once, at 0."""
    irc = result.irc
    if irc is None or not irc.points:
        raise NoPath("this result has no IRC path")
    backward = [p for p in irc.points if p.direction == "backward"]
    forward = [p for p in irc.points if p.direction == "forward"]
    rows = [("backward", -p.path_bohr_amu + 0.0, p.energy_hartree, p.coordinates_angstrom)
            for p in reversed(backward)]
    rows += [("forward", p.path_bohr_amu, p.energy_hartree, p.coordinates_angstrom)
             for p in forward[1:] if forward]
    if not backward and forward:
        rows.insert(0, ("forward", 0.0, forward[0].energy_hartree,
                        forward[0].coordinates_angstrom))
    return rows


def irc_csv(result: Result) -> str:
    rows = _irc_rows(result)
    saddle = next(e for _d, s, e, _c in rows if s == 0)
    lines = ["direction,path_bohr_amu,energy_hartree,relative_kj_mol"]
    for direction, path, energy, _coords in rows:
        relative = (energy - saddle) * HARTREE_TO_KJ_PER_MOL
        lines.append(f"{direction},{path:.6f},{energy:.10f},{relative:.4f}")
    return "\n".join(lines) + "\n"


def irc_xyz(result: Result) -> str:
    elements = result.final_molecule.elements
    return "".join(format_xyz(f"{direction} path {path:.6f} bohr amu^1/2 energy {energy:.10f}",
                              elements, coords, decimals=6)
                   for direction, path, energy, coords in _irc_rows(result))


def _column(kind: str, atoms: Sequence[int]) -> str:
    unit = "angstrom" if kind == "distance" else "degree"
    return f"{kind}_{'_'.join(str(a) for a in atoms)}_{unit}"


def scan_csv(result: Result) -> str:
    scan = result.scan
    if scan is None:
        raise NoPath("this result has no scan")
    converged = [p.energy_hartree for p in scan.points if p.converged]
    lowest = min(converged) if converged else None
    header = [_column(c.kind, c.atoms) for c in scan.coordinates]
    lines = [",".join([*header, "energy_hartree", "relative_kj_mol", "converged"])]
    for point in sorted(scan.points, key=lambda p: p.grid_index):
        targets = [f"{t:.4f}" for t in point.targets]
        energy = "" if point.energy_hartree is None else f"{point.energy_hartree:.10f}"
        relative = ("" if point.energy_hartree is None or lowest is None
                    else f"{(point.energy_hartree - lowest) * HARTREE_TO_KJ_PER_MOL:.4f}")
        lines.append(",".join([*targets, energy, relative, str(point.converged).lower()]))
    return "\n".join(lines) + "\n"
