"""Relaxed scans: one constrained geomeTRIC optimisation per grid point.

Each point holds its coordinates at their target values with a geomeTRIC `$set` constraint and
optimises every other degree of freedom. Points are visited in serpentine order, each starting
from the optimised structure of the point before it (core/paths.py). A point that does not
converge keeps its last structure and energy and is marked as not converged, and the scan goes
on from that structure; a point whose SCF fails has no energy or structure, and the next point
starts from the last structure that has one (docs/decisions.md, "Transition-state searches").
"""

import os
import tempfile
from collections.abc import Sequence

from ..core.calculation import ResolvedCalculation
from ..core.molecule import Molecule
from ..core.paths import (
    measure,
    scan_guess_1d,
    scan_saddles_2d,
    scan_values,
    serpentine,
)
from ..core.progress import ProgressWriter
from ..core.result import OptimisationStep, Scan, ScanCoordinate, ScanPoint
from .engine import build_scf
from .errors import CalculationFailed
from .optimise import step_callback

NO_POINT_CONVERGED = "No point of the scan converged."


def scan_coordinates(scan_settings: dict) -> tuple[ScanCoordinate, ...]:
    """The scanned coordinates with their values, from the resolved [calculation.scan]."""
    out = []
    for c in scan_settings["coordinates"].value:
        out.append(ScanCoordinate(
            kind=c["kind"], atoms=tuple(c["atoms"]),
            values=scan_values(c["start"], c["stop"], c["points"], c["kind"]),
            unit="angstrom" if c["kind"] == "distance" else "degree"))
    return tuple(out)


def constraint_text(coordinates: Sequence[ScanCoordinate], targets: Sequence[float]) -> str:
    """geomeTRIC's `$set` block for one grid point, with 1-based atoms and four decimals."""
    lines = ["$set"]
    for c, target in zip(coordinates, targets, strict=True):
        lines.append(f"{c.kind} {' '.join(str(a) for a in c.atoms)} {target:.4f}")
    return "\n".join(lines) + "\n"


def _constrained_optimisation(molecule: Molecule, calc: ResolvedCalculation, device: str,
                              constraints: str, progress: ProgressWriter | None,
                              steps: list[OptimisationStep]):
    """(converged, last structure, last energy) of one constrained optimisation. The last
    energy is the energy of the last recorded step, at the structure geomeTRIC returns."""
    from pyscf.geomopt.geometric_solver import kernel as geometric_kernel

    mf = build_scf(molecule, calc, device)
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "constraints.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(constraints)
        converged, mol_eq = geometric_kernel(
            mf, assert_convergence=True, maxsteps=calc.value("opt_max_steps"),
            constraints=path,
            callback=(step_callback(progress, calc, steps, "scan") if progress is not None
                      else None),
            **calc.value("opt_convergence"))
    structure = molecule.with_coordinates(mol_eq.atom_coords(unit="Angstrom"))
    return bool(converged), structure


def _point_energy(structure: Molecule, calc: ResolvedCalculation, device: str) -> float:
    """The SCF energy at a point's final structure. geomeTRIC returns the structure of its last
    accepted step, and the callback's last energy can belong to a rejected trial step, so the
    point's energy is computed at the returned structure."""
    from .engine import run_scf

    return run_scf(build_scf(structure, calc, device))


def run_scan(molecule: Molecule, calc: ResolvedCalculation, device: str,
             progress: ProgressWriter | None) -> tuple[Scan, Molecule, float]:
    """The scan block, and the structure and energy the result reports: the guess point's, or
    the last point with a structure when the scan has no guess."""
    coordinates = scan_coordinates(calc.scan)
    shape = tuple(len(c.values) for c in coordinates)
    if progress is not None:
        progress.stage("scan")
    start = molecule
    points: list[ScanPoint] = []
    for index in serpentine(shape):
        targets = tuple(c.values[i] for c, i in zip(coordinates, index, strict=True))
        steps: list[OptimisationStep] = []
        try:
            converged, structure = _constrained_optimisation(
                start, calc, device, constraint_text(coordinates, targets), progress, steps)
            energy = _point_energy(structure, calc, device)
        except CalculationFailed:
            points.append(ScanPoint(grid_index=index, targets=targets, achieved=None,
                                    energy_hartree=None, converged=False, steps=len(steps),
                                    coordinates_angstrom=None))
            continue
        except RuntimeError as exc:
            # PySCF raises RuntimeError when an SCF along the path does not converge
            # (runner/optimise.py).
            if "not converged" not in str(exc):
                raise
            points.append(ScanPoint(grid_index=index, targets=targets, achieved=None,
                                    energy_hartree=None, converged=False, steps=len(steps),
                                    coordinates_angstrom=None))
            continue
        achieved = tuple(measure(c.kind, c.atoms, structure.coordinates_angstrom)
                         for c in coordinates)
        points.append(ScanPoint(grid_index=index, targets=targets, achieved=achieved,
                                energy_hartree=energy, converged=converged, steps=len(steps),
                                coordinates_angstrom=structure.coordinates_angstrom))
        start = structure
    if not any(p.converged for p in points):
        raise CalculationFailed(
            "scan_not_converged", NO_POINT_CONVERGED,
            suggestions=["Check the coordinate's atoms and range.", "Increase opt_max_steps."],
            partial_molecule=start if start is not molecule else None)
    guess, warning, saddles = _guesses(points, shape)
    scan = Scan(coordinates=coordinates, points=tuple(points), guess_point=guess,
                guess_warning=warning, saddle_points=saddles)
    chosen = points[guess] if guess is not None else next(
        p for p in reversed(points) if p.coordinates_angstrom is not None)
    structure = molecule.with_coordinates(chosen.coordinates_angstrom)
    return scan, structure, chosen.energy_hartree


def _guesses(points: Sequence[ScanPoint], shape: tuple[int, ...]):
    """(guess index, warning, saddle indices) into the points in visiting order. Only converged
    points take part."""
    by_grid = {p.grid_index: i for i, p in enumerate(points)}

    def energy(p: ScanPoint) -> float | None:
        return p.energy_hartree if p.converged else None

    if len(shape) == 1:
        energies = [energy(points[by_grid[(i,)]]) for i in range(shape[0])]
        index, warning = scan_guess_1d(energies)
        return (None if index is None else by_grid[(index,)]), warning, ()
    grid = [[energy(points[by_grid[(i, j)]]) for j in range(shape[1])] for i in range(shape[0])]
    saddles = tuple(by_grid[s] for s in scan_saddles_2d(grid))
    if saddles:
        return saddles[0], None, saddles
    return None, ("This two-coordinate scan has no saddle point inside its grid. Extend the "
                  "ranges, or scan one coordinate."), ()
