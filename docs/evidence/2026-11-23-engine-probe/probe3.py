"""Does wB97X-V (with VV10) run on CPU and GPU, with gradients and Hessians, and do they agree?"""
import faulthandler, json, traceback
faulthandler.enable()
import numpy as np
from pyscf import gto, dft
from pyscf.dft import libxc
WATER = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"
out = {"parse_wb97x_v": str(libxc.parse_xc("wb97x-v"))[:200]}
def g(x): return np.asarray(x.get() if hasattr(x, "get") else x)
for dev in ("cpu", "gpu"):
    r = {}
    try:
        mol = gto.M(atom=WATER, basis="def2-svp", verbose=0)
        if dev == "cpu":
            mf = dft.RKS(mol, xc="wb97x-v")
        else:
            from gpu4pyscf.dft import rks
            mf = rks.RKS(mol, xc="wb97x-v")
        r["nlc"] = str(getattr(mf, "nlc", None))
        r["e"] = float(mf.kernel()); r["conv"] = bool(mf.converged)
        r["grad"] = g(mf.Gradients().kernel()).tolist()
        try:
            from pyscf.hessian import thermo
            h = g(mf.Hessian().kernel())
            r["freq"] = np.asarray(thermo.harmonic_analysis(mol, h, imaginary_freq=False)["freq_wavenumber"]).tolist()
        except Exception as ex:
            r["hessian_error"] = f"{type(ex).__name__}: {ex}"[:300]
    except Exception as ex:
        r["error"] = f"{type(ex).__name__}: {ex}"[:300]; r["tb"] = traceback.format_exc()[-800:]
    out[dev] = r
    print(dev, json.dumps(r, default=str)[:1200], flush=True)
json.dump(out, open("probe3-result.json", "w"), indent=1, default=str)
print("done3")
