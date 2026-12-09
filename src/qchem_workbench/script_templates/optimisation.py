"""Title: Optimisation
Description: Optimises the job's structure with B3LYP-D3(BJ)/def2-SVP.
Device: cpu
Needs a structure: yes

This script reads the job's structure and optimises it with PySCF and the geomeTRIC
optimiser. It reports the energy and structure it started from, the optimised structure and
its energy, and writes a summary and the optimised structure as XYZ text.

The method and basis set are examples: change them to the ones your work needs. The
workbench's preset optimisation also checks the residual gradient of the final structure,
which this script leaves out; run a frequency calculation to check that the structure is a
minimum.
"""

from pyscf import dft, gto
from pyscf.geomopt.geometric_solver import optimize

import qcw_script as qcw

METHOD = "b3lyp-d3bj"  # B3LYP with Grimme's D3 dispersion and Becke-Johnson damping
BASIS = "def2-svp"
LEVEL = f"B3LYP-D3(BJ)/{BASIS}"

structure = qcw.structure()
mol = gto.M(atom=structure.atom, basis=BASIS, charge=structure.charge, spin=structure.spin,
            unit="Angstrom")

# A restricted Kohn-Sham calculation, for a closed-shell molecule.
mf = dft.RKS(mol, xc=METHOD)
mf.conv_tol = 1e-9
mf.grids.level = 3
mf.run()
qcw.report_energy(mf.e_tot, label="Starting energy", method=LEVEL)

qcw.progress("Optimising the structure")
optimised = optimize(mf, maxsteps=100)

# The SCF once more at the optimised structure, for its energy.
final = dft.RKS(optimised, xc=METHOD)
final.conv_tol = 1e-9
final.grids.level = 3
final.run()
if not final.converged:
    raise SystemExit("The SCF at the optimised structure did not converge.")

qcw.report_energy(final.e_tot, label="Optimised energy", method=LEVEL)
qcw.report_structure(optimised, label="Optimised structure")

coordinates = optimised.atom_coords(unit="Angstrom")
with open("optimised.xyz", "w", encoding="utf-8") as xyz:
    xyz.write(f"{optimised.natm}\noptimised with {LEVEL}\n")
    for i in range(optimised.natm):
        x, y, z = coordinates[i]
        xyz.write(f"{optimised.atom_symbol(i)} {x:.8f} {y:.8f} {z:.8f}\n")
with open("summary.txt", "w", encoding="utf-8") as summary:
    summary.write(f"Method: {LEVEL}\n")
    summary.write(f"Starting energy: {mf.e_tot:.10f} hartree\n")
    summary.write(f"Optimised energy: {final.e_tot:.10f} hartree\n")
