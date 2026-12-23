"""Probe the pinned engine for the behaviours the QM/MM design relies on (plan Task 2).

Run in the full GPU engine image from the repository root:

    docker run --rm --gpus all -v "$PWD":/repo -w /repo qcw-engine-test:qmmm \
        python docs/evidence/2026-12-08-qmmm-probe/probe.py gpu   # or cpu

Each check prints one line that starts with its number.
"""

import time

import numpy as np
from pyscf import dft, gto, qmmm, scf

WATER = [("O", (-0.778803, 0.0, 1.132683)), ("H", (-0.666682, 0.764099, 1.706291)),
         ("H", (-0.666682, -0.764099, 1.706290))]
# Psi4 tests/extern1 at commit f2492db1: a TIP3P water as point charges, in ångström.
EXTERN1_COORDS = np.array([[1.649232019048, 0.0, -2.356023604706],
                           [0.544757019107, 0.0, -3.799961446760],
                           [0.544757019107, 0.0, -0.912085762652]])
EXTERN1_CHARGES = np.array([-0.834, 0.417, 0.417])
EXTERN1_REFERENCE = -76.0194112285529968


def water(basis="6-31g*", cart=False, **kw):
    return gto.M(atom=WATER, basis=basis, unit="Angstrom", cart=cart, verbose=0, **kw)


def to_np(x):
    return np.asarray(x.get() if hasattr(x, "get") else x)


def charge_gradient(mf):
    g = mf.nuc_grad_method()
    g.verbose = 0
    g_qm = to_np(g.kernel())
    dm = mf.make_rdm1()
    if dm.ndim == 3:  # an unrestricted SCF: grad_hcore_mm takes the total density
        dm = dm[0] + dm[1]
    g_mm = to_np(g.grad_hcore_mm(dm)) + to_np(g.grad_nuc_mm())
    return g_qm, g_mm


def check1():
    base = dft.RKS(water(None)).dft3c("r2scan-3c")
    base.verbose = 0
    e0 = base.kernel()
    wrapped = qmmm.mm_charge(dft.RKS(water(None)).dft3c("r2scan-3c"), [[20.0, 20.0, 20.0]],
                             [0.0], unit="Angstrom")
    wrapped.verbose = 0
    e1 = wrapped.kernel()
    summary = sorted(k for k in wrapped.scf_summary if k in ("dispersion", "gcp"))
    print(f"1 r2SCAN-3c CPU wrapped by pyscf.qmmm: |E(zero charge) - E| = {abs(e1 - e0):.2e}; "
          f"scf_summary keeps {summary}; ok={abs(e1 - e0) < 1e-10 and 'dispersion' in summary}")


def wb97x3c_pair(mol_atoms, coords, charges, spin=0, charge=0, gpu=True):
    """The CPU object and, when gpu is true, the GPU object (None otherwise); GPU4PySCF is
    imported only for the GPU one, so the CPU checks run where it is not installed."""
    mol = gto.M(atom=mol_atoms, unit="Angstrom", verbose=0, spin=spin, charge=charge)
    kind = dft.RKS if spin == 0 else dft.UKS
    cpu = qmmm.mm_charge(kind(mol).dft3c("wb97x-3c"), coords, charges, unit="Angstrom")
    cpu.verbose = 0
    if not gpu:
        return cpu, None
    from gpu4pyscf import qmmm as gqmmm
    from gpu4pyscf.dft import rks, uks

    base = kind(mol).dft3c("wb97x-3c")
    gkind = rks.RKS if spin == 0 else uks.UKS
    gpu = gqmmm.mm_charge(gkind(base.mol, xc="wb97x-3c"), coords, charges, unit="Angstrom")
    gpu.verbose = 0
    return cpu, gpu


def check2():
    cpu, gpu = wb97x3c_pair(WATER, EXTERN1_COORDS, EXTERN1_CHARGES)
    e_cpu, e_gpu = cpu.kernel(), float(gpu.kernel())
    print(f"2 wB97X-3c with three TIP3P charges: CPU {e_cpu:.10f}, GPU {e_gpu:.10f}, "
          f"|diff| = {abs(e_cpu - e_gpu):.2e}; ok={abs(e_cpu - e_gpu) < 1e-6}")


def finite_difference_charges(make, coords, charges, step_bohr=1e-4):
    step = step_bohr * 0.529177210544
    fd = np.zeros_like(coords)
    for i in range(len(coords)):
        for k in range(3):
            plus, minus = coords.copy(), coords.copy()
            plus[i, k] += step
            minus[i, k] -= step
            ep, em = make(plus).kernel(), make(minus).kernel()
            fd[i, k] = (float(ep) - float(em)) / (2 * step_bohr)
    return fd


