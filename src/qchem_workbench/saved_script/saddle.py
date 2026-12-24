"""Transition-state searches, the reaction path (IRC) and relaxed scans in a saved script, as
runner/ts.py, runner/irc.py and runner/scan.py run them."""

import math

from ..core.result import Irc, Result
from .agreement import ground_tolerances
from .ground import TO_NUMPY, write_final_structure, write_optimise
from .writer import Script, ScriptRefused, literal, setting

RUN_GEOMETRIC = '''
def run_geometric(atoms, hessian, steps, **options):
    """Run geomeTRIC from these atoms and this Hessian. PySCF's own interface would compute the
    Hessian again, so this calls geomeTRIC with PySCF's engine. It returns whether the run
    converged, the last atoms and geomeTRIC's path."""
    scanner = make_scf(atoms).nuc_grad_method().as_scanner()
    engine = geometric_solver.PySCFEngine(scanner)
    engine.mol = scanner.mol.copy()
    engine.assert_convergence = True
    if not os.path.exists(os.path.join(os.path.dirname(geometric.optimize.__file__), "log.ini")):
        options["logIni"] = os.path.join(os.path.dirname(geometric_solver.__file__), "log.ini")
    size, path = 3 * len(atoms), None
    with tempfile.TemporaryDirectory() as folder:
        hessian_file = os.path.join(folder, "start.hess")
        np.savetxt(hessian_file, hessian.transpose(0, 2, 1, 3).reshape(size, size))
        try:
            path = geometric.optimize.run_optimizer(
                customengine=engine, input=os.path.join(folder, "run"), maxiter=steps,
                hessian=f"file:{hessian_file}", **CONVERGENCE, **options)
        except GeomOptNotConvergedError:
            pass
    return path is not None, atoms_of(engine.mol), path
'''

FIND_SADDLE = '''
def find_saddle(atoms):
    """The saddle point near these atoms, from the analytic Hessian there."""
    for _ in range(1 + HESSIAN_RESTARTS):
        mf = make_scf(atoms)
        run_scf(mf)
        hessian = to_numpy(mf.Hessian().kernel())
        converged, atoms, _ = run_geometric(atoms, hessian, SEARCH_STEPS, transition=True)
        if converged:
            return atoms
    raise SystemExit("The transition-state search did not converge.")
'''

FOLLOW_IRC = '''
def follow_irc(atoms, hessian):
    """The reaction path (IRC) in both directions from the saddle point, from the forward end to
    the backward end."""
    # geomeTRIC 1.1.1 does not build the molecule's topology for PySCF's engine, and its IRC
    # stops without it (leeping/geomeTRIC issue 256), so it is built here.
    get_molecule_engine = geometric.optimize.get_molecule_engine

    def with_topology(**kwargs):
        molecule, engine = get_molecule_engine(**kwargs)
        molecule.build_topology()
        return molecule, engine

    geometric.optimize.get_molecule_engine = with_topology
    try:
        converged, _, path = run_geometric(atoms, hessian, IRC_STEPS, irc=True)
    finally:
        geometric.optimize.get_molecule_engine = get_molecule_engine
    if not converged:
        raise SystemExit("The IRC did not reach a minimum in both directions.")
    return path
'''


def write_search(script: Script, result: Result) -> None:
    """The search for the saddle point; `atoms` holds it afterwards."""
    settings, ts = result.provenance.settings, result.provenance.settings_ts
    script.stdlib |= {"import os", "import tempfile"}
    script.imports |= {"import geometric.optimize", "import numpy as np",
                       "from geometric.errors import GeomOptNotConvergedError"}
    script.helper("to_numpy", TO_NUMPY)
    write_optimise(script, settings)
    constants = [
        *setting(f"SEARCH_STEPS = {literal(settings['opt_max_steps'].value)}",
                 settings["opt_max_steps"], "most steps of one search", 0),
        *setting(f"HESSIAN_RESTARTS = {literal(ts['hessian_restarts'].value)}",
                 ts["hessian_restarts"], "new searches with a new Hessian after a failed one", 0)]
    script.helper("search_constants", "\n".join(constants))
    script.helper("run_geometric", RUN_GEOMETRIC)
    script.port("run_geometric is adapted from kernel in PySCF 2.15.1, "
                "pyscf/geomopt/geometric_solver.py (Apache-2.0, the PySCF developers).")
    script.helper("find_saddle", FIND_SADDLE)
    script.section("Transition-state search", "atoms = find_saddle(atoms)")


# Two ends whose interatomic distances all agree this closely (angstrom), such as mirror images,
# cannot be told apart by a distance.
_SAME_DISTANCE = 0.05


def _telling_distance(irc: Irc) -> tuple[int, int, float, float] | None:
    """The 0-based pair of atoms whose distance differs most between the last points of the
    job's path, with the distance at the forward and at the backward end; None when no distance
    tells the ends apart."""
    ends = [[p.coordinates_angstrom for p in irc.points if p.direction == direction][-1:]
            for direction in ("forward", "backward")]
    if not all(ends):
        return None
    (forward,), (backward,) = ends
    pairs = [(i, j, math.dist(forward[i], forward[j]), math.dist(backward[i], backward[j]))
             for i in range(len(forward)) for j in range(i + 1, len(forward))]
    widest = max(pairs, key=lambda p: abs(p[2] - p[3]))
    return widest if abs(widest[2] - widest[3]) > _SAME_DISTANCE else None


