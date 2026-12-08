# Chemist review packet

Quachem Workbench is an open-source application for quantum chemistry on GPUs or CPUs, built on PySCF and GPU4PySCF, and its chemistry defaults are provisional until a chemist reviews them.

We would really appreciate chemists validating our defaults to ensure the app gives good information. Items that benefit most from a chemist's oversight are labelled "Priority", so if you're willing to help, please start with those.

To answer an item, type after its `Answer:` line, in this file or a copy: "agree", or "change to ..." with a short reason and a reference where you can. The project records the reviewer's source beside each value it keeps.

Section F covers the UV-Vis step, whose validation results are still pending: tiers A0, B and C have their code, tier B has a timed pilot of four molecules, and tiers A1 and C wait for reference data to be transcribed.

Paths are under `src/qchem_workbench/` unless they start with `web/`, `tests/` or `docs/`.

The validation suite's first full run, made on 27 and 28 November 2026 on one RTX 3070, is reported with its open findings in `docs/evidence/2026-11-28-validation-workstation/README.md`, and items D3, E1, E3, E4, E6 and E7 quote its results. Polling intervals, PubChem throttling and archive limits are also marked provisional, but they have no chemical content and are not listed here.

## A. Methods and basis sets

| Item | Value now | Source recorded | Set in |
|---|---|---|---|
| A1 (priority) | r2SCAN-3c by default: def2-mTZVPP, RI-J with def2-mTZVPP-RIJ, CPU only | Grimme, Hansen, Ehlert and Mewes, J. Chem. Phys. 2021, 154, 064103 (full text not read); spec section 4 | `core/defaults.py` (`DEFAULTS["method"]`); `core/methods.py` (`METHODS["r2scan-3c"]`); `runner/engine.py` (`build_scf`) |
| A2 (priority) | def2-TZVP for B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and HF | Spec section 4; no literature source | `core/defaults.py` (`DEFAULTS["basis"]`); `core/methods.py` (`default_basis`) |
| A3 | Exact Coulomb and exchange for all methods but r2SCAN-3c | Workbench choice; PySCF has no auxiliary basis for vDZP (`pyscf/dft/dft3c.py`) | `core/methods.py` (`density_fitting`) |
| A4 | r2SCAN-3c: the def2 ECP (named `def2-tzvpp`) for Rb to Rn | Gasevic, Stückrath, Grimme and Bursch, J. Phys. Chem. A 2022, 126, 3826; the choice of ECP is an inference | `runner/ecp.py` (`METHOD_ECP`, `apply_method_ecp`); `docs/decisions.md`, "Effective core potentials are assigned from the basis set's own definition" |
| A5 | r2SCAN-3c: def2-universal-jfit outside def2-mTZVPP-RIJ's 19 elements | Weigend, Phys. Chem. Chem. Phys. 2006, 8, 1057; workbench decision | `runner/ecp.py` (`r2scan_3c_auxbasis`); `docs/decisions.md`, "Effective core potentials are assigned from the basis set's own definition" |
| A6 | Other methods: the ECP the basis set's definition names | basis-set-exchange 0.12 and PySCF 2.15.1 behaviour | `runner/ecp.py` (`assign_ecp`, `lacks_valence_s`); `docs/decisions.md`, "Effective core potentials are assigned from the basis set's own definition" |
| A7 | B3LYP is Libxc 402 (VWN-RPA), with D3(BJ) | PySCF documentation; engine probe, `docs/evidence/2026-11-23-engine-probe` | `core/methods.py` (`METHODS["b3lyp-d3bj"]`) |
| A8 | ωB97X-3c: vDZP and its ECPs, exact integrals, CPU and GPU | Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103 | `core/methods.py` (`METHODS["wb97x-3c"]`); `docs/decisions.md`, "Calculation defaults" and "Effective core potentials are assigned from the basis set's own definition" |
| A9 | PBE0-D3(BJ), ωB97X-V and HF, in def2-TZVP | ωB97X-V: Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904; others: spec section 4 | `core/methods.py` |
| A10 | A note and a methods-paragraph template per method | ωB97X-V note: abstracts only (Najibi and Goerigk, J. Chem. Theory Comput. 2018, 14, 5725, and the authors' follow-up); no source for the rest | `core/methods.py` (`notes`, `methods_template`) |
| A11 | Singlets, even electron count, no d-block or lanthanides, gas phase | Spec section 5 and an open question; a scope decision | `core/molecule.py` (`v1_problems`); `core/elements.py` (`EXCLUDED_IN_V1`) |
| A12 | Six basis sets offered first; auxiliary sets excluded by name | Workbench choices (`docs/decisions.md`, "The basis set list" and "Calculation defaults") | `core/methods.py` (`BASIS_DISPLAY`); `core/basis.py` (`is_auxiliary`); `core/basis_coverage.json` |

### Priority: A1. Default method: r2SCAN-3c

Every job that keeps the default uses this method. GPU4PySCF 1.9.2 raises "Only wb97x-3c is supported" for it, and its GPU gradient lacks gCP; GPU support is merged upstream (pyscf/gpu4pyscf#1032) but not released as of 1.9.3.

- Question: Is r2SCAN-3c the right default for optimisations and frequencies of closed-shell organics, and does the workbench's combination (r2SCAN, D4, gCP, def2-mTZVPP, RI-J) match the published definition?
- Answer:

### Priority: A2. Default basis set for methods without a fixed basis: def2-TZVP

The basis sets the cost and accuracy of every non-composite job. Researchers can name any basis PySCF or basis-set-exchange accepts.

- Question: Is def2-TZVP right for these methods, in particular B3LYP-D3(BJ) and Hartree-Fock? Should def2-SVP be a quick option, or a larger set be offered for single points?
- Answer:

### A3. Coulomb and exchange treatment: no density fitting for most methods

Exact integrals avoid fitting error but cost time and memory, which limits molecule size on an 8 GB GPU.

- Question: At about 50 atoms, should the hybrids use RI-J or RIJK with def2/J or def2/JK instead? Does the published ωB97X-3c assume exact integrals?
- Answer:

### A4. r2SCAN-3c effective core potentials (the def2 ECP)

Without a core potential, energies for elements from Rb onward are meaningless. PySCF's `dft3c` assigns none, and all def2 sets share one ECP. The 2022 paper says r2SCAN-3c "is based on a modified Ahlrichs basis set that is constructed for default use with ECPs" without naming it, and the 2021 paper is paywalled. HI gives 26 electrons and -298.33057570 hartree, and the methods paragraph names the ECP and cites Peterson et al., 2003.

- Question: Does r2SCAN-3c use the def2 ECP for Rb to Rn? If not, which one?
- Answer:

### A5. r2SCAN-3c Coulomb-fitting fallback (def2-universal-jfit)

basis-set-exchange 0.12 defines def2-mTZVPP-RIJ only for H to Ar and Fe, so without the fallback a bromine or iodine compound fails at the first SCF. Other molecules are unchanged. HBr gives -2574.73599295 hartree.

- Question: Is def2-universal-jfit acceptable for these elements, or should r2SCAN-3c be refused for them?
- Answer:

### A6. Effective core potentials for all other methods (`ecp = basis-defined`)

A valence-only basis without its ECP gives a wrong energy silently: HI in def2-SVP gave 54 electrons and -298.39 hartree before the fix. A basis with fewer contracted s functions than the element's occupied s shells counts as a valence basis, and the job is refused when no ECP is known, for example minao for In to Xe and def2-mTZVP(P) for Cs. Provenance records the element-to-ECP map.

- Question: Is "use the ECP the basis set names" right, and is the s-shell count a sound test for valence-only bases? Should any basis and element pair be refused or get another ECP?
- Answer:

### A7. B3LYP-D3(BJ): functional variant and dispersion

VWN-RPA and VWN5 give slightly different energies, which matters when comparing with published B3LYP numbers. The spec says `b3lyp5` "is available for reproducing results from codes that use it", but the code offers no such entry. The D3(BJ) parameters applied were not recorded.

- Question: Is VWN-RPA acceptable as "B3LYP", and should VWN5 be offered as the spec says? Are PySCF's D3(BJ) parameters for B3LYP the published ones?
- Answer:

### A8. ωB97X-3c: vDZP basis, ECPs and exact integrals

It is the only range-separated hybrid without a GPU restriction, so the interface suggests it when a GPU is missing. On water, CPU and GPU agree to 9e-13 hartree, 4e-7 hartree/bohr and 0.2 cm⁻¹, and the GPU's analytic IR tensors differ from finite differences by 6.1e-5 au for an undiagnosed reason. The developer approved it on 2026-11-23, before any chemist's review.

- Question: Is ωB97X-V without VV10, with D4, vDZP and exact integrals, consistent with the published ωB97X-3c and a good hybrid option for organics?
- Answer:

### A9. Other offered methods: PBE0-D3(BJ), ωB97X-V and Hartree-Fock

ωB97X-V optimisations and frequencies need an NVIDIA GPU, because PySCF 2.15.1 has no CPU gradient for it. Its VV10 term uses PySCF's default grid. Najibi and Goerigk, J. Chem. Theory Comput. 2018, 14, 5725 backs its note, but only the abstract was read.

- Question: Is this the right set for closed-shell organics, or is something missing (a double hybrid, MP2, a meta-GGA hybrid) or superfluous? Is the default VV10 grid adequate?
- Answer:

### A10. Method caveat notes and generated methods-paragraph wording

Researchers pick a method from these notes and copy the paragraph into papers. An earlier ωB97X-V claim ("ranks among the most accurate on the GMTKN55 benchmark") was withdrawn because the abstract did not support it. The notes read:

- r2SCAN-3c: "This is the default, a fast all-round method for geometries, frequencies and energies. It runs on the CPU only for now, because the released GPU engine does not support it yet."
- B3LYP-D3(BJ): "This is the most widely used hybrid, and it is useful for comparison with published work. The workbench uses the Libxc definition with VWN-RPA correlation; some programs use VWN5 instead, which gives slightly different energies."
- PBE0-D3(BJ): "This widely used hybrid has no empirical fitting in the functional itself, which makes it a useful second opinion beside B3LYP-D3(BJ)."
- ωB97X-3c: "This range-separated hybrid runs on both the CPU and the GPU. It uses a compact basis set designed for it, which keeps it cheap. It is newer than the other options, so fewer published benchmarks use it."
- ωB97X-V: "Its developers, and an independent assessment on the GMTKN55 benchmark (Najibi and Goerigk, 2018), found it accurate and robust. Optimisations and frequencies need an NVIDIA GPU, because the CPU engine has no gradients for it, while single-point energies also run on the CPU. Without a GPU, choose ωB97X-3c."
- Hartree-Fock: "Hartree-Fock includes no electron correlation, so its energies and frequencies are less accurate than the other options. It is mainly useful for teaching and for checking results."
- Question: Is each note accurate and fair, and does each paragraph template describe its method correctly and cite the right works?
- Answer:

### A11. Scope of version 1: closed-shell, gas phase, and excluded elements

These rules decide what can run at all. The exclusion covers Sc to Zn, Y to Cd, Hf to Hg and La to Lu, so Zn, Cd and Hg are rejected. Solvent models are planned for version 1.1.

- Question: Should Zn, Cd and Hg be accepted, and with which methods and basis sets (def2 uses ECPs for Cd and Hg)? Is a gas-phase label enough for tautomer rankings, where solvent can change the order?
- Answer:

### A12. The basis sets offered first, and which names count as auxiliary sets

The form offers def2-TZVP, def2-mTZVPP, def2-QZVP, def2-SVP, def2-TZVPP and vDZP, with the method's default first, marked "(default, provisional)". "Other basis set..." searches 367 PySCF names and the basis-set-exchange names in the engine image, and checks the molecule's elements. Names with FIT anywhere (JFIT, JKFIT, XFIT, MP2FIT, RIFIT, weigendcfit, ccpvdzfit), a trailing RI or RIJ, OPTRI or CABS are left out and refused as auxiliary sets. In PySCF 2.15.1, weigendcfit is def2-universal-jfit and ccpvdzfit is the cc-pVDZ fitting set of Bernholdt and Harrison (J. Chem. Phys. 1998, 109, 1593).

- Question: Are these six the right sets to offer first? Does the name rule exclude every auxiliary set and no orbital set?
- Answer:

## B. Numerical settings

| Item | Value now | Source recorded | Set in |
|---|---|---|---|
| B1 (priority) | Grid level 5 for r2SCAN-3c frequency jobs | PySCF 2.15.1's meta-GGA Hessian warning (`_check_mgga_grids`); developer, 2026-11-23 | `core/methods.py` (`hessian_grid_level`); `docs/decisions.md`, "Calculation defaults" |
| B2 (priority) | Grid level 3 for everything else | PySCF 2.15.1 default (`Grids.level`); no chemistry source | `core/defaults.py` (`DEFAULTS["grid_level"]`) |
| B3 (priority) | SCF to 1e-9 hartree, at most 100 cycles, restricted, no stability check | PySCF 2.15.1 default (`conv_tol`); 100 cycles is a workbench choice (PySCF allows 50); no source for skipping stability | `core/defaults.py` (`scf_conv_tol`, `scf_max_cycle`); `runner/engine.py` (`run_scf`) |
| B4 (priority) | geomeTRIC 1.1.1, 100 steps; energy 1e-6 hartree; gradient RMS 3e-4 and max 4.5e-4 hartree/bohr; step RMS 1.2e-3 and max 1.8e-3 bohr | PySCF 2.15.1 (`geometric_solver.kernel` docstring; geomeTRIC defaults) | `core/defaults.py` (`optimizer`, `opt_max_steps`, `opt_convergence`) |
| B5 (priority) | Minimum: residual gradient RMS < 3e-4 and max < 4.5e-4 hartree/bohr, and no negative frequency | Developer, 2026-11-23; geomeTRIC's `calcGradNorm`; no source for the thresholds or zero tolerance | `core/result.py` (`is_stationary`, `is_minimum`); `docs/decisions.md`, "Frequencies, thermochemistry and dipoles" |
| B6 (priority) | Symmetry within 0.01 bohr for the point group and σ | NWChem's `autosym` threshold (`threquiv`, 1d-2 au), read 2026-11-23 | `core/defaults.py` (`symmetry_tolerance_bohr`); `runner/symmetry.py`; `docs/decisions.md`, "Frequencies, thermochemistry and dipoles" |

### Priority: B1. DFT integration grid for r2SCAN-3c frequency jobs: level 5

Water's frequencies are 1636.55, 3869.16 and 3990.46 cm⁻¹ at level 3 and 1638.14, 3869.50 and 3991.22 cm⁻¹ at level 5. A CPU frequency job took 24.9 s against 47.9 s, and opt+freq 37.7 s against 72.6 s. The polar tensors' gap to finite differences falls from 2.2e-3 to 8.6e-4 au. Optimisations stay at level 3, so the frequency step meets a slightly different surface (see B5). A `grid_level` in the input wins.

- Question: Is level 5 right for r2SCAN-3c Hessians? Should the optimisation also use level 5, or should the level be higher?
- Answer:

### Priority: B2. DFT integration grid for everything else: level 3

Grid error matters most for meta-GGAs and for ωB97X-V's nonlocal term. On water, IR tensor gaps to finite differences were 2e-6 au for B3LYP-D3(BJ)/def2-SVP and 1.8e-5 au for ωB97X-3c.

- Question: Is level 3 adequate for optimisations and relative energies, or should some methods use a finer grid?
- Answer:

### Priority: B3. SCF convergence settings

Loose convergence adds noise to gradients and Hessians, and an unstable restricted solution gives a wrong energy without warning. The gradient threshold is PySCF's default, 3e-6 here.

- Question: Are 1e-9 hartree and 100 cycles right? Should the restricted solution be tested for instability, and what should happen if one is found?
- Answer:

### Priority: B4. Geometry optimiser and its convergence criteria

Loose criteria leave residual gradients that B5 flags, and the optimiser decides how often floppy molecules fail. geomeTRIC is a GPU4PySCF dependency, and the spec leaves the choice between it and pyberny to the chemist.

- Question: Are these criteria and 100 steps enough before a frequency job? Which optimiser converges more reliably on organics?
- Answer:

### Priority: B5. Stationary-point check and the definition of a minimum

This decides who gets Gibbs energies. The gradient is taken at the Hessian's geometry, as per-atom norms without grid response. A result that fails either test keeps its frequencies but loses its thermochemistry, so one small imaginary mode from grid noise withholds it all. On water, an unoptimised structure gave RMS 4.4e-3 and was flagged, and a level-3 optimum analysed at level 5 gave 2.9e-5 and passed.

- Question: Should small imaginary frequencies (a few tens of cm⁻¹) be tolerated? Are the optimiser's thresholds the right "stationary" test, given only water was measured? Should thermochemistry be withheld or reported with a warning?
- Answer:

### Priority: B6. Symmetry tolerance for the point group and symmetry number: 0.01 bohr

σ changes G by RT ln σ. Methane with one C-H bond 0.005 Å longer is still Td (σ = 12), and 0.01 Å or more is not. PySCF's own 1e-5 bohr loses σ to file rounding noise, which shifts methane's G by 1.47 kcal/mol. A job can set `symmetry_tolerance_bohr`, and without σ the result has no thermochemistry.

- Question: Is 0.01 bohr right, including for flexible near-symmetric molecules? Is the number of proper rotations the right σ, without internal-rotor or chirality corrections?
- Answer:

## C. Structure building in the 3D editor and structure preparation

| Item | Value now | Source recorded | Set in |
|---|---|---|---|
| C1 | Seven idealised fragments, listed under C1 | The project's own values, not yet compared with Allen et al., J. Chem. Soc., Perkin Trans. 2, 1987, S1-S19 | `editor/fragments.py` (`FRAGMENTS`); `docs/decisions.md`, "Fragments" |
| C2 | New atom at the radius sum and 109.4712206° | The project's own rule | `editor/edits.py` (`bonded_position`); `docs/decisions.md`, "New atoms" |
| C3 | Single-bond radii, H to Rn; 0.75 Å fallback | Pyykkö and Atsumi, Chem. Eur. J. 2009, 15, 186, via Blue Obelisk `elements.xml` at `abff999b6bc6a893252eed7df0fae52ddfeed9dd` (`docs/decisions.md`, "Bond perception"), not checked against the paper; no source for 0.75 Å | `editor/elements.py` (`COVALENT_RADIUS`) |
| C4 | Bond if 0.4 Å < d < radius sum + 0.45 Å; single bonds only | Open Babel's `ConnectTheDots` rule (`src/mol.cpp`, read 2026-11-24) | `editor/structure.py` (`perceive_bonds`); `docs/decisions.md`, "Bond perception" |
| C5 | Formal charges from bonds and total charge | No source | `chem/rdmol.py` (`formal_charges`); `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" |
| C6 | RDKit and valence checks after every edit; no edit refused | RDKit's detector | `chem/editing.py` (`chemistry_problems`); `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" |
| C7 | MMFF94, else UFF, at most 2000 steps | Halgren, J. Comput. Chem. 1996, 17, 490-519; Rappe et al., J. Am. Chem. Soc. 1992, 114, 10024-10035; PyMOL's `clean`; no source for 2000 | `chem/editing.py` (`clean`); `chem/prepare.py`; `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" and "Structure preparation and the project archive" |
| C8 | RDKit `Chem.AddHs(mol, addCoords=True)` | RDKit's behaviour | `chem/editing.py` (`add_hydrogens`); `docs/decisions.md`, "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" and "Structure preparation and the project archive" |
| C9 | ETKDGv3, seed 20261123, one conformer | Wang, Witek, Landrum and Riniker, J. Chem. Inf. Model. 2020, 60, 2044-2058; the rest are workbench choices | `chem/prepare.py`; `chem/smiles.py` (`EMBED_SEED`); `docs/decisions.md`, "Structure preparation and the project archive" |
| C10 | Caps of 500, 300, 3000 and 20,000 atoms | Development-machine timings | `chem/editing.py`, `chem/symmetry.py`, `chem/prepare.py`, `api/editor.py`, `editor/structure.py`; `docs/decisions.md`, "Editor limits", "Chemistry in the 3D editor: formal charges, clean-up, hydrogens and checks" and "Symmetry tools in the 3D editor" |
| C11 | Named-group `symmetrize` doubles the tolerance up to 1 bohr | The project's own policy | `chem/symmetry.py` (`symmetrize`); `docs/decisions.md`, "Symmetry tools in the 3D editor" |
| C12 | Point group from found operations; σ = proper rotations | Standard definitions, tested against PySCF (`tests/engine/test_editor_point_groups.py`) | `chem/symmetry.py` (`_classify`); `docs/decisions.md`, "Symmetry tools in the 3D editor" |
| C13 | Fixed axis orientation per group in `replicate` | Cotton, *Chemical Applications of Group Theory*, 3rd edition, Wiley, 1990, cited from memory | `chem/symmetry.py` (`generators`); `docs/decisions.md`, "Symmetry tools in the 3D editor" |
| C14 | Images within 0.001 Å of a same-element atom merge | Workbench choice | `chem/symmetry.py` (`_MERGE_ANGSTROM`); `docs/decisions.md`, "Symmetry tools in the 3D editor" |

### C1. Fragment geometries compared with Allen 1987

Fragments start the clean-up and optimisation, so a poor value costs steps and can bias the conformer. Values in Å and degrees:

- Methyl: C-H 1.09; H-C-H and X-C-H 109.5°.
- Trifluoromethyl: C-F 1.35; F-C-F and X-C-F 109.5°.
- Hydroxyl: O-H 0.96; X-O-H 108.5°.
- Amino: N-H 1.01; H-N-H and X-N-H 109.5° (pyramidal).
- Phenyl: C-C 1.39, C-H 1.08, all angles 120.0°, Kekulé bonds.
- Carboxylic acid: C=O 1.21, C-O 1.34, O-H 0.97; O=C-O, C-O-H and X-C-O 120.0°.
- Nitrile: C≡N 1.16; X-C≡N 180.0°.
- Question: Please mark any value that is off against Allen et al. 1987. Are a 120° C-O-H angle and a pyramidal amino nitrogen reasonable starts?
- Answer:

### C2. Placement of new atoms and attached groups: bond length and angle

Every drawn atom starts here, so sp2 and sp carbons also get the sp3 angle and a single-bond length. With one neighbour the new atom goes trans to a second so chains zigzag; with none it goes along +x, and with several opposite their sum.

- Question: Is this an acceptable start before the clean-up, or should length and angle follow hybridisation or the drawn bond order?
- Answer:

### C3. Covalent radii and the 0.75 Å fallback

Every perceived bond and placed atom depends on these radii, for example H 0.32, C 0.75, N 0.71, O 0.63 and Br 1.14 Å.

- Question: Are single-bond radii right for both uses? Please spot-check the elements you use most.
- Answer:

### C4. Bond perception: 0.45 Å tolerance and 0.4 Å minimum

Perceived bonds feed C5 to C8, so a wrong bond gives a wrong chemistry report. There is no valence pruning, so overlapping atoms can show extra bonds.

- Question: Is 0.45 Å sound for organics, including strained rings, hydrogen bonds and long heavier-element bonds? Should bonds beyond an atom's valence be pruned?
- Answer:

### C5. Formal-charge assignment from bonds and total charge

The charges decide which valences RDKit accepts, the force-field types and where hydrogens go. N, P, O or S with one bond more than its lowest RDKit valence gets +1, and four-bonded B gets -1. Leftover charge goes to atoms one bond short: negative to O, then S, N, C, and positive to C. The record's examples are ammonium, hydronium, nitro, tetrafluoroborate, hydroxide, carboxylate and a carbocation.

- Question: Does the rule give the right charges for sulfoxides, phosphates, quaternary ammoniums, nitro groups and carbanions? Which cases need another rule?
- Answer:

### C6. Chemistry checks shown after every edit

These are the only checks before submission. They report RDKit's `DetectChemistryProblems`, unpaired electrons the multiplicity does not explain, and atom charges that do not add up. Hypervalent atoms are allowed.

- Question: Do these checks catch what matters for organics, or do they miss wrong aromaticity, impossible stereo or unrealistic charge separation?
- Answer:

### C7. Force-field clean-up: MMFF94 or UFF, 2000 steps

The clean-up sets every drawn molecule's starting geometry, which can decide the conformer reached. Named atoms stay fixed. Structure preparation (C9) uses the same choice without checking convergence, since the optimisation follows.

- Question: Are MMFF94 with a UFF fallback and 2000 steps right, including for ions and heavier elements? Should the workbench warn when it uses UFF?
- Answer:

### C8. Hydrogen placement: `addh` and hydrogens missing from a file

Hydrogens fill each atom's usual valence given the C5 charges. When an imported 3D file lacks some hydrogens, preparation adds them the same way and warns.

- Question: Is RDKit's placement a good start, and does it add the wrong number for hypervalent S or P or charged centres?
- Answer:

### C9. 3D structure from a SMILES string or 2D sketch: ETKDGv3, fixed seed, one conformer

The starting conformer decides which minimum a flexible molecule reaches. SMILES and flat sketches (every z below 1e-4 Å) embed with a fixed seed, so the same input gives the same geometry. No conformer search runs, and the preparation text says ranking conformers needs one. Radicals, odd electron counts and contradictory charges are refused.

- Question: Is one seeded conformer acceptable for the four jobs, or should the workbench optimise several or warn about flexible molecules?
- Answer:

### C10. Size caps on chemistry operations: 500, 300, 3000 and 20,000 atoms

`clean` and `addh` take at most 500 atoms, symmetry commands and preparation 300, and a scene 20,000. Checks cover 3000 atoms per answer, so larger structures are checked only while active. MMFF94 took 0.55 s for 498 atoms, 2.24 s for 999 and 24.0 s for 2,100. The spec targets about 50 atoms.

- Question: Do these caps cut off anything your users need, such as peptides, active sites or clusters?
- Answer:

### C11. `symmetrize` with a named group: the tolerance-widening policy

Widening can silently move atoms by up to 1 bohr. From the given tolerance (0.01 bohr by default), `symmetrize` doubles at most 30 times until the structure has the group, and reports the tolerance and largest displacement. Tolerances outside 1e-6 to 1 bohr are refused. Without a group it suggests a larger one ("already Cs; name a higher group to try, for example symmetrize C2v") from Altmann and Herzig, Point-Group Theory Tables (Oxford, 1994), except for Dnh (n ≥ 4), Oh, Ih and D∞h.

- Question: Is doubling to 1 bohr sensible, or should the editor ask before a large displacement? Are the suggested groups sensible next tries?
- Answer:

### C12. Point-group naming and symmetry number in the editor

The group and σ feed RT ln σ. Two or more C3 axes give T, Td, Th, O, Oh, I or Ih; a principal Cn with n perpendicular C2 gives Dnh, Dnd or Dn; otherwise Cnh, Cnv, S2n or Cn; no rotation gives Cs, Ci or C1; linear gives D∞h or C∞v. The comparison tolerance is 1e-4, and the thermochemistry uses the same search.

- Question: Is this complete and correct, for example D2d against D2h, S4 and the icosahedral groups?
- Answer:

### C13. `replicate`: the orientation of each point group

The orientation decides where atoms' images go. The principal axis is z, a D group's C2 is x and a Cnv mirror contains x. Cubic groups have C2 on x, y and z, with Td's mirror perpendicular to (1, -1, 0). Icosahedral groups have C5 on z and C2 along (0, 1, 1.618034). Orders above 240, more than 240 operations or 200,000 bonds are refused.

- Question: Please check these orientations against a standard reference, especially the C2 and σv axes of D, Dnd, Cnv, cubic and icosahedral groups.
- Answer:

### C14. `replicate`: merge threshold for coincident images

Too large merges real neighbours and too small leaves duplicates. 0.001 Å is below any bond and above four-decimal file rounding.

- Question: Is 0.001 Å suitable for atoms on or near a symmetry element?
- Answer:

## D. Spectra and thermochemistry

| Item | Value now | Source recorded | Set in |
|---|---|---|---|
| D1 (priority) | 298.15 K and 101325 Pa (1 atm), ideal gas | "IUPAC standard ambient temperature"; PySCF 2.15.1's pressure default | `core/defaults.py` (`temperature_k`, `pressure_pa`) |
| D2 (priority) | Pure RRHO with unscaled frequencies, minima only | No source | `runner/frequencies.py` (`rrho_thermochemistry`) |
| D3 (priority) | IR tab starts with a fitted factor, else a published one, else 1 | `docs/decisions.md`, "Scale factors on the IR tab (provisional)"; UX pass, 2026-11-28 | `core/scale_factors.py`; `core/data/published_scale_factors.toml`; `web/app/src/chem/startingFactor.ts` |
| D4 | Lorentzian, 10 cm⁻¹ FWHM; one-to-one pairing within 60 cm⁻¹ with bands of at least 5% | `docs/decisions.md`, "Spectrum match score (provisional)" | `web/app/src/chem/spectrum.ts`; `core/spectrum_match.py` (`pair_peaks`) |
| D5 | Analytic intensities without grid response | The project's water measurements (`docs/decisions.md`, "Calculation defaults") | `runner/frequencies.py`; `docs/decisions.md`, "Calculation defaults" and "GPU IR intensities use the workbench's own dipole derivatives" |
| D6 | Dipole about the centre of mass | Developer, 2026-11-23; not marked provisional | `runner/engine.py` (`scf_properties`); `docs/decisions.md`, "Frequencies, thermochemistry and dipoles" |
| D7 | Job-set ranking by ΔG, else ΔE, with Boltzmann populations | `docs/decisions.md`, "Job-set comparison (provisional)"; R from CODATA 2022 | `core/isomers.py` (`compare`); `web/app/src/sets/Ranking.tsx` |
| D8 | Spectrum match score 0 to 1; best named only with a 0.10 lead | `docs/decisions.md`, "Spectrum match score (provisional)" | `core/spectrum_match.py` (`match_score`) |

### Priority: D1. Thermochemistry conditions: 298.15 K and 101325 Pa

1 atm and 1 bar differ by RT ln 1.01325, about 0.008 kcal/mol in G. IUPAC's standard ambient conditions pair 298.15 K with 1 bar, and the project has made no decision on that. Jobs can set `temperature_k` and `pressure_pa`.

- Question: Should the default be 1 atm or 1 bar? Should a 1 mol/L standard-state correction be offered for solution-phase comparisons?
- Answer:

### Priority: D2. Thermochemistry treatment: RRHO with no low-frequency or quasi-harmonic correction

Soft torsions dominate the entropy error of flexible molecules, so conformer and isomer free energies depend on this choice.

- Question: Should a quasi-harmonic or low-frequency correction be the default, and which one with which cut-off? Should thermal terms use scaled frequencies?
- Answer:

### Priority: D3. IR frequency scale factor: a published factor as the starting value

The starting factor decides how close the first spectrum is to experiment. A fitted factor applies only to results from the engine image it was fitted on. Each factor is offered with its source, any factor can be typed, and the choice is saved and used in the paper download. A job set at one level starts with the same factor; a mixed set starts at 1. The first run fitted factors for every method (E4), but the app does not use them yet: `report --scale-factors` writes them only from a run with no failed section, and one tier A0 job failed.

- Question: Should the tab start from a factor fitted with another program (ORCA 5 for all three) until the workbench offers its own, or start unscaled, or warn more strongly?
- Answer:

### D4. Spectrum line shape and how measured peaks pair with predicted modes

Strong bands are scaled real modes from 400 to 4000 cm⁻¹ with at least 5% of the strongest band's intensity, paired closest first. An unpaired peak names the nearest mode within 15 cm⁻¹ as "weak". The tab calls the pairing a reading aid, and the 60 cm⁻¹ window matches the job-set score (D8).

- Question: Are these sensible for comparing a gas-phase calculation with a measured spectrum? Should the line be Gaussian, or wider for condensed-phase work?
- Answer:

### D5. IR intensities: method and the integration-grid limit

Intensities identify functional groups, so a few per cent of error can change an assignment. For r2SCAN-3c on water, the polar tensors' gap to finite differences is 2.2e-3 au at level 3, 8.6e-4 at level 5 and 2.8e-4 at level 7, and 7e-6 against a frozen grid. Level-5 intensities are 77.261, 4.161 and 54.808 km/mol against 77.232, 4.157 and 54.792 by differences. The workbench computes its own dipole derivatives because GPU4PySCF 1.9.2 looks up masses by ECP-reduced charge (reported as pyscf/gpu4pyscf#1074). Only water and a few small cases were measured.

- Question: Are these deviations acceptable for checking a structure by IR, or should a larger molecule be tested first?
- Answer:

### D6. Dipole moments are reported about the centre of mass

An ion's dipole depends on the origin. Results record `dipole_origin = "centre_of_mass"`.

- Question: For ions, should the workbench use the centre of mass, the centre of charge, or report no dipole?
- Answer:

### D7. Relative energies of isomers and conformers in a job set

Researchers pick the most stable isomer from this table. It compares one method, basis, formula and charge, and compares ΔG and ΔH only between minima at the same conditions. It shows ΔE, ΔE+ZPE, ΔG, ΔH and populations exp(−ΔG/RT) / Σ exp(−ΔG/RT), with an equilibrium caveat. A lowest non-minimum reads "lowest E (not a minimum)", and mixed grids, ECPs or spin states carry warnings. It omits RT ln 2 for chiral pairs, conformer sums and σ errors.

- Question: Are these rules and the ranking right? Should spin-state gaps need a stronger caution, and should populations wait for conformer sums?
- Answer:

### D8. The spectrum match score for a job set

The score answers "which isomer did I make?". For a measured trace, both spectra go on a 2 cm⁻¹ grid from 400 to 4000 cm⁻¹, scaled to 0..1 (transmittance as 1 − T), and the score is their cosine similarity. For a peak list it is the fraction of peaks paired times the fraction of strong bands paired times exp(−mean absolute difference / 30 cm⁻¹). The ranking says it proves no structure and that the two scores are not comparable.

- Question: Are these reasonable aids? Are 60 cm⁻¹, 30 cm⁻¹ and the 0.10 margin sensible, and should intensities count in the peak-list score?
- Answer:

## E. Reference data and validation settings

These items cover the validation suite (`validation/`, specified in Plan 6) and its reference extracts in `validation/data/`.

| Item | Value now | Source recorded | Set in |
|---|---|---|---|
| E1 | Shimanouchi fundamentals of 22 molecules: 198 values, 158 in the fit | T. Shimanouchi, NSRDS-NBS 39 (1972), transcribed and checked 2026-11-24 (`docs/decisions.md`, "Validation reference data") | `validation/data/shimanouchi_fundamentals.toml` |
| E2 | Grades A to C, gas phase, no OC, CF or SF; pairing by order | Shimanouchi section 3.6; workbench choice | `validation/shimanouchi.py` |
| E3 | Published factors r2SCAN-3c 0.9688, B3LYP-D3(BJ)/def2-TZVP 0.9671, PBE0-D3(BJ)/def2-TZVP 0.9591 | Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1, ORCA 5 (`docs/decisions.md`) | `core/data/published_scale_factors.toml` |
| E4 | Least-squares s = Σων / Σω², plus a relative factor | Scott and Radom, J. Phys. Chem. 1996, 100, 16502; Tikhonov et al. 2024, equation 5 | `validation/stats.py` (`fit_scale_factor`) |
| E5 | CCCBDB `re` is equilibrium; `r0`, `rz`, `rg`, `ra` are averaged | Spec section 6; mapping is a workbench choice | `validation/cccbdb.py` (`structure_type`) |
| E6 | A0: 1e-6 hartree, 1e-5 hartree/bohr, 0.5 cm⁻¹; A1: 0.10 kcal/mol per reaction, MAD within 0.02 | GPU4PySCF's Psi4 comparison; spec section 6 | `validation/tier_a0.py`; `validation/tier_gmtkn.py`; `docs/decisions.md` |
| E7 | GMTKN55 ISO34, TAUT15, ACONF, SCONF, BUT14DIOL, Amino20x4 | Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184; Psi4 tests | `validation/profiles.py`; `validation/data/sources.toml` |
| E8 | CODATA 2022 (2625.499639479 kJ/mol, 27.211386245981 eV per hartree); 4.184 J per calorie | CODATA 2022 (NIST) | `core/units.py`; `web/app/src/chem/units.ts` |

### E1. Shimanouchi gas-phase fundamentals (the transcribed values)

These are the experimental reference for the fitted factors. Examples: water 3657, 1595 and 3756 cm⁻¹; ammonia 3337, 950, 3444 and 1627 cm⁻¹ (the last two doubly degenerate); carbon dioxide 1333, 667 (doubly degenerate) and 2349 cm⁻¹. Every row was checked against the page images and the PDF text layer, but not by a chemist. The run flagged carbon dioxide mode 1 (a deperturbed Fermi-resonance value) and allene mode 4 (865 cm⁻¹ in the gas IR column for a b1 mode, IR-inactive in D2d). Both stay as printed.

- Question: Please spot-check molecules you know. Should the carbon dioxide and allene values stay in the fit?
- Answer:

### E2. Which fundamentals enter the fit, and how modes are paired

Grade C means an uncertainty of up to 6 cm⁻¹. OC, CF and SF mark overtone-derived, calculated and other-state values. Results carry no symmetry labels, so modes pair by frequency order, and the report lists every pair.

- Question: Is the grade C cut-off sound, and should Fermi-resonance (FR) and overlapped (OV) modes stay? Is pairing by order acceptable?
- Answer:

### E3. Published frequency scale factors shown beside the workbench's own

The IR tab offers these three, with relative factors 0.982, 0.979 and 0.967. An unpublished Database v5 factor (0.959) was removed on 2026-11-28. No published factor was found for ωB97X-3c, ωB97X-V or HF. The workbench's fitted factors agree to 0.0018 or better (0.9670, 0.9665 and 0.9595). ORCA's B3LYP uses VWN5, about 1 cm⁻¹ of difference against the fit's 32 cm⁻¹ spread, and the paper's D4 and D3BJ rows (0.9673, 0.9671) show the dispersion model does not matter. The paper does not state its grids, RI or Hessian type.

- Question: Please check each factor against its table and confirm the method labels match. Are any unsuitable to recommend?
- Answer:

### E4. How the workbench fits its own scale factor

The fitted factor becomes each method's recommended factor. Each fundamental counts once, and only minima enter, from CCCBDB's experimental geometries (or SMILES for methylamine and acetaldehyde). In the run, ωB97X-3c/vDZP gave 0.9374 (relative 0.9465), RMS 34.7 cm⁻¹ after scaling. That is the lowest DFT factor, with an unscaled MAD of 112.2 cm⁻¹ against 59.1 to 78.6 for the others, and no published value to compare.

- Question: Is this the right fit, and are 22 molecules enough to publish factors? Is the low ωB97X-3c factor plausible?
- Answer:

### E5. CCCBDB structure and dipole conventions

Comparing an equilibrium geometry with an averaged one inflates the error. Dipoles use the ground state's first configuration, and nonpolar molecules are left out of the statistics.

- Question: Is this classification right, and is that the right experimental dipole?
- Answer:

### E6. Validation tolerances

The tolerances bound what the project may claim. A0 also requires HF to match Psi4 to 1e-6 hartree (after nuclear repulsion matches to 1e-8) and DFT to 5e-5. Tier B has no threshold. In the run, 7 of 40 A0 frequency comparisons exceeded 0.5 cm⁻¹: B3LYP-D3(BJ) acetylene 1.150, formaldehyde 0.566 and formic acid 0.554; PBE0-D3(BJ) hydrogen cyanide 0.504 and formic acid 0.992; ωB97X-3c acetylene 0.556 and ethylene 1.074 cm⁻¹. Hartree-Fock agreed to 0.009 cm⁻¹, and all energies and gradients were within tolerance.

- Question: Are these tolerances right, and is 0.5 cm⁻¹ realistic for CPU-to-GPU DFT frequencies?
- Answer:

### E7. Choice of reference sets and functionals for tiers A1 and B

A1 runs r2SCAN-3c on all six subsets and PBE0-D3(BJ)/def2-QZVP on ACONF, and all seven comparisons passed. Published values are the `.res` reference plus the page deviation. The GMTKN55 maintainers corrected two r2SCAN-3c pages on 2026-11-30 after the project's report: the ACONF page's "Ref." column now holds the reference values, and Amino20x4 reaction 1 now reads −0.02 kcal/mol. Scored against the corrected pages, Amino20x4 passes 80 of 80 reactions. Tier B reports every method on these subsets (about 225 reactions), with def2-TZVP for the non-composite methods; the workstation profile leaves Amino20x4 out for the def2-TZVP methods and runs PBE0-D3(BJ)/def2-QZVP on ACONF only. Tier A0 uses ten small molecules and the Psi4 cases in `validation/data/a0.toml`.

- Question: Are these subsets right for isomer ranking, or is something missing, such as noncovalent interactions or halogenated molecules?
- Answer:

### E8. Energy unit conversions (CODATA edition)

The edition changes no conclusion, so it matters only that the app and the report agree, which a test checks.

- Question: Which CODATA edition and calorie should the project use?
- Answer:

## F. UV-Vis spectra

These items cover the UV-Vis step (`[calculation.uv_vis]`, design `docs/superpowers/specs/2026-11-28-spectroscopy-and-transition-states-design.md`, section 2) and its validation tiers. Every value is recorded with its source in `core/uvvis.py` (`uv_vis_defaults`).

| Item | Value now | Source recorded | Set in |
|---|---|---|---|
| F1 (priority) | CAM-B3LYP/def2-TZVP by default; PBE0, B3LYP, ωB97X-3c (screening) and Hartree-Fock offered; r2SCAN-3c and ωB97X-V refused | Yanai, Tew and Handy, Chem. Phys. Lett. 2004, 393, 51; design section 2.2 | `core/uvvis.py`; `core/methods.py` (`UV_VIS_METHODS`, `UV_VIS_REFUSED`) |
| F2 (priority) | Full TDDFT (TDHF for Hartree-Fock), TDA offered; length-gauge oscillator strengths | Design section 2.3; Hirata and Head-Gordon, Chem. Phys. Lett. 1999, 314, 291 | `core/uvvis.py` (`approximation`); `runner/excited.py` |
| F3 (priority) | The step runs at the job's structure, by default r2SCAN-3c | Design section 1.2 | `runner/run.py` (`_execute_step`) |
| F4 (priority) | Gaussian broadening of 0.3 eV FWHM on the energy axis; a labelled uniform shift, 0 eV by default | `docs/decisions.md`, "UV-Vis display defaults" | `core/spectrum.py`; `web/app/src/chem/uvvis.ts` |
| F5 | 10 states reported, 3 more computed, up to 50 with `min_wavelength_nm`; singlets by default | Design section 2.3; the 2026-11-27 probe | `core/uvvis.py` |
| F6 | Gas phase unless the job names a solvent | Workbench choice (`docs/decisions.md`, "UV-Vis step: solvent, model and device rules") | `core/uvvis.py` (`solvent`) |
| F7 | IEF-PCM with the engines' cavity: modified Bondi radii × 1.2, Lebedev order 29, SWIG; non-equilibrium for the excitations | Cancès, Mennucci and Tomasi 1997; Cossi and Barone 2000; Lange and Herbert 2010; PySCF 2.15.1 and GPU4PySCF 1.9.2 defaults | `core/uvvis.py`; `runner/excited.py` |
| F8 | Λ below 0.3 warns of charge transfer for B3LYP and PBE0 | Peach, Benfield, Helgaker and Tozer, J. Chem. Phys. 2008, 128, 044118 | `runner/overlap.py`; `core/methods_text.py` |
| F9 | Measured bands pair with states of f ≥ 0.01; orbital pairs listed at weight ≥ 0.1 | `docs/decisions.md`, "UV-Vis display defaults" | `core/spectrum.py`; `web/app/src/chem/uvvis.ts` |
| F10 | Tier C compares the lowest state with f ≥ 0.1 with the measured λmax | `docs/decisions.md`, "UV-Vis references and their programs" | `validation/uvvis.py` (`C_BRIGHT_F`) |
| F11 | Validation tolerances: A0 1e-4 eV and 1e-4 in f; A1 0.02 eV and 0.005 in f | Design section 2.8 | `validation/uvvis.py` |
| F12 | Tier B runs each offered UV-Vis method in def2-TZVP (ωB97X-3c in vDZP), singlets and triplets; def2-TZVPD only in the optional profile `uv-vis-b-all-bases` | The developer's decision of 8 December 2026 (`docs/decisions.md`, "UV-Vis references and their programs") | `validation/uvvis.py` (`B_METHODS`, `B_BASES`); `validation/profiles.py` |

### Priority: F1. Default UV-Vis method: CAM-B3LYP/def2-TZVP

A range-separated hybrid avoids the worst underestimates of charge-transfer states, and PBE0 is often closer for local valence excitations. The tier B results will show both against QUESTDB once the full run is made.

- Question: Is CAM-B3LYP/def2-TZVP the right default for UV-Vis spectra of organic molecules? Should the interface suggest a functional from the Λ diagnostic?
- Answer:

### Priority: F2. Full TDDFT or TDA, and the gauge of the oscillator strengths

Full linear response keeps the Thomas-Reiche-Kuhn sum rule in a complete basis; TDA is cheaper on the CPU and more robust near an instability, and the failure message for an unstable ground state suggests it.

- Question: Is full TDDFT or TDA the better default, and should velocity-gauge oscillator strengths be shown beside the length-gauge values?
- Answer:

### Priority: F3. The structure the step runs at

The step uses the job's final structure, so a default job computes excitations at an r2SCAN-3c geometry.

- Question: Are r2SCAN-3c structures suitable for excitation energies of conjugated molecules, or should the UV-Vis default use a hybrid geometry?
- Answer:

### Priority: F4. Broadening width and the energy shift

The width and the shift you choose are saved with the job and stated in the methods paragraph and every export.

- Question: Is a 0.3 eV Gaussian width a sensible default for comparison with measured spectra, and is a labelled uniform shift acceptable?
- Answer:

### F6. Gas phase when no solvent is named

Most UV-Vis spectra are measured in solution, but the workbench cannot know which solvent, so a job without one runs in the gas phase and every view says so. The New job form asks for the solvent of the measurement.

- Question: Should the step default to the gas phase when the researcher names no solvent, or ask for one every time?
- Answer:

### F7. IEF-PCM with the engines' default cavity

The step uses the engines' cavity settings unchanged and non-equilibrium solvation for vertical excitations.

- Question: Does IEF-PCM with these cavity settings suit organic dyes, or should the radii or the scaling change?
- Answer:

### F10. The tier C rule for the measured band

Tier C pairs the measured λmax with the lowest computed singlet of f ≥ 0.1 and reports a molecule without one as "no bright state computed".

- Question: Is this rule sound for the lowest bright band, or should the tier pair by oscillator strength within an energy window?
- Answer:

### F12. What tier B covers

Tier B covers the choices the New job form offers: the five UV-Vis methods in def2-TZVP, for singlets and triplets. Other basis sets, def2-TZVPD included, are available only through the basis set search, so the workbench makes no claim for them. Rydberg states need diffuse functions, so their deviations in def2-TZVP are large.

- Question: Is this coverage enough, or should the form offer def2-TZVPD by name for Rydberg states and anions, and tier B validate it too?
- Answer:
