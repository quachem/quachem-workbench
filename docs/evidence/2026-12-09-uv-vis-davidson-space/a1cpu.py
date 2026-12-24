"""Singlet TDDFT states of a QUESTDB structure in aug-cc-pVTZ on the CPU, with each state's
irrep (PySCF's frame) from its dominant orbital pair and the <r^2> of the pair's virtual orbital.
Usage: python a1cpu.py molecule xc nstates [frozen] [grid]
frozen: number of frozen core orbitals (default 0); grid: 'ultrafine' for (99, 590)."""
import sys
import numpy as np
from pyscf import gto, dft, symm

H2EV = 27.211386245988
name, xc, nstates = sys.argv[1], sys.argv[2], int(sys.argv[3])
frozen = int(sys.argv[4]) if len(sys.argv) > 4 else 0
grid = sys.argv[5] if len(sys.argv) > 5 else "level3"
lines = open(f"./{name}.xyz").read().splitlines()[2:]
atom = [(l.split()[0], tuple(float(v) for v in l.split()[1:4])) for l in lines if l.strip()]
mol = gto.M(atom=atom, basis="aug-cc-pvtz", symmetry=True, verbose=0)
mf = dft.RKS(mol, xc=xc)
mf.conv_tol = 1e-9
if grid == "ultrafine":
    mf.grids.atom_grid = (99, 590)
else:
    mf.grids.level = 3
mf.kernel()
orbsym = symm.label_orb_symm(mol, mol.irrep_id, mol.symm_orb, mf.mo_coeff)
names = dict(zip(mol.irrep_id, mol.irrep_name))
r2 = mol.intor("int1e_r2")
nocc = mol.nelectron // 2
td = mf.TDDFT(frozen=frozen) if frozen else mf.TDDFT()
td.nstates = nstates
td.conv_tol = 1e-5
td.max_cycle = 100
td.kernel()
f = td.oscillator_strength(gauge="length")
print(f"{name} {xc} frozen={frozen} grid={grid} group={mol.groupname} conv={all(td.converged)}")
for k, (e, (x, y)) in enumerate(zip(td.e, td.xy)):
    w = x ** 2 - y ** 2
    i, a = np.unravel_index(np.argmax(w), w.shape)
    i += frozen
    a += nocc
    c = mf.mo_coeff[:, a]
    irrep = names[orbsym[i] ^ orbsym[a]]
    print(f"  {k + 1:2d} {e * H2EV:8.4f} eV f={f[k]:.4f} {irrep:3s} "
          f"HOMO-{nocc - 1 - i}->LUMO+{a - nocc} ({names[orbsym[i]]}->{names[orbsym[a]]}) "
          f"w={w.max() / w.sum():.2f} <r2>_virt={c @ r2 @ c:6.1f}")
