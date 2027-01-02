# Chemistry checks

These are the chemistry defaults in Quachem Workbench that need a chemist's check. You can answer one or several at a time on the [chemistry review page](https://quachem.org/docs/chemistry-review/) with no account, or in a [chemistry review issue](https://github.com/quachem/quachem-workbench/issues/new?template=chemistry-review.yml) on GitHub. Everyone who checks something is credited by name beside it.

## Methods and basis sets

### A1. Default method
- Priority: yes
- Now: r2SCAN-3c (def2-mTZVPP, RI-J with def2-mTZVPP-RIJ), CPU or GPU
- Check: The default method is r2SCAN-3c. Is that a sensible default for optimising small closed-shell organic molecules and computing their frequencies?
- Source: Grimme, Hansen, Ehlert and Mewes, J. Chem. Phys. 2021, 154, 064103 (full text not read); spec section 4
- Set in: `core/defaults.py` (`DEFAULTS["method"]`); `core/methods.py` (`METHODS["r2scan-3c"]`); `runner/engine.py` (`build_scf`)
- Checked by: nobody yet

Every job that keeps the default uses this method. It runs on the GPU through the engine image's backport of pyscf/gpu4pyscf#1032, which adds D4 and gCP to GPU4PySCF 1.9.2, and its GPU energies agree with the CPU to 2e-11 hartree. Please also check that the workbench's combination of r2SCAN, D4, gCP, def2-mTZVPP and RI-J matches the published definition.

### A2. Default basis set
- Priority: yes
- Now: def2-TZVP for B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and HF
- Check: Methods without their own basis set default to def2-TZVP. Is that a sensible default for B3LYP-D3(BJ), PBE0-D3(BJ) and Hartree-Fock?
- Source: Spec section 4; no literature source
- Set in: `core/defaults.py` (`DEFAULTS["basis"]`); `core/methods.py` (`default_basis`)
- Checked by: nobody yet

The basis set decides the cost and accuracy of every non-composite job. Researchers can name any basis that PySCF or basis-set-exchange accepts. Should def2-SVP be offered as a quick option, or a larger set for single points?

### A3. Density fitting for most methods
- Now: Exact Coulomb and exchange for all methods but r2SCAN-3c
- Check: Every method except r2SCAN-3c computes Coulomb and exchange exactly, with no density fitting. Should the hybrids use RI-J or RIJK for molecules of about 50 atoms?
- Source: Workbench choice; PySCF has no auxiliary basis for vDZP (`pyscf/dft/dft3c.py`)
- Set in: `core/methods.py` (`density_fitting`)
- Checked by: nobody yet

Exact integrals avoid fitting error but cost time and memory, which limits molecule size on an 8 GB GPU. The fitted options would use def2/J or def2/JK. Does the published ωB97X-3c assume exact integrals?

### A4. r2SCAN-3c effective core potential
- Now: The def2 ECP (named `def2-tzvpp`) for Rb to Rn
- Check: For Rb to Rn, r2SCAN-3c uses the def2 effective core potential. Is that the core potential r2SCAN-3c was designed for?
- Source: Gasevic, Stückrath, Grimme and Bursch, J. Phys. Chem. A 2022, 126, 3826; the choice of ECP is an inference
- Set in: `runner/ecp.py` (`METHOD_ECP`, `apply_method_ecp`); `docs/decisions.md`, "Effective core potentials are assigned from the basis set's own definition"
- Checked by: nobody yet

Without a core potential, energies for elements from Rb onward are meaningless. PySCF's `dft3c` assigns none, and all def2 sets share one ECP. The 2022 paper says r2SCAN-3c "is based on a modified Ahlrichs basis set that is constructed for default use with ECPs" without naming it, and the 2021 paper is paywalled. HI gives 26 electrons and -298.33057570 hartree, and the methods paragraph names the ECP and cites Peterson et al., 2003. If r2SCAN-3c uses another ECP, which one is it?

### A5. r2SCAN-3c Coulomb-fitting fallback
- Now: def2-universal-jfit outside def2-mTZVPP-RIJ's 19 elements
- Check: For elements that def2-mTZVPP-RIJ does not cover, such as Br and I, r2SCAN-3c falls back to the def2-universal-jfit auxiliary basis. Is that acceptable?
- Source: Weigend, Phys. Chem. Chem. Phys. 2006, 8, 1057; workbench decision
- Set in: `runner/ecp.py` (`r2scan_3c_auxbasis`); `docs/decisions.md`, "Effective core potentials are assigned from the basis set's own definition"
- Checked by: nobody yet

basis-set-exchange 0.12 defines def2-mTZVPP-RIJ only for H to Ar and Fe, so without the fallback a bromine or iodine compound fails at the first SCF. Other molecules are unchanged. HBr gives -2574.73599295 hartree. The alternative is to refuse r2SCAN-3c for these elements.

### A6. Core potentials for other methods
- Now: The ECP the basis set's definition names (`ecp = basis-defined`)
- Check: Methods other than r2SCAN-3c use the effective core potential that the basis set's own definition names. Is that the right rule?
- Source: basis-set-exchange 0.12 and PySCF 2.15.1 behaviour
- Set in: `runner/ecp.py` (`assign_ecp`, `lacks_valence_s`); `docs/decisions.md`, "Effective core potentials are assigned from the basis set's own definition"
- Checked by: nobody yet

A valence-only basis without its ECP gives a wrong energy silently: HI in def2-SVP gave 54 electrons and -298.39 hartree before the fix. A basis with fewer contracted s functions than the element's occupied s shells counts as a valence basis, and the job is refused when no ECP is known, for example minao for In to Xe and def2-mTZVP(P) for Cs. Provenance records the element-to-ECP map. Is the s-shell count a sound test for valence-only bases, and should any basis and element pair be refused or get another ECP?

### A7. B3LYP variant and dispersion
- Now: Libxc 402 (VWN-RPA), with D3(BJ)
- Check: B3LYP in the app uses VWN-RPA correlation, as PySCF does. Is that acceptable, or should VWN5 be offered as well?
- Source: PySCF documentation; engine probe, `docs/evidence/2026-11-23-engine-probe`
- Set in: `core/methods.py` (`METHODS["b3lyp-d3bj"]`)
- Checked by: nobody yet

VWN-RPA and VWN5 give slightly different energies, which matters when comparing with published B3LYP numbers. The spec says `b3lyp5` "is available for reproducing results from codes that use it", but the code offers no such entry. The D3(BJ) parameters applied were not recorded, so please also say whether PySCF's D3(BJ) parameters for B3LYP are the published ones.

### A8. ωB97X-3c setup
- Now: vDZP and its ECPs, exact integrals, CPU and GPU
- Check: ωB97X-3c runs with the vDZP basis and exact integrals. Does that match the published method, and is it a good hybrid option for organic molecules?
- Source: Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103
- Set in: `core/methods.py` (`METHODS["wb97x-3c"]`); `docs/decisions.md`, "Calculation defaults" and "Effective core potentials are assigned from the basis set's own definition"
- Checked by: nobody yet

The workbench runs ωB97X-V without VV10, with D4. It is the only range-separated hybrid without a GPU restriction, so the interface suggests it when a GPU is missing. On water, CPU and GPU agree to 9e-13 hartree, 4e-7 hartree/bohr and 0.2 cm⁻¹, and the GPU's analytic IR tensors differ from finite differences by 6.1e-5 au for an undiagnosed reason. The developer approved it on 2026-11-23, before any chemist's review.

### A9. Other offered methods
- Now: PBE0-D3(BJ), ωB97X-V and HF, in def2-TZVP
- Check: The app also offers PBE0-D3(BJ), ωB97X-V and Hartree-Fock. Is anything important for organic chemistry missing from this list?
- Source: ωB97X-V: Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904; others: spec section 4
- Set in: `core/methods.py`
- Checked by: nobody yet

ωB97X-V optimisations and frequencies need an NVIDIA GPU, because PySCF 2.15.1 has no CPU gradient for it. Its VV10 term uses PySCF's default grid. Najibi and Goerigk, J. Chem. Theory Comput. 2018, 14, 5725 backs its note, but only the abstract was read. Is something missing, such as a double hybrid, MP2 or a meta-GGA hybrid, or is any method superfluous? Is the default VV10 grid adequate?

