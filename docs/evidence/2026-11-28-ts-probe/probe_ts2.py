# docs/evidence/2026-11-28-ts-probe/probe_ts2.py
"""Transition-state routes probe for the TS plan (2026-11-28). Runs in the engine image. Not a
validation run. HF/def2-SVP, SCF conv_tol 1e-9."""
import inspect, os, sys, tempfile, time, traceback, warnings
import numpy as np
warnings.filterwarnings("ignore")
import geometric.optimize
from pyscf import gto, scf
from pyscf.geomopt import geometric_solver
from pyscf.hessian import thermo

GUESS = "C 0 0 0\nN 1.18 0 0\nH 0.40 1.13 0"   # probe_ts.py GUESS
HCN_XYZ = "C 0 0 0\nN 1.156 0 0\nH -1.065 0 0"
TS = "C -0.0198 0.1311 0\nN 1.1066 -0.1692 0\nH 0.4931 1.1684 0"   # probe-ts-cpu.txt, TRIC search
WATER = "O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692"
H2O2 = "O 0 0.7375 -0.0528\nO 0 -0.7375 -0.0528\nH 0.8190 0.8170 0.4220\nH -0.8190 -0.8170 0.4220"
LOG_INI = os.path.join(os.path.dirname(geometric_solver.__file__), "log.ini")


def rhf(atom, gpu=False):
    mol = gto.M(atom=atom, basis="def2-svp", verbose=0)
    if gpu:
        from gpu4pyscf import scf as gscf
        mf = gscf.RHF(mol)
    else:
        mf = scf.RHF(mol)
    mf.conv_tol = 1e-9
    return mf


def flat_hessian(mf):
    mf.kernel()
    h = mf.Hessian().kernel()
    h = h.get() if hasattr(h, "get") else h
    n = mf.mol.natm
    return h.transpose(0, 2, 1, 3).reshape(3 * n, 3 * n), h


def section(title):
    print(f"\n=== {title} ===", flush=True)


def dihedral(c, i, j, k, l):
    b0, b1, b2 = c[j] - c[i], c[k] - c[j], c[l] - c[k]
    n1, n2 = np.cross(b0, b1), np.cross(b1, b2)
    return np.degrees(np.arctan2(np.dot(np.cross(n1, n2), b1 / np.linalg.norm(b1)), np.dot(n1, n2)))


