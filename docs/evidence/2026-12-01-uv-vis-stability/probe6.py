"""Probe 6: the step's watch_subspace_solver over the 60 full-response rows of probe 5. Each
row runs the 13-state TD calculation twice, without and with the wrapper, and prints what the
wrapper recorded and the largest energy difference between the two runs."""
import sys
import time

import numpy as np

sys.path.insert(0, "/repo/src")
sys.path.insert(0, "/repo")
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve  # noqa: E402
from qchem_workbench.runner.engine import run_scf, to_numpy  # noqa: E402
from qchem_workbench.runner.excited import (  # noqa: E402
    _td,
    build_uv_vis_scf,
    lr_eig_module,
    watch_subspace_solver,
)
from tests.engine.test_engine_excited import FORMALDEHYDE  # noqa: E402
from tests.engine.test_engine_excited_gpu import ETHYLENE, PYRIDINE  # noqa: E402

EV = 27.211386245988
device = sys.argv[1]
module = lr_eig_module(device)
original = module.TDDFT_subspace_eigen_solver


def kernel(mf, step, spin, wrap):
    td = _td(mf, step, spin)
    td.nstates = 13
    t = time.perf_counter()
    error = None
    if wrap:
        with watch_subspace_solver(module) as record:
            try:
                td.kernel()
            except Exception as exc:  # recorded, so the row still prints
                error = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
    else:
        record = None
        try:
            td.kernel()
        except Exception as exc:
            error = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
    assert module.TDDFT_subspace_eigen_solver is original
    e = None if error else to_numpy(td.e)
    conv = None if error else np.atleast_1d(to_numpy(td.converged)).astype(bool)
    return e, conv, record, error, time.perf_counter() - t


methods = [("hf", "def2-svp"), ("cam-b3lyp", "def2-svp"), ("pbe0", "def2-svp"),
           ("b3lyp", "def2-svp"), ("wb97x-3c", None)]
for mname, mol in (("ethylene", ETHYLENE), ("pyridine", PYRIDINE), ("formaldehyde", FORMALDEHYDE)):
    for method, basis in methods:
        for solvent in (None, "ethanol"):
            uv = {"method": method, "approximation": "tddft", "states": 10}
            if basis:
                uv["basis"] = basis
            if solvent:
                uv["solvent"] = solvent
            step = resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis=uv)).uv_vis
            mf = build_uv_vis_scf(mol, step, device)
            run_scf(mf)
            for spin in ("singlet", "triplet"):
                e0, c0, _, err0, t0 = kernel(mf, step, spin, False)
                e1, c1, rec, err1, t1 = kernel(mf, step, spin, True)
                if e0 is not None and e1 is not None and e0.shape == e1.shape:
                    de = f"{np.max(np.abs(e1 - e0)) * EV:.1e}"
                    same_conv = bool(np.array_equal(c0, c1))
                else:
                    de, same_conv = "n/a", None
                flag = "FLAGGED" if rec.dropped or rec.failure else ""
                lowest = f"{float(e1.min()) * EV:.4f}" if e1 is not None else "n/a"
                print(f"P6 {device} {mname} {method} {solvent or 'gas'} tddft {spin}: "
                      f"calls={rec.calls} dropped={rec.dropped} failure={rec.failure} "
                      f"max|dE|={de} eV same_conv={same_conv} lowest={lowest} eV "
                      f"errors={err0}/{err1} t={t0:.1f}/{t1:.1f}s {flag}", flush=True)
