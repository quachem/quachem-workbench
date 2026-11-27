"""Engine capability probe: which APIs work in the candidate version set."""
import faulthandler, inspect, json, sys, time, traceback
faulthandler.enable()
import numpy as np
from importlib.metadata import version, PackageNotFoundError

out = {}
def step(name):
    def deco(fn):
        t = time.time()
        try:
            out[name] = {"ok": True, "value": fn(), "s": round(time.time() - t, 1)}
        except Exception as e:
            out[name] = {"ok": False, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-1500:]}
        print(name, json.dumps(out[name], default=str)[:600], flush=True)
    return deco

pk = {}
for p in ["pyscf", "gpu4pyscf-cuda12x", "gpu4pyscf-libxc-cuda12x", "cupy-cuda12x", "cutensor-cu12",
          "pyscf-dispersion", "basis-set-exchange", "geometric", "pyscf-properties", "numpy", "scipy"]:
    try: pk[p] = version(p)
    except PackageNotFoundError: pk[p] = None
print("versions", pk, flush=True)

from pyscf import gto, dft
from pyscf.hessian import thermo
WATER = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"

def cpu_mf():
    mol = gto.M(atom=WATER, verbose=0)
    mf = dft.RKS(mol).dft3c("r2scan-3c").density_fit()
    return mf.mol, mf

@step("cpu_r2scan3c_energy")
def _():
    mol, mf = cpu_mf(); e = mf.kernel()
    return {"e": e, "conv": mf.converged, "nao": mol.nao, "disp": mf.scf_summary.get("dispersion"), "gcp": mf.scf_summary.get("gcp")}

@step("cpu_r2scan3c_gradient")
def _():
    mol, mf = cpu_mf(); mf.kernel(); g = mf.Gradients().kernel(); return np.asarray(g).tolist()

@step("cpu_r2scan3c_hessian_thermo")
def _():
    mol, mf = cpu_mf(); mf.kernel(); h = mf.Hessian().kernel()
    ha = thermo.harmonic_analysis(mol, h)
    th = thermo.thermo(mf, ha["freq_au"], 298.15, 101325)
    return {"keys": sorted(ha), "freq_cm": np.asarray(ha["freq_wavenumber"]).tolist(),
            "thermo_keys": sorted(th), "G_tot": th["G_tot"]}

@step("cpu_geometric_opt")
def _():
    from pyscf.geomopt.geometric_solver import optimize
    mol, mf = cpu_mf()
    conv_params = {}
    mol_eq = optimize(mf, maxsteps=50)
    return {"coords_A": mol_eq.atom_coords(unit="Angstrom").tolist(), "sig": str(inspect.signature(optimize))}

@step("cpu_dipole")
def _():
    mol, mf = cpu_mf(); mf.kernel(); return np.asarray(mf.dip_moment(unit="Debye", verbose=0)).tolist()

@step("cpu_ir_pyscf_properties")
def _():
    from pyscf.prop.infrared import rks as irks
    mol = gto.M(atom=WATER, basis="def2-tzvp", verbose=0); mf = dft.RKS(mol, xc="b3lyp-d3bj").density_fit(); mf.kernel()
    ir = irks.Infrared(mf).run()
    return {"attrs": [a for a in dir(ir) if not a.startswith("_")][:60], "ir_inten": np.asarray(getattr(ir, "ir_inten", [])).tolist()}

@step("gpu_props")
def _():
    import cupy as cp
    d = cp.cuda.runtime.getDeviceProperties(0)
    return {k: d.get(k) for k in ("name", "managedMemory", "concurrentManagedAccess", "pageableMemoryAccess")}

def gpu_mf():
    from gpu4pyscf.dft import rks
    mol = gto.M(atom=WATER, basis="def2-tzvp", verbose=0)
    return mol, rks.RKS(mol, xc="b3lyp-d3bj").density_fit()

@step("gpu_b3lypd3bj_energy_grad_hess")
def _():
    mol, mf = gpu_mf(); e = mf.kernel()
    g = mf.Gradients().kernel(); h = mf.Hessian().kernel()
    ha = thermo.harmonic_analysis(mol, h.get() if hasattr(h, "get") else h)
    return {"e": float(e), "disp": float(mf.scf_summary.get("dispersion")), "gcp": float(mf.scf_summary.get("gcp", float("nan"))),
            "grad": np.asarray(g.get() if hasattr(g, "get") else g).tolist(), "freq_cm": np.asarray(ha["freq_wavenumber"]).tolist()}

@step("gpu_ir")
def _():
    print("cpu ref for IR comparison above", flush=True)
    from gpu4pyscf.properties import ir
    mol, mf = gpu_mf(); mf.kernel()
    sig = str(inspect.signature(ir.eval_ir_freq_intensity))
    res = ir.eval_ir_freq_intensity(mf, mf.Hessian())
    return {"sig": sig, "result": [np.asarray(r.get() if hasattr(r, "get") else r).tolist() for r in res]}

@step("gpu_geometric_opt")
def _():
    from pyscf.geomopt.geometric_solver import optimize
    mol, mf = gpu_mf()
    mol_eq = optimize(mf, maxsteps=50)
    return mol_eq.atom_coords(unit="Angstrom").tolist()

json.dump({"versions": pk, "steps": out}, open("probe-result-2.json", "w"), indent=1, default=str)
print("done", flush=True)
