"""Probe 2: the step's response_stability against the lowest root of a 13-state TD run."""
import sys
import time

sys.path.insert(0, "/repo/src")
sys.path.insert(0, "/repo")
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve  # noqa: E402
from qchem_workbench.runner.engine import run_scf, to_numpy  # noqa: E402
from qchem_workbench.runner.excited import _td, build_uv_vis_scf, response_stability  # noqa: E402
from tests.engine.test_engine_excited import FORMALDEHYDE  # noqa: E402
from tests.engine.test_engine_excited_gpu import ETHYLENE, PYRIDINE  # noqa: E402

EV = 27.211386245988
device = sys.argv[1]
methods = [("hf", "def2-svp"), ("cam-b3lyp", "def2-svp"), ("pbe0", "def2-svp"),
           ("b3lyp", "def2-svp"), ("wb97x-3c", None)]
for mname, mol in (("ethylene", ETHYLENE), ("pyridine", PYRIDINE), ("formaldehyde", FORMALDEHYDE)):
    for method, basis in methods:
        for solvent in (None, "ethanol"):
            for approx in ("tda", "tddft"):
                uv = {"method": method, "approximation": approx, "states": 10}
                if basis:
                    uv["basis"] = basis
                if solvent:
                    uv["solvent"] = solvent
                step = resolve(CalculationRequest(task=Task.SINGLE_POINT, uv_vis=uv)).uv_vis
                mf = build_uv_vis_scf(mol, step, device)
                run_scf(mf)
                for spin in ("singlet", "triplet"):
                    t = time.perf_counter()
                    lam, conv, thr = response_stability(mf, step, spin=spin, device=device)
                    tc = time.perf_counter() - t
                    td = _td(mf, step, spin)
                    td.nstates = 13
                    t = time.perf_counter()
                    td.kernel()
                    tt = time.perf_counter() - t
                    e0 = float(to_numpy(td.e).min()) * EV
                    flag = "UNSTABLE" if lam < thr else ""
                    if approx == "tda" and abs(lam * EV - e0) > 1e-3:
                        flag += " TDA-MISMATCH"
                    print(f"P2 {device} {mname} {method} {solvent or 'gas'} {approx} {spin}: "
                          f"lowest={lam * EV:.4f} eV conv={conv} t_check={tc:.1f}s | "
                          f"td13 first={e0:.4f} eV t_td13={tt:.1f}s {flag}", flush=True)