def check3():
    for device in ("cpu", "gpu"):
        def make(c, device=device):
            mol = water()
            if device == "cpu":
                mf = qmmm.mm_charge(scf.RHF(mol), c, EXTERN1_CHARGES, unit="Angstrom")
            else:
                from gpu4pyscf import qmmm as gqmmm
                from gpu4pyscf import scf as gscf
                mf = gqmmm.mm_charge(gscf.RHF(mol), c, EXTERN1_CHARGES, unit="Angstrom")
            mf.verbose = 0
            mf.conv_tol = 1e-12
            return mf
        mf = make(EXTERN1_COORDS)
        mf.kernel()
        g_qm, g_mm = charge_gradient(mf)
        fd = finite_difference_charges(make, EXTERN1_COORDS, EXTERN1_CHARGES)
        err = np.abs(fd - g_mm).max()
        print(f"3 {device.upper()} HF/6-31G* gradient on the charges against central "
              f"differences (1e-4 bohr): max |diff| = {err:.2e} hartree/bohr; quantum-atom "
              f"gradient shape {g_qm.shape}; ok={err < 1e-5}")


def check4():
    out = {}
    for xc in ("pbe0-d3zero", "pbe0-d3bj"):
        mf = dft.RKS(water("def2-svp"), xc=xc)
        mf.verbose = 0
        mf.kernel()
        out[xc] = (mf.e_tot, mf.scf_summary.get("dispersion"))
    d0, dbj = out["pbe0-d3zero"][1], out["pbe0-d3bj"][1]
    print(f"4 pbe0-d3zero accepted: E = {out['pbe0-d3zero'][0]:.10f}, dispersion {d0}; "
          f"pbe0-d3bj dispersion {dbj}; ok={d0 is not None and dbj is not None and d0 != dbj}")


def check5():
    results = []
    for aux_cart in (False, True):
        mol = water(cart=True)
        mf = scf.RHF(mol).density_fit(auxbasis="cc-pvdz-jkfit")
        if not aux_cart:
            # Psi4 reads cc-pvdz-jkfit with its own "spherical" header whatever the orbital
            # basis uses.
            from pyscf.df import addons
            auxmol = addons.make_auxmol(mol, "cc-pvdz-jkfit")
            auxmol.cart = False
            auxmol.build(False, False)
            mf.with_df.auxmol = auxmol
        mf = qmmm.mm_charge(mf, EXTERN1_COORDS, EXTERN1_CHARGES, unit="Angstrom")
        mf.verbose = 0
        mf.conv_tol = 1e-12
        e = mf.kernel()
        results.append((aux_cart, e, abs(e - EXTERN1_REFERENCE)))
    exact = qmmm.mm_charge(scf.RHF(water(cart=True)), EXTERN1_COORDS, EXTERN1_CHARGES,
                           unit="Angstrom")
    exact.verbose = 0
    exact.conv_tol = 1e-12
    e_exact = exact.kernel()
    for aux_cart, e, d in results:
        kind = "cartesian" if aux_cart else "spherical"
        print(f"5 HF/6-31G* (cartesian, as Psi4 reads it) with DF cc-pvdz-jkfit ({kind} fitting "
              f"functions) and Psi4 extern1's charges: {e:.10f}; |E - {EXTERN1_REFERENCE}| = "
              f"{d:.2e}; ok={d < 1e-6}")
    print(f"5 the same without density fitting: {e_exact:.10f}; "
          f"|diff| = {abs(e_exact - EXTERN1_REFERENCE):.2e}")


