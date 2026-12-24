# QM/MM for proteins: design

Status: **design written 2026-12-08; the developer approved the decisions and the dependencies below on 2026-12-08.** QM/MM is a planned feature. Every chemistry default is provisional until the chemist collaborator reviews it.

A biochemist computes an enzyme active site, a cofactor or a bound ligand with DFT while the rest of the protein and the surrounding water act on it as a classical environment. The workbench computes the quantum region with PySCF or GPU4PySCF and the classical region with the Amber force fields through OpenMM, joins them with hydrogen link atoms across cut covalent bonds, and lets the quantum density feel every classical charge (electrostatic embedding). The first version offers single points and optimisations with a movable shell of nearby residues and water.

## Decisions (decided 2026-12-08)

1. **Decided: where structures come from.** The researcher imports a PDB entry or file in the 3D editor (the protein editor design on branch `editors-rd-design`), and the workbench prepares it: missing heavy atoms, protonation states at a chosen pH, hydrogens, a layer of water and a short restrained relaxation. A computational chemist who already has an Amber topology (`prmtop`) from their own preparation can import it with its coordinates instead, and the workbench takes every charge and parameter from that file. **Recommendation:** offer both routes. The second covers ligands and cofactors that the first version cannot parameterise, and OpenMM reads `prmtop` files without AmberTools.
2. **Decided: how much of the environment moves in an optimisation.** Published practice relaxes residues and water within about 6 Å of the quantum region (Sun and Ryde 2025 relaxed 534 to 891 atoms), often with microiterations that alternate quantum and classical steps. **Recommendation:** one optimiser (geomeTRIC, as for other optimisations) moves the quantum atoms and every whole residue or water with an atom within 5 Å of them, up to 500 movable atoms in all, and the rest stays fixed. This computes the exact QM/MM gradient at every step and needs no approximate charges. Microiterations come later if the size benchmark (plan Task 32) shows that larger shells are needed.
3. **Decided: how charges are handled at a cut bond.** The charge of the classical atom bonded to the quantum region would sit about 1.5 Å from the quantum density and distort it. Sun and Ryde showed that the choice of scheme moves a reaction energy by up to 52 kJ/mol. **Recommendation:** the redistributed charge and dipole scheme (RCD, Lin and Truhlar 2005) by default, which ComQum and ORCA both implement and on which they agree to 1 kJ/mol, and the simpler Z1 scheme (that atom's charge removed) as an option, because many published studies use it.
4. **Decided: the default quantum method.** **Recommendation:** ωB97X-3c, which runs on the GPU and was designed for near triple-zeta accuracy at double-zeta cost (Müller et al. 2023). r2SCAN-3c runs on the CPU only in the pinned GPU4PySCF, which makes it slow for quantum regions of 100 atoms or more. The other offered methods stay available.
5. **Decided: van der Waals parameters of a ligand in the quantum region.** Quantum atoms carry no classical charges, but they still need Lennard-Jones parameters for their contact with the protein. For protein atoms these come from the Amber force field. For a ligand or cofactor, the full Open Force Field toolkit would bring PyTorch, the charge model and several other packages. **Recommendation:** read only the van der Waals section of the OpenFF Sage 2.3.0 force field file (in `openff-forcefields`, data only, CC BY 4.0) and assign its patterns with RDKit, which the workbench already ships. A test compares the assignment with the toolkit's own on a fixed set of molecules.
6. **Decided: water without molecular dynamics.** MD is planned after QM/MM, so a structure cannot be equilibrated in water before QM/MM. **Recommendation:** keep the crystal waters, add an 8 Å layer of water around the protein, relax hydrogens and water with the protein's heavy atoms restrained, and show a warning on every result from a structure prepared this way. Sun and Ryde found that QM/MM on minimised structures of a solvent-exposed active site gave reaction and activation energies that differed by 24 and 33 kJ/mol between three runs of the same setup, and the warning cites that. An imported topology from the researcher's own MD (decision 1) avoids the problem.
7. **Decided: metals are allowed in the quantum region from the first version, with a standing warning.** Version 1's quantum rules exclude transition metals and open-shell systems, and the developer lifted both for QM/MM, so a zinc or iron active site can be computed. Wherever a researcher adds a metal (in the editor, when a metal atom enters the structure or the quantum region) or submits, approves or reads a job whose quantum region contains a metal, the app shows this note verbatim: "Metals are unvalidated. Please check your work." The result records a warning with the same text. No metal calculation has validation evidence yet, and that evidence is planned (section "Later"). Metal ions in the classical region are allowed as non-bonded ions with the parameters in OpenMM's Amber water files. The metal needs these in the quantum region: any multiplicity (the editor's lifted spin limit feeds the setup, and the runner uses unrestricted HF or DFT when the multiplicity is not 1), effective core potentials for heavy elements from the basis set's own definition (as for existing jobs), and a whole first coordination shell inside the quantum region, so a cut through a bond to a metal is refused.
8. **Decided: PBE0-D3 with zero damping.** The published cross-program comparison that validation uses (below) was computed with PBE0-D3(0)/6-31G*. **Recommendation:** add PBE0-D3(0) to the offered methods, so the validation runs on the same path a researcher uses. GMTKN55 also publishes PBE0-D3(0) results, so tier B can cover it.
9. **Decided: new dependencies** (section "Dependencies"): OpenMM 8.6.1, PDBFixer 1.12, PROPKA 3.5.1 and `openff-forcefields` 2026.11.0, all approved on 2026-12-08. The MD design (2026-11-28) proposes the first three for MD as well, so one approval serves both.

## Who this is for

1. **Look at an enzyme's active site.** A biochemist imports a PDB entry, picks the catalytic residues and the substrate as the quantum region, and gets the optimised active site, its energy and its frontier orbitals.
2. **Compare two states of an active site.** The same researcher computes a reactant and a product, or two protonation states, with the same environment, and reads the energy difference in kJ/mol.
3. **Refine a ligand pose.** A medicinal chemist optimises a bound ligand with the binding-site residues in the quantum region and the protein around it.
4. **Continue from their own simulation.** A computational chemist imports a snapshot and its Amber topology from their own MD and runs the QM/MM step in the workbench, on their own GPU or cluster.

## What PySCF and GPU4PySCF provide

Read from the sources in the engine image (PySCF 2.15.1, GPU4PySCF 1.9.2):

- **Electrostatic embedding.** `pyscf.qmmm.mm_charge(mf, coords, charges, radii=None)` adds the potential of classical charges to the one-electron Hamiltonian of any HF or DFT object and adds the charge-nucleus interaction to `energy_nuc`. Charges are point charges, or Gaussian-smeared charges when `radii` is given. Its docstring states that the energy "does not include the static Coulomb interactions of the MM point charges, the MM energy, the vdw interaction or other bonding/non-bonding effects between QM region and MM particles", so the workbench supplies all of those.
- **Gradients.** The wrapped gradient object gives the gradient on quantum atoms, and `grad_hcore_mm(dm)` plus `grad_nuc_mm()` give the force on each classical charge. Both exist on the CPU and the GPU.
- **GPU.** `gpu4pyscf.qmmm.mm_charge` mirrors the CPU interface. Its `energy_nuc` asserts `charge_model == 'point'` ("TODO: support Gaussian charge"), so the GPU accepts point charges only. GPU4PySCF also has CHELPG charges (`gpu4pyscf.qmmm.chelpg`), which PySCF has no CPU counterpart for.
- **Periodic QM/MM.** Both packages have `qmmm.pbc`, with Ewald sums for a periodic classical box. The first version does not use it (section "Later").
- **Not provided:** Hessians and frequencies for the embedded system, link atoms, charge redistribution, force fields and structure preparation.

## What a workflow needs beyond that

- **Force field parameters for the classical region.** OpenMM 8.6.1 ships Amber ff14SB (`amber14-all.xml`), ff19SB (`amber19/protein.ff19SB.xml`), CHARMM36 and the TIP3P and OPC water models with their ion parameters (`amber14/tip3p.xml` lists Na⁺, K⁺, Cl⁻, Mg²⁺, Ca²⁺, Zn²⁺ and others as non-bonded ions). OpenMM builds the classical energy and forces from these files or from an Amber `prmtop`. AmberTools, the usual way to parameterise a new ligand with GAFF, is GPL-3.0 in its conda-forge recipe and stays out (MD design, section 2.2), so the first version keeps any non-standard molecule wholly inside the quantum region unless the researcher brings a topology.
- **Preparation.** PDBFixer adds missing heavy atoms and removes unwanted heterogens. PROPKA 3 predicts residue pKa values in the protein environment (Olsson et al. 2011). OpenMM's `Modeller` adds hydrogens for the chosen residue variants (Asp/ASH, Glu/GLH, His as HID, HIE or HIP, Lys/LYN, Cys/CYX for disulfides) and adds water.
- **Link atoms.** A bond cut between the quantum and classical regions is capped with a hydrogen on the line between the quantum atom (Q1) and the classical atom (M1). Cutting a non-polar single bond to an sp³ carbon is the established choice (Senn and Thiel 2009).
- **Charges near the boundary.** RCD (Lin and Truhlar 2005) removes the charge of M1, places twice a share of it at the midpoint of each bond from M1 to its classical neighbours (M2), and subtracts one share from each M2, which keeps the bond dipoles. Proton affinities are the sensitive test of a boundary scheme (Wang and Truhlar 2010).
- **Size.** The classical charges cost little: one batch of one-electron integrals per charge block. The quantum region sets the cost, as for any DFT job. Published active-site models use 50 to 150 quantum atoms; Sun and Ryde used 83.

## The first version

- **Tasks:** single point and optimisation. The quantum region may be open-shell and may contain transition metals, with the note "Metals are unvalidated. Please check your work." shown and recorded as a warning on the result.
- **Systems:** a protein with ligands, cofactors, crystal waters and an added water layer, up to 20,000 atoms (the 3D editor's limit, `MAX_RECORD_ATOMS`), not periodic, with every charge included and no cutoff.
- **Force fields:** Amber ff14SB with TIP3P by default; ff19SB with TIP3P offered (the validation uses it); or the researcher's Amber topology.
- **Quantum region:** up to 150 atoms including link atoms (provisional until the size benchmark). Every ligand or cofactor without a topology lies wholly inside it.
- **Boundary:** hydrogen link atoms on single bonds whose quantum atom is an sp³ carbon; RCD or Z1 charges.
- **Environment:** the quantum atoms and a movable shell (decision 2) move, and the rest is fixed.
- **Outputs:** total energy and its parts, frontier orbitals, the optimised system, and the optimisation trajectory.

## What the editor hands the QM/MM job

The protein editor design (branch `editors-rd-design`) imports structures, shows them, and lets the researcher select the quantum region and the residues to keep. This design defines the two records that cross between them, and the job checks both before it starts.

**`ProteinSystem`** (written by the preparation job, or by the topology import, and shown and edited in the editor):

- atoms: element, atom name, residue name as the force field's template name (for example `HIE`, `ASH`, `CYX`), residue number, insertion code, chain, coordinates in Å;
- bonds, including disulfides and every bond of a ligand with its order;
- each ligand or cofactor: its residue, its atoms' formal charges and bond orders (the editor resolves these from the PDB chemical component dictionary or a SMILES the researcher confirms);
- the force field (`amber-ff14sb-tip3p`, `amber-ff19sb-tip3p`, or `amber-prmtop` with the file's SHA-256);
- the protonation state of every titratable residue, with its source (PROPKA pKa at the chosen pH, or the researcher's choice);
- the preparation's provenance (the job that made it, or the imported files and their SHA-256) and a content hash.

**`QmmmSetup`** (written by the editor when the researcher finishes selecting):

- the `ProteinSystem` content hash;
- the quantum atoms, by index;
- the quantum region's charge and multiplicity (any multiplicity; the editor's value feeds the job, and a metal in the region raises the metal note);
- the movable atoms, either a radius in Å or an explicit list.

The cut bonds are not part of the record: the job derives them from the bonds that cross the selection and refuses a selection that cuts a bond other than a single bond from an sp³ carbon on the quantum side, that splits a ligand without a topology, or whose charge does not match the formal charges of the atoms it holds. The editor runs the same check (exposed by the service) as the researcher selects, so the job rarely refuses a setup.

## The preparation job

A preparation job runs in the engine image like any job, so it has provenance and runs on any target:

1. PDBFixer adds missing heavy atoms to present residues and drops the heterogens and waters the researcher removed. Missing residues are not built; a chain break becomes a pair of termini, and the result lists each break.
2. PROPKA 3.5.1 computes residue pKa values; each titratable residue takes the state for the chosen pH (7.0 by default), unless the researcher set it.
3. OpenMM's `Modeller.addHydrogens` adds hydrogens with those variants, choosing His tautomers by its hydrogen-bond rule.
4. `Modeller.addSolvent` fills a box of TIP3P around the protein, and the job keeps waters within 8 Å of the protein.
5. OpenMM minimises the energy with every heavy atom of the protein, the ligands and the crystal waters restrained (41.84 kJ/mol/Å²); ligand atoms are fixed and carry their Sage van der Waals parameters without charges.

The result is a `ProteinSystem` with a table of pKa values and chosen states, the chain breaks, and the warnings.

## The QM/MM job

### The job file

```toml
[qmmm]
setup = "mpro-active-site.qmmm.json"  # a QmmmSetup, with its ProteinSystem beside it
task = "opt"                          # "single-point" or "opt"
method = "wb97x-3c"                   # optional; the defaults table applies
boundary_charges = "rcd"              # optional; "rcd" or "z1"
movable_radius_angstrom = 5.0         # optional
```

A `[qmmm]` job takes no `[[molecule]]` table. Several setups (for example reactant and product) form a job set.

### The energy

E = E_QM(embedded) + E_MM

- **E_QM(embedded)** is the PySCF energy of the quantum atoms and link atoms in the field of the classical charges after the boundary scheme has modified them, including empirical dispersion within the quantum region.
- **E_MM** is OpenMM's energy of the whole system with the quantum atoms' charges set to zero, every bond, angle and torsion whose atoms are all quantum removed, and every non-bonded pair of two quantum atoms excluded. It therefore holds the classical energy of the environment, the Lennard-Jones contact between quantum and classical atoms, and the bonded terms that cross the boundary. Classical-classical electrostatics use the force field's own charges.
- Link atoms carry no classical terms. Their gradient is passed to Q1 and M1 by the chain rule, as are the gradients on RCD midpoint charges to M1 and M2.

The result reports E_QM(embedded), E_MM, the quantum-classical Lennard-Jones energy and the boundary bonded energy separately, as Sun and Ryde report theirs, so a researcher can compare components with published work.

### How it runs

The runner builds the OpenMM system on its CPU platform with no cutoff, builds the quantum molecule with the method's basis and settings (as `build_scf` does today), wraps it with `pyscf.qmmm` or `gpu4pyscf.qmmm` with point charges, and computes the energy and gradient. An optimisation uses geomeTRIC through a workbench engine whose coordinates are only the movable atoms, with the existing convergence thresholds. Progress shows "Building the force field", then each optimisation step with its energy and gradient.

### Results

A `QmmmResult` (`kind = "qmmm"`) holds a `warnings` list (it contains "Metals are unvalidated. Please check your work." when the quantum region has a metal), the energies above, the frontier orbitals, the optimisation steps, whether the optimisation converged, the final coordinates of the movable atoms, the link atoms, the boundary bonds and charges, the partition hash, warnings, and the provenance: everything a preset result records, plus the force field files and their SHA-256, the OpenMM version, the preparation job or imported files, the protonation table, the boundary scheme and the movable atoms.

The **partition hash** covers the atoms, their classical parameters, the quantum atoms, the boundary scheme and the fixed atoms' coordinates. A job set compares QM/MM energies only between jobs with the same partition hash, because only then are the environments the same, and it labels each difference "one structure each, no sampling of the environment".

### Presentation

The New job form offers "QM/MM" when the structure is a `ProteinSystem` with a finished `QmmmSetup`. The job page has the tabs Energies, Structure (the 3D view with the quantum region, link atoms and movable shell marked), Optimisation and Provenance. The methods paragraph names the scheme ("electrostatic embedding, hydrogen link atoms, RCD charges"), the force fields, OpenMM, PySCF and the citations. Exports include the whole system as PDB and mmCIF, the quantum region with link atoms as XYZ, and the setup records.

## Defaults (all provisional)

| Setting | Default | Source |
|---|---|---|
| Method | ωB97X-3c; every offered method allowed | Müller et al., J. Chem. Phys. 2023, 158, 014103; runs on the GPU in GPU4PySCF 1.9.2 |
| Protein and water force field | Amber ff14SB with TIP3P; ff19SB with TIP3P offered | Maier et al., J. Chem. Theory Comput. 2015, 11, 3696; Tian et al., J. Chem. Theory Comput. 2020, 16, 528; MD design section 2.2 |
| Ligand van der Waals | OpenFF Sage 2.3.0 vdW section | Boothroyd et al., J. Chem. Theory Comput. 2023, 19, 3251 |
| Boundary charges | RCD | Lin and Truhlar, J. Phys. Chem. A 2005, 109, 3991 |
| Fractional charge of a cut residue | Added to M1 before redistribution, so the classical region carries an integer charge | Workbench choice after the balanced schemes of Wang and Truhlar, J. Chem. Theory Comput. 2010, 6, 359 |
| Link atom position | On the Q1–M1 line at 0.714 of the Q1–M1 distance | ff14SB equilibrium lengths CT–HC 1.090 Å and CT–CT 1.526 Å |
| Allowed cuts | Single bonds with an sp³ carbon as Q1 | Senn and Thiel, Angew. Chem. Int. Ed. 2009, 48, 1198 |
| Classical charges | Point charges, all of them, no cutoff | GPU4PySCF 1.9.2 supports point charges only; the 20,000-atom limit keeps every charge affordable |
| Movable shell | Whole residues and waters with an atom within 5 Å of the quantum region; at most 500 movable atoms | Workbench choice under Sun and Ryde's 6 Å; set by the size benchmark |
| Optimiser | geomeTRIC with the existing thresholds | Spec section 4 |
| pH | 7.0 | Workbench choice |
| pKa | PROPKA 3.5.1 | Olsson et al., J. Chem. Theory Comput. 2011, 7, 525 |
| Water layer | 8 Å of TIP3P around the protein | Workbench choice; Giudetti et al.'s setup used about 10 Å around the active site |
| Preparation restraint | 41.84 kJ/mol/Å² on heavy atoms | Workbench choice (10 kcal/mol/Å², a common value) |
| Quantum region size | At most 150 atoms including link atoms | Set by the size benchmark |

## Validation

Each tier runs through the workbench service, like the existing suite.

- **Tier Q0, correctness of the embedding.** (a) The workbench's embedded energy and gradient equal a direct `pyscf.qmmm` call to 1e-8 hartree. (b) HF/6-31G* water with three TIP3P charges reproduces Psi4's `extern1` test value of −76.0194112285529968 hartree (Psi4 commit `f2492db1`, already a tier A0 source) to 1e-6 hartree, with the density-fitting basis Psi4 uses. (c) The total QM/MM gradient, including link atoms, RCD charges and movable classical atoms, matches finite differences to 1e-5 hartree/bohr. (d) CPU and GPU agree to the tier A0 tolerances.
- **Tier Q1, the boundary scheme.** For capped amino acids (Ace-X-NMe with X = Asp, Glu, Cys, Tyr, His, Lys, Arg), the deprotonation energy of the side chain, cut at Cα–Cβ with the backbone and caps in ff14SB, is compared with the same energy from DFT on the whole molecule at the same geometry, for RCD and Z1. The report states each scheme's mean and largest error, beside the errors Wang and Truhlar (2010) published for their 25-molecule proton-affinity set (about 20 kcal/mol for conventional schemes, 1.3 kcal/mol for their tuned scheme). This tier has no pass or fail threshold.
- **Tier Q2, a published cross-program comparison.** Sun and Ryde (J. Chem. Theory Comput. 2025, 21, 7711, CC BY 4.0) computed the reaction of the inhibitor carmofur with Cys145 of the SARS-CoV-2 main protease (PDB 7BUY) with PBE0-D3(0)/6-31G*, ff19SB and TIP3P, an 83-atom quantum region, in ComQum and ORCA, on the structures of Giudetti et al. (J. Chem. Theory Comput. 2022, 18, 5056). Their Table 1 gives the embedded quantum energy difference ΔE_QM1 for each charge scheme: Z1 −74 kJ/mol (ComQum) and −75 (ORCA); RCD −41 and −40. The workbench reproduces ΔE_QM1 for Z1 and RCD within 4 kJ/mol of each. The optimised structures of all their setups are on Zenodo (doi:10.5281/zenodo.15812391, CC BY 4.0), which a second check uses if Giudetti et al.'s structures cannot be fetched.

The validation sources are recorded in `docs/decisions.md` with their checksums, as for the existing tiers. The tolerances are provisional until the chemist collaborator reviews them.

## Dependencies

Each licence was read from the project's repository at the tag on 2026-12-08.

| Package | Licence and source | Use | Notes |
|---|---|---|---|
| OpenMM 8.6.1 | MIT for the API, Reference and CPU platforms; LGPL for the CUDA and OpenCL platforms ([Licenses.txt](https://github.com/openmm/openmm/blob/b399af4725573963b46d6c1083fdcf7a37615857/docs-source/licenses/Licenses.txt)) | Classical energies and forces, preparation | The workbench uses the CPU platform. The force field XML files come with it; their AmberTools origin is checked before code (plan Task 1). |
| PDBFixer 1.12 | MIT ([LICENSE](https://github.com/openmm/pdbfixer/blob/94cfa4c0ca551cdc5f13320f9a658efd59f2b881/LICENSE)) | Missing heavy atoms, heterogen removal | Pure Python |
| PROPKA 3.5.1 | LGPL-2.1 ([LICENSE](https://github.com/jensengroup/propka/blob/94142ffc0433ed1095e8160b3531a43bca0340b0/LICENSE)) | pKa values | Imported unmodified, as the image already does with the LGPL dispersion libraries |
| openff-forcefields 2026.11.0 | CC BY 4.0 ([LICENSE](https://github.com/openforcefield/openff-forcefields/blob/1a4063b18a16636833a0f0f0a119a9d741cf3c61/LICENSE)) | Sage 2.3.0 van der Waals parameters | Data only; attribution goes in NOTICE |

Considered and left out: `openff-toolkit` 0.19.1 (MIT, [LICENSE](https://github.com/openforcefield/openff-toolkit/blob/bdf350ce6c34b9d932e3f7ad2f8380b3bd5b5838/LICENSE)), because its `pyproject.toml` requires `openff-nagl`, `openff-nagl-models`, `openff-interchange` and `openmm`, which bring PyTorch; it is used once, outside the image, to generate the test fixtures of decision 5. AmberTools, because parts are GPL. PDB2PQR (BSD-3-Clause), because OpenMM's `Modeller` places hydrogens for the chosen states; its hydrogen-bond optimisation is a documented limit.

## Documented limits

- One structure per state, with no sampling of the environment; reaction energies from minimised structures can vary by tens of kJ/mol with the starting structure (Sun and Ryde 2025), and the result says so.
- Metal-containing quantum regions run with the standing warning, because no metal calculation is validated yet; no frequencies, transition-state searches or excited states for QM/MM; no periodic boundary conditions.
- A ligand or cofactor without an imported topology lies wholly in the quantum region.
- Missing residues are not built, and chain breaks become charged termini.
- His tautomers come from OpenMM's hydrogen-bond rule, and Asn, Gln and His side chains are not flipped.
- Water added by the preparation is minimised, not equilibrated.
- Polarisation of the environment by the quantum region is not modelled (electrostatic embedding with fixed charges).
- Up to 20,000 atoms, 150 quantum atoms and 500 movable atoms.

## Later

- Microiterative optimisation for larger movable regions.
- Periodic QM/MM with `qmmm.pbc` for MD snapshots in a box, after the MD plan.
- QM/MM transition-state searches, frequencies by finite differences of gradients, and TDDFT in the protein (a QM/MM SCF already supports TDDFT in PySCF; it needs its own validation).
- Ligands partly in the classical region with Sage charges, after the MD plan decides on NAGL.
- GROMACS and CHARMM topology import.
- Atomic charges of the quantum region, once a charge model runs on both the CPU and the GPU.
- Validation of metal-containing quantum regions against published QM/MM results on metalloenzymes, which will replace the standing warning once the evidence exists.

## References

- Sun and Ryde, J. Chem. Theory Comput. 2025, 21, 7711, [doi:10.1021/acs.jctc.5c00841](https://doi.org/10.1021/acs.jctc.5c00841); structures [doi:10.5281/zenodo.15812391](https://doi.org/10.5281/zenodo.15812391).
- Giudetti et al., J. Chem. Theory Comput. 2022, 18, 5056, [doi:10.1021/acs.jctc.2c00286](https://doi.org/10.1021/acs.jctc.2c00286).
- Lin and Truhlar, J. Phys. Chem. A 2005, 109, 3991.
- Wang and Truhlar, J. Chem. Theory Comput. 2010, 6, 359.
- Senn and Thiel, Angew. Chem. Int. Ed. 2009, 48, 1198.
- Olsson et al., J. Chem. Theory Comput. 2011, 7, 525.
- PySCF 2.15.1 `pyscf/qmmm/itrf.py` and GPU4PySCF 1.9.2 `gpu4pyscf/qmmm/itrf.py`, read in the engine image.
