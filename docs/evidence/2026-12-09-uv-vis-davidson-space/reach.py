"""How far the missing-states fault reaches: one case per run, on the GPU, in the engine image.

    python reach.py CASE

Each case runs one SCF, solves for a reference with the workbench's setting (twice the states,
at least 20) and ten more states than any run of the case, and then solves with GPU4PySCF 1.9.2's
own setting (MAX_SPACE_INC = None, as releases 0.3.0 to 0.8.0 ran) for each number of computed
states. It prints the states that are missing. The workbench computes three more states than it
reports, so 13 computed states are the default job of 10.
"""

import sys
import time

import numpy as np

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner import excited
from qchem_workbench.runner.engine import run_scf

EV = 27.211386245988
# QUESTDB benzene.xyz, commit dc2ce7b5b26f9763c808cd06d7abd3de06974b6f.
BENZENE = """C 0.00000000 1.39250263 0.00000000
C -1.20594266 0.69625132 0.00000000
C -1.20594266 -0.69625132 0.00000000
C 0.00000000 -1.39250263 0.00000000
C 1.20594266 -0.69625132 0.00000000
C 1.20594266 0.69625132 0.00000000
H -2.14171592 1.23652026 0.00000000
H -2.14171592 -1.23652026 0.00000000
H 0.00000000 -2.47304053 0.00000000
H 2.14171592 -1.23652026 0.00000000
H 2.14171592 1.23652026 0.00000000
H 0.00000000 2.47304053 0.00000000"""
# RDKit structures; naphthalene's is averaged over the operations of D2h.
NAPHTHALENE = """C 0.000000 -0.695907 -2.434137
C 0.000000 0.695907 -2.434137
C 0.000000 1.393657 -1.225143
C 0.000000 0.707066 0.000000
C 0.000000 1.393657 1.225143
C 0.000000 0.695907 2.434137
C 0.000000 -0.695907 2.434137
C 0.000000 -1.393657 1.225143
C 0.000000 -0.707066 0.000000
C 0.000000 -1.393657 -1.225143
H 0.000000 -1.240233 -3.374790
H 0.000000 1.240233 -3.374790
H 0.000000 2.481036 -1.245366
H 0.000000 2.481036 1.245366
H 0.000000 1.240233 3.374790
H 0.000000 -1.240233 3.374790
H 0.000000 -2.481036 1.245366
H 0.000000 -2.481036 -1.245366"""
PHENYLETHANOL = """C -2.332956 -0.222145 -0.560541
C -1.410594 -0.334761 0.647373
O -1.815686 0.612057 1.634715
C 0.033509 -0.102346 0.262490
C 0.583550 1.187890 0.224669
C 1.911209 1.387006 -0.158618
C 2.705219 0.299111 -0.514470
C 2.172526 -0.987983 -0.487809
C 0.844677 -1.188001 -0.104055
H -2.297763 0.784295 -0.993471
H -2.065389 -0.941901 -1.340899
H -3.372833 -0.399948 -0.265510
H -1.509101 -1.327841 1.101459
H -2.720695 0.378510 1.898572
H -0.025511 2.045975 0.502456
H 2.323771 2.392122 -0.176799
H 3.738765 0.454808 -0.811411
H 2.791277 -1.837029 -0.765812
H 0.446025 -2.199819 -0.092340"""


def distorted(xyz: str, size: float) -> Molecule:
    """The structure with every coordinate moved at random by up to `size` angstrom."""
    plain = Molecule.from_xyz(xyz)
    moves = np.random.default_rng(1).uniform(-size, size, (len(plain.elements), 3))
    moved = np.array(plain.coordinates_angstrom) + moves
    return Molecule(elements=plain.elements,
                    coordinates_angstrom=tuple(tuple(map(float, r)) for r in moved))


SMALL = dict(method="b3lyp", basis="def2-svp")
# case: (molecules by label, UV-Vis settings, the numbers of states to compute)
CASES = {
    # The known fault: how it depends on the number of states.
    "benzene-states": ({"D6h": Molecule.from_xyz(BENZENE)}, SMALL, (8, 10, 13, 18, 23)),
    # The workbench's default method, basis set and number of states.
    "benzene-default": ({"D6h": Molecule.from_xyz(BENZENE)}, {}, (13,)),
    # The Tamm-Dancoff approximation has a solver of its own.
    "benzene-tda": ({"D6h": Molecule.from_xyz(BENZENE)}, {**SMALL, "approximation": "tda"},
                    (8, 13)),
    # Symmetric, and no two states share an energy by symmetry.
    "naphthalene": ({"D2h": Molecule.from_xyz(NAPHTHALENE)}, SMALL, (6, 8, 10, 13, 18)),
    # Benzene with its symmetry broken a little and more.
    "benzene-distorted": ({"by 0.005 A": distorted(BENZENE, 0.005),
                           "by 0.05 A": distorted(BENZENE, 0.05)}, SMALL, (8, 13)),
    # An ordinary molecule with no symmetry.
    "phenylethanol": ({"C1": Molecule.from_xyz(PHENYLETHANOL)}, SMALL, (6, 8, 10, 13, 18)),
}


def solve(mf, step, count: int, space) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Energies (eV), oscillator strengths and convergence, lowest first, with the solver
    following `space(count)` states."""
    keep = excited.davidson_space_inc
    excited.davidson_space_inc = space
    try:
        e, f, _, _, converged, _ = excited.run_excitations(mf, step, spin="singlet",
                                                           nstates=count, device="gpu")
    finally:
        excited.davidson_space_inc = keep
    order = np.argsort(e)
    return e[order] * EV, f[order], converged[order]


def main() -> None:
    case = sys.argv[1]
    molecules, settings, counts = CASES[case]
    step = resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis=dict(settings))).uv_vis
    lines = []
    for label, molecule in molecules.items():
        started = time.monotonic()
        mf = excited.build_uv_vis_scf(molecule, step, "gpu")
        run_scf(mf)
        reference, strengths, ok = solve(mf, step, max(counts) + 10, excited.davidson_space_inc)
        lines.append(f"{case} {label}: reference (eV, f) " + " ".join(
            f"{e:.3f}({f:.3f})" for e, f in zip(reference[:max(counts)], strengths, strict=False))
            + ("" if ok[:max(counts)].all() else "  NOT ALL CONVERGED"))
        for count in counts:
            found, _, converged = solve(mf, step, count, lambda n: None)
            unused, lost = list(found), []
            for energy, strength in zip(reference[:count], strengths, strict=False):
                near = [e for e in unused if abs(e - energy) < 2e-3]
                if near:
                    unused.remove(min(near, key=lambda e: abs(e - energy)))
                else:
                    lost.append(f"{energy:.3f} eV (f={strength:.3f})")
            # A state among the last three belongs to the extra ones and is not reported.
            lines.append(f"  {count} computed, {count - 3} reported, "
                         f"{'all converged' if converged.all() else 'NOT ALL CONVERGED'}: "
                         + ("none missing" if not lost else "missing " + ", ".join(lost)))
        lines.append(f"  {time.monotonic() - started:.0f} s")
    print("\n=== Reach ===")
    print("\n".join(lines))


main()
