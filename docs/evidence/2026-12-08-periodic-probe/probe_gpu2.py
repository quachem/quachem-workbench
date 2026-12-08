import time, numpy as np
from pyscf.pbc import gto
from gpu4pyscf.pbc import dft as gdft
def si(a=5.431):
    c = gto.Cell(); c.a=(np.ones((3,3))-np.eye(3))*a/2
    c.atom=[['Si',(0,0,0)],['Si',(a/4,a/4,a/4)]]; c.basis='gth-dzvp'; c.pseudo='gth-pbe'; c.verbose=0; c.build(); return c
c=si(); k=c.make_kpts([3,3,3])
def arr(x): return np.asarray(x.get() if hasattr(x,'get') else x)
for label, mk in [('FFTDF', lambda: gdft.KRKS(c,k,xc='pbe')), ('multigrid', lambda: gdft.KRKS(c,k,xc='pbe').multigrid_numint())]:
    t=time.time()
    try:
        mf=mk(); e=mf.kernel(); g=mf.Gradients(); gr=arr(g.kernel())
        try: s=np.round(arr(g.get_stress()),7).tolist()
        except Exception as ex: s=f"ERR {type(ex).__name__}: {str(ex)[:150]}"
        print(f"{label}: E={e:.8f} gradmax={abs(gr).max():.2e} stress={s} t={time.time()-t:.1f}s", flush=True)
    except Exception as ex: print(label,'ERR',type(ex).__name__,str(ex)[:200], flush=True)
import traceback
H=27.211386
for label, mk in [('bands FFTDF', lambda: gdft.KRKS(c,k,xc='pbe')), ('bands GDF', lambda: gdft.KRKS(c,k,xc='pbe').density_fit())]:
    t=time.time()
    try:
        mf=mk(); mf.kernel(); X=c.get_abs_kpts([[0.5,0,0.5]]); eb,_=mf.get_bands(np.vstack([np.zeros((1,3)),X]))
        print(label, [np.round(arr(b)[:6]*H,3).tolist() for b in eb], f"t={time.time()-t:.1f}s", flush=True)
    except Exception:
        print(label,'ERR'); traceback.print_exc(limit=-3)
