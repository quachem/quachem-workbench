"""wB97X-3c: energy, gradient, Hessian on CPU (dft3c) and GPU (xc name), and agreement."""
import faulthandler, json, traceback
faulthandler.enable()
import numpy as np
from pyscf import gto, dft
from pyscf.hessian import thermo
WATER = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"
def g(x): return np.asarray(x.get() if hasattr(x, "get") else x)
out = {}
for dev in ("cpu", "gpu"):
    r = {}
    try:
        if dev == "cpu":
            mf = dft.RKS(gto.M(atom=WATER, verbose=0)).dft3c("wb97x-3c")
        else:
            from gpu4pyscf.dft import rks
            mol = gto.M(atom=WATER, basis="Grimme vDZP", ecp="Grimme vDZP", verbose=0)
            mf = rks.RKS(mol, xc="wb97x-3c")
        r["basis"] = str(mf.mol.basis)[:60]; r["nao"] = mf.mol.nao
        r["e"] = float(mf.kernel()); r["conv"] = bool(mf.converged)
        r["disp"] = float(mf.scf_summary.get("dispersion", float("nan")))
        r["grad"] = g(mf.Gradients().kernel()).tolist()
        h = g(mf.Hessian().kernel())
        r["freq"] = np.asarray(thermo.harmonic_analysis(mf.mol, h, imaginary_freq=False)["freq_wavenumber"]).tolist()
    except Exception as ex:
        r["error"] = f"{type(ex).__name__}: {ex}"[:300]; r["tb"] = traceback.format_exc()[-700:]
    out[dev] = r
    print(dev, json.dumps(r, default=str)[:1500], flush=True)
json.dump(out, open("probe4-result.json", "w"), indent=1, default=str)
print("done4")
