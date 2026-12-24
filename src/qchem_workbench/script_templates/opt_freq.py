"""Title: Optimisation and frequencies
Description: Optimises the structure with B3LYP-D3(BJ)/def2-SVP, then computes its frequencies.
Device: cpu
Needs a structure: yes

This script optimises the job's structure with PySCF and the geomeTRIC optimiser, computes
the Hessian at the optimised structure, and from it the harmonic frequencies, the zero-point
energy, and the enthalpy and Gibbs free energy at 298.15 K and 1 atm. It reports the energies,
the optimised structure and the number of imaginary frequencies, and writes the frequencies
and a summary as text files.

The method and basis set are examples: change them to the ones your work needs. The
workbench's preset job adds checks this script leaves out: the minimum check with the
residual gradient at the frequency grid, and the symmetry number that the rotational entropy
needs. PySCF's thermo.thermo finds the symmetry number from the structure here, so check it
for your molecule.
"""

from pyscf import dft, gto
from pyscf.geomopt.geometric_solver import optimize
from pyscf.hessian import thermo

import qcw_script as qcw

METHOD = "b3lyp-d3bj"  # B3LYP with Grimme's D3 dispersion and Becke-Johnson damping
BASIS = "def2-svp"
LEVEL = f"B3LYP-D3(BJ)/{BASIS}"
TEMPERATURE_K = 298.15
PRESSURE_PA = 101325.0

structure = qcw.structure()
mol = gto.M(atom=structure.atom, basis=BASIS, charge=structure.charge, spin=structure.spin,
            unit="Angstrom")


def scf(molecule):
    """A converged restricted Kohn-Sham calculation, for a closed-shell molecule."""
    mf = dft.RKS(molecule, xc=METHOD)
    mf.conv_tol = 1e-9
    mf.grids.level = 3
    mf.run()
    if not mf.converged:
        raise SystemExit("The SCF did not converge.")
    return mf


qcw.progress("Optimising the structure")
optimised = optimize(scf(mol), maxsteps=100)
mf = scf(optimised)
qcw.report_energy(mf.e_tot, label="Optimised energy", method=LEVEL)
qcw.report_structure(optimised, label="Optimised structure")

qcw.progress("Computing the Hessian")
hessian = mf.Hessian().kernel()
# With imaginary_freq=False, PySCF gives an imaginary frequency as a negative number.
modes = thermo.harmonic_analysis(optimised, hessian, imaginary_freq=False)
frequencies = [float(f) for f in modes["freq_wavenumber"]]
imaginary = [f for f in frequencies if f < 0]

data = thermo.thermo(mf, modes["freq_au"], TEMPERATURE_K, PRESSURE_PA)
zpe, enthalpy, gibbs = data["ZPE"][0], data["H_tot"][0], data["G_tot"][0]

qcw.report_value("Imaginary frequencies", len(imaginary))
qcw.report_value("Zero-point energy", float(zpe), unit="hartree")
qcw.report_energy(float(enthalpy), label=f"Enthalpy at {TEMPERATURE_K} K", method=LEVEL)
qcw.report_energy(float(gibbs), label=f"Gibbs free energy at {TEMPERATURE_K} K", method=LEVEL)

with open("frequencies.txt", "w", encoding="utf-8") as out:
    out.write("# harmonic frequencies in cm-1; imaginary ones are negative\n")
    for value in frequencies:
        out.write(f"{value:.2f}\n")
with open("summary.txt", "w", encoding="utf-8") as summary:
    summary.write(f"Method: {LEVEL}\n")
    summary.write(f"Optimised energy: {mf.e_tot:.10f} hartree\n")
    summary.write(f"Imaginary frequencies: {len(imaginary)}\n")
    summary.write(f"Zero-point energy: {zpe:.10f} hartree\n")
    summary.write(f"Enthalpy at {TEMPERATURE_K} K: {enthalpy:.10f} hartree\n")
    summary.write(f"Gibbs free energy at {TEMPERATURE_K} K: {gibbs:.10f} hartree\n")
