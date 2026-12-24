# QM/MM

A QM/MM job computes part of a protein, its quantum region, with DFT, and the rest of the protein and its water with the Amber force fields. QM/MM is unvalidated: every job and result carries "QM/MM is unvalidated. Please check your work.", and a quantum region with a metal also carries "Metals are unvalidated. Please check your work."

## Preparing a protein

A preparation job reads a PDB or mmCIF file and writes a protein system for QM/MM. PDBFixer adds missing heavy atoms of the residues present, PROPKA 3 predicts each titratable residue's pKa and the job picks its state at the pH you give, OpenMM adds hydrogens and an 8 Å layer of TIP3P water, and a short minimisation relaxes the hydrogens and water with the heavy atoms restrained. Missing residues are not built: a chain break becomes two charged termini, and the result lists it. Ligands, cofactors and other heterogens are removed, and water and ions are kept.

```toml
[prepare]
structure = "1l2y.pdb"
ph = 7.0                        # provisional default
remove_waters = false
force_field = "amber-ff14sb-tip3p"
states = [{ chain = "A", residue_number = 57, state = "HID" }]   # optional: your own choice
```

`qcw jobs result <job>` lists the pKa values and states, and `qcw jobs system <job> > prepared.system.json` writes the prepared system. In the interface, the preparation's page has "Start QM/MM from this structure".

## The job file

A QM/MM job reads a protein system (`ProteinSystem`, written by the preparation job) and one or more setups (`QmmmSetup`: the system's content hash, the quantum atoms by index, their charge and multiplicity). Several setups make a job set. In the interface, "Choose the quantum region in the 3D editor" on the QM/MM form opens the system; type `qmregion` with a selection and choose "Use this quantum region". From the command line, `qcw edit run prepared.system.json -c "qmregion ..." --out reactant.qmmm.json --format qmmm` writes the setup. Side chains can be cut cleanly at the CA-CB bond: `qmregion resi 57 and sidechain` takes one, and `qmregion (byres within 4 of resi 57) and sidechain and not resn PRO` takes those near residue 57 (a proline's side chain is bonded to the backbone nitrogen, so it cannot be cut this way). The editor applies the job's own check, and when it refuses a selection that cuts peptide bonds it names the command that works. You can also write the setup file by hand and check it with `qcw qmmm check system.json setup.json`.

```toml
[qmmm]
setup = ["reactant.qmmm.json", "product.qmmm.json"]
system = "mpro.system.json"
task = "opt"                     # "single-point" (the default) or "opt"
method = "wb97x-3c"              # optional; ωB97X-3c is the default
boundary_charges = "rcd"         # optional; "rcd" (the default) or "z1"
movable_radius_angstrom = 5.0    # optional
```

Run it with `qcw run qmmm.toml`, or use New job, Protein (QM/MM), in the interface. The workbench checks each setup before the job starts, and refuses one whose cut bonds are not single bonds from an sp3 carbon, that cuts a bond to a metal, that splits a ligand, or whose charge does not match the formal charges of its atoms. The 3D editor runs the same check while you select (`POST /api/v1/qmmm/check`).

## Reading the result

`qcw jobs result <job>` prints the total energy and its parts: the embedded quantum region, the classical energy, and within it the environment, the quantum-classical Lennard-Jones contact and the bonded terms across the boundary, in hartree and kJ/mol. The job folder's `output/` holds the whole system as `system.pdb` and `system.cif` and the quantum region with its link atoms as `quantum-region.xyz`.

Compare energies only between jobs with the same partition hash: the same system, quantum atoms, boundary scheme and fixed atoms. Each structure is one snapshot of the environment, and energies from minimised structures can vary by tens of kJ/mol with the starting structure.

## Limits

Up to 20,000 atoms, 150 quantum atoms with their link atoms, and 500 movable atoms. Single points and optimisations only; no frequencies, transition states, excited states or periodic boundaries. The environment is not polarised by the quantum region. High-spin transition-metal states may not converge with the default SCF settings: an iron(II) quintet did not in the engine's own test, and such a setup carries a warning.
