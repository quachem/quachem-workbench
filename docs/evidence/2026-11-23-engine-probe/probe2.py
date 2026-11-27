"""Which xc names for the offered methods work on CPU and GPU, and what dispersion they apply."""
import faulthandler, json, traceback
faulthandler.enable()
from pyscf import gto, dft, lib
WATER = "O 0 0 0.1173; H 0 0.7572 -0.4692; H 0 -0.7572 -0.4692"
NAMES = ["b3lyp-d3bj", "pbe0-d3bj", "wb97x-d3", "wb97x-d3zero", "wb97x-d3bj", "b3lyp", "b3lyp5", "b3lypg"]
res = {"pyscf_b3lyp_alias": getattr(dft, "B3LYP_WITH_VWN5", "n/a")}
from pyscf.dft import libxc
for xc in NAMES:
    r = {}
    for dev in ("cpu", "gpu"):
        try:
            mol = gto.M(atom=WATER, basis="def2-svp", verbose=0)
            if dev == "cpu":
                mf = dft.RKS(mol, xc=xc)
            else:
                from gpu4pyscf.dft import rks
                mf = rks.RKS(mol, xc=xc)
            e = float(mf.kernel())
            r[dev] = {"e": e, "disp": mf.scf_summary.get("dispersion"), "disp_attr": getattr(mf, "disp", None)}
        except Exception as ex:
            r[dev] = {"error": f"{type(ex).__name__}: {ex}"[:300]}
    try:
        r["libxc_parse"] = str(libxc.parse_xc(xc.split("-d3")[0]))[:200]
    except Exception as ex:
        r["libxc_parse"] = str(ex)[:200]
    res[xc] = r
    print(xc, json.dumps(r, default=str), flush=True)
# CPU vs GPU UKS check is out of scope (closed-shell only in v1).
json.dump(res, open("probe2-result.json", "w"), indent=1, default=str)
print("done2", flush=True)
