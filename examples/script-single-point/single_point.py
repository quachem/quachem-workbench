"""A minimal PySCF script for a script job: one Hartree-Fock energy of the job's structure.

The method and basis set are examples: change them to the ones your work needs. The script
reads the structure and reports its results with qcw_script, which the workbench's engine image
includes. Outside the workbench, qcw.structure() reads structure.xyz from the working folder and
each report is printed.
"""

from pyscf import gto, scf

import qcw_script as qcw

structure = qcw.structure()  # the job's [[molecule]], with its charge and spin
mol = gto.M(atom=structure.atom, basis="def2-svp", charge=structure.charge,
            spin=structure.spin, unit="Angstrom")
mf = scf.RHF(mol).run()

qcw.report_energy(mf.e_tot, label="SCF energy", method="HF/def2-SVP")
qcw.report_value("SCF converged", bool(mf.converged))
dipole = mf.dip_moment(verbose=0)
qcw.report_value("Dipole moment", float(sum(d * d for d in dipole) ** 0.5), unit="debye")

with open("energy.txt", "w", encoding="utf-8") as out:  # an output file of the job
    out.write(f"{mf.e_tot:.10f}\n")
