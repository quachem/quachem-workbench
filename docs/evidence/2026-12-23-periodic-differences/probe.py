"""Why three CPU engine tests of the periodic single point missed their tolerances.

    PYTHONPATH=src:tests python docs/evidence/2026-12-23-periodic-differences/probe.py

It prints one JSON object per line and needs PySCF 2.15.1 and pyscf-dispersion 1.7.0. No GPU.

D3: the analytic strain derivative of the D3(BJ) energy of h-BN was 1.26e-5 hartree below the
central difference. The hypothesis is simple-dftd3's hard pair cutoff of 60 bohr: a strain moves
pairs across it, which the difference counts and the derivative does not. Then the gap falls with
the cube of the cutoff, does not depend on the step, and is absent with Ewald summation.

Charges: the two equivalent silicon atoms had Mulliken charges of 1e-6 to 3e-5. The hypothesis is
the plane-wave mesh, whose size PySCF makes odd, so the atom at 0 is on a grid point and the atom
at 1/4 is not. Then the charges vanish on a mesh divisible by 4, shrink on a finer mesh, and do
not depend on the SCF threshold.

Timing: the SCF, gradient and stress of silicon on 3 x 3 x 3 k-points, for the estimate of the
default 7 x 7 x 7 mesh.
"""

import json
import time

import numpy as np
from periodic_cases import HBN, SILICON

from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.core.units import BOHR_IN_ANGSTROM
from qchem_workbench.runner.periodic.bands import band_edges, mulliken_charges
from qchem_workbench.runner.periodic.scf import build_cell, build_kscf, run_kscf

VOIGT = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]


def say(**values) -> None:
    print(json.dumps(values), flush=True)


def resolved(structure, **request):
    return resolve_periodic(PeriodicRequest(device="cpu", **request), structure)


def strained(structure, i, j, strain):
    e = np.eye(3)
    e[i, j] += strain / 2
    e[j, i] += strain / 2
    return structure.moved(np.array(structure.coordinates_angstrom) @ e,
                           np.array(structure.lattice_vectors_angstrom) @ e)


def d3(structure, setup):
    from pyscf.dispersion.dftd3 import DFTD3Dispersion

    model = DFTD3Dispersion(build_cell(structure, resolved(structure, kmesh=(1, 1, 1))), "pbe",
                            version="d3bj")
    setup(model)
    found = model.get_dispersion(grad=True)
    return float(found["energy"]), np.array(found["virial"])


def dispersion_part() -> None:
    xyz = np.array(HBN.coordinates_angstrom)
    xyz[2, 2] += 0.1 * BOHR_IN_ANGSTROM
    shifted = HBN.moved(xyz)
    setups = {"default": lambda m: None,
              **{f"cutoff {r}": lambda m, r=r: m.set_realspace_cutoff(r, 40.0, 40.0)
                 for r in (60.0, 90.0, 120.0)},
              "cutoff 60, width 20": lambda m: m.set_realspace_cutoff(60.0, 40.0, 40.0, 20.0),
              "ewald": lambda m: m.set_ewald_summation()}
    for name, setup in setups.items():
        energy, analytic = d3(shifted, setup)
        for step in (1e-3, 2e-4):
            gaps = [(d3(strained(shifted, i, j, step), setup)[0]
                     - d3(strained(shifted, i, j, -step), setup)[0]) / (2 * step)
                    - analytic[i, j] for i, j in VOIGT]
            say(part="d3", setup=name, step=step, energy=energy,
                analytic=[float(analytic[i, j]) for i, j in VOIGT], difference_minus_analytic=gaps)


def charges_part() -> None:
    for basis in ("gth-szv", "gth-dzvp-molopt-sr"):
        for tol in (1e-8, 1e-11):
            for choice in ("default", "divisible by 4", "finer, not divisible by 4"):
                r = resolved(SILICON, method="pbe", basis=basis, kmesh=(2, 2, 2),
                             scf_conv_tol=tol)
                cell = build_cell(SILICON, r)
                default = int(cell.mesh[0])
                n = {"default": default, "divisible by 4": (default + 3) // 4 * 4}.get(
                    choice, default + 10)
                cell.mesh = [n] * 3
                mf = build_kscf(cell, r, "cpu")
                energy = run_kscf(mf, r)
                say(part="charges", basis=basis, scf_conv_tol=tol, mesh=n, choice=choice,
                    energy=energy, gap_ev=band_edges(mf).gap_ev, charges=mulliken_charges(mf))


def timing_part() -> None:
    r = resolved(SILICON, method="pbe", basis="gth-dzvp", kmesh=(3, 3, 3))
    mf = build_kscf(build_cell(SILICON, r), r, "cpu")
    marks = [time.time()]
    run_kscf(mf, r)
    marks.append(time.time())
    gradients = mf.Gradients()
    gradients.kernel()
    marks.append(time.time())
    gradients.get_stress()
    marks.append(time.time())
    say(part="timing", kpoints=27, scf_cycles=mf.cycles,
        **{k: round(b - a, 1) for k, a, b in
           zip(("scf_s", "gradient_s", "stress_s"), marks, marks[1:], strict=False)})


if __name__ == "__main__":
    dispersion_part()
    charges_part()
    timing_part()
