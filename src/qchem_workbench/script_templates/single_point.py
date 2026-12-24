"""Title: Single point
Description: Computes one B3LYP-D3(BJ)/def2-SVP energy of the job's structure.
Device: cpu
Needs a structure: yes

This script reads the job's structure, runs one self-consistent field (SCF) calculation with
PySCF and reports the energy. It writes a short summary to summary.txt, which the job page
lists with the job's output files.

The method and basis set are examples: change them to the ones your work needs. The
workbench's preset single-point job runs the same calculation; the presets also check the
SCF convergence for you and cite every method they use.
"""

from pyscf import dft, gto

import qcw_script as qcw

METHOD = "b3lyp-d3bj"  # B3LYP with Grimme's D3 dispersion and Becke-Johnson damping
BASIS = "def2-svp"

structure = qcw.structure()
mol = gto.M(atom=structure.atom, basis=BASIS, charge=structure.charge, spin=structure.spin,
            unit="Angstrom")

# A restricted Kohn-Sham calculation, for a closed-shell molecule.
mf = dft.RKS(mol, xc=METHOD)
mf.conv_tol = 1e-9
mf.grids.level = 3
mf.run()
if not mf.converged:
    raise SystemExit("The SCF did not converge.")

qcw.report_energy(mf.e_tot, label="SCF energy", method=f"B3LYP-D3(BJ)/{BASIS}")
qcw.report_value("SCF converged", bool(mf.converged))

with open("summary.txt", "w", encoding="utf-8") as summary:
    summary.write(f"Structure: {structure.name or 'the job structure'}\n")
    summary.write(f"Method: B3LYP-D3(BJ)/{BASIS}\n")
    summary.write(f"SCF energy: {mf.e_tot:.10f} hartree\n")
