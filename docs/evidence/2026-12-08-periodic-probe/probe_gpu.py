import time, numpy as np, traceback
from pyscf.pbc import gto
from gpu4pyscf.pbc import dft as gdft
H=27.211386
def si(a=5.431, basis='gth-dzvp', dim=3):
    c = gto.Cell(); c.a = (np.ones((3,3))-np.eye(3))*a/2
    c.atom=[['Si',(0,0,0)],['Si',(a/4,a/4,a/4)]]; c.basis=basis; c.pseudo='gth-pbe'; c.verbose=0; c.build(); return c
def gap(mf):
    me=[np.asarray(m.get() if hasattr(m,'get') else m) for m in mf.mo_energy]; mo=[np.asarray(o.get() if hasattr(o,'get') else o) for o in mf.mo_occ]
    return (min(m[o==0].min() for m,o in zip(me,mo))-max(m[o>0].max() for m,o in zip(me,mo)))*H
def run(label, f):
    t=time.time()
    try:
        out=f(); print(f"{label}: {out} t={time.time()-t:.1f}s", flush=True)
    except Exception as e:
        print(f"{label}: ERR {type(e).__name__}: {str(e)[:200]} t={time.time()-t:.1f}s", flush=True)
c=si(); k3=c.make_kpts([3,3,3]); k2=c.make_kpts([2,2,2])
def gdf_pbe():
    mf=gdft.KRKS(c,k3,xc='pbe').density_fit(); e=mf.kernel(); g=mf.Gradients()
    s=g.get_stress(); gr=g.kernel()
    return f"E={e:.8f} gap={gap(mf):.3f} gradmax={float(abs(gr).max()):.2e} stress={np.round(np.asarray(s.get() if hasattr(s,'get') else s),6).tolist()}"
def fft_pbe():
    mf=gdft.KRKS(c,k3,xc='pbe'); e=mf.kernel(); return f"E={e:.8f} gap={gap(mf):.3f} df={type(mf.with_df).__name__}"
def mg_pbe():
    mf=gdft.KRKS(c,k3,xc='pbe'); mf._numint=mf.multigrid_numint(); e=mf.kernel(); g=mf.Gradients(); s=g.get_stress()
    return f"E={e:.8f} gap={gap(mf):.3f} stress={np.round(np.asarray(s.get() if hasattr(s,'get') else s),6).tolist()}"
def pbe0():
    mf=gdft.KRKS(c,k2,xc='pbe0').density_fit(); e=mf.kernel(); return f"E={e:.8f} gap={gap(mf):.3f}"
def hse():
    mf=gdft.KRKS(c,k2,xc='hse06').density_fit(); e=mf.kernel(); return f"E={e:.8f} gap={gap(mf):.3f}"
def r2scan():
    mf=gdft.KRKS(c,k2,xc='r2scan').density_fit(); e=mf.kernel(); return f"E={e:.8f} gap={gap(mf):.3f}"
def molopt():
    cc=si(basis='gth-dzvp-molopt-sr'); mf=gdft.KRKS(cc,cc.make_kpts([3,3,3]),xc='pbe').density_fit(); e=mf.kernel(); return f"nao={cc.nao} E={e:.8f} gap={gap(mf):.3f}"
def bands():
    mf=gdft.KRKS(c,k3,xc='pbe').density_fit(); mf.kernel()
    X=c.get_abs_kpts([[0.5,0,0.5]]); eb,_=mf.get_bands(np.vstack([np.zeros((1,3)),X]))
    return [np.round(np.asarray(b.get() if hasattr(b,'get') else b)[:6]*H,3).tolist() for b in eb]
def slab2d():
    s=gto.Cell(); s.a=np.diag([3.0,3.0,20.0]); s.atom='H 0 0 0; H 0 0 0.74'; s.basis='gth-dzvp'; s.pseudo='gth-pbe'; s.dimension=2; s.verbose=0; s.build()
    mf=gdft.KRKS(s,s.make_kpts([2,2,1]),xc='pbe').density_fit(); e=mf.kernel(); return f"dim2 E={e:.8f}"
for l,f in [('GDF PBE k333 +grad+stress',gdf_pbe),('default-DF PBE k333',fft_pbe),('multigrid PBE k333 +stress',mg_pbe),('GDF PBE0 k222',pbe0),('GDF HSE06 k222',hse),('GDF r2SCAN k222',r2scan),('GDF PBE molopt-sr k333',molopt),('bands G,X',bands),('dimension=2 H2 layer',slab2d)]:
    run(l,f)
