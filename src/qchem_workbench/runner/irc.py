"""The intrinsic reaction coordinate from a saddle point in both directions (geomeTRIC 1.1.1
irc=True; Gonzalez and Schlegel, J. Phys. Chem. 1990, 94, 5523), and a full optimisation of each
end with the job's method.

geomeTRIC 1.1.1 runs the forward direction first. When it turns to the backward direction it
reverses the path it has kept (Optimizer.reset_irc: self.progress = self.progress[::-1]) and
appends the backward points, and it drops rejected steps from the path. So the path it returns,
and the path file it writes at each step, runs from the forward end through the saddle point to
the backward end, and `maxiter` counts each direction on its own (reset_irc sets Iteration to 0).
The IRC switches to a plain optimisation near each end, and those steps are part of the path.
"""

import contextlib
import os
import tempfile
import traceback
from collections.abc import Sequence

from ..chem.compare import bond_set, fragments
from ..core.calculation import ResolvedCalculation
from ..core.molecule import Molecule
from ..core.paths import cumulative_path
from ..core.progress import ProgressWriter
from ..core.result import Irc, IrcEnd, IrcPoint
from .engine import build_scf, run_scf
from .errors import CalculationFailed
from .geometric_call import run_geometric
from .hessian_file import write_hessian

END_NOT_CONVERGED = "The optimisation of this end did not converge."


@contextlib.contextmanager
def topology_built():
    """Build the molecule's topology right after geomeTRIC's get_molecule_engine returns it.

    With a custom engine (PySCF's), geomeTRIC 1.1.1 does not build the topology of the molecule
    get_molecule_engine returns, and the IRC check at geometric/optimize.py line 1291
    (`len(M.molecules)`) then fails with AttributeError: 'super' object has no attribute
    'molecules' (docs/evidence/2026-11-27-spectroscopy-ts-probe; the draft upstream report is in
    docs/evidence/2026-11-28-geometric-irc-report). The original function is restored on exit,
    also after an exception."""
    import geometric.optimize

    original = geometric.optimize.get_molecule_engine

    def patched(**kwargs):
        molecule, engine = original(**kwargs)
        molecule.build_topology()
        return molecule, engine

    geometric.optimize.get_molecule_engine = patched
    try:
        yield
    finally:
        geometric.optimize.get_molecule_engine = original


def parse_path_text(text: str) -> list[tuple[float, list]]:
    """(energy, coordinates in ångström) of each frame of geomeTRIC's path file, whose comment
    lines read "Iteration <n> Energy <E>"."""
    frames = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        count = int(lines[i].split()[0])
        comment = lines[i + 1].split()
        energy = float(comment[comment.index("Energy") + 1])
        coords = [[float(v) for v in line.split()[1:4]] for line in lines[i + 2:i + 2 + count]]
        frames.append((energy, coords))
        i += 2 + count
    return frames


def split_directions(frames: Sequence[tuple[float, list]], saddle_index: int):
    """The forward and backward points, each in order from the saddle point, of a path that runs
    from the forward end through the saddle point (at saddle_index) to the backward end."""
    forward = list(frames[saddle_index::-1])
    backward = list(frames[saddle_index:])
    return forward, backward


def saddle_index_of(frames: Sequence[tuple[float, list]], saddle_coords) -> int:
    """The index of the frame at the saddle point: the frame closest to its coordinates."""
    def distance(coords) -> float:
        return sum((a - b) ** 2 for row, ref in zip(coords, saddle_coords, strict=True)
                   for a, b in zip(row, ref, strict=True))

    return min(range(len(frames)), key=lambda i: distance(frames[i][1]))


def _points(direction: str, frames, masses) -> list[IrcPoint]:
    from pyscf.lib.param import BOHR  # ångström per bohr, as the engine converts

    bohr = [[[c / BOHR for c in row] for row in coords] for _e, coords in frames]
    lengths = cumulative_path(bohr, masses)
    return [IrcPoint(direction=direction, path_bohr_amu=s, energy_hartree=e,
                     coordinates_angstrom=tuple(tuple(row) for row in coords))
            for (e, coords), s in zip(frames, lengths, strict=True)]


