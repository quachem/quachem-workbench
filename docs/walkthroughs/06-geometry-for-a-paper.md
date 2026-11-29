# 6. Job 3: geometry and properties for a paper

## What the researcher wants to get done

The spec's third job (section 2): "A chemist optimises a molecule and exports the coordinates, the energy, the dipole moment and the frontier orbital energies, together with a generated methods paragraph that states the engine version, method, basis set and settings."

In lab terms: a paper's supporting information usually includes the optimised coordinates of each computed structure, its energy, and a short "Computational methods" paragraph so that others can repeat the work. The frontier orbitals are the HOMO (highest occupied molecular orbital) and the LUMO (lowest unoccupied one); their energies and the gap between them are a rough guide to how easily the molecule gives or accepts electrons. The dipole moment measures how unevenly the molecule's charge is spread.

This walkthrough uses the real water result from walkthrough 4 (r2SCAN-3c on the CPU).

## Steps

1. Open the finished water job (click Jobs, then the water row).

   The Summary tab shows the energy (-76.4189210434 hartree), the minimum marking, the dipole moment (1.8615 D about the centre of mass), HOMO (-0.273078 hartree, -7.431 eV) and LUMO (0.070628 hartree, 1.922 eV), the conditions and the thermochemistry.

2. Click the Structure tab.

   A small ball-and-stick drawing labels the atoms H, O and H, with the hint "Drag, or use the arrow keys (Shift for larger steps), to turn the structure; Home resets the view." A table lists each atom's element and its x, y and z coordinates in ångström.

3. Click the Export tab.

   The tab starts with "All results are gas-phase values." and the methods paragraph. It begins "All calculations are gas-phase calculations performed with PySCF 2.15.1 (Sun et al., 2020), with the workbench's patches listed in the job's provenance, run through qchem-workbench X.Y.Z. The electronic structure method was r2SCAN-3c (Grimme et al., 2021)...", and goes on to state the basis set, density fitting, the SCF convergence and integration grid level 5, the geomeTRIC optimisation thresholds, that frequencies are unscaled, the thermochemistry conditions and symmetry-number tolerance, and "Calculations ran on the CPU." The version in place of X.Y.Z is the installed release. A "Copy the methods paragraph" button follows, then six numbered references (PySCF, r2SCAN-3c, r2SCAN, D4, gCP and geomeTRIC).

   ![The Export tab with the methods paragraph and its references](images/06-methods-paragraph.png)

4. Under "Files", look at the three downloads.

   "Download the structure (XYZ)", "Download the summary (text)" and "Download the full result (JSON)". The page previews the summary text: the job, "All results are gas-phase values.", the energy, the dipole moment with its x, y and z components, HOMO, LUMO, the HOMO-LUMO gap (9.353 eV), the thermochemistry, the provisional defaults, the methods paragraph and the numbered references.

5. Click the Provenance tab.

   The tab lists the workbench version, the engine package versions (pyscf 2.15.1, gpu4pyscf-cuda12x 1.9.2, geometric 1.1.1 and others), the container image with its digest, the device (cpu), the target, the route ("interface"), the input molecule's hash, the run time (2026-11-25 21:33 to 21:36, 3 min 22 s), the job and result IDs, and a "Resolved settings" table. That table gives every setting, its value, where it came from (method, default, or set in the input) and its source, for example the PySCF warning that justifies grid level 5 for r2SCAN-3c frequencies.

To export every result in a project at once, with all the methods paragraphs in one file, see walkthrough 8.

## Where the app differs from the plan

1. **The Summary tab leaves out what the downloaded summary includes.** The HOMO-LUMO gap and the dipole moment's components appear only in the text download, so a researcher copying numbers from the screen misses them. (Spec section 2, job 3: export the dipole moment and frontier orbital energies.) Suggestion: show the gap and the components on the Summary tab. Fixed in 729ed31: the Summary tab shows the HOMO-LUMO gap and the dipole moment's components.
2. **The paper's data comes as three separate downloads.** Coordinates, summary and methods text are separate files, and the methods paragraph is copied by hand. (Spec section 2, job 3.) Suggestion: add one "Download for a paper" that bundles the XYZ, the summary, the methods paragraph and the references for one result, or for a selection of results. Fixed in 2436298: "Download for a paper (ZIP)" bundles the structure, the summary, the full result, the frequencies, the measured peaks, the methods paragraph with its references and a README, for one job or a whole job set.
