"""Title: UV-Vis
Description: Computes 10 singlet excited states with CAM-B3LYP/def2-SVP TDDFT.
Device: cpu
Needs a structure: yes

This script runs a CAM-B3LYP ground-state calculation on the job's structure with PySCF, then
time-dependent DFT (TDDFT) for the 10 lowest singlet excited states. It reports the ground-state
energy, and the excitation energy, wavelength and oscillator strength of each state, and
writes the states as a CSV file.

The method and basis set are examples: change them to the ones your work needs. The structure
should already be optimised. The workbench's preset UV-Vis job adds checks this script leaves
out, such as the convergence of every state and the overlap diagnostic that flags
charge-transfer states, and it draws the broadened spectrum.

If you change the script to run on a GPU, set gpu4pyscf.tdscf._lr_eig.MAX_SPACE_INC to 20 or to
twice STATES, whichever is larger, before td.kernel(). GPU4PySCF from version 1.7.0 can otherwise
miss states, such as benzene's bright pair.
"""

from pyscf import dft, gto

import qcw_script as qcw

METHOD = "camb3lyp"
BASIS = "def2-svp"
LEVEL = f"CAM-B3LYP/{BASIS} TDDFT"
STATES = 10
HARTREE_TO_EV = 27.211386245988  # CODATA 2018
EV_NM = 1239.84198  # h c in eV nm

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
qcw.report_energy(mf.e_tot, label="Ground-state energy", method=f"CAM-B3LYP/{BASIS}")

qcw.progress(f"Computing {STATES} excited states")
td = mf.TDDFT()
td.nstates = STATES
td.kernel()
strengths = td.oscillator_strength()

with open("excited-states.csv", "w", encoding="utf-8") as out:
    out.write("state,energy_ev,wavelength_nm,oscillator_strength,converged\n")
    for i, (energy, strength) in enumerate(zip(td.e, strengths, strict=True), start=1):
        ev = float(energy) * HARTREE_TO_EV
        nm = EV_NM / ev
        qcw.report_value(f"State {i} energy", ev, unit="eV")
        qcw.report_value(f"State {i} wavelength", round(nm, 2), unit="nm")
        qcw.report_value(f"State {i} oscillator strength", round(float(strength), 5))
        out.write(f"{i},{ev:.5f},{nm:.2f},{float(strength):.5f},{bool(td.converged[i - 1])}\n")
