"""Second TS probe (2026-11-27): a closer HCN <-> HNC guess, two coordinate systems, and IRC
through PySCF's geomeTRIC engine with and without the molecule's topology built first."""
import time
import traceback
import warnings

import numpy as np

warnings.filterwarnings("ignore")
import geometric.optimize  # noqa: E402
from pyscf import gto, scf  # noqa: E402
from pyscf.geomopt import geometric_solver  # noqa: E402
from pyscf.hessian import thermo  # noqa: E402

# H nearer C than N, H-C-N angle about 70 degrees.
GUESS = """
C 0.000000 0.000000 0.000000
N 1.180000 0.000000 0.000000
H 0.400000 1.130000 0.000000
"""


def rhf(atom_or_mol):
    m = atom_or_mol if isinstance(atom_or_mol, gto.Mole) else gto.M(
        atom=atom_or_mol, basis="def2-svp", verbose=0)
    mf = scf.RHF(m)
    mf.conv_tol = 1e-10
    return mf


def freqs(m):
    mf = rhf(m)
    mf.kernel()
    return thermo.harmonic_analysis(m, mf.Hessian().kernel())["freq_wavenumber"]


def ts(coordsys):
    evals = []
    t0 = time.perf_counter()
    conv, m = geometric_solver.kernel(
        rhf(GUESS), transition=True, hessian=True, maxsteps=100, coordsys=coordsys,
        callback=lambda env: evals.append(float(env["energy"])))
    print(f"[ts {coordsys}] converged={conv} evaluations={len(evals)} "
          f"{time.perf_counter() - t0:.1f}s E={evals[-1]:.8f}", flush=True)
    print("   geometry (A):", m.atom_coords(unit="Angstrom").round(4).tolist())
    print("   frequencies cm-1:", np.round(freqs(m), 1), flush=True)
    return conv, m


def irc(m, build_topology):
    original = geometric.optimize.get_molecule_engine

    def patched(**kwargs):
        M, engine = original(**kwargs)
        if build_topology:
            M.build_topology()
        return M, engine

    geometric.optimize.get_molecule_engine = patched
    evals = []
    t0 = time.perf_counter()
    try:
        conv, end = geometric_solver.kernel(
            rhf(m), irc=True, hessian=True, maxsteps=300,
            callback=lambda env: evals.append(float(env["energy"])))
        print(f"[irc topology={build_topology}] converged={conv} evaluations={len(evals)} "
              f"{time.perf_counter() - t0:.1f}s")
        print(f"   energies first {evals[0]:.6f} min {min(evals):.6f} last {evals[-1]:.6f}")
        print("   final geometry (A):", end.atom_coords(unit="Angstrom").round(4).tolist())
    except Exception as exc:
        print(f"[irc topology={build_topology}] FAILED {type(exc).__name__}: {exc}")
    finally:
        geometric.optimize.get_molecule_engine = original


if __name__ == "__main__":
    found = None
    for cs in ("tric", "dlc", "cart"):
        try:
            conv, m = ts(cs)
            if conv and found is None:
                found = m
        except Exception:
            traceback.print_exc()
    if found is not None:
        irc(found, build_topology=False)
        irc(found, build_topology=True)