def water_cluster(n):
    atoms = []
    for k in range(n):
        x, y, z = 3.1 * (k % 4), 3.1 * (k // 4 % 3), 3.1 * (k // 12)
        for symbol, d in WATER:
            atoms.append((symbol, (x + d[0], y + d[1], z + d[2])))
    return atoms


def random_charges(atoms, count, rng):
    xyz = np.array([a[1] for a in atoms])
    centre = xyz.mean(axis=0)
    radius = np.linalg.norm(xyz - centre, axis=1).max() + 8.0
    out = []
    while len(out) < count:
        p = centre + rng.uniform(-radius - 25, radius + 25, size=3)
        if np.linalg.norm(xyz - p, axis=1).min() >= 8.0:
            out.append(p)
    q = rng.uniform(-0.8, 0.8, size=count)
    return np.array(out), q - q.mean()


def check6_7(wanted=("cpu", "gpu")):
    rng = np.random.default_rng(7)
    atoms = water_cluster(20)
    for count, devices in ((5000, ("cpu", "gpu")), (20000, ("gpu",))):
        devices = [d for d in devices if d in wanted]
        if not devices:
            continue
        coords, charges = random_charges(atoms, count, rng)
        cpu, gpu = wb97x3c_pair(atoms, coords, charges, gpu="gpu" in devices)
        for device in devices:
            mf = cpu if device == "cpu" else gpu
            if device == "gpu":
                import cupy

                cupy.get_default_memory_pool().free_all_blocks()
                pool = cupy.get_default_memory_pool()
            start = time.perf_counter()
            mf.kernel()
            g = mf.nuc_grad_method()
            g.verbose = 0
            g.kernel()
            dm = mf.make_rdm1()
            g.grad_hcore_mm(dm)
            g.grad_nuc_mm()
            seconds = time.perf_counter() - start
            peak = f", GPU memory pool total {pool.total_bytes() / 2**30:.2f} GiB" \
                if device == "gpu" else ""
            print(f"6/7 wB97X-3c, 60 quantum atoms (20 waters), {count} charges 8 Å or more "
                  f"away, {device.upper()}: SCF, gradient and charge gradient in "
                  f"{seconds:.1f} s{peak}")


def check8():
    zinc = [("Zn", (0.0, 0.0, 0.0)), ("O", (0.0, 0.0, 2.0)), ("H", (0.76, 0.0, 2.6)),
            ("H", (-0.76, 0.0, 2.6))]
    iron = [("Fe", (0.0, 0.0, 0.0)), ("O", (0.0, 0.0, 2.1)), ("H", (0.76, 0.0, 2.7)),
            ("H", (-0.76, 0.0, 2.7))]
    coords = np.array([[0.0, 3.5, 0.0], [3.5, 0.0, 0.0]])
    charges = np.array([-0.5, -0.5])
    for label, atoms, charge, spin in (("[Zn(H2O)]+ doublet", zinc, 1, 1),
                                       ("[Fe(H2O)]2+ quintet", iron, 2, 4)):
        try:
            cpu, gpu = wb97x3c_pair(atoms, coords, charges, spin=spin, charge=charge)
            e_cpu, e_gpu = cpu.kernel(), float(gpu.kernel())
            gc = charge_gradient(cpu)[1]
            gg = charge_gradient(gpu)[1]
            print(f"8 wB97X-3c UKS {label}: CPU {e_cpu:.8f} (converged {cpu.converged}), GPU "
                  f"{e_gpu:.8f} (converged {gpu.converged}), |dE| = {abs(e_cpu - e_gpu):.1e}, "
                  f"max |dgrad on charges| = {np.abs(gc - gg).max():.1e}")
        except Exception as exc:  # noqa: BLE001 - the probe reports every failure
            print(f"8 wB97X-3c UKS {label}: failed: {type(exc).__name__}: {exc}")
        try:
            mol = gto.M(atom=atoms, unit="Angstrom", basis="def2-svp", ecp="def2-svp",
                        charge=charge, spin=spin, verbose=0)
            cpu = qmmm.mm_charge(dft.UKS(mol, xc="pbe0-d3bj"), coords, charges,
                                 unit="Angstrom")
            from gpu4pyscf import qmmm as gqmmm
            from gpu4pyscf.dft import uks
            gpu = gqmmm.mm_charge(uks.UKS(mol, xc="pbe0-d3bj"), coords, charges,
                                  unit="Angstrom")
            cpu.verbose = gpu.verbose = 0
            e_cpu, e_gpu = cpu.kernel(), float(gpu.kernel())
            gc, gg = charge_gradient(cpu)[1], charge_gradient(gpu)[1]
            print(f"8 PBE0-D3(BJ)/def2-SVP UKS {label}: CPU {e_cpu:.8f}, GPU {e_gpu:.8f}, "
                  f"|dE| = {abs(e_cpu - e_gpu):.1e}, max |dgrad on charges| = "
                  f"{np.abs(gc - gg).max():.1e}")
        except Exception as exc:  # noqa: BLE001
            print(f"8 PBE0-D3(BJ)/def2-SVP UKS {label}: failed: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    import sys

    import pyscf
    try:  # the CPU part also runs where GPU4PySCF is not installed
        import gpu4pyscf
        gpu4pyscf_version = gpu4pyscf.__version__
    except ImportError:
        gpu4pyscf_version = "not installed"
    print(f"PySCF {pyscf.__version__}, GPU4PySCF {gpu4pyscf_version}")
    # "gpu": the checks that need the GPU; "cpu": the others, with the CPU timing.
    part = sys.argv[1] if len(sys.argv) > 1 else "all"
    checks = {"gpu": (check2, check3, check8, lambda: check6_7(("gpu",))),
              "cpu": (check1, check4, check5, lambda: check6_7(("cpu",)))}
    for check in checks.get(part, checks["cpu"] + checks["gpu"]):
        try:
            check()
        except Exception as exc:  # noqa: BLE001
            print(f"{getattr(check, '__name__', 'check')} failed: {type(exc).__name__}: {exc}")
