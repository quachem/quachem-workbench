"""Probe 3: the TD run (13 states), then the step's response_stability started from its roots."""
import sys
import time

sys.path.insert(0, "/repo/src")
sys.path.insert(0, "/repo")
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve  # noqa: E402
from qchem_workbench.runner.engine import run_scf, to_numpy  # noqa: E402
from qchem_workbench.runner.excited import build_uv_vis_scf, response_stability, run_excitations  # noqa: E402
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
                    e, f, dip, xy, conv13, eps = run_excitations(mf, step, spin=spin, nstates=13)
                    tt = time.perf_counter() - t
                    e0 = float(e.min()) * EV
                    t = time.perf_counter()
                    lam, conv, thr = response_stability(mf, step, spin=spin, device=device, xy=xy)
                    tc = time.perf_counter() - t
                    flag = "UNSTABLE" if lam < thr else ""
                    if approx == "tda" and abs(lam * EV - e0) > 1e-4:
                        flag += " TDA-MISMATCH"
                    print(f"P3 {device} {mname} {method} {solvent or 'gas'} {approx} {spin}: "
                          f"lowest={lam * EV:.4f} eV conv={conv} t_check={tc:.1f}s | "
                          f"td13 first={e0:.4f} eV t_td13={tt:.1f}s {flag}", flush=True)
