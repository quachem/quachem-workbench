import time, numpy as np, sys
from pyscf.pbc import gto, dft
from pyscf.pbc.grad import krks_stress
a = float(sys.argv[1]) if len(sys.argv) > 1 else 5.431
def cell_si(a, basis='gth-dzvp'):
    c = gto.Cell()
    c.a = (np.ones((3,3)) - np.eye(3)) * a/2
    c.atom = [['Si',(0,0,0)],['Si',(a/4,a/4,a/4)]]
    c.basis = basis; c.pseudo = 'gth-pbe'; c.verbose = 0
    c.build(); return c
c = cell_si(a)
for mesh in ([2,2,2],[3,3,3],[4,4,4]):
    kpts = c.make_kpts(mesh)
    for df in ('GDF','FFTDF'):
        t=time.time()
        mf = dft.KRKS(c, kpts, xc='pbe')
        if df=='GDF': mf = mf.density_fit()
        e = mf.kernel()
        homo = max(m[o>0].max() for m,o in zip(mf.mo_energy, mf.mo_occ))
        lumo = min(m[o==0].min() for m,o in zip(mf.mo_energy, mf.mo_occ))
        print(f"Si a={a} k={mesh} {df} nao={c.nao} E={e:.8f} gap_on_mesh_eV={(lumo-homo)*27.211386:.3f} t={time.time()-t:.1f}s conv={mf.converged}", flush=True)
        if mesh==[3,3,3] and df=='FFTDF':
            t=time.time(); g = mf.nuc_grad_method().kernel(); print("grad max", abs(g).max(), f"{time.time()-t:.1f}s", flush=True)
            t=time.time(); s = krks_stress.kernel(mf.Gradients()); print("stress au", np.round(s,6).tolist(), f"{time.time()-t:.1f}s", flush=True)
        if mesh==[3,3,3] and df=='GDF':
            try:
                g = mf.nuc_grad_method().kernel(); print("GDF grad ok", abs(g).max())
            except Exception as ex: print("GDF grad ERR", type(ex).__name__, ex)
# hybrid
kpts = c.make_kpts([2,2,2]); t=time.time()
mf = dft.KRKS(c, kpts, xc='pbe0').density_fit(); e=mf.kernel()
homo = max(m[o>0].max() for m,o in zip(mf.mo_energy, mf.mo_occ)); lumo = min(m[o==0].min() for m,o in zip(mf.mo_energy, mf.mo_occ))
print(f"PBE0 k=222 GDF E={e:.8f} gap_eV={(lumo-homo)*27.211386:.3f} t={time.time()-t:.1f}s")
# band structure along a few k points (non-SCF)
kband = c.make_kpts([1,1,1]) ; X = c.get_abs_kpts([[0.5,0,0.5]]); G=np.zeros((1,3))
mf = dft.KRKS(c, c.make_kpts([3,3,3]), xc='pbe').density_fit(); mf.kernel()
eb, cb = mf.get_bands(np.vstack([G,X]))
print("bands G,X (eV) first 6:", [np.round(np.array(b[:6])*27.211386,3).tolist() for b in eb])
