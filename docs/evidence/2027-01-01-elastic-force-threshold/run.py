"""C44 at every step of the relaxation of the atoms in a sheared cell, so that one run shows
the constant each force threshold would give."""
import sys
import time

import numpy as np

from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.runner.periodic.forces import HARTREE_PER_BOHR3_TO_GPA as GPA
from qchem_workbench.runner.periodic.relax import Evaluator, relax
from qchem_workbench.validation.crystals.structures import from_prototype

CRYSTALS = {"Si": ("diamond", ("Si",), 5.47), "C": ("diamond", ("C",), 3.57),
            "SiC": ("zincblende", ("Si", "C"), 4.38)}
name = sys.argv[1]
base = from_prototype(name, *CRYSTALS[name])
for strain in (0.005, 0.01):
    d = np.eye(3)
    d[1, 2] = d[2, 1] = strain
    s = base.moved(np.array(base.coordinates_angstrom) @ d,
                   np.array(base.lattice_vectors_angstrom) @ d)
    common = {"method": "pbe", "kmesh": (3, 3, 3), "device": "cpu"}
    atoms = resolve_periodic(PeriodicRequest(task="relax-atoms",
                             force_threshold_ev_per_angstrom=0.0005, **common), s)
    cell = resolve_periodic(PeriodicRequest(task="relax-cell", **common), s)
    evaluator, start, seen = Evaluator(cell, "cpu"), time.time(), []

    def evaluate(structure):
        found = evaluator(structure)
        seen.append(found.values.stress_hartree_per_bohr3[1, 2] * GPA)
        return found

    def on_step(step, _):
        print(f"{name} strain {strain} step {step.step} force {step.max_force_ev_per_angstrom:.5f}"
              f" eV/A C44 {seen[-1] / (2 * strain):.3f} GPa {time.time() - start:.0f} s", flush=True)

    relax(s, atoms, evaluate, on_step)
print("THR DONE", name)
