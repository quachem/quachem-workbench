# QM/MM

A QM/MM job computes part of a protein, its quantum region, with DFT, and the rest of the protein and its water with the Amber force fields. QM/MM is unvalidated: every job and result carries "QM/MM is unvalidated. Please check your work.", and a quantum region with a metal also carries "Metals are unvalidated. Please check your work."

## The job file

A QM/MM job reads a protein system (`ProteinSystem`, written by the preparation job or by the import of your Amber topology) and one or more setups (`QmmmSetup`, written by the 3D editor when you select the quantum region). Several setups make a job set.

```toml
[qmmm]
setup = ["reactant.qmmm.json", "product.qmmm.json"]
system = "mpro.system.json"
topology = "mpro.prmtop"        # only for a system from your own Amber topology
task = "opt"                     # "single-point" (the default) or "opt"
method = "wb97x-3c"              # optional; ωB97X-3c is the default
boundary_charges = "rcd"         # optional; "rcd" (the default) or "z1"
movable_radius_angstrom = 5.0    # optional
```

Run it with `qcw run qmmm.toml`. The workbench checks each setup before the job starts, and refuses one whose cut bonds are not single bonds from an sp3 carbon, that cuts a bond to a metal, that splits a ligand, or whose charge does not match the formal charges of its atoms. The 3D editor runs the same check while you select (`POST /api/v1/qmmm/check`).

## Reading the result

`qcw jobs result <job>` prints the total energy and its parts: the embedded quantum region, the classical energy, and within it the environment, the quantum-classical Lennard-Jones contact and the bonded terms across the boundary, in hartree and kJ/mol. The job folder's `output/` holds the whole system as `system.pdb` and `system.cif` and the quantum region with its link atoms as `quantum-region.xyz`.

Compare energies only between jobs with the same partition hash: the same system, quantum atoms, boundary scheme and fixed atoms. Each structure is one snapshot of the environment, and energies from minimised structures can vary by tens of kJ/mol with the starting structure.

## Limits

Up to 20,000 atoms, 150 quantum atoms with their link atoms, and 500 movable atoms. Single points and optimisations only; no frequencies, transition states, excited states or periodic boundaries. The environment is not polarised by the quantum region. Protein preparation from a PDB entry and the editor's QM/MM selection are planned.
