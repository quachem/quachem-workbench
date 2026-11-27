"""Residual-gradient check for frequency jobs: cost, gradient terms and stationary-point cases.

Run in the engine-test container from the repository root, with the GPU when one is present:

    docker run --rm --gpus all --network none -v <repo>:/repo -w /repo \
      -e PYTHONPATH=/repo/src -e OMP_NUM_THREADS=12 -e CUDA_LAUNCH_BLOCKING=1 \
      qcw-engine-test:dev python docs/evidence/2026-11-23-residual-gradient/measure.py

It writes result.json next to this script. Values are in hartree/bohr and seconds.
"""

import json
import os
import time
from pathlib import Path

import numpy as np
import pyscf.grad  # noqa: F401  (attaches Gradients() to the CPU SCF classes)

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.device import gpu_is_usable, probe_gpu
from qchem_workbench.runner.engine import build_scf, run_scf, to_numpy
from qchem_workbench.runner.frequencies import residual_gradient
from qchem_workbench.runner.optimise import optimise

# The conftest water fixture (the 2026-11-23 engine probe geometry).
WATER = Molecule.from_xyz(
    "O 0.0000 0.0000 0.1173\nH 0.0000 0.7572 -0.4692\nH 0.0000 -0.7572 -0.4692", name="water")
# One O-H bond stretched to 1.12 angstrom (tests/engine/test_engine_run_bundle.py).
DISTORTED = Molecule.from_xyz(
    "O 0.0 0.0 0.1173\nH 0.0 0.9 -0.55\nH 0.0 -0.7572 -0.4692", name="distorted water")


def scf(molecule, device="cpu", task=Task.FREQ, **request):
    calc = resolve(CalculationRequest(task=task, **request))
    mf = build_scf(molecule, calc, device)
    mf.verbose = 0
    run_scf(mf)
    return mf, calc


def summary(mf, calc):
    g = residual_gradient(mf, calc)
    return {"rms": g.rms_hartree_per_bohr, "max": g.max_hartree_per_bohr,
            "grid_level": g.grid_level, "is_stationary": g.is_stationary,
            "gradient": [list(r) for r in g.gradient_hartree_per_bohr]}


def largest(x):
    return float(np.abs(to_numpy(x)).max())


out = {"omp_num_threads": os.environ.get("OMP_NUM_THREADS")}

# Cost of the check on the default r2SCAN-3c frequency job (grid level 5), two repetitions.
out["cost_r2scan3c_water_level5"] = []
for _ in range(2):
    t0 = time.perf_counter()
    mf, calc = scf(WATER)
    t1 = time.perf_counter()
    residual_gradient(mf, calc)
    t2 = time.perf_counter()
    mf.Hessian().kernel()
    t3 = time.perf_counter()
    out["cost_r2scan3c_water_level5"].append(
        {"scf_s": t1 - t0, "gradient_s": t2 - t1, "hessian_s": t3 - t2})

# Size of the dispersion and gCP gradient terms on water (CPU).
mf, _ = scf(WATER)
out["terms_cpu"] = {"r2scan-3c_gcp": largest(mf.Gradients().get_gcp()),
                    "r2scan-3c_d4": largest(mf.Gradients().get_dispersion())}
mf, _ = scf(WATER, method="b3lyp-d3bj", basis="def2-svp")
out["terms_cpu"]["b3lyp-d3bj_d3bj"] = largest(mf.Gradients().get_dispersion())
mf, _ = scf(WATER, method="wb97x-3c")
out["terms_cpu"]["wb97x-3c_d4"] = largest(mf.Gradients().get_dispersion())

# Stationary-point cases.
cases = {}
mf, calc = scf(WATER)
cases["r2scan3c_unoptimised_level5"] = summary(mf, calc)
opt_calc = resolve(CalculationRequest(task=Task.OPT))
level3 = optimise(WATER, opt_calc, "cpu")
mf, calc = scf(level3, task=Task.OPT)
cases["r2scan3c_opt_level3_gradient_level3"] = summary(mf, calc)
mf, calc = scf(level3)
cases["r2scan3c_opt_level3_then_freq_level5"] = summary(mf, calc)
optfreq_calc = resolve(CalculationRequest(task=Task.OPT_FREQ))
mf, calc = scf(optimise(WATER, optfreq_calc, "cpu"), task=Task.OPT_FREQ)
cases["r2scan3c_opt_freq_level5"] = summary(mf, calc)
mf, calc = scf(DISTORTED, method="hf", basis="def2-svp")
cases["hf_def2svp_distorted"] = summary(mf, calc)
mf, calc = scf(WATER, method="b3lyp-d3bj", basis="def2-svp")
cases["b3lyp_d3bj_def2svp_unoptimised_cpu"] = summary(mf, calc)
out["cases"] = cases

# GPU against CPU residual gradients, where a usable GPU is present.
if gpu_is_usable(probe_gpu()):
    gpu = {}
    for name, request in (("b3lyp-d3bj", dict(method="b3lyp-d3bj", basis="def2-svp")),
                          ("wb97x-3c", dict(method="wb97x-3c"))):
        cpu_mf, calc = scf(WATER, **request)
        gpu_mf, _ = scf(WATER, device="gpu", **request)
        g_cpu = np.asarray(residual_gradient(cpu_mf, calc).gradient_hartree_per_bohr)
        g_gpu = np.asarray(residual_gradient(gpu_mf, calc).gradient_hartree_per_bohr)
        gpu[name] = {"max_gpu_minus_cpu": float(np.abs(g_gpu - g_cpu).max()),
                     "gpu_dispersion_term": largest(gpu_mf.Gradients().get_dispersion())}
    out["gpu_against_cpu"] = gpu

path = Path(__file__).with_name("result.json")
path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "cases"}, indent=1))