def _orientation(irc: Irc) -> str:
    """The lines that put the script's path in the direction of the job's. geomeTRIC starts along
    the imaginary mode, an eigenvector whose sign is arbitrary (geometric/optimize.py,
    IRC_step), so two runs can name the ends the other way round."""
    found = _telling_distance(irc)
    if found is None:
        return "\n".join([
            "# The sign of the imaginary mode is arbitrary, so the forward and backward ends can "
            "swap", "# between two runs. In this job no distance tells the two ends apart.",
            "points = list(zip(path.qm_energies, path.xyzs))"])
    i, j, forward, backward = found
    further = forward > backward
    return f'''
points = list(zip(path.qm_energies, path.xyzs))
# The sign of the imaginary mode is arbitrary, so geomeTRIC can name the two ends the other way
# round. In the job, atoms {i + 1} and {j + 1} were {forward:.3f} angstrom apart at the forward
# end and {backward:.3f} at the backward end, so the path is turned to match.
first, last = (np.linalg.norm(xyz[{i}] - xyz[{j}]) for _, xyz in (points[0], points[-1]))
if first {'<' if further else '>'} last:
    points.reverse()
'''.strip()


def write_irc(script: Script, result: Result) -> None:
    """The IRC from the frequency section's Hessian, and an optimisation of each end."""
    irc = result.irc
    if irc is None:
        script.note("The job did not follow the reaction path (IRC), so the script does not.")
        return
    if irc.problem is not None or any(e.problem or e.optimised is None for e in irc.ends):
        raise ScriptRefused("the reaction path (IRC) of this job did not finish, so a script "
                            "could not repeat its ends")
    steps = result.provenance.settings_ts["irc_max_steps"]
    script.helper("irc_constants", "\n".join(setting(
        f"IRC_STEPS = {literal(steps.value)}", steps, "most steps in each direction", 0)))
    script.helper("follow_irc", FOLLOW_IRC)
    script.section("Reaction path (IRC) and its two ends", f'''
path = follow_irc(atoms, hessian)
{_orientation(irc)}
elements = [element for element, _ in atoms]
irc_ends = {{}}
for direction, coordinates in (("forward", points[0][1]), ("backward", points[-1][1])):
    end = optimise([(e, tuple(xyz)) for e, xyz in zip(elements, coordinates.tolist())])
    irc_ends[direction] = run_scf(make_scf(end))
''')
    script.results += [
        "for direction, end_energy in irc_ends.items():",
        '    report(f"IRC {direction} end energy", end_energy, 10, "hartree")',
        'with open("irc-path.xyz", "w", encoding="utf-8") as xyz:',
        "    for point_energy, coordinates in points:",
        '        xyz.write(f"{len(elements)}\\nenergy {point_energy:.10f} hartree\\n")',
        "        for element, (x, y, z) in zip(elements, coordinates):",
        '            xyz.write(f"{element} {x:.10f} {y:.10f} {z:.10f}\\n")',
        'print("Reaction path: irc-path.xyz")']
    limits = ground_tolerances(result.provenance.task, result.provenance.device)
    for end in irc.ends:
        script.record(f"IRC {end.direction} end energy", end.optimised_energy_hartree,
                      limits.irc_end)


def write_scan(script: Script, result: Result) -> None:
    """The relaxed scan: one constrained optimisation per point, each from the point before."""
    scan, settings = result.scan, result.provenance.settings
    if not all(p.converged and p.energy_hartree is not None for p in scan.points):
        raise ScriptRefused("some points of this scan did not converge, so a script could not "
                            "repeat them")
    script.stdlib |= {"import os", "import tempfile"}
    write_optimise(script, settings, constrained=True)
    units = ", ".join(f"{c.kind} of atoms {'-'.join(map(str, c.atoms))} in "
                      f"{'angstrom' if c.unit == 'angstrom' else 'degrees'}"
                      for c in scan.coordinates)
    values = "\n".join("    (" + ", ".join(literal(float(t)) for t in p.targets) + ",),"
                       if len(p.targets) == 1 else
                       "    (" + ", ".join(literal(float(t)) for t in p.targets) + "),"
                       for p in scan.points)
    held = "".join(f"{c.kind} {' '.join(map(str, c.atoms))} {{targets[{i}]:.4f}}\\n"
                   for i, c in enumerate(scan.coordinates))
    chosen = scan.guess_point if scan.guess_point is not None else len(scan.points) - 1
    why = ("the job's guess for a transition state" if scan.guess_point is not None
           else "the last point")
    script.section("Relaxed scan", f'''
# The points in the order the job visited them: {units}
points = [
{values}
]
energies, structures = [], []
for targets in points:
    atoms = optimise(atoms, f"$set\\n{held}")
    energies.append(run_scf(make_scf(atoms)))
    structures.append(atoms)
# The job reports point {chosen + 1}, {why}.
energy, atoms = energies[{chosen}], structures[{chosen}]
''')
    script.results += [
        "for i, point_energy in enumerate(energies):",
        '    report("Point", point_energy, 10, "hartree", i)',
        'report("Total energy", energy, 10, "hartree")']
    limits = ground_tolerances(result.provenance.task, result.provenance.device)
    script.record("Point", [p.energy_hartree for p in scan.points], limits.energy)
    script.record("Total energy", result.energy_hartree, limits.energy)
    write_final_structure(script)