if __name__ == "__main__":
    gpu = "--gpu" in sys.argv
    section("(a) PySCF _make_hessian and kernel sources")
    print(inspect.getsource(geometric_solver._make_hessian)[:2500])
    print("\n".join(l for l in inspect.getsource(geometric_solver.kernel).splitlines()
                    if "hessian" in l or "run_optimizer" in l or "engine" in l))
    section("(a) TS search from a Hessian file written by the probe")
    flat, _ = flat_hessian(rhf(GUESS))
    path = os.path.join(tempfile.mkdtemp(), "guess.hess")
    np.savetxt(path, flat)
    evals = []
    conv, m = geometric_solver.kernel(rhf(GUESS), transition=True, hessian=f"file:{path}", maxsteps=100,
                                      callback=lambda env: evals.append((float(env["energy"]), sorted(env))))
    print(f"converged={conv} evaluations={len(evals)} E={evals[-1][0]:.8f}")
    print("callback keys:", evals[0][1])
    section("(b) IRC through run_optimizer with the topology built: what it returns")
    original = geometric.optimize.get_molecule_engine

    def patched(**kw):
        M, eng = original(**kw)
        M.build_topology()
        return M, eng

    geometric.optimize.get_molecule_engine = patched
    try:
        flat_ts, _ = flat_hessian(rhf(TS))
        hpath = os.path.join(tempfile.mkdtemp(), "ts.hess")
        np.savetxt(hpath, flat_ts)
        mf_ts = rhf(TS)
        mf_ts.kernel()
        engine = geometric_solver.PySCFEngine(mf_ts.nuc_grad_method().as_scanner())
        work = tempfile.mkdtemp()
        print("PySCFEngine signature:", inspect.signature(geometric_solver.PySCFEngine.__init__))
        progress = geometric.optimize.run_optimizer(customengine=engine, input=os.path.join(work, "irc"),
                                                    irc=True, hessian=f"file:{hpath}", maxiter=300, logIni=LOG_INI)
        print("returned type:", type(progress).__name__, "frames:", len(progress))
        print("energies:", [round(e, 7) for e in progress.qm_energies])
        print("files written:", sorted(os.listdir(work)))
        for name in sorted(os.listdir(work)):
            if name.endswith(".xyz"):
                print(name, "first lines:", open(os.path.join(work, name)).read()[:400])
    except Exception:
        traceback.print_exc()
    finally:
        geometric.optimize.get_molecule_engine = original
    section("(c) thermo.thermo with an imaginary mode, and norm_mode")
    mf_ts = rhf(TS)
    mf_ts.kernel()
    modes = thermo.harmonic_analysis(mf_ts.mol, mf_ts.Hessian().kernel(), imaginary_freq=False)
    print("freq_wavenumber:", np.round(modes["freq_wavenumber"], 2))
    every = thermo.thermo(mf_ts, modes["freq_au"], 298.15, 101325)
    real = thermo.thermo(mf_ts, modes["freq_au"][modes["freq_au"] > 0], 298.15, 101325)
    print("ZPE all modes:", every["ZPE"], "ZPE real only:", real["ZPE"])
    nm = np.asarray(modes["norm_mode"])
    print("norm_mode shape:", nm.shape, "norms:", np.round(np.linalg.norm(nm.reshape(nm.shape[0], -1), axis=1), 6))
    section("(d) $set constraints")
    cases = (("distance", WATER, "distance 1 2 1.05", lambda c: np.linalg.norm(c[0] - c[1])),
             ("angle", WATER, "angle 2 1 3 95.0", lambda c: np.degrees(np.arccos(
                 np.dot(c[1] - c[0], c[2] - c[0]) / np.linalg.norm(c[1] - c[0]) / np.linalg.norm(c[2] - c[0])))),
             ("dihedral", H2O2, "dihedral 3 1 2 4 150.0", lambda c: dihedral(c, 2, 0, 1, 3)))
    for name, atom, line, measure in cases:
        cpath = os.path.join(tempfile.mkdtemp(), "constraints.txt")
        with open(cpath, "w") as fh:
            fh.write("$set\n" + line + "\n")
        try:
            conv, mc = geometric_solver.kernel(rhf(atom), constraints=cpath, maxsteps=100)
            print(f"{name}: converged={conv} target {line.split()[-1]} achieved {measure(mc.atom_coords(unit='Angstrom')):.5f}")
        except Exception as exc:
            print(f"{name}: FAILED {type(exc).__name__}: {exc}")
    section("(e) geomeTRIC NEB with PySCF's engine")
    try:
        import geometric.neb as neb
        print("geometric.neb names:", [n for n in dir(neb) if not n.startswith("_")])
        print(inspect.getsource(neb)[:200])
        # geometric-neb builds an ElasticBand from a molecule holding the chain's images and runs
        # OptimizeChain (geometric/neb.py, main). The chain here is a linear interpolation of 7
        # images from HCN to HNC, with PySCF's engine, climbing image on, at most 50 cycles.
        from geometric.molecule import Molecule as GMolecule
        from geometric.params import NEBParams
        hcn = np.array([[0, 0, 0], [1.156, 0, 0], [-1.065, 0, 0]], float)
        # HNC with the C and N of HCN in place, so the hydrogen moves from C to N.
        hnc = np.array([[0, 0, 0], [1.17, 0, 0], [2.165, 0, 0]], float)
        # Bend the path so the images are not collinear (a linear chain has no barrier to climb).
        chain_xyz = []
        for i in range(7):
            t = i / 6
            xyz = (1 - t) * hcn + t * hnc
            xyz[2, 1] += 1.1 * np.sin(np.pi * t)
            chain_xyz.append(xyz)
        M = GMolecule()
        M.elem = ["C", "N", "H"]
        M.xyzs = chain_xyz
        M.comms = [f"image {i}" for i in range(7)]
        engine = geometric_solver.PySCFEngine(rhf(HCN_XYZ).nuc_grad_method().as_scanner())
        engine.M = M
        params = NEBParams(images=7, neb_maxcyc=50, climb=0.5, align=False)
        tmp = tempfile.mkdtemp()
        chain = neb.ElasticBand(M, engine=engine, tmpdir=tmp, params=params, plain=0)
        t0 = time.perf_counter()
        neb.OptimizeChain(chain, engine, params)
        top = max(range(len(chain)), key=lambda i: chain.Structures[i].energy)
        print(f"NEB ran in {time.perf_counter() - t0:.1f}s; highest image {top} energy "
              f"{chain.Structures[top].energy:.8f}")
        print("image energies:", [round(float(st.energy), 7) for st in chain.Structures])
    except Exception as exc:
        print(f"NEB FAILED {type(exc).__name__}: {exc}")
        traceback.print_exc(limit=6)
    if gpu:
        section("(f) TS search on the GPU")
        t0 = time.perf_counter()
        conv, mg = geometric_solver.kernel(rhf(GUESS, gpu=True), transition=True, hessian=True, maxsteps=100)
        print(f"gpu converged={conv} {time.perf_counter() - t0:.1f}s")
