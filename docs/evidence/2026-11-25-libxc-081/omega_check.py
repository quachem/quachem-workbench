"""Range-separated functionals on the GPU against PySCF on the CPU, with omega set at
initialisation and changed after a functional has already been evaluated.

Run in an engine-test image: python omega_check.py <out.json>
The density is the Hartree-Fock density of the water fixture in def2-SVP on a level-3 grid.

1. NumInt.eval_xc_eff for CAM-B3LYP, wB97X-V and LR_HF(0.3)+ITYH,LYP with the default omega,
   0.25 and 0.4. GPU4PySCF creates a new functional for each omega and sets omega with
   _set_omega after xc_func_init.
2. One GPU functional (HYB_GGA_XC_CAM_B3LYP, a mix whose auxiliary functionals carry omega)
   evaluated, then changed with libxc._set_omega to 0.4 and evaluated again, then set back to
   its default and evaluated a third time. Each result is compared with the CPU at the same
   omega, and the third with the first.
"""
import faulthandler
import json
import os
import sys

faulthandler.enable()

import cupy
import numpy as np
import pyscf
from pyscf.dft import Grids
from pyscf.dft import libxc as cpu_libxc
from pyscf.dft.numint import NumInt as CpuNumInt

from gpu4pyscf.dft import libxc as gpu_libxc
from gpu4pyscf.dft.numint import NumInt as GpuNumInt


mol = pyscf.M(atom="O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692",
              basis="def2-svp", verbose=0)
dm = mol.RHF().run().make_rdm1()
grids = Grids(mol)
grids.level = 3
grids.build()
ni_cpu = CpuNumInt()
ao = ni_cpu.eval_ao(mol, grids.coords, 1)
rho = ni_cpu.eval_rho(mol, ao, dm, xctype="GGA")


def maxdiff(a, b):
    return float(np.max(np.abs(np.asarray(a) - np.asarray(b))))


rows = []
for xc in ("CAM_B3LYP", "WB97X_V", "LR_HF(0.3)+ITYH,LYP"):
    for omega in (None, 0.25, 0.4):
        ni_c, ni_g = CpuNumInt(), GpuNumInt()
        ni_c.omega = ni_g.omega = omega
        exc_c, vxc_c = ni_c.eval_xc_eff(xc, rho, deriv=1, xctype="GGA")[:2]
        exc_g, vxc_g = ni_g.eval_xc_eff(xc, cupy.asarray(rho), deriv=1, xctype="GGA")[:2]
        row = {"check": "eval_xc_eff", "xc": xc, "omega": omega,
               "max_abs_exc": maxdiff(exc_g.get(), exc_c), "max_abs_vxc": maxdiff(vxc_g.get(), vxc_c)}
        rows.append(row)
        print(json.dumps(row), flush=True)

# One functional object, omega changed after it has been evaluated.
name = "HYB_GGA_XC_CAM_B3LYP"
rho0 = cupy.asarray(rho[0])
sigma = cupy.asarray(np.einsum("xi,xi->i", rho[1:4], rho[1:4]))
default_omega = cpu_libxc.rsh_coeff(name)[0]


def gpu_eval(fun):
    out = fun.compute({"rho": rho0, "sigma": sigma}, do_exc=True, do_vxc=True)
    return out["zk"].get().ravel(), out["vrho"].get().ravel(), out["vsigma"].get().ravel()


def cpu_eval(omega):
    exc, vxc = cpu_libxc.eval_xc(name, rho, spin=0, deriv=1, omega=omega)[:2]
    return exc, vxc[0], vxc[1]


fun = gpu_libxc.XCfun(name, "unpolarized")
first = gpu_eval(fun)
gpu_libxc._set_omega(fun.xc_func, 0.4)
second = gpu_eval(fun)
gpu_libxc._set_omega(fun.xc_func, default_omega)
third = gpu_eval(fun)
for label, result, omega in (("before the change", first, default_omega),
                             ("after _set_omega(0.4)", second, 0.4),
                             ("after setting omega back", third, default_omega)):
    ref = cpu_eval(omega)
    rel = np.abs(result[2] - ref[2]) / np.maximum(np.abs(ref[2]), 1.0)
    row = {"check": "set_omega_after_evaluation", "xc": name, "stage": label, "omega": omega,
           "max_abs_exc": maxdiff(result[0], ref[0]), "max_abs_vrho": maxdiff(result[1], ref[1]),
           "max_abs_vsigma": maxdiff(result[2], ref[2]),
           "max_vsigma_diff_over_max_1_abs_ref": float(rel.max()),
           "max_abs_vsigma_ref": float(np.abs(ref[2]).max())}
    rows.append(row)
    print(json.dumps(row), flush=True)
row = {"check": "set_omega_changes_the_result", "xc": name,
       "max_abs_exc_0.4_vs_default": maxdiff(second[0], first[0]),
       "max_abs_exc_back_vs_first": maxdiff(third[0], first[0])}
rows.append(row)
print(json.dumps(row), flush=True)

import importlib.metadata as md
json.dump({"cuda_launch_blocking": os.environ.get("CUDA_LAUNCH_BLOCKING"),
           "libxc_wheel": md.version("gpu4pyscf-libxc-cuda12x"),
           "libxc_version": gpu_libxc.__version__, "rows": rows}, open(sys.argv[1], "w"), indent=1)
