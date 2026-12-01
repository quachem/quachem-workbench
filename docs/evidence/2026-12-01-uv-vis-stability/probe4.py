"""Probe 4: the step's lowest_eigenvalue with as many roots as unit vectors, against the one-root
solve of probe 2 and a full get_ab() diagonalisation; the stretched-H2 CIS triplet; and the HF
triplet of ethylene in ethanol through the step."""
import sys

import numpy as np

sys.path.insert(0, "/repo/src")
sys.path.insert(0, "/repo")
from pyscf import gto, scf  # noqa: E402

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve  # noqa: E402
from qchem_workbench.core.molecule import Molecule  # noqa: E402
from qchem_workbench.runner.engine import run_scf, to_numpy  # noqa: E402
from qchem_workbench.runner.errors import CalculationFailed  # noqa: E402
from qchem_workbench.runner.excited import (  # noqa: E402
    _td,
    build_uv_vis_scf,
    excited_states,
    lowest_eigenvalue,
    response_stability,
    run_excitations,
)
from tests.engine.test_engine_excited_gpu import ETHYLENE, PYRIDINE  # noqa: E402

EV = 27.211386245988
device = sys.argv[1]
H2 = Molecule.from_xyz("H 0 0 0\nH 0 0 3.0", name="stretched H2")


def step(**uv):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis={
        "method": "hf", "basis": "def2-svp", **uv})).uv_vis


def get_ab(molecule, spin):
    atoms = zip(molecule.elements, molecule.coordinates_angstrom, strict=True)
    mf = scf.RHF(gto.M(atom=list(atoms), basis="def2-svp", verbose=0))
    mf.conv_tol = 1e-9
    mf.kernel()
    td = mf.TDHF()
    td.singlet = spin == "singlet"
    a, b = td.get_ab()
    n = a.shape[0] * a.shape[1]
    a, b = a.reshape(n, n), b.reshape(n, n)
    return np.linalg.eigvalsh(a)[0], np.linalg.eigvalsh(a + b)[0]


def one_root_solve(op, diag, guesses, verbose):
    """Probe 2's setup: 13 unit vectors and one random vector, nroots = 1."""
    if device == "cpu":
        import numpy as xp
        from pyscf.tdscf._lr_eig import eigh
    else:
        import cupy as xp
        from gpu4pyscf.tdscf._lr_eig import eigh
    n = diag.size
    x0 = np.zeros((guesses + 1, n))
    x0[np.arange(guesses), to_numpy(xp.argsort(diag))[:guesses]] = 1.0
    x0[-1] = np.random.default_rng(0).standard_normal(n)
    x0[-1] /= np.linalg.norm(x0[-1])

    def precond(r, e, *args):
        d = diag - xp.asarray(e).reshape(-1, 1) if r.ndim == 2 else diag - e
        d[abs(d) < 1e-8] = 1e-8
        return r / d

    conv, e, _ = eigh(op, xp.asarray(x0), precond, tol_residual=1e-5, nroots=1,
                      pick=lambda w, v, nroots, envs: (w, v, np.arange(len(w))), max_cycle=100,
                      verbose=verbose)
    return float(to_numpy(e)[0]), bool(to_numpy(conv)[0])


# 1. Pyridine HF/def2-SVP singlet, the probe-2 case, with unit vectors only (13 = 10 + 3).
ref_a, ref_apb = get_ab(PYRIDINE, "singlet")
s = step(approximation="tda", states=10)
mf = build_uv_vis_scf(PYRIDINE, s, device)
run_scf(mf)
td = _td(mf, s, "singlet")
vind, hdiag = td.gen_vind(td._scf)
verbose = td if device == "cpu" else td.verbose
if device == "gpu":
    import cupy

    hdiag = cupy.asarray(hdiag).ravel()
old = one_root_solve(vind, hdiag, 13, verbose)
new = lowest_eigenvalue(vind, hdiag, nroots=13, device=device, conv_tol=1e-5, max_cycle=100,
                        verbose=verbose)
print(f"P4 {device} pyridine A singlet: one-root={old[0] * EV:.4f} eV conv={old[1]} | "
      f"13-root={new[0] * EV:.4f} eV conv={new[1]} | get_ab={ref_a * EV:.4f} eV", flush=True)

# The A + B solve of response_stability with unit vectors only (no TD roots as start vectors).
s = step(approximation="tddft", states=10)
mf = build_uv_vis_scf(PYRIDINE, s, device)
run_scf(mf)
lam, conv = response_stability(mf, s, spin="singlet", device=device, xy=[(0, None)] * 13)
print(f"P4 {device} pyridine A+B singlet, unit vectors only, 13 roots: {lam * EV:.4f} eV "
      f"conv={conv} | get_ab={ref_apb * EV:.4f} eV", flush=True)

# 2. Stretched H2 (3.0 Å), CIS triplet: the step's TDA run keeps its root below zero.
ref_a, ref_apb = get_ab(H2, "triplet")
try:
    excited_states(H2, step(approximation="tda", states=2, spin="triplet"), device, device,
                   None, None, None)
    print(f"P4 {device} H2 CIS triplet: ran", flush=True)
except CalculationFailed as exc:
    print(f"P4 {device} H2 CIS triplet: {exc.reason}: {exc.message} | get_ab A "
          f"{ref_a * EV:.4f} eV", flush=True)

# 3. Ethylene HF triplet in ethanol, TDHF, through the step.
s = step(approximation="tddft", states=5, spin="triplet", solvent="ethanol")
mf = build_uv_vis_scf(ETHYLENE, s, device)
run_scf(mf)
e, f, dip, xy, conv, eps = run_excitations(mf, s, spin="triplet", nstates=8)
lam, lconv = response_stability(mf, s, spin="triplet", device=device, xy=xy)
r = excited_states(ETHYLENE, s, device, device, None, None, None)
print(f"P4 {device} ethylene HF triplet ethanol: A+B lowest {lam:.7f} hartree "
      f"({lam * EV:.4f} eV) conv={lconv}; step reports {[round(x.energy_ev, 4) for x in r.states]}",
      flush=True)