def _optimise_end(direction: str, last: tuple[float, list], ts_molecule: Molecule,
                  calc: ResolvedCalculation, device: str) -> IrcEnd:
    """A full optimisation of the last IRC point with the job's method, and that end's
    fragments and bonds."""
    from .optimise import optimise

    start = ts_molecule.with_coordinates(last[1])
    optimised, energy, converged, problem = None, None, None, None
    try:
        optimised = optimise(start, calc, device)
        energy = run_scf(build_scf(optimised, calc, device))
        converged = True
    except CalculationFailed as exc:
        print(f"[qcw] the optimisation of the {direction} IRC end failed: {exc.message}")
        converged, problem = False, END_NOT_CONVERGED
    structure = optimised or start
    return IrcEnd(direction=direction, last_energy_hartree=last[0], optimised=optimised,
                  optimised_energy_hartree=energy, optimisation_converged=converged,
                  fragments=tuple(f.formula for f in fragments(structure.elements,
                                                               structure.coordinates_angstrom)),
                  bonds=tuple(sorted(bond_set(structure.elements,
                                              structure.coordinates_angstrom))),
                  problem=problem)


def _is_topology_crash(exc: Exception) -> bool:
    return isinstance(exc, AttributeError) and "'molecules'" in str(exc)


def run_irc(ts_molecule: Molecule, calc: ResolvedCalculation, device: str, hessian,
            progress: ProgressWriter | None, *, build_topology: bool = True) -> Irc:
    """Follow the IRC in both directions from the saddle point `ts_molecule`, whose
    (natm, natm, 3, 3) Hessian the frequency step computed, and optimise both ends. Problems
    with the IRC never fail the job: they are recorded in the block."""
    if progress is not None:
        progress.stage("irc")
    max_steps = calc.ts["irc_max_steps"].value
    mf = build_scf(ts_molecule, calc, device)
    masses = [float(m) for m in mf.mol.atom_mass_list()]
    evaluations = []

    def count(_envs: dict) -> None:
        evaluations.append(1)

    try:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "saddle.hess")
            write_hessian(path, hessian)
            with topology_built() if build_topology else contextlib.nullcontext():
                run = run_geometric(mf, irc=True, hessian=f"file:{path}", maxsteps=max_steps,
                                    callback=count, **calc.value("opt_convergence"))
    except Exception as exc:
        if not build_topology and _is_topology_crash(exc):
            raise
        traceback.print_exc()
        empty = IrcEnd(direction="forward", last_energy_hartree=0.0, optimised=None,
                       optimised_energy_hartree=None, optimisation_converged=None, fragments=(),
                       bonds=(), problem="The IRC did not run.")
        return Irc(points=(), ends=(empty, empty.model_copy(update={"direction": "backward"})),
                   evaluations=len(evaluations), topology_step=build_topology,
                   problem=f"The IRC stopped with {type(exc).__name__}: {exc}")
    if run.progress is not None:
        frames = [(float(e), [list(map(float, row)) for row in xyz])
                  for e, xyz in zip(run.progress.qm_energies, run.progress.xyzs, strict=True)]
    else:
        frames = parse_path_text(run.path_text or "")
    saddle = saddle_index_of(frames, ts_molecule.coordinates_angstrom)
    forward, backward = split_directions(frames, saddle)
    problem = None
    if not run.converged:
        problem = (f"The IRC stopped after {max_steps} steps in a direction before both "
                   "directions reached a minimum.")
    if progress is not None:
        progress.stage("irc_ends")
    ends = (_optimise_end("forward", forward[-1], ts_molecule, calc, device),
            _optimise_end("backward", backward[-1], ts_molecule, calc, device))
    points = _points("forward", forward, masses) + _points("backward", backward, masses)
    return Irc(points=tuple(points), ends=ends, evaluations=len(evaluations),
               topology_step=build_topology, problem=problem)