### A10. Method notes and methods paragraphs
- Now: A note and a methods-paragraph template per method
- Check: Each method has a one-sentence note in the app, listed in the details. Is each note accurate and fair?
- Source: ωB97X-V note: abstracts only (Najibi and Goerigk, J. Chem. Theory Comput. 2018, 14, 5725, and the authors' follow-up); no source for the rest
- Set in: `core/methods.py` (`notes`, `methods_template`)
- Checked by: nobody yet

Researchers pick a method from these notes and copy the generated paragraph into papers, so please also check that each paragraph template describes its method correctly and cites the right works. An earlier ωB97X-V claim ("ranks among the most accurate on the GMTKN55 benchmark") was withdrawn because the abstract did not support it. The notes read:

- r2SCAN-3c: "This is the default, a fast all-round method for geometries, frequencies and energies."
- B3LYP-D3(BJ): "This is the most widely used hybrid, and it is useful for comparison with published work. The workbench uses the Libxc definition with VWN-RPA correlation; some programs use VWN5 instead, which gives slightly different energies."
- PBE0-D3(BJ): "This widely used hybrid has no empirical fitting in the functional itself, which makes it a useful second opinion beside B3LYP-D3(BJ)."
- ωB97X-3c: "This range-separated hybrid runs on both the CPU and the GPU. It uses a compact basis set designed for it, which keeps it cheap. It is newer than the other options, so fewer published benchmarks use it."
- ωB97X-V: "Its developers, and an independent assessment on the GMTKN55 benchmark (Najibi and Goerigk, 2018), found it accurate and robust. Optimisations and frequencies need an NVIDIA GPU, because the CPU engine has no gradients for it, while single-point energies also run on the CPU. Without a GPU, choose ωB97X-3c."
- Hartree-Fock: "Hartree-Fock includes no electron correlation, so its energies and frequencies are less accurate than the other options. It is mainly useful for teaching and for checking results."

### A11. Version 1 scope
- Now: Singlets, even electron count, gas phase; molecules with metals are accepted and marked as unvalidated
- Check: Version 1 runs only closed-shell molecules in the gas phase, and it runs molecules with metals with a note that their results are unvalidated. Is that a sensible scope?
- Source: Spec section 5 and an open question; a scope decision
- Set in: `core/molecule.py` (`v1_problems`); `core/validation_status.py`
- Checked by: nobody yet

These rules decide what can run at all. Closed-shell molecules with metals, Zn, Cd and Hg included, now run, and their results carry a note that the workbench has not validated them. Which methods and basis sets suit them, given that def2 uses ECPs for Cd and Hg? Solvent models are planned for version 1.1. Until then, is a gas-phase label enough for tautomer rankings, where solvent can change the order?

### A12. Basis sets offered first
- Now: def2-TZVP, def2-mTZVPP, def2-QZVP, def2-SVP, def2-TZVPP and vDZP first; auxiliary sets excluded by name
- Check: The basis set list shows def2-TZVP, def2-mTZVPP, def2-QZVP, def2-SVP, def2-TZVPP and vDZP first. Are these the right six to show first?
- Source: Workbench choices (`docs/decisions.md`, "The basis set list" and "Calculation defaults")
- Set in: `core/methods.py` (`BASIS_DISPLAY`); `core/basis.py` (`is_auxiliary`); `core/basis_coverage.json`
- Checked by: nobody yet

The form lists the method's default first, marked "(default, provisional)". "Other basis set..." searches 367 PySCF names and the basis-set-exchange names in the engine image, and checks the molecule's elements. Names with FIT anywhere (JFIT, JKFIT, XFIT, MP2FIT, RIFIT, weigendcfit, ccpvdzfit), a trailing RI or RIJ, OPTRI or CABS are left out and refused as auxiliary sets. In PySCF 2.15.1, weigendcfit is def2-universal-jfit and ccpvdzfit is the cc-pVDZ fitting set of Bernholdt and Harrison (J. Chem. Phys. 1998, 109, 1593). Does the name rule exclude every auxiliary set and no orbital set?

## Numerical settings

### B1. DFT grid for r2SCAN-3c frequencies
- Priority: yes
- Now: Grid level 5 for r2SCAN-3c frequency jobs
- Check: r2SCAN-3c frequency jobs use PySCF's DFT integration grid level 5. Is that fine enough for meta-GGA frequencies?
- Source: PySCF 2.15.1's meta-GGA Hessian warning (`_check_mgga_grids`); developer, 2026-11-23
- Set in: `core/methods.py` (`hessian_grid_level`); `docs/decisions.md`, "Calculation defaults"
- Checked by: nobody yet

Water's frequencies are 1636.55, 3869.16 and 3990.46 cm⁻¹ at level 3 and 1638.14, 3869.50 and 3991.22 cm⁻¹ at level 5. A CPU frequency job took 24.9 s against 47.9 s, and opt+freq 37.7 s against 72.6 s. The polar tensors' gap to finite differences falls from 2.2e-3 to 8.6e-4 au. Optimisations stay at level 3, so the frequency step meets a slightly different surface (see B5). A `grid_level` in the input wins. Should the optimisation also use level 5, or should the level be higher?

### B2. DFT grid for other jobs
- Priority: yes
- Now: Grid level 3 for everything else
- Check: All other jobs use PySCF's DFT integration grid level 3. Is that fine enough for optimisations and relative energies?
- Source: PySCF 2.15.1 default (`Grids.level`); no chemistry source
- Set in: `core/defaults.py` (`DEFAULTS["grid_level"]`)
- Checked by: nobody yet

Grid error matters most for meta-GGAs and for ωB97X-V's nonlocal term. On water, IR tensor gaps to finite differences were 2e-6 au for B3LYP-D3(BJ)/def2-SVP and 1.8e-5 au for ωB97X-3c. Should some methods use a finer grid?

### B3. SCF convergence and stability
- Priority: yes
- Now: 1e-9 hartree, at most 100 cycles, restricted, no stability check
- Check: The SCF converges to 1e-9 hartree within 100 cycles, and the app does not test the restricted solution for instability. Should it?
- Source: PySCF 2.15.1 default (`conv_tol`); 100 cycles is a workbench choice (PySCF allows 50); no source for skipping stability
- Set in: `core/defaults.py` (`scf_conv_tol`, `scf_max_cycle`); `runner/engine.py` (`run_scf`)
- Checked by: nobody yet

Loose convergence adds noise to gradients and Hessians, and an unstable restricted solution gives a wrong energy without warning. The gradient threshold is PySCF's default, 3e-6 here. Are 1e-9 hartree and 100 cycles right, and what should happen if an instability is found?

### B4. Geometry optimiser and convergence
- Priority: yes
- Now: geomeTRIC 1.1.1, 100 steps; energy 1e-6 hartree; gradient RMS 3e-4 and max 4.5e-4 hartree/bohr; step RMS 1.2e-3 and max 1.8e-3 bohr
- Check: Optimisations use geomeTRIC with its default convergence criteria and at most 100 steps. Is that tight enough before a frequency job?
- Source: PySCF 2.15.1 (`geometric_solver.kernel` docstring; geomeTRIC defaults)
- Set in: `core/defaults.py` (`optimizer`, `opt_max_steps`, `opt_convergence`)
- Checked by: nobody yet

Loose criteria leave residual gradients that B5 flags, and the optimiser decides how often floppy molecules fail. geomeTRIC is a GPU4PySCF dependency, and the spec leaves the choice between it and pyberny to the chemist. Which optimiser converges more reliably on organics?

### B5. Definition of a minimum
- Priority: yes
- Now: Residual gradient RMS < 3e-4 and max < 4.5e-4 hartree/bohr, and no negative frequency
- Check: The app withholds thermochemistry when a structure has any imaginary frequency. Should a small one, a few tens of cm⁻¹, get a warning instead?
- Source: Developer, 2026-11-23; geomeTRIC's `calcGradNorm`; no source for the thresholds or zero tolerance
- Set in: `core/result.py` (`is_stationary`, `is_minimum`); `docs/decisions.md`, "Frequencies, thermochemistry and dipoles"
- Checked by: nobody yet

This decides who gets Gibbs energies. The gradient is taken at the Hessian's geometry, as per-atom norms without grid response. A result that fails either test keeps its frequencies but loses its thermochemistry, so one small imaginary mode from grid noise withholds it all. On water, an unoptimised structure gave RMS 4.4e-3 and was flagged, and a level-3 optimum analysed at level 5 gave 2.9e-5 and passed. Only water was measured, so are the optimiser's thresholds the right "stationary" test?

### B6. Symmetry tolerance
- Priority: yes
- Now: 0.01 bohr for the point group and symmetry number σ
- Check: The app finds the point group and symmetry number with a tolerance of 0.01 bohr. Is that a sensible tolerance?
- Source: NWChem's `autosym` threshold (`threquiv`, 1d-2 au), read 2026-11-23
- Set in: `core/defaults.py` (`symmetry_tolerance_bohr`); `runner/symmetry.py`; `docs/decisions.md`, "Frequencies, thermochemistry and dipoles"
- Checked by: nobody yet

σ changes G by RT ln σ. Methane with one C-H bond 0.005 Å longer is still Td (σ = 12), and 0.01 Å or more is not. PySCF's own 1e-5 bohr loses σ to file rounding noise, which shifts methane's G by 1.47 kcal/mol. A job can set `symmetry_tolerance_bohr`, and without σ the result has no thermochemistry. Does 0.01 bohr suit flexible near-symmetric molecules, and is the number of proper rotations the right σ, without internal-rotor or chirality corrections?

## Structure building in the 3D editor and structure preparation

### C1. Fragment geometries
- Now: Seven idealised fragments, listed below
- Check: The 3D editor adds groups such as methyl, hydroxyl and phenyl with the fixed bond lengths and angles listed in the details. Do any of them look wrong?
- Source: The project's own values, not yet compared with Allen et al., J. Chem. Soc., Perkin Trans. 2, 1987, S1-S19
- Set in: `editor/fragments.py` (`FRAGMENTS`); `docs/decisions.md`, "Fragments"
- Checked by: nobody yet

Fragments start the clean-up and optimisation, so a poor value costs steps and can bias the conformer. Please mark any value that is off against Allen et al. 1987, and say whether a 120° C-O-H angle and a pyramidal amino nitrogen are reasonable starts. Values are in Å and degrees:

- Methyl: C-H 1.09; H-C-H and X-C-H 109.5°.
- Trifluoromethyl: C-F 1.35; F-C-F and X-C-F 109.5°.
- Hydroxyl: O-H 0.96; X-O-H 108.5°.
- Amino: N-H 1.01; H-N-H and X-N-H 109.5° (pyramidal).
- Phenyl: C-C 1.39, C-H 1.08, all angles 120.0°, Kekulé bonds.
- Carboxylic acid: C=O 1.21, C-O 1.34, O-H 0.97; O=C-O, C-O-H and X-C-O 120.0°.
- Nitrile: C≡N 1.16; X-C≡N 180.0°.

### C2. Placement of new atoms
- Now: At the covalent radius sum and 109.4712206°
- Check: The editor places a new atom at the sum of the covalent radii and at the tetrahedral angle, whatever its hybridisation, before the force-field clean-up. Is that an acceptable start?
- Source: The project's own rule
- Set in: `editor/edits.py` (`bonded_position`); `docs/decisions.md`, "New atoms"
- Checked by: nobody yet

Every drawn atom and attached group starts here, so sp2 and sp carbons also get the sp3 angle and a single-bond length. With one neighbour the new atom goes trans to a second so chains zigzag. With none it goes along +x, and with several it goes opposite their sum. Should length and angle follow hybridisation or the drawn bond order?

### C3. Covalent radii
- Now: Pyykkö single-bond radii, H to Rn; 0.75 Å fallback
- Check: The editor uses Pyykkö's single-bond covalent radii, for example C 0.75 Å and O 0.63 Å. Are they right for the elements you use?
- Source: Pyykkö and Atsumi, Chem. Eur. J. 2009, 15, 186, via Blue Obelisk `elements.xml` at `abff999b6bc6a893252eed7df0fae52ddfeed9dd` (`docs/decisions.md`, "Bond perception"), not checked against the paper; no source for 0.75 Å
- Set in: `editor/elements.py` (`COVALENT_RADIUS`)
- Checked by: nobody yet

Every perceived bond and placed atom depends on these radii, for example H 0.32, C 0.75, N 0.71, O 0.63 and Br 1.14 Å. Are single-bond radii right for both uses? Please spot-check the elements you use most.

### C4. Bond perception rule
- Now: Bond if 0.4 Å < d < radius sum + 0.45 Å; single bonds only
- Check: The editor draws a bond when two atoms are closer than their covalent radii plus 0.45 Å. Is that a sound rule for organic molecules?
- Source: Open Babel's `ConnectTheDots` rule (`src/mol.cpp`, read 2026-11-24)
- Set in: `editor/structure.py` (`perceive_bonds`); `docs/decisions.md`, "Bond perception"
- Checked by: nobody yet

Perceived bonds feed C5 to C8, so a wrong bond gives a wrong chemistry report. There is no valence pruning, so overlapping atoms can show extra bonds. Does 0.45 Å hold for strained rings, hydrogen bonds and long heavier-element bonds, and should bonds beyond an atom's valence be pruned?

### C5. Formal-charge assignment
- Now: Formal charges from bonds and total charge
- Check: The editor assigns formal charges from bond counts and the total charge, by the rule in the details. Does it get sulfoxides, phosphates, nitro groups and carbanions right?
- Source: No source
- Set in: `chem/rdmol.py` (`formal_charges`); `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks"
- Checked by: nobody yet

The charges decide which valences RDKit accepts, the force-field types and where hydrogens go. N, P, O or S with one bond more than its lowest RDKit valence gets +1, and four-bonded B gets -1. Leftover charge goes to atoms one bond short: negative to O, then S, N, C, and positive to C. The record's examples are ammonium, hydronium, nitro, tetrafluoroborate, hydroxide, carboxylate and a carbocation. Does the rule also handle quaternary ammoniums, and which cases need another rule?

### C6. Chemistry checks after each edit
- Now: RDKit and valence checks after every edit; no edit refused
- Check: After every edit, the editor runs RDKit's chemistry checks and looks for unexplained unpaired electrons and charges that do not add up. Does it miss anything important?
- Source: RDKit's detector
- Set in: `chem/editing.py` (`chemistry_problems`); `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks"
- Checked by: nobody yet

These are the only checks before submission. They report RDKit's `DetectChemistryProblems`, unpaired electrons the multiplicity does not explain, and atom charges that do not add up. Hypervalent atoms are allowed. Do the checks miss wrong aromaticity, impossible stereo or unrealistic charge separation?

### C7. Force-field clean-up
- Now: MMFF94, else UFF, at most 2000 steps
- Check: The editor's clean-up uses MMFF94, or UFF when MMFF94 has no parameters, for at most 2000 steps. Is that a good choice?
- Source: Halgren, J. Comput. Chem. 1996, 17, 490-519; Rappe et al., J. Am. Chem. Soc. 1992, 114, 10024-10035; PyMOL's `clean`; no source for 2000
- Set in: `chem/editing.py` (`clean`); `chem/prepare.py`; `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" and "Structure preparation and the project archive"
- Checked by: nobody yet

The clean-up sets every drawn molecule's starting geometry, which can decide the conformer reached. Named atoms stay fixed. Structure preparation (C9) uses the same choice without checking convergence, since the optimisation follows. Does the choice suit ions and heavier elements, and should the workbench warn when it uses UFF?

### C8. Hydrogen placement
- Now: RDKit `Chem.AddHs(mol, addCoords=True)`
- Check: The editor adds hydrogens with RDKit to fill each atom's usual valence. Does it add the wrong number for common cases such as hypervalent S or P?
- Source: RDKit's behaviour
- Set in: `chem/editing.py` (`add_hydrogens`); `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" and "Structure preparation and the project archive"
- Checked by: nobody yet

The `addh` command fills each atom's usual valence given the C5 charges. When an imported 3D file lacks some hydrogens, preparation adds them the same way and warns. Is RDKit's placement a good start, and does it go wrong for charged centres?

### C9. 3D structure from SMILES or sketch
- Now: ETKDGv3, seed 20261123, one conformer
- Check: A structure from a SMILES string or a 2D sketch gets one 3D conformer from RDKit's ETKDGv3, with no conformer search. Is one conformer acceptable?
- Source: Wang, Witek, Landrum and Riniker, J. Chem. Inf. Model. 2020, 60, 2044-2058; the rest are workbench choices
- Set in: `chem/prepare.py`; `chem/smiles.py` (`EMBED_SEED`); `docs/decisions.md`, "Structure preparation and the project archive"
- Checked by: nobody yet

The starting conformer decides which minimum a flexible molecule reaches. SMILES and flat sketches (every z below 1e-4 Å) embed with a fixed seed, so the same input gives the same geometry. No conformer search runs, and the preparation text says ranking conformers needs one. Radicals, odd electron counts and contradictory charges are refused. Is one seeded conformer acceptable for the four job types, or should the workbench optimise several or warn about flexible molecules?

### C10. Size limits on editor tools
- Now: Caps of 500, 300, 3000 and 20,000 atoms
- Check: The editor's clean-up and hydrogen tools take up to 500 atoms, and its symmetry tools up to 300. Would these limits get in your way?
- Source: Development-machine timings
- Set in: `chem/editing.py`, `chem/symmetry.py`, `chem/prepare.py`, `api/editor.py`, `editor/structure.py`; `docs/decisions.md`, "Editor limits", "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" and "Symmetry tools in the 3D editor"
- Checked by: nobody yet

`clean` and `addh` take at most 500 atoms, symmetry commands and preparation 300, and a scene 20,000. Checks cover 3000 atoms per answer, so larger structures are checked only while active. MMFF94 took 0.55 s for 498 atoms, 2.24 s for 999 and 24.0 s for 2,100. The spec targets about 50 atoms. Do these caps cut off anything your users need, such as peptides, active sites or clusters?

### C11. Symmetrize tolerance widening
- Now: With a named group, `symmetrize` doubles the tolerance up to 1 bohr
- Check: When you symmetrize to a named point group, the editor widens its tolerance up to 1 bohr and reports how far atoms moved. Should it ask before moving atoms that far?
- Source: The project's own policy
- Set in: `chem/symmetry.py` (`symmetrize`); `docs/decisions.md`, "Symmetry tools in the 3D editor"
- Checked by: nobody yet

Widening can silently move atoms by up to 1 bohr. From the given tolerance (0.01 bohr by default), `symmetrize` doubles it at most 30 times until the structure has the group, and reports the tolerance and largest displacement. Tolerances outside 1e-6 to 1 bohr are refused. Without a group it suggests a larger one ("already Cs; name a higher group to try, for example symmetrize C2v") from Altmann and Herzig, Point-Group Theory Tables (Oxford, 1994), except for Dnh (n ≥ 4), Oh, Ih and D∞h. Are the suggested groups sensible next tries?

### C12. Point-group naming and symmetry number
- Now: Point group from found operations; σ = proper rotations
- Check: The editor names point groups from the symmetry operations it finds, by the rules in the details. Are the rules complete and correct?
- Source: Standard definitions, tested against PySCF (`tests/engine/test_editor_point_groups.py`)
- Set in: `chem/symmetry.py` (`_classify`); `docs/decisions.md`, "Symmetry tools in the 3D editor"
- Checked by: nobody yet

The group and σ feed RT ln σ. Two or more C3 axes give T, Td, Th, O, Oh, I or Ih. A principal Cn with n perpendicular C2 gives Dnh, Dnd or Dn, and otherwise Cnh, Cnv, S2n or Cn. No rotation gives Cs, Ci or C1, and linear gives D∞h or C∞v. The comparison tolerance is 1e-4, and the thermochemistry uses the same search. Please look especially at D2d against D2h, S4 and the icosahedral groups.

### C13. Replicate orientation per point group
- Now: Fixed axis orientation per group, principal axis on z
- Check: The replicate tool orients each point group by a fixed convention, with the principal axis on z. Do the orientations in the details match a standard reference?
- Source: Cotton, *Chemical Applications of Group Theory*, 3rd edition, Wiley, 1990, cited from memory
- Set in: `chem/symmetry.py` (`generators`); `docs/decisions.md`, "Symmetry tools in the 3D editor"
- Checked by: nobody yet

The orientation decides where atoms' images go. The principal axis is z, a D group's C2 is x and a Cnv mirror contains x. Cubic groups have C2 on x, y and z, with Td's mirror perpendicular to (1, -1, 0). Icosahedral groups have C5 on z and C2 along (0, 1, 1.618034). Orders above 240, more than 240 operations or 200,000 bonds are refused. Please check especially the C2 and σv axes of D, Dnd, Cnv, cubic and icosahedral groups.

### C14. Replicate merge threshold
- Now: Images within 0.001 Å of a same-element atom merge
- Check: The replicate tool merges images that fall within 0.001 Å of an atom of the same element. Is that a sensible threshold?
- Source: Workbench choice
- Set in: `chem/symmetry.py` (`_MERGE_ANGSTROM`); `docs/decisions.md`, "Symmetry tools in the 3D editor"
- Checked by: nobody yet

Too large a threshold merges real neighbours and too small leaves duplicates. 0.001 Å is below any bond and above four-decimal file rounding. Does it suit atoms on or near a symmetry element?

## Spectra and thermochemistry

### D1. Thermochemistry temperature and pressure
- Priority: yes
- Now: 298.15 K and 101325 Pa (1 atm), ideal gas
- Check: Thermochemistry defaults to 298.15 K and 1 atm (101325 Pa). Should the default pressure be 1 bar?
- Source: "IUPAC standard ambient temperature"; PySCF 2.15.1's pressure default
- Set in: `core/defaults.py` (`temperature_k`, `pressure_pa`)
- Checked by: nobody yet

1 atm and 1 bar differ by RT ln 1.01325, about 0.008 kcal/mol in G. IUPAC's standard ambient conditions pair 298.15 K with 1 bar, and the project has made no decision on that. Jobs can set `temperature_k` and `pressure_pa`. Should a 1 mol/L standard-state correction be offered for solution-phase comparisons?

### D2. Thermochemistry model
- Priority: yes
- Now: Pure RRHO with unscaled frequencies, minima only, no low-frequency correction
- Check: Free energies use the plain rigid-rotor harmonic-oscillator model, with no correction for low frequencies. Should a quasi-harmonic correction be the default, and which one?
- Source: No source
- Set in: `runner/frequencies.py` (`rrho_thermochemistry`)
- Checked by: nobody yet

Soft torsions dominate the entropy error of flexible molecules, so conformer and isomer free energies depend on this choice. If a correction becomes the default, which cut-off should it use? Should the thermal terms use scaled frequencies?

### D3. Starting IR scale factor
- Priority: yes
- Now: A fitted factor, else a published one, else 1
- Check: The IR tab starts with a published scale factor for the method, fitted with ORCA 5, or with 1 when none exists. Is that a sensible starting point?
- Source: `docs/decisions.md`, "Scale factors on the IR tab (provisional)"; UX pass, 2026-11-28
- Set in: `core/scale_factors.py`; `core/data/published_scale_factors.toml`; `web/app/src/chem/startingFactor.ts`
- Checked by: nobody yet

The starting factor decides how close the first spectrum is to experiment. A fitted factor applies only to results from the engine image it was fitted on. Each factor is offered with its source, any factor can be typed, and the choice is saved and used in the paper download. A job set at one level starts with the same factor, and a mixed set starts at 1. The first run fitted factors for every method (E4), but the app does not use them yet: `report --scale-factors` writes them only from a run with no failed section, and one tier A0 job failed. Until the workbench offers its own factors, should the tab start from a factor fitted with another program (ORCA 5 for all three), start unscaled, or warn more strongly?

### D4. IR line shape and peak pairing
- Now: Lorentzian, 10 cm⁻¹ FWHM; one-to-one pairing within 60 cm⁻¹ with bands of at least 5%
- Check: The IR tab draws predicted bands as Lorentzians 10 cm⁻¹ wide and pairs measured peaks with predicted bands within 60 cm⁻¹. Are those sensible for gas-phase comparisons?
- Source: `docs/decisions.md`, "Spectrum match score (provisional)"
- Set in: `web/app/src/chem/spectrum.ts`; `core/spectrum_match.py` (`pair_peaks`)
- Checked by: nobody yet

Strong bands are scaled real modes from 400 to 4000 cm⁻¹ with at least 5% of the strongest band's intensity, paired closest first. An unpaired peak names the nearest mode within 15 cm⁻¹ as "weak". The tab calls the pairing a reading aid, and the 60 cm⁻¹ window matches the job-set score (D8). Should the line be Gaussian, or wider for condensed-phase work?

### D5. IR intensities
- Now: Analytic intensities without grid response
- Check: IR intensities come from analytic dipole derivatives without the grid response, and for water they agree with finite differences to about 0.05%. Is that good enough for checking a structure by IR?
- Source: The project's water measurements (`docs/decisions.md`, "Calculation defaults")
- Set in: `runner/frequencies.py`; `docs/decisions.md`, "Calculation defaults" and "GPU IR intensities use the workbench's own dipole derivatives"
- Checked by: nobody yet

Intensities identify functional groups, so a few per cent of error can change an assignment. For r2SCAN-3c on water, the polar tensors' gap to finite differences is 2.2e-3 au at level 3, 8.6e-4 at level 5 and 2.8e-4 at level 7, and 7e-6 against a frozen grid. Level-5 intensities are 77.261, 4.161 and 54.808 km/mol against 77.232, 4.157 and 54.792 by differences. The workbench computes its own dipole derivatives because GPU4PySCF 1.9.2 looks up masses by ECP-reduced charge (reported as pyscf/gpu4pyscf#1074). Only water and a few small cases were measured, so should a larger molecule be tested first?

### D6. Dipole origin
- Now: Dipole about the centre of mass
- Check: Dipole moments are reported about the centre of mass, which matters for ions. Is that the right origin for ions?
- Source: Developer, 2026-11-23; not marked provisional
- Set in: `runner/engine.py` (`scf_properties`); `docs/decisions.md`, "Frequencies, thermochemistry and dipoles"
- Checked by: nobody yet

An ion's dipole depends on the origin. Results record `dipole_origin = "centre_of_mass"`. For ions, should the workbench use the centre of mass, the centre of charge, or report no dipole?

### D7. Isomer and conformer ranking
- Now: Job-set ranking by ΔG, else ΔE, with Boltzmann populations
- Check: In a set of isomers or conformers, the app ranks them by ΔG, or ΔE when ΔG is missing, and shows Boltzmann populations. Are the rules in the details right?
- Source: `docs/decisions.md`, "Job-set comparison (provisional)"; R from CODATA 2022
- Set in: `core/isomers.py` (`compare`); `web/app/src/sets/Ranking.tsx`
- Checked by: nobody yet

Researchers pick the most stable isomer from this table. It compares one method, basis, formula and charge, and compares ΔG and ΔH only between minima at the same conditions. It shows ΔE, ΔE+ZPE, ΔG, ΔH and populations exp(−ΔG/RT) / Σ exp(−ΔG/RT), with an equilibrium caveat. A lowest non-minimum reads "lowest E (not a minimum)", and mixed grids, ECPs or spin states carry warnings. It omits RT ln 2 for chiral pairs, conformer sums and σ errors. Should spin-state gaps need a stronger caution, and should populations wait for conformer sums?

### D8. Spectrum match score
- Now: Score from 0 to 1; the best is named only with a 0.10 lead
- Check: The app scores how well each isomer's predicted IR spectrum matches a measured one, by the method in the details. Is that a reasonable aid?
- Source: `docs/decisions.md`, "Spectrum match score (provisional)"
- Set in: `core/spectrum_match.py` (`match_score`)
- Checked by: nobody yet

The score answers "which isomer did I make?". For a measured trace, both spectra go on a 2 cm⁻¹ grid from 400 to 4000 cm⁻¹, scaled to 0..1 (transmittance as 1 − T), and the score is their cosine similarity. For a peak list it is the fraction of peaks paired times the fraction of strong bands paired times exp(−mean absolute difference / 30 cm⁻¹). The ranking says it proves no structure and that the two scores are not comparable. Are 60 cm⁻¹, 30 cm⁻¹ and the 0.10 margin sensible, and should intensities count in the peak-list score?

### D9. NMR method, basis set and gauge
- Priority: yes
- Now: B3LYP/pcSseg-2 with GIAO on grid level 3, exact Coulomb and exchange, gas phase
- Check: NMR shieldings default to B3LYP in the pcSseg-2 basis set with gauge-including atomic orbitals, in the gas phase. Is that a sound default for 1H and 13C shifts of organic molecules?
- Source: Lodewyk, Siebert and Tantillo, Chem. Rev. 2012, 112, 1839; Jensen, J. Chem. Theory Comput. 2015, 11, 132
- Set in: `core/nmr_step.py` (`NMR_DEFAULTS`); `core/methods.py` (`NMR_METHODS`)
- Checked by: nobody yet

PBE0, CAM-B3LYP and Hartree-Fock are offered too. r2SCAN-3c, ωB97X-3c and ωB97X-V are refused, each with its reason. A ground-state method with a dispersion correction resolves to its base functional for the shieldings. The structure comes from the job's ground-state method, r2SCAN-3c by default. Should the default structure level be different for NMR work?

### D10. Conversion of shieldings to shifts
- Priority: yes
- Now: TMS computed at the same levels, or the workbench's regression fitted against DELTA50 once validation has fitted one
- Check: Shifts are taken against TMS optimised and computed at the same levels, or from a linear regression fitted against DELTA50's measured shifts in CDCl₃. Is a gas-phase shielding with a CDCl₃-fitted regression acceptable, or should a continuum solvent come first?
- Source: `docs/decisions.md`, "NMR shifts, groups and conformers" and "NMR references"
- Set in: `core/nmr_shifts.py`; `core/nmr_regressions.py`; `jobs/references.py`
- Checked by: nobody yet

No published scaling factor is offered, because every gas-phase factor found was fitted at B3LYP geometries without a dispersion correction, which the workbench does not run. Only 1H and 13C get shifts; other nuclei show shieldings.

### D11. Equivalent atoms
- Now: Topological symmetry, methyl hydrogens averaged, diastereotopic atoms kept apart
- Check: Equivalent atoms are averaged by topological symmetry, methyl hydrogens always, and diastereotopic atoms are kept separate. Is keeping diastereotopic atoms apart the right default?
- Source: Workbench choice (`docs/decisions.md`, "NMR shifts, groups and conformers")
- Set in: `chem/nmr_equivalence.py`
- Checked by: nobody yet

The researcher can merge or split any group, and the choice is saved with the job. Diastereotopic atoms are found by an isotope-substitution test with the 3D stereochemistry, so E/Z-distinct hydrogens of a =CH₂ group are kept apart too.

### D12. Conformer search
- Priority: yes
- Now: RDKit ETKDGv3, 50/200/300 embeddings by rotatable bonds, MMFF94, a 25 kJ/mol window, at most 20 conformers
- Check: An NMR set searches conformers with RDKit and keeps at most 20 within 25 kJ/mol of the lowest by MMFF94. Do these defaults suit typical natural-product and drug-like molecules?
- Source: Ebejer, Morris and Deane 2012 (counts not yet checked against the full text); CREST's 6 kcal/mol window (Pracht, Bohle and Grimme 2020)
- Set in: `chem/conformers.py` (`CONFORMER_DEFAULTS`)
- Checked by: nobody yet

After the quantum-chemistry optimisation, two conformers count as one when their heavy-atom RMSD is below 0.125 Å and their energies differ by less than 0.2092 kJ/mol (CREST's defaults). Are these duplicate thresholds sound after a DFT optimisation?

### D13. Boltzmann weights of conformers
- Priority: yes
- Now: Gibbs energies when every conformer is a minimum with frequencies, else electronic energies, at 298.15 K
- Check: Conformer shifts are Boltzmann-averaged with the ground-state level's Gibbs energies, or electronic energies when any conformer lacks frequencies. Should the weights use the ground-state level's energies or the shielding level's?
- Source: `docs/decisions.md`, "NMR sets"
- Set in: `core/nmr_sets.py` (`average_candidate`)
- Checked by: nobody yet

Candidates are ranked by the mean absolute difference from the measured shifts, by 13C when 13C shifts are given. DP4 is not applied, because its error distributions were fitted at other levels of theory. Is that ranking a useful aid?

### D14. Transition-state search settings
- Priority: yes
- Now: geomeTRIC's partitioned rational-function step from an analytic Hessian at the guess, TRIC coordinates, trust radius 0.01 Å (at most 0.03 Å), the optimiser's convergence thresholds, no Hessian restart; the method's Hessian grid level
- Check: A transition-state search starts from the analytic Hessian at the researcher's guess and stops at the optimiser's usual thresholds. Are these settings sound defaults, and should a failed search restart from a fresh Hessian by default?
- Source: geomeTRIC 1.1.1 defaults for `transition=True`; `docs/decisions.md`, "Transition-state searches"
- Set in: `core/ts_settings.py` (`TS_DEFAULTS`, `TS_FIXED`)
- Checked by: nobody yet

### D15. Classifying a saddle point
- Priority: yes
- Now: Every imaginary frequency counts; a message suggests a finer grid when every extra one is below 50i cm⁻¹
- Check: A structure is shown as a transition state only with exactly one imaginary frequency and a residual gradient below the optimiser's thresholds. Is 50i cm⁻¹ a sensible line below which extra imaginary frequencies are likely grid noise?
- Source: Workbench choice; `core/stationary.py`
- Set in: `core/stationary.py` (`NOISE_THRESHOLD_CM1`)
- Checked by: nobody yet

### D16. IRC and its ends
- Priority: yes
- Now: Both directions, at most 300 steps each, then a full optimisation of each end; ends compared by bonding graph, with a note above 0.5 Å RMSD
- Check: The IRC's ends are optimised and compared with the reactants and products by their bonding, and a fragment that matches but differs by more than 0.5 Å RMSD is noted as another conformation. Is bonding a sound test of "connects", and is 0.5 Å a useful threshold?
- Source: Gonzalez and Schlegel, J. Phys. Chem. 1990, 94, 5523; `docs/decisions.md`, "Transition-state searches"
- Set in: `core/ts_settings.py`; `chem/compare.py` (`CONFORMATION_NOTE_RMSD_ANGSTROM`)
- Checked by: nobody yet

### D17. Barrier thermochemistry: quasi-RRHO
- Priority: yes
- Now: RRHO by default; Grimme's quasi-RRHO entropy offered with ω₀ = 100 cm⁻¹, α = 4 and B_av = 1e-44 kg m²
- Check: The quasi-RRHO Gibbs energies of a reaction set use ω₀ = 100 cm⁻¹ and α = 4, values taken from secondary descriptions and not yet checked against the paper's full text. Are they the values of Grimme, Chem. Eur. J. 2012, 18, 9955, and should quasi-RRHO be the default for barriers?
- Source: Grimme, Chem. Eur. J. 2012, 18, 9955 (citation checked on Crossref; parameters unchecked)
- Set in: `core/kinetics.py`; `web/app/src/chem/reaction.ts`
- Checked by: nobody yet

### D18. Standard state and rates
- Priority: yes
- Now: 1 atm by default, 1 mol/L offered; Eyring rates with κ = 1, the Wigner correction offered
- Check: Barriers default to the gas-phase 1 atm standard state, and a bimolecular rate is shown only in the 1 mol/L standard state. Rates use Eyring's equation with a transmission coefficient of 1, and the Wigner correction is the only tunnelling correction. Are these the right defaults?
- Source: Eyring, J. Chem. Phys. 1935, 3, 107; Wigner, Z. Phys. Chem. B 1932, 19, 203; `docs/decisions.md`, "Reaction sets"
- Set in: `core/reaction_sets.py`; `core/kinetics.py`
- Checked by: nobody yet

## Reference data and validation settings

### E1. Shimanouchi reference fundamentals
- Now: Shimanouchi fundamentals of 22 molecules: 198 values, 158 in the fit
- Check: The validation suite compares frequencies with Shimanouchi's gas-phase fundamentals for 22 molecules. Could you spot-check the values for a molecule you know?
- Source: T. Shimanouchi, NSRDS-NBS 39 (1972), transcribed and checked 2026-11-24 (`docs/decisions.md`, "Validation reference data")
- Set in: `validation/data/shimanouchi_fundamentals.toml`
- Checked by: nobody yet

These are the experimental reference for the fitted factors. Examples: water 3657, 1595 and 3756 cm⁻¹; ammonia 3337, 950, 3444 and 1627 cm⁻¹ (the last two doubly degenerate); carbon dioxide 1333, 667 (doubly degenerate) and 2349 cm⁻¹. Every row was checked against the page images and the PDF text layer, but not by a chemist. The run flagged carbon dioxide mode 1 (a deperturbed Fermi-resonance value) and allene mode 4 (865 cm⁻¹ in the gas IR column for a b1 mode, IR-inactive in D2d). Both stay as printed. Should they stay in the fit?

### E2. Fundamentals in the fit and mode pairing
- Now: Grades A to C, gas phase, no OC, CF or SF; pairing by frequency order
- Check: The scale-factor fit uses Shimanouchi's grades A to C and pairs modes by frequency order. Is that sound?
- Source: Shimanouchi section 3.6; workbench choice
- Set in: `validation/shimanouchi.py`
- Checked by: nobody yet

Grade C means an uncertainty of up to 6 cm⁻¹. OC, CF and SF mark overtone-derived, calculated and other-state values. Results carry no symmetry labels, so modes pair by frequency order, and the report lists every pair. Should Fermi-resonance (FR) and overlapped (OV) modes stay in the fit?

### E3. Published frequency scale factors
- Now: r2SCAN-3c 0.9688, B3LYP-D3(BJ)/def2-TZVP 0.9671, PBE0-D3(BJ)/def2-TZVP 0.9591
- Check: The app offers published scale factors from Tikhonov et al. 2024: 0.9688 for r2SCAN-3c, 0.9671 for B3LYP-D3(BJ)/def2-TZVP and 0.9591 for PBE0-D3(BJ)/def2-TZVP. Do they match the paper's Table 1?
- Source: Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1, ORCA 5 (`docs/decisions.md`)
- Set in: `core/data/published_scale_factors.toml`
- Checked by: nobody yet

The IR tab offers these three beside the workbench's own, with relative factors 0.982, 0.979 and 0.967. An unpublished Database v5 factor (0.959) was removed on 2026-11-28. No published factor was found for ωB97X-3c, ωB97X-V or HF. The workbench's fitted factors agree to 0.0018 or better (0.9670, 0.9665 and 0.9595). ORCA's B3LYP uses VWN5, about 1 cm⁻¹ of difference against the fit's 32 cm⁻¹ spread, and the paper's D4 and D3BJ rows (0.9673, 0.9671) show the dispersion model does not matter. The paper does not state its grids, RI or Hessian type. Please also confirm the method labels match, and say whether any factor is unsuitable to recommend.

### E4. Scale-factor fitting method
- Now: Least-squares s = Σων / Σω², plus a relative factor
- Check: The app fits its own scale factors by least squares over 22 molecules, and ωB97X-3c gets a low 0.9374. Is that plausible?
- Source: Scott and Radom, J. Phys. Chem. 1996, 100, 16502; Tikhonov et al. 2024, equation 5
- Set in: `validation/stats.py` (`fit_scale_factor`)
- Checked by: nobody yet

The fitted factor becomes each method's recommended factor. Each fundamental counts once, and only minima enter, from CCCBDB's experimental geometries (or SMILES for methylamine and acetaldehyde). In the run, ωB97X-3c/vDZP gave 0.9374 (relative 0.9465), RMS 34.7 cm⁻¹ after scaling. That is the lowest DFT factor, with an unscaled MAD of 112.2 cm⁻¹ against 59.1 to 78.6 for the others, and no published value to compare. Is this the right fit, and are 22 molecules enough to publish factors?

### E5. CCCBDB structure and dipole conventions
- Now: CCCBDB `re` is equilibrium; `r0`, `rz`, `rg`, `ra` are averaged
- Check: The validation suite counts CCCBDB geometries marked re as equilibrium structures and r0, rz, rg and ra as averaged ones. Is that right?
- Source: Spec section 6; mapping is a workbench choice
- Set in: `validation/cccbdb.py` (`structure_type`)
- Checked by: nobody yet

Comparing an equilibrium geometry with an averaged one inflates the error. Dipoles use the ground state's first configuration, and nonpolar molecules are left out of the statistics. Is that the right experimental dipole?

### E6. Validation tolerances
- Now: A0: 1e-6 hartree, 1e-5 hartree/bohr, 0.5 cm⁻¹; A1: 0.10 kcal/mol per reaction, MAD within 0.02
- Check: The validation suite expects DFT frequencies from the CPU and the GPU to agree within 0.5 cm⁻¹. Is that realistic?
- Source: GPU4PySCF's Psi4 comparison; spec section 6
- Set in: `validation/tier_a0.py`; `validation/tier_gmtkn.py`; `docs/decisions.md`
- Checked by: nobody yet

The tolerances bound what the project may claim. A0 also requires HF to match Psi4 to 1e-6 hartree (after nuclear repulsion matches to 1e-8) and DFT to 5e-5. Tier B has no threshold. In the run, 7 of 40 A0 frequency comparisons exceeded 0.5 cm⁻¹: B3LYP-D3(BJ) acetylene 1.150, formaldehyde 0.566 and formic acid 0.554; PBE0-D3(BJ) hydrogen cyanide 0.504 and formic acid 0.992; ωB97X-3c acetylene 0.556 and ethylene 1.074 cm⁻¹. Hartree-Fock agreed to 0.009 cm⁻¹, and all energies and gradients were within tolerance. Are the other tolerances right too?

### E7. Validation reference sets
- Now: GMTKN55 ISO34, TAUT15, ACONF, SCONF, BUT14DIOL, Amino20x4
- Check: The validation suite checks isomer and conformer energies against six GMTKN55 subsets: ISO34, TAUT15, ACONF, SCONF, BUT14DIOL and Amino20x4. Is anything important missing?
- Source: Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184; Psi4 tests
- Set in: `validation/profiles.py`; `validation/data/sources.toml`
- Checked by: nobody yet

Tier A1 runs r2SCAN-3c on all six subsets and PBE0-D3(BJ)/def2-QZVP on ACONF, and all seven comparisons passed. Published values are the `.res` reference plus the page deviation. The GMTKN55 maintainers corrected two r2SCAN-3c pages on 2026-11-30 after the project's report: the ACONF page's "Ref." column now holds the reference values, and Amino20x4 reaction 1 now reads −0.02 kcal/mol. Scored against the corrected pages, Amino20x4 passes 80 of 80 reactions. Tier B reports every method on these subsets (about 225 reactions), with def2-TZVP for the non-composite methods. The workstation profile leaves Amino20x4 out for the def2-TZVP methods and runs PBE0-D3(BJ)/def2-QZVP on ACONF only. Tier A0 uses ten small molecules and the Psi4 cases in `validation/data/a0.toml`. Are these subsets right for isomer ranking, or is something missing, such as noncovalent interactions or halogenated molecules?

### E8. Energy unit conversions
- Now: CODATA 2022 (2625.499639479 kJ/mol, 27.211386245981 eV per hartree); 4.184 J per calorie
- Check: The app converts energies with CODATA 2022 and 4.184 J per calorie. Is that the right choice?
- Source: CODATA 2022 (NIST)
- Set in: `core/units.py`; `web/app/src/chem/units.ts`
- Checked by: nobody yet

The edition changes no conclusion, so it matters only that the app and the report agree, which a test checks.

## QM/MM

### F1. Default quantum method for QM/MM
- Now: ωB97X-3c
- Check: QM/MM jobs compute the quantum region with ωB97X-3c unless the researcher chooses another method. Is that a good default for enzyme active sites?
- Source: Müller et al., J. Chem. Phys. 2023, 158, 014103; it runs on the GPU in GPU4PySCF 1.9.2
- Set in: `core/defaults.py` (`QMMM_DEFAULTS`)
- Checked by: nobody yet

### F2. Boundary charges
- Now: the redistributed charge and dipole scheme (RCD); Z1 offered
- Check: At a cut bond the charge of the classical atom M1 is redistributed to the midpoints of its bonds to the next classical atoms (RCD). Before that, the fractional charge of the cut residue is added to M1, so the classical region carries an integer charge. Is that a good default?
- Source: Lin and Truhlar, J. Phys. Chem. A 2005, 109, 3991; Wang and Truhlar, J. Chem. Theory Comput. 2010, 6, 359; Sun and Ryde, J. Chem. Theory Comput. 2025, 21, 7711
- Set in: `core/boundary.py`; `core/defaults.py` (`QMMM_DEFAULTS`)
- Checked by: nobody yet

### F3. Link atoms and allowed cuts
- Now: a hydrogen at 0.714 of the Q1-M1 distance; only single bonds from an sp3 carbon on the quantum side
- Check: Each cut bond is capped with a hydrogen on the bond, and a cut must start from a carbon with four single bonds. Are the ratio and the rule right?
- Source: the ff14SB lengths CT-HC 1.090 Å and CT-CT 1.526 Å; Senn and Thiel, Angew. Chem. Int. Ed. 2009, 48, 1198
- Set in: `core/qmmm.py` (`check_setup`); `core/defaults.py` (`QMMM_DEFAULTS`)
- Checked by: nobody yet

### F4. Movable shell and size limits
- Now: whole residues and waters within 5 Å of the quantum region move; at most 150 quantum atoms with link atoms and 500 movable atoms
- Check: Are these sensible until the size benchmark sets them?
- Source: Sun and Ryde 2025 relaxed residues within 6 Å; the limits are workbench choices
- Set in: `core/defaults.py` (`QMMM_DEFAULTS`)
- Checked by: nobody yet

### F5. Force fields and ligand van der Waals parameters
- Now: Amber ff14SB with TIP3P (ff19SB with TIP3P offered); ligands in the quantum region take the Sage 2.3.0 van der Waals parameters and no charges
- Check: Is ff14SB with TIP3P a good default, and are Sage parameters a fair choice for a ligand's contact with the protein?
- Source: Maier et al., J. Chem. Theory Comput. 2015, 11, 3696; Tian et al., J. Chem. Theory Comput. 2020, 16, 528; Boothroyd et al., J. Chem. Theory Comput. 2023, 19, 3251
- Set in: `runner/qmmm/mm.py`; `core/sage_vdw.py`
- Checked by: nobody yet

The classical energy runs on OpenMM's double-precision Reference platform, with every charge and no cutoff.

### F6. High-spin transition metals in the quantum region
- Now: a warning, not a refusal, for a transition metal of groups 3 to 11 with a multiplicity above 2; the default SCF settings are kept
- Check: An iron(II) quintet did not converge with the default SCF settings in the engine's test. Should the workbench use another SCF strategy for such states (for example level shifting, damping or a fragment guess), and which states should it warn about?
- Source: docs/evidence/2026-12-08-qmmm-probe, item 8; workbench choice
- Set in: `core/qmmm.py` (`open_shell_metal_note`, `OPEN_SHELL_METALS`)
- Checked by: nobody yet

## UV-Vis spectra

These items cover the UV-Vis step (`[calculation.uv_vis]`) and its validation tiers. The deviations quoted here come from docs/evidence/2026-12-31-uv-vis-validation.

### G1. Default UV-Vis method
- Priority: yes
- Now: CAM-B3LYP/def2-TZVP; PBE0, B3LYP, ωB97X-3c (screening) and Hartree-Fock offered; r2SCAN-3c and ωB97X-V refused
- Check: UV-Vis spectra use CAM-B3LYP/def2-TZVP by default. Is that the right default for organic molecules?
- Source: Yanai, Tew and Handy, Chem. Phys. Lett. 2004, 393, 51; design section 2.2
- Set in: `core/uvvis.py`; `core/methods.py` (`UV_VIS_METHODS`, `UV_VIS_REFUSED`)
- Checked by: nobody yet

A range-separated hybrid avoids the worst underestimates of charge-transfer states. Against QUESTDB's valence singlets, CAM-B3LYP and PBE0 have the same mean absolute deviation, 0.30 eV. Should the interface suggest a functional from the Λ diagnostic?

### G2. Full TDDFT or TDA
- Priority: yes
- Now: full TDDFT (TDHF for Hartree-Fock), TDA offered; length-gauge oscillator strengths
- Check: The step runs full linear response by default and offers the Tamm-Dancoff approximation. Is that the better default?
- Source: design section 2.3; Hirata and Head-Gordon, Chem. Phys. Lett. 1999, 314, 291
- Set in: `core/uvvis.py` (`approximation`); `runner/excited.py`
- Checked by: nobody yet

Full linear response keeps the Thomas-Reiche-Kuhn sum rule in a complete basis. TDA is cheaper on the CPU and more robust near an instability, and the failure message for an unstable ground state suggests it. Should velocity-gauge oscillator strengths be shown beside the length-gauge values?

### G3. The structure the step runs at
- Priority: yes
- Now: the job's final structure, by default r2SCAN-3c
- Check: A default job computes excitations at an r2SCAN-3c structure. Is that suitable for conjugated molecules, or should the UV-Vis default use a hybrid structure?
- Source: design section 1.2
- Set in: `runner/run.py`
- Checked by: nobody yet

### G4. Broadening and energy shift
- Priority: yes
- Now: Gaussian broadening of 0.3 eV FWHM on the energy axis; a labelled uniform shift, 0 eV by default
- Check: Is a 0.3 eV Gaussian width a sensible default for comparison with measured spectra, and is a labelled uniform shift acceptable?
- Source: `docs/decisions.md`, "UV-Vis display defaults"
- Set in: `core/spectrum.py`; `web/app/src/chem/uvvis.ts`
- Checked by: nobody yet

The width and the shift you choose are saved with the job and stated in the methods paragraph and every export.

### G5. Number of states
- Now: 10 states reported and 3 more computed, up to 50 with a shortest wavelength; singlets by default
- Check: Are 10 reported singlets a sensible default?
- Source: design section 2.3; the probe of 2026-11-27
- Set in: `core/uvvis.py`
- Checked by: nobody yet

### G6. Gas phase when no solvent is named
- Now: gas phase unless the job names a solvent
- Check: Should the step default to the gas phase when the researcher names no solvent, or ask for one every time?
- Source: `docs/decisions.md`, "UV-Vis step: solvent, model and device rules"
- Set in: `core/uvvis.py` (`solvent`)
- Checked by: nobody yet

Most UV-Vis spectra are measured in solution, but the workbench cannot know in which solvent. The New job form asks for the solvent of the measurement, and every view states the phase.

### G7. IEF-PCM with the engines' default cavity
- Now: modified Bondi radii × 1.2, Lebedev order 29, SWIG; non-equilibrium solvation for the excitations
- Check: Does IEF-PCM with these cavity settings suit organic dyes, or should the radii or the scaling change?
- Source: Cancès, Mennucci and Tomasi 1997; Cossi and Barone 2000; Lange and Herbert 2010; PySCF 2.15.1 and GPU4PySCF 1.9.2 defaults
- Set in: `core/uvvis.py`; `runner/excited.py`
- Checked by: nobody yet

### G8. Charge-transfer warning
- Now: Λ below 0.3 warns of charge transfer for B3LYP and PBE0
- Check: Is 0.3 the right threshold for the overlap diagnostic?
- Source: Peach, Benfield, Helgaker and Tozer, J. Chem. Phys. 2008, 128, 044118
- Set in: `runner/overlap.py`; `core/methods_text.py`
- Checked by: nobody yet

### G9. Pairing with measured bands
- Now: measured bands pair with states of f ≥ 0.01; orbital pairs are listed at weight ≥ 0.1
- Check: Are these two thresholds sensible?
- Source: `docs/decisions.md`, "UV-Vis display defaults"
- Set in: `core/spectrum.py`; `web/app/src/chem/uvvis.ts`
- Checked by: nobody yet

### G10. Tier C rule for the measured band
- Now: the lowest computed singlet of f ≥ 0.1 is compared with the measured λmax
- Check: Is this rule sound for the lowest bright band, or should the tier pair by oscillator strength within an energy window?
- Source: `docs/decisions.md`, "UV-Vis references and their programs"
- Set in: `validation/uvvis.py` (`C_BRIGHT_F`)
- Checked by: nobody yet

For three of the 30 dyes a weaker state, with f between 0.047 and 0.095, lies closer to the measured band. A limit of 0.04 would lower the mean absolute deviation in solution from 0.374 to 0.279 eV.

### G11. UV-Vis validation tolerances
- Now: tier A0 1e-4 eV and 1e-4 in f; tier A1 0.02 eV and 0.005 in f
- Check: Are these tolerances right for GPU against CPU, and for published values computed with a frozen core and another grid?
- Source: design section 2.8
- Set in: `validation/uvvis.py`
- Checked by: nobody yet

### G12. What tier B covers
- Now: each offered UV-Vis method in def2-TZVP (ωB97X-3c in vDZP), singlets and triplets; def2-TZVPD only in the optional profile `uv-vis-b-all-bases`
- Check: Is this coverage enough, or should the form offer def2-TZVPD by name for Rydberg states and anions, and tier B validate it too?
- Source: the developer's decision of 8 December 2026 (`docs/decisions.md`, "UV-Vis references and their programs")
- Set in: `validation/uvvis.py` (`B_METHODS`, `B_BASES`); `validation/profiles.py`
- Checked by: nobody yet

Rydberg states need diffuse functions, so their deviations in def2-TZVP are large.

### G13. The excited-state solver and its retries
- Now: the solver follows twice the states it computes, and at least 20; an unconverged state is run again with 3 times the iterations, then with 5 more states as well
- Check: Are these numbers sensible for organic molecules?
- Source: PySCF 2.15.1's value of 20; the rest are workbench choices (`docs/decisions.md`, "UV-Vis step: the Davidson solve" and "Retrying unconverged excited states")
- Set in: `core/uvvis.py` (`davidson_space_inc`, `RETRY_CYCLE_FACTOR`, `RETRY_EXTRA_STATES`)
- Checked by: nobody yet

## Crystals and surfaces

### H1. Default method and pseudopotentials for crystals
- Now: PBE-D3(BJ) with GTH-PBE pseudopotentials and the DZVP-MOLOPT-SR basis set; PBE, PBEsol and PBEsol-D3(BJ) are offered
- Check: Is PBE-D3(BJ) the right single default, or should dense inorganic solids default to PBEsol? Is DZVP-MOLOPT-SR good enough for lattice constants, or should relaxations default to TZV2P?
- Source: Perdew, Burke and Ernzerhof, Phys. Rev. Lett. 1996, 77, 3865; Grimme, Ehrlich and Goerigk, J. Comput. Chem. 2011, 32, 1456; VandeVondele and Hutter, J. Chem. Phys. 2007, 127, 114105
- Set in: `core/defaults.py` (`PERIODIC_DEFAULTS`); `core/periodic.py` (`PERIODIC_METHODS`)
- Checked by: nobody yet

### H2. PBEsol with PBE pseudopotentials
- Now: PBEsol calculations use the GTH-PBE pseudopotentials
- Check: PySCF 2.15.1 has a GTH-PBEsol pseudopotential for boron only. Is GTH-PBE acceptable with PBEsol, and for which properties is it not?
- Source: PySCF 2.15.1, `pyscf/pbc/gto/pseudo/gth-pbesol.dat`; workbench choice
- Set in: `core/periodic.py` (`PERIODIC_METHODS`)
- Checked by: nobody yet

### H3. k-point density and relaxation thresholds
- Now: 25 Å (points along a direction = 25 Å divided by the cell length, rounded up, at most 12); forces below 0.023 eV/Å and stress below 0.1 GPa
- Check: Are the density, the limit of 12 and the two thresholds right for insulators and semiconductors?
- Source: Workbench choice
- Set in: `core/defaults.py` (`PERIODIC_DEFAULTS`); `core/crystal.py` (`KMESH_CAP`)
- Checked by: nobody yet

### H4. Hybrid band-gap step
- Now: HSE06 with GTH-PBE pseudopotentials at a k-point density of 12.5 Å, half that of the geometry; PBE0 is offered
- Check: Should the step default to HSE06 or PBE0, and is 12.5 Å dense enough for a reported gap? The cost of exact exchange grows with the square of the number of k-points.
- Source: Heyd, Scuseria and Ernzerhof, J. Chem. Phys. 2003, 118, 8207; Krukau et al., J. Chem. Phys. 2006, 125, 224106; the density is a workbench choice
- Set in: `core/defaults.py` (`PERIODIC_DEFAULTS`)
- Checked by: nobody yet

### H5. Metals and slabs
- Now: a gap below 0.05 eV without smearing fails the job as metallic; smearing is Fermi-Dirac at 0.01 hartree; a slab with a dipole above 0.1 e·Å per Å² across its vacuum, from Mulliken charges, is refused
- Check: Are the three limits sensible?
- Source: Workbench choice
- Set in: `runner/periodic/scf.py` (`METALLIC_GAP_EV`); `runner/periodic/slab.py` (`MAX_DIPOLE_PER_AREA`); `core/defaults.py` (`PERIODIC_DEFAULTS`)
- Checked by: nobody yet

### H6. The plane-wave cutoff
- Now: PySCF's estimate from the tightest basis function of the cell, times 0.4 for hydrogen, carbon, nitrogen and silicon, 0.5 for oxygen, fluorine and magnesium, 0.51 for lithium, 0.751 for calcium and 1.067 for zinc; other elements get the whole estimate. The forces of a cell with fluorine use the whole estimate, and with magnesium 1.5 times it. A job warns when its forces add up to more than 0.0023 eV/Å
- Check: Are the limits behind the shares sensible (1e-6 hartree per atom, 1e-3 eV in the gap, a tenth of the relaxation thresholds)? Is a limit of 0.0023 eV/Å for the mesh error of a force acceptable?
- Source: `docs/evidence/2026-12-23-periodic-meshes`, one crystal for each element
- Set in: `core/periodic_cost.py` (`TESTED_SHARES`); `runner/periodic/run.py` (`MAX_NET_FORCE_EV_PER_ANGSTROM`)
- Checked by: nobody yet

### H7. Equation of state
- Now: seven volumes from 94% to 106% of the starting crystal's, one k-mesh for all of them, the cell's shape held fixed, and a warning when the fit's residual is above 1% of the spread of the energies
- Check: Is the range right for soft molecular crystals as well as hard solids? Is 1% a sensible limit?
- Source: Bosoni et al., Nat. Rev. Phys. 2024, 6, 45 for the volumes; the limit is a workbench choice
- Set in: `core/eos_sets.py` (`EOS_DEFAULTS`, `MAX_RESIDUAL_SHARE`)
- Checked by: nobody yet

### H9. Elastic constants
- Now: strains of −1%, −0.5%, 0.5% and 1% of one component at a time, the k-mesh of the starting crystal, and the atoms relaxed in each strained cell to a force of 0.002 eV/Å. The workbench gives no constants when the starting crystal's stress is above 0.1 GPa. It warns when the residual is above 1% of the largest change of stress, and when the smaller and the larger strains give constants that differ by more than 5% of the constant and 1% of the largest one
- Check: Do the strains suit both hard solids and molecular crystals? Is the force threshold tight enough? It was measured on C44 of silicon, diamond and silicon carbide, where it leaves an error of at most about 0.5 GPa (docs/evidence/2027-01-01-elastic-force-threshold). The error grows as the strain gets smaller, and softer crystals were not measured. Are the limits of the warnings sensible?
- Source: de Jong et al., Sci. Data 2015, 2, 150009 for the strains; the workbench's own measurement for the force threshold; the limits are workbench choices
- Set in: `core/elastic_sets.py` (`ELASTIC_DEFAULTS`, `MAX_RESIDUAL_SHARE`, `MAX_SLOPE_DIFFERENCE`, `MIN_SLOPE_DIFFERENCE`, `MAX_STARTING_STRESS_GPA`)
- Checked by: nobody yet

### H10. Magnetic crystals
- Now: collinear moments from starting moments that the researcher gives. Without smearing the total moment stays at the sum of the starting moments, and with smearing both spins share one Fermi level. The starting density puts an atom's moment in its partly filled shells and its outermost d or f shell. An atom with a Mulliken moment below 0.1 Bohr magnetons counts as having none, which decides the warning about a changed pattern and the name of the order a job ended in
- Check: Are these the right rules for the total moment of insulators and metals? Is a starting density with the moment in the d shell a good start for oxides of transition metals? Is 0.1 Bohr magnetons a sensible limit, also for weakly magnetic metals? Should the workbench suggest starting moments by element?
- Source: workbench choices. The rules for the total moment are those of PySCF's unrestricted k-point SCF and its smearing (`pyscf/pbc/scf/kuhf.py` and `smearing.py`, 2.15.1)
- Set in: `core/magnetism.py` (`NO_MOMENT`), `runner/periodic/magnetism.py` (`shell_spins`)
- Checked by: nobody yet

## Notes

Paths are under `src/qchem_workbench/` unless they start with `web/`, `tests/` or `docs/`. The E items cover the validation suite (`validation/`, specified in Plan 6) and its reference extracts in `validation/data/`.

The validation suite's first full run, made on 27 and 28 November 2026 on one RTX 3070, is reported with its open findings in `docs/evidence/2026-11-28-validation-workstation/README.md`, and items D3, E1, E3, E4, E6 and E7 quote its results. Polling intervals, PubChem throttling and archive limits are also provisional, but they have no chemical content and are not listed here.

The four starter templates for script jobs (`script_templates/`) use B3LYP-D3(BJ)/def2-SVP, and CAM-B3LYP/def2-SVP for UV-Vis. These methods are examples for the researcher to change, and each template's header says so. They are not workbench defaults, so they are not listed here.
