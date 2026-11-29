# Chemist review packet

Quachem Workbench is an open-source application for running quantum-chemistry calculations on GPUs or CPUs, built on PySCF and GPU4PySCF. A researcher draws or imports a closed-shell organic molecule, optimises it, computes harmonic frequencies and an IR spectrum, ranks isomers by energy, and exports the results with a generated methods paragraph. Version 1 computes gas-phase values only. The project rule is that every chemistry default stays provisional until a chemist reviews it, and each default records its source. This packet collects every item that needs a chemist's judgement, in one place, so that you can review them without reading the code.

Please return your answers inline. Each item ends with an `Answer:` line directly under its question. Type your answer after it, in this file or in a copy, and say "agree" where the current value is fine and "change to ..." where it is not. A short reason helps, because the project records the reviewer's source next to each value it keeps.

Each item gives the same five facts. "Now" is what the workbench does today, with the exact value. "Set in" is the file and line that sets it. "Source recorded" is what the project cites, or "no source recorded" when it cites none; a citation that the project took from memory or could not read is marked as such. "Why it matters" says how the value changes a result. "Question" is what the project needs from you. Line numbers refer to the repository on the `main` branch when this packet was written, so a line may have moved since.

The items are grouped by area. Within each group, the items most likely to change a computed result come first. The groups are A (methods and basis sets), B (numerical settings), C (structure building in the 3D editor and structure preparation), D (spectra and thermochemistry) and E (reference data and validation settings).

Two scope notes apply throughout. The validation suite is built (`src/qchem_workbench/validation`), and its smoke profile has run end to end (`docs/evidence/2026-11-24-validation-smoke`), and the first workstation run is reported in `docs/evidence/2026-11-28-validation-workstation`. The items in group E describe the suite's data and settings, and that folder's README lists the run's open findings for review. Interface display colours, remote-job polling intervals, PubChem request throttling and archive size limits are also marked provisional in the code. They are technical choices without chemical content, and this packet leaves them out.

## A. Methods and basis sets

### A1. Default method: r2SCAN-3c

- Now: a job that names no method runs r2SCAN-3c, with its basis fixed at def2-mTZVPP and its Coulomb term fitted (RI-J) with def2-mTZVPP-RIJ. The resolver marks the method choice provisional and marks the basis and the density fitting as part of the method's definition. The method runs on the CPU only, because GPU4PySCF 1.9.2 raises "Only wb97x-3c is supported" for it. The GPU gradient in GPU4PySCF 1.9.2 also has no gCP term, so the project plans to check that term before it enables r2SCAN-3c on the GPU.
- Set in: `src/qchem_workbench/core/defaults.py:15`; `src/qchem_workbench/core/methods.py:50-73`; `src/qchem_workbench/runner/engine.py:68-86` (the PySCF `dft3c` setup) and `:106-111` (density fitting).
- Source recorded: Grimme, Hansen, Ehlert and Mewes, J. Chem. Phys. 2021, 154, 064103, and the spec's chemistry defaults table (`docs/spec.md:210`). The project could not read the paper's full text (see A4), so the description of r2SCAN-3c as "designed for accurate geometries and energies at low cost" is the spec's own summary.
- Why it matters: this method produces the energies, geometries, frequencies and spectra of every job that keeps the default.
- Question: Is r2SCAN-3c the right default for optimisations and frequencies of closed-shell organic molecules for experimental chemists, and does the combination the workbench builds (r2SCAN, D4, gCP, def2-mTZVPP, RI-J) match the published definition?
- Answer:

### A2. Default basis set for methods without a fixed basis: def2-TZVP

- Now: B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and Hartree-Fock default to def2-TZVP. A researcher can name any basis set that PySCF or basis-set-exchange accepts. The workbench uses def2-SVP only as the basis of its CPU-against-GPU agreement tests, and it does not use def2-SVP as a default anywhere.
- Set in: `src/qchem_workbench/core/defaults.py:17`; `src/qchem_workbench/core/methods.py:77`, `:102`, `:147` and `:173`.
- Source recorded: the spec's chemistry defaults table (`docs/spec.md:211`), which lists each of these methods with def2-TZVP. No literature source is recorded for choosing the triple-zeta level.
- Why it matters: the basis set sets the cost and the accuracy of every non-composite calculation, and DFT geometries and frequencies shift with it.
- Question: Is def2-TZVP the right default for these four methods, in particular for B3LYP-D3(BJ) optimisations and frequencies and for Hartree-Fock? Should a smaller option such as def2-SVP be offered as a quick choice, or a larger one for single-point energies?
- Answer:

### A3. Coulomb and exchange treatment: no density fitting for most methods

- Now: B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V, Hartree-Fock and ωB97X-3c compute Coulomb and exchange exactly, with no density fitting. Only r2SCAN-3c uses density fitting, as its definition requires. The resolver marks the choice provisional for the first five.
- Set in: `src/qchem_workbench/core/methods.py:76-81`, `:101-106`, `:123-128`, `:146-150` and `:172-176` (the `density_fitting` fields and their sources); `src/qchem_workbench/runner/engine.py:106-111`.
- Source recorded: "Workbench choice: exact Coulomb and exchange for non-composite methods; provisional". For ωB97X-3c the recorded reason is that PySCF has no dedicated auxiliary basis for vDZP (`pyscf/dft/dft3c.py`). No literature source is recorded.
- Why it matters: exact integrals remove fitting error from the energies and cost more time and memory, which limits the molecule size on an 8 GB GPU.
- Question: Is exact Coulomb and exchange the right choice for these methods and for the molecule sizes the workbench targets (about 50 atoms), or should RI-J or RIJK fitting with def2/J or def2/JK auxiliary basis sets be the default for the hybrids? Does the published ωB97X-3c definition assume exact integrals?
- Answer:

### A4. r2SCAN-3c effective core potentials (the def2 ECP)

- Now: PySCF's `dft3c` setup gives r2SCAN-3c no effective core potential. The runner then assigns the def2 ECP to every element that has one in the def2 family (Rb to Rn), on the CPU. basis-set-exchange holds no ECP record under def2-mTZVPP, so the runner names the potential `def2-tzvpp`; the project notes that all def2 sets share one ECP. A test with HI gives 26 electrons and -298.33057570 hartree. The methods paragraph states the assignment, for example "The def2 effective core potentials replaced the core electrons of I (Peterson et al., 2003)."
- Set in: `src/qchem_workbench/runner/ecp.py:17` (`METHOD_ECP`) and `:162-175` (assignment); `src/qchem_workbench/runner/engine.py:59-65`; `docs/decisions.md:336`.
- Source recorded: the r2SCAN-3c paper (Grimme, Hansen, Ehlert and Mewes, J. Chem. Phys. 2021, 154, 064103) is behind a paywall and the project could not read it. The project relies instead on Gasevic, Stückrath, Grimme and Bursch, J. Phys. Chem. A 2022, 126, 3826, which says that "the original GTO-based r2SCAN-3c is based on a modified Ahlrichs basis set that is constructed for default use with ECPs". That text does not name the ECP. Choosing the def2 ECP is an inference from the Ahlrichs basis, recorded as provisional until a chemist checks it.
- Why it matters: for any molecule containing an element from Rb onward (iodine, for example), the energy is meaningless without a core potential, and a different ECP gives different results.
- Question: Does r2SCAN-3c use the def2 ECP for Rb to Rn, as the paper and its supporting information state? If it uses another potential, which one?
- Answer:

### A5. r2SCAN-3c Coulomb-fitting fallback (def2-universal-jfit)

- Now: r2SCAN-3c fits its Coulomb term with def2-mTZVPP-RIJ. basis-set-exchange 0.12 defines that auxiliary basis only for H to Ar and Fe (19 elements), and PySCF stops with a `BasisNotFoundError` for any other element. For a molecule containing such an element, the runner gives that element def2-universal-jfit and keeps def2-mTZVPP-RIJ for the others. Molecules made only of H to Ar and Fe are unchanged. A test with HBr gives -2574.73599295 hartree.
- Set in: `src/qchem_workbench/runner/ecp.py:187-203` (`r2scan_3c_auxbasis`); `src/qchem_workbench/runner/engine.py:106-111`; `docs/decisions.md:336`.
- Source recorded: Weigend, Phys. Chem. Chem. Phys. 2006, 8, 1057 for def2-universal-jfit as the def2/J fitting basis. The choice of that basis for r2SCAN-3c is recorded as "a workbench decision, provisional until the chemist reviews it".
- Why it matters: bromine, iodine and every other element outside the covered 19 would otherwise fail at the first SCF, and the fitting basis changes their energies by the fitting error.
- Question: Is def2-universal-jfit an acceptable Coulomb-fitting basis for r2SCAN-3c with the def2-mTZVPP orbital basis for these elements, or should the workbench refuse r2SCAN-3c for them and suggest another method?
- Answer:

### A6. Effective core potentials for all other methods (`ecp = basis-defined`)

- Now: for a method with a free basis choice, an element receives an ECP when the basis set's own definition gives it one. The runner reads that definition from basis-set-exchange (PySCF's `bse_predefined_ecp`) and from PySCF's own files. A third rule treats a basis with fewer contracted s functions than the element's occupied s shells as an ECP valence basis, and the job is refused when no ECP is known for that pair (for example minao for In to Xe, and def2-mTZVP and def2-mTZVPP for Cs). ωB97X-3c keeps the vDZP ECPs that PySCF's `dft3c` assigns per element. Elements without a defined ECP stay all-electron. The result's provenance records the element-to-ECP map.
- Set in: `src/qchem_workbench/core/defaults.py:19`; `src/qchem_workbench/runner/ecp.py:76-117` (the three rules); `docs/decisions.md:332-340`.
- Source recorded: basis-set-exchange 0.12 and PySCF 2.15.1 behaviour, "for the chemist's review". The decision record states that "nothing here has had a chemist's review of which basis and element pairs should use an ECP". For minao the project could not determine which ECP matches, so it refuses the basis.
- Why it matters: a missing ECP with a valence-only basis gives a meaningless energy with no error message (HI in def2-SVP gave 54 electrons and -298.39 hartree before the fix), so each assignment decides whether a heavy-element result is usable.
- Question: Is "use the ECP that the basis set's own definition names" the right rule, and is the s-shell-count rule a sound way to detect valence-only bases? Are there basis and element pairs for which the workbench should refuse the job or choose another ECP?
- Answer:

### A7. B3LYP-D3(BJ): functional variant and dispersion

- Now: the method uses PySCF's `b3lyp-d3bj`. The engine probe showed that PySCF's `b3lyp` resolves to Libxc functional 402 (`HYB_GGA_XC_B3LYP`, the VWN-RPA variant, identical to PySCF's `b3lypg`). The provenance names the variant. The method adds D3 dispersion with Becke-Johnson damping.
- Set in: `src/qchem_workbench/core/methods.py:76-96`; `docs/spec.md:217`.
- Source recorded: PySCF documentation and the engine probe of 2026-11-23 (`docs/evidence/2026-11-23-engine-probe`); citations for B3LYP, LYP, Libxc, D3 and BJ in `core/citations.py`. The spec also says that `b3lyp5` (VWN5) "is available for reproducing results from codes that use it", but `core/methods.py` has no entry that offers it, so the spec and the code disagree on this point.
- Why it matters: the VWN-RPA and VWN5 variants give slightly different energies, so a comparison with published B3LYP numbers depends on the variant. The project did not record which D3(BJ) parameters the dispersion library applies to B3LYP.
- Question: Is the VWN-RPA variant acceptable as the workbench's "B3LYP", and should VWN5 be offered as a separate choice (the spec says it should)? Are the D3(BJ) parameters PySCF applies to B3LYP the published ones?
- Answer:

### A8. ωB97X-3c: vDZP basis, ECPs and exact integrals

- Now: the basis is fixed at vDZP (`grimme vdzp`), with the effective core potentials that PySCF's `dft3c` assigns per element. Coulomb and exchange are exact. The method runs on both the CPU and the GPU. CPU and GPU agree to 9e-13 hartree in energy, 4e-7 hartree/bohr in gradient and 0.2 cm⁻¹ in frequencies on water. On the GPU, the analytic IR tensors differ from GPU finite differences by 6.1e-5 atomic units; the cause inside GPU4PySCF is undiagnosed.
- Set in: `src/qchem_workbench/core/methods.py:123-139`; `docs/decisions.md:141-156` and `:215`.
- Source recorded: Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103. The project lead approved the method on 2026-11-23, which predates any chemist's review.
- Why it matters: this is the only range-separated hybrid on offer that runs without a GPU restriction, so it is the fallback the interface suggests when a method needs a GPU that is missing.
- Question: Is the workbench's ωB97X-3c (the ωB97X-V functional without VV10, D4 dispersion, the vDZP basis and its ECPs, exact integrals) consistent with the published method, and is it appropriate as the range-separated hybrid option for organic molecules?
- Answer:

### A9. Other offered methods: PBE0-D3(BJ), ωB97X-V and Hartree-Fock

- Now: PBE0-D3(BJ)/def2-TZVP, ωB97X-V/def2-TZVP and HF/def2-TZVP are offered. ωB97X-V optimisations and frequencies need an NVIDIA GPU, because PySCF 2.15.1 has no CPU gradient for it; single points run on either device. The workbench sets one grid level for the whole calculation and adds no separate setting for the VV10 nonlocal term, so PySCF's own default applies to it.
- Set in: `src/qchem_workbench/core/methods.py:101-121`, `:146-170` and `:172-190`; `docs/spec.md:211`.
- Source recorded: ωB97X-V, Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904, added at the project lead's request. PBE0 and B3LYP are "benchmarked in GMTKN55 and covered by published frequency scale factors" (`docs/spec.md:211`). Najibi and Goerigk, J. Chem. Theory Comput. 2018, 14, 5725 backs the ωB97X-V note, but the project could not read its full text (see A10).
- Why it matters: the option list decides which levels of theory a researcher can choose, and the VV10 grid affects ωB97X-V energies.
- Question: Is this the right set of methods to offer for closed-shell organics? Is anything missing that you would expect (for example a double-hybrid, MP2 or a meta-GGA hybrid), or anything here that you would remove? Is PySCF's default VV10 grid adequate for ωB97X-V?
- Answer:

### A10. Method caveat notes and generated methods-paragraph wording

- Now: each method carries a plain-language note that the interface and `qcw methods` show wherever a researcher chooses a method, and a template for the generated methods paragraph. The notes read as follows.
- r2SCAN-3c: "This is the default, a fast all-round method for geometries, frequencies and energies. It runs on the CPU only for now, because the released GPU engine does not support it yet."
- B3LYP-D3(BJ): "This is the most widely used hybrid, and it is useful for comparison with published work. The workbench uses the Libxc definition with VWN-RPA correlation; some programs use VWN5 instead, which gives slightly different energies."
- PBE0-D3(BJ): "This widely used hybrid has no empirical fitting in the functional itself, which makes it a useful second opinion beside B3LYP-D3(BJ)."
- ωB97X-3c: "This range-separated hybrid runs on both the CPU and the GPU. It uses a compact basis set designed for it, which keeps it cheap. It is newer than the other options, so fewer published benchmarks use it."
- ωB97X-V: "Its developers, and an independent assessment on the GMTKN55 benchmark (Najibi and Goerigk, 2018), found it accurate and robust. Optimisations and frequencies need an NVIDIA GPU, because the CPU engine has no gradients for it, while single-point energies also run on the CPU. Without a GPU, choose ωB97X-3c."
- Hartree-Fock: "Hartree-Fock includes no electron correlation, so its energies and frequencies are less accurate than the other options. It is mainly useful for teaching and for checking results."
- Set in: `src/qchem_workbench/core/methods.py:64`, `:93`, `:117`, `:139`, `:160` and `:187` (notes); `:58`, `:88`, `:113`, `:132`, `:154` and `:183` (methods-paragraph templates).
- Source recorded: for the ωB97X-V note, the paper's abstract and the authors' follow-up paper (`docs/decisions.md:182-186`). The first wording ("ranks among the most accurate on the GMTKN55 benchmark") was withdrawn because the abstract did not support it, and the project read only the abstract of the 2018 paper because the full text is paywalled. No source is recorded for the other five notes or for the methods-paragraph templates.
- Why it matters: researchers choose a method from these notes and copy the paragraph into papers.
- Question: Is each note accurate and fair? Does each methods-paragraph template describe its method correctly and cite the right works?
- Answer:

### A11. Scope of version 1: closed-shell, gas phase, and excluded elements

- Now: the workbench accepts only singlet molecules with an even electron count. It excludes the d-block elements of groups 3 to 12 (Sc to Zn, Y to Cd, and Hf to Hg together with La to Lu), so it rejects zinc, cadmium and mercury along with the transition metals. Every result is a gas-phase value and the interface labels it as such. Solvent models are planned for version 1.1.
- Set in: `src/qchem_workbench/core/molecule.py:26-36` (the rules); `src/qchem_workbench/core/elements.py:11-15` (the excluded elements).
- Source recorded: spec section 5 (`docs/spec.md:234-238`) and an open question (`docs/spec.md:399`) that asks whether Zn, Cd and Hg should be accepted. The exclusion is recorded as a scope decision with no chemical source.
- Why it matters: the rules decide which molecules a researcher can run at all, and the restricted closed-shell treatment is wrong for some species that pass the electron-count check.
- Question: Should version 1 accept Zn, Cd and Hg, and with which methods and basis sets (the def2 sets use ECPs for Cd and Hg)? Is the gas-phase label sufficient for tautomer and isomer rankings, where solvent can change the order?
- Answer:

### A12. The basis sets offered first, and which names count as auxiliary sets

- Now: the New job form offers six basis sets first (def2-TZVP, def2-mTZVPP, def2-QZVP, def2-SVP, def2-TZVPP and vDZP), with the method's default first and marked "(default, provisional)", and "Other basis set..." searches every name the engine accepts: the 367 PySCF names and the basis-set-exchange names recorded from the engine image. The chosen set is checked against the molecules' elements before submission. The search leaves out auxiliary (fitting) basis sets, which it recognises by name: FIT anywhere in the name (JFIT, JKFIT, XFIT, MP2FIT, RIFIT, and PySCF's own CFIT and FIT sets such as weigendcfit and ccpvdzfit), a trailing RI or RIJ, OPTRI and CABS; choosing one is refused with "X is an auxiliary (fitting) basis set; choose an orbital basis set such as def2-TZVPP". Every setting left at its default is listed by a plain name as provisional on the form, the job page and the command line.
- Set in: `src/qchem_workbench/core/methods.py:216` (`BASIS_DISPLAY`, the curated list); `src/qchem_workbench/core/basis.py` (`is_auxiliary`, `check_basis_covers`); `src/qchem_workbench/core/basis_coverage.json` (written by `scripts/basis-coverage.sh` in the engine image); `src/qchem_workbench/core/defaults.py` (`SETTING_LABEL`, the plain names).
- Source recorded: `docs/decisions.md`, "The basis set list and the provisional marks on the New job form" and "Auxiliary basis sets are left out of the basis set list". The curated list and the name rule are the workbench's choices; the rule was read against the names in `basis_coverage.json` and against PySCF 2.15.1's alias table, where weigendcfit maps to def2-universal-jfit and ccpvdzfit to the cc-pVDZ fitting set of Bernholdt and Harrison (J. Chem. Phys. 1998, 109, 1593).
- Why it matters: the sets offered first are the ones occasional users will choose, and a fitting set chosen as an orbital basis would give meaningless results.
- Question: Are these six the right basis sets to offer first for closed-shell organic molecules, and is any of them unsuitable for a method on the list? Does the name rule leave out every auxiliary set and no orbital set you know of?
- Answer:

## B. Numerical settings

### B1. DFT integration grid for r2SCAN-3c frequency jobs: level 5

- Now: r2SCAN-3c frequency and opt+freq jobs run the whole job on PySCF grid level 5. Single points and plain optimisations use level 3. A `grid_level` in the job input always wins, and the methods paragraph reports the level used. On the water fixture on the CPU, a frequency job took 24.9 s at level 3 and 47.9 s at level 5, and an opt+freq job took 37.7 s and 72.6 s. The analytic atomic polar tensors differ from finite differences by 2.2e-3 au at level 3 and 8.6e-4 au at level 5.
- Set in: `src/qchem_workbench/core/methods.py:69-73`; `src/qchem_workbench/core/calculation.py:126-131`; `docs/decisions.md:214`; `docs/spec.md:213`.
- Source recorded: PySCF 2.15.1 (`pyscf/hessian/rks.py`, `_check_mgga_grids`) warns "MGGA Hessian is sensitive to dft grids. grids.level {grids.level} may not be dense enough." when a meta-GGA Hessian runs below level 5. The level itself is a decision of the project lead on 2026-11-23, "provisional until the chemist collaborator reviews it".
- Why it matters: the grid changes the frequencies (water: 1636.55, 3869.16 and 3990.46 cm⁻¹ at level 3, and 1638.14, 3869.50 and 3991.22 cm⁻¹ at level 5) and the IR intensities. A structure optimised at level 3 and analysed at level 5 meets a slightly different surface, which the stationary-point check (B5) reports.
- Question: Is level 5 the right grid for r2SCAN-3c Hessians? Should the optimisation also run at level 5 so that both steps use the same surface, or is a level above 5 warranted?
- Answer:

### B2. DFT integration grid for everything else: level 3

- Now: every other DFT task and method uses PySCF grid level 3. That covers B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and ωB97X-3c (including their frequency jobs), and r2SCAN-3c single points and optimisations. The workbench sets no separate grid for the VV10 term of ωB97X-V.
- Set in: `src/qchem_workbench/core/defaults.py:28`; `src/qchem_workbench/runner/engine.py:114-115`; `docs/spec.md:213`.
- Source recorded: "PySCF 2.15.1 default (`dft.gen_grid.Grids.level`)". The project records no chemistry source for level 3 being adequate. For the GGA hybrids it measured IR tensor gaps of 2e-6 au (B3LYP-D3(BJ)/def2-SVP) and 1.8e-5 au (ωB97X-3c) against finite differences on water.
- Why it matters: grid error enters energies, geometries and frequencies, and it matters most for meta-GGAs and for ωB97X-V's nonlocal term.
- Question: Is level 3 adequate for DFT optimisations and relative energies of the target molecules, or should the default be finer for some or all methods?
- Answer:

### B3. SCF convergence settings

- Now: the SCF energy convergence threshold is 1e-9 hartree and the SCF stops with a "did not converge" failure after 100 cycles. The workbench sets no gradient threshold of its own, so PySCF's default applies (the square root of the energy threshold, 3e-6 here). It runs a restricted (closed-shell) SCF and performs no stability analysis of the solution.
- Set in: `src/qchem_workbench/core/defaults.py:25-26`; `src/qchem_workbench/runner/engine.py:112-113` and `:119-131`.
- Source recorded: the threshold is "PySCF 2.15.1 default (`scf.hf.SCF.conv_tol`)". The 100-cycle limit is a workbench choice (PySCF allows 50) with no further source. No source is recorded for omitting a stability check.
- Why it matters: a looser threshold leaves noise in gradients and Hessians, and an unconverged or unstable restricted solution gives a wrong energy with no warning.
- Question: Are 1e-9 hartree and 100 cycles appropriate? Should the workbench test the restricted solution for an instability to an unrestricted one, and what should it do when it finds one?
- Answer:

### B4. Geometry optimiser and its convergence criteria

- Now: geomeTRIC 1.1.1 optimises the geometry in at most 100 steps. The criteria are energy 1e-6 hartree, RMS gradient 3e-4 hartree/bohr, maximum gradient 4.5e-4 hartree/bohr, RMS displacement 1.2e-3 bohr and maximum displacement 1.8e-3 bohr. Every SCF along the path must converge, or the job fails.
- Set in: `src/qchem_workbench/core/defaults.py:30-37`; `src/qchem_workbench/runner/optimise.py:8-16`; `docs/spec.md:400`.
- Source recorded: geomeTRIC 1.1.1 as a required dependency of GPU4PySCF, and "PySCF 2.15.1 (`geomopt.geometric_solver.kernel` docstring; geomeTRIC defaults)" for the criteria. The choice between geomeTRIC and pyberny is an open question that the spec assigns to the chemist (`docs/spec.md:400`).
- Why it matters: looser criteria leave residual gradients that the stationary-point check (B5) can flag, and the optimiser's robustness determines how often jobs fail on floppy molecules.
- Question: Are these criteria tight enough for a geometry that feeds a frequency calculation, and is 100 steps enough? Which optimiser converges more reliably on organic molecules, geomeTRIC or pyberny?
- Answer:

### B5. Stationary-point check and the definition of a minimum

- Now: every frequency job computes the nuclear gradient at the Hessian's geometry (per-atom RMS and maximum norms, without grid response). If the RMS is not strictly below 3e-4 hartree/bohr or the maximum is not strictly below 4.5e-4 hartree/bohr, the result carries a warning, is not marked a minimum, and has no thermochemistry. Any negative frequency, with no tolerance, also makes the result "not a minimum" and removes the thermochemistry. The warning leaves the frequencies and intensities in the result. Measured on water: an unoptimised structure gave RMS 4.4e-3 and was flagged; a level-3 optimum analysed at level 5 gave 2.9e-5 and was not flagged.
- Set in: `src/qchem_workbench/core/result.py:86-89` (the thresholds test) and `:135-141` (`is_minimum`); `src/qchem_workbench/runner/frequencies.py:150-176` and `:255-272`; `docs/decisions.md:225-259`; `docs/spec.md:214`.
- Source recorded: the project lead's decisions of 2026-11-23, "provisional until the chemist collaborator reviews it": a warning in place of a failure, and thermochemistry only for a minimum. The per-atom norms follow geomeTRIC 1.1.1 (`OptObject.calcGradNorm`). No source is recorded for using the optimiser's thresholds as the stationary-point test, and none for a zero tolerance on imaginary frequencies.
- Why it matters: it decides when a researcher receives Gibbs energies. A small imaginary frequency from a soft mode or from grid noise withholds all thermochemistry from an otherwise good result.
- Question: Should small imaginary frequencies (for example below a few tens of cm⁻¹) be tolerated, flagged or treated as real? Are the optimiser's gradient thresholds the right test for "stationary", especially for floppy molecules, where the project measured only water? Is withholding thermochemistry the right response, or should it be reported with a warning?
- Answer:

### B6. Symmetry tolerance for the point group and symmetry number: 0.01 bohr

- Now: the runner finds every symmetry operation that maps the structure onto itself within 0.01 bohr (5.29e-3 Å), symmetrises the structure, names its point group with PySCF and counts the proper rotations as the rotational symmetry number σ. The RRHO entropy and Gibbs energy use that σ. A distortion smaller than about the tolerance counts as symmetric (methane with one C-H bond 0.005 Å longer is treated as Td, σ = 12), and one of 0.01 Å or more does not. The tolerance can be set per job as `symmetry_tolerance_bohr`. When σ cannot be found (for example a nearly linear structure), the result keeps its frequencies and has no thermochemistry.
- Set in: `src/qchem_workbench/core/defaults.py:42-46`; `src/qchem_workbench/runner/symmetry.py:1-12` (whose docstring names a `SYMMETRY_TOLERANCE_ANGSTROM` constant that does not exist; the setting is `symmetry_tolerance_bohr`); `docs/decisions.md:261-288`; `docs/spec.md:215`.
- Source recorded: NWChem's default atom-equivalence threshold for automatic symmetry detection (`autosym`, default 1d-2 in atomic units, `threquiv` in `src/geom/geom_input.F`), read from the NWChem source on 2026-11-23. The decision record rejects other documented defaults as too loose or not a single distance. PySCF's own detection uses 1e-5 bohr, which loses σ for a structure with file rounding noise and shifts G by RT ln σ (1.47 kcal/mol for methane).
- Why it matters: σ changes entropy and Gibbs energy by RT ln σ, and a researcher comparing isomers or conformers sees that directly.
- Question: Is 0.01 bohr the right tolerance, and is treating near-symmetric structures as symmetric acceptable for flexible molecules? Is the number of proper rotations of the point group the right σ here, with no further correction for internal rotors or chirality?
- Answer:

## C. Structure building in the 3D editor and structure preparation

### C1. Fragment geometries compared with Allen 1987

- Now: the `fragment` command attaches one of seven groups, each with an idealised geometry. The table gives each group's bond lengths (Å) and angles, computed from the stored coordinates.
- Methyl: C-H 1.09; H-C-H and X-C-H 109.5°.
- Trifluoromethyl: C-F 1.35; F-C-F and X-C-F 109.5°.
- Hydroxyl: O-H 0.96; X-O-H 108.5°.
- Amino: N-H 1.01; H-N-H and X-N-H 109.5° (a pyramid).
- Phenyl: aromatic C-C 1.39; aromatic C-H 1.08; every ring angle and the X-C-C angles 120.0°; bonds alternate single and double (Kekulé form).
- Carboxylic acid: C=O 1.21; C-O 1.34; O-H 0.97; O=C-O 120.0°; C-O-H 120.0°; X-C-O 120.0°.
- Nitrile: C≡N 1.16; X-C≡N 180.0°.
- Set in: `src/qchem_workbench/editor/fragments.py:29-51`; `docs/decisions.md:838-840`.
- Source recorded: the values are "this project's own idealisations", rounded typical values for each bond type, taken from no program's templates and not copied from any table. The record names a published table of average bond lengths as the place to check them, Allen et al., J. Chem. Soc., Perkin Trans. 2, 1987, S1-S19, and states that the values "have not yet been compared with it, which is the chemist's review". The project has not read that table for this purpose.
- Why it matters: the fragment is the starting geometry for a clean-up and then a quantum-chemical optimisation, so a poor value costs optimiser steps and can bias the conformer the optimiser finds.
- Question: Please compare each value in the list with Allen et al. 1987 and mark any that are off. In particular, are a 120° C-O-H angle in the carboxylic acid and tetrahedral geometry at the amino nitrogen reasonable starting points?
- Answer:

### C2. Placement of new atoms and attached groups: bond length and angle

- Now: `add <element>, <atom>` places a new atom at the sum of the two covalent radii from its anchor, pointing away from the anchor's other bonds. With one existing bond it uses the tetrahedral angle (109.4712206°) in the plane that puts the new atom trans to a second neighbour, so chains zigzag; with no bond it goes along +x; with several bonds it points opposite their sum. `fragment` uses the same radius-sum rule for the new bond to the attached group, whatever the bond order or hybridisation. An element with no radius entry falls back to 0.75 Å.
- Set in: `src/qchem_workbench/editor/edits.py:70-95` (`bonded_position`) and `:11` (`TETRAHEDRAL`); `src/qchem_workbench/editor/fragments.py:64-96`; `docs/decisions.md:715-717`.
- Source recorded: the sum of covalent radii (see C3) and the ideal sp3 angle of valence-shell electron-pair repulsion theory. The record states that "the rule is this project's own and no program's code was used", and marks it provisional.
- Why it matters: the placement sets the starting bond lengths and angles for every drawn or attached atom, including sp2 and sp carbons that receive the sp3 angle and a single-bond radius sum.
- Question: Is the radius-sum bond length with a tetrahedral angle an acceptable starting rule for the clean-up, or should the new bond length and angle depend on the element's hybridisation or on the bond order the researcher draws?
- Answer:

### C3. Covalent radii and the 0.75 Å fallback

- Now: the editor holds one covalent radius per element, H to Rn (for example H 0.32, C 0.75, N 0.71, O 0.63 and Br 1.14 Å), used for bond perception (C4) and for placing atoms (C2). The radii are the single-bond radii of Pyykkö and Atsumi, taken from the Blue Obelisk Data Repository.
- Set in: `src/qchem_workbench/editor/elements.py:11-37`; `src/qchem_workbench/editor/edits.py:77`; `src/qchem_workbench/editor/fragments.py:77-78`.
- Source recorded: Pyykkö and Atsumi, Chem. Eur. J. 2009, 15, 186 (single-bond radii), through the Blue Obelisk Data Repository `elements.xml` at commit `abff999b6bc6a893252eed7df0fae52ddfeed9dd` (`docs/decisions.md:692`). The project copied the values from the repository and has not checked them against the paper. The 0.75 Å fallback has no source recorded.
- Why it matters: every perceived bond and every placed atom depends on these radii.
- Question: Are single-bond radii the right basis for both perceiving bonds and placing atoms? Please spot-check the radii for the elements you use most.
- Answer:

### C4. Bond perception: 0.45 Å tolerance and 0.4 Å minimum

- Now: a single bond joins two atoms that are farther apart than 0.4 Å and closer than the sum of their covalent radii plus 0.45 Å. The rule creates only single bonds; the researcher changes orders by hand. It has no valence-based pruning, so overlapping atoms can show extra bonds until the researcher fixes them.
- Set in: `src/qchem_workbench/editor/structure.py:23-26` (`BOND_TOLERANCE_ANGSTROM` and `MIN_BOND_ANGSTROM`) and `:174` (`perceive_bonds`); `docs/decisions.md:711-713`.
- Source recorded: the rule in Open Babel's `ConnectTheDots` (`src/mol.cpp`, read 2026-11-24: `cutoff = SQUARE(rad[j] + rad[k] + 0.45)` and `if (d2 < 0.16)`). The project took only the rule, with its own radii, and marks it provisional.
- Why it matters: bonds perceived here feed formal-charge assignment (C5), the RDKit checks (C6), the force-field clean-up (C7) and hydrogen placement (C8), so a wrong bond gives a wrong chemistry report.
- Question: Is 0.45 Å a sound tolerance with these radii for organic molecules, including strained rings, hydrogen-bonded contacts and long bonds in the heavier main-group elements? Should the rule prune bonds that exceed an atom's valence?
- Answer:

### C5. Formal-charge assignment from bonds and total charge

- Now: an editor structure stores bonds and a total charge, and RDKit needs a charge on each atom. The rule assigns +1 to an N, P, O or S atom with one bond more than its lowest usual valence, and -1 to a B atom with four bonds. Any remaining structure charge goes, one unit at a time, to atoms with one bond fewer than their lowest usual valence: negative charges on O, then S, N and C, and positive charges on C. Valences are RDKit's periodic-table valence lists. A structure the rule cannot explain is reported by the chemistry check (C6).
- Set in: `src/qchem_workbench/chem/rdmol.py:18-19` and `:45-76`; `docs/decisions.md:852`.
- Source recorded: no source recorded. The decision record calls the rule provisional "until the chemist collaborator reviews it", and its examples are ammonium, hydronium, a nitro nitrogen, tetrafluoroborate, hydroxide, carboxylate, a nitro oxygen and a carbocation.
- Why it matters: the assigned charges decide which valences RDKit accepts, which force-field types the clean-up uses, and where `addh` puts hydrogens.
- Question: Does the rule give the right formal charges for the charged and zwitterionic organic species you expect researchers to draw (for example sulfoxides, phosphates, quaternary ammoniums, nitro groups and carbanions)? Which cases need a different rule?
- Answer:

### C6. Chemistry checks shown after every edit

- Now: after every command the service reports, for each structure, RDKit's `DetectChemistryProblems` findings (such as an atom with more bonds than its valence allows), atoms with unpaired electrons that the multiplicity does not account for, and a structure charge that the atoms' charges do not add up to. The editor shows these and never refuses an edit because of them, and it allows hypervalent atoms (a fragment attached to a saturated atom).
- Set in: `src/qchem_workbench/chem/editing.py:131-165`; `docs/decisions.md:855` and `:842`.
- Source recorded: no source recorded beyond the use of RDKit's own detector. The decision record marks the rules provisional until the chemist reviews them.
- Why it matters: this is the only guard against an invalid structure before a researcher submits a job, and the checks decide what the editor calls a problem.
- Question: Do these checks flag the problems that matter for organic molecules, and do they miss any common error (for example wrong aromaticity, impossible stereo, or an unrealistic charge separation)?
- Answer:

### C7. Force-field clean-up: MMFF94 or UFF, 2000 steps

- Now: `clean` minimises with MMFF94 when RDKit has parameters for every atom and with UFF otherwise, for at most 2000 steps, with any atoms the researcher names held fixed. It refuses a structure with more than 500 atoms (see C11). The structure-preparation path uses the same choice (C9), and its result status is not checked, because the quantum-chemical optimisation refines the geometry afterwards.
- Set in: `src/qchem_workbench/chem/editing.py:14-17` and `:50-70`; `src/qchem_workbench/chem/smiles.py:23-29`; `src/qchem_workbench/chem/prepare.py:33` and `:108-111`; `docs/decisions.md:625` and `:853`.
- Source recorded: Halgren, J. Comput. Chem. 1996, 17, 490-519 (MMFF94); Rappe et al., J. Am. Chem. Soc. 1992, 114, 10024-10035 (UFF); and PyMOL's `clean`, which also uses MMFF94 (`pymolwiki.org/index.php/Clean`, read 2026-11-25). The step limit of 2000 has no source recorded.
- Why it matters: the clean-up decides the starting geometry of every drawn molecule, and the optimiser may reach a different conformer from a different start.
- Question: Are MMFF94 with a UFF fallback and a 2000-step limit appropriate for preparing starting geometries of organic molecules, including charged species and heavier main-group elements? Should the workbench warn when it uses UFF?
- Answer:

### C8. Hydrogen placement: `addh` and hydrogens missing from a file

- Now: `addh` lets RDKit fill each atom's usual valence, given the formal charges from C5, and places the new hydrogens from the existing geometry (`Chem.AddHs(mol, addCoords=True)`). All new bonds are single bonds. When an imported file with 3D coordinates leaves hydrogens off some heavy atoms, the preparation step adds them the same way and warns the researcher to check the structure.
- Set in: `src/qchem_workbench/chem/editing.py:72-96`; `src/qchem_workbench/chem/prepare.py:117-122`; `docs/decisions.md:854` and `:628`.
- Source recorded: no source recorded beyond RDKit's behaviour. The decision record marks the rule provisional.
- Why it matters: the hydrogen positions seed the geometry of every molecule drawn heavy-atom-first, and a wrong valence assumption adds the wrong number of hydrogens.
- Question: Is RDKit's default hydrogen placement acceptable as a starting geometry, and are there atom types (for example hypervalent sulfur or phosphorus, or charged centres) where the number of hydrogens it adds is wrong?
- Answer:

### C9. 3D structure from a SMILES string or 2D sketch: ETKDGv3, fixed seed, one conformer

- Now: a SMILES string, or a structure whose z coordinates are all below 1e-4 Å (treated as a flat sketch), is embedded in 3D with RDKit's ETKDGv3 and the fixed random seed 20261123, so the same input always gives the same geometry. The workbench keeps one conformer, the first that embeds, and runs no conformer search. The force-field clean-up follows (C7). A structure with an odd electron count or any radical is refused. If the researcher states a charge that contradicts the formal charge in the input, the preparation refuses it.
- Set in: `src/qchem_workbench/chem/prepare.py:38-58`, `:73-78` and `:95-111`; `src/qchem_workbench/chem/smiles.py:8`; `docs/decisions.md:620-628`.
- Source recorded: Wang, Witek, Landrum and Riniker, J. Chem. Inf. Model. 2020, 60, 2044-2058 for ETKDGv3. The project records the seed, the single-conformer choice and the flatness threshold as "workbench choices, provisional" with no further source.
- Why it matters: for a flexible molecule the starting conformer decides which minimum the optimiser finds, and energy rankings of isomers depend on it. The preparation text says that ranking conformers needs a conformer search.
- Question: Is a single seeded ETKDGv3 conformer an acceptable starting geometry for the workbench's four jobs? Should the workbench generate several conformers and optimise the lowest, or warn about flexible molecules (for example by counting rotatable bonds)?
- Answer:

### C10. Size caps on chemistry operations: 500, 300, 3000 and 20,000 atoms

- Now: `clean` and `addh` refuse a structure of more than 500 atoms. The symmetry commands (`pointgroup`, `symmetrize`, `replicate`) refuse more than 300 atoms. The structure-preparation service accepts at most 300 atoms, hydrogens included. The service runs the chemistry checks of a scene within a budget of 3000 atoms per answer; a larger structure is checked only while it is the active one. The editor holds at most 20,000 atoms in a scene.
- Set in: `src/qchem_workbench/chem/editing.py:23`; `src/qchem_workbench/chem/symmetry.py:47`; `src/qchem_workbench/chem/prepare.py:31`; `src/qchem_workbench/api/editor.py:84`; `src/qchem_workbench/editor/structure.py:19`; `docs/decisions.md:694-709`, `:856-857` and `:867`.
- Source recorded: workbench choices based on timings on the development machine (for example MMFF94 clean-up of water molecules took 0.55 s for 498 atoms, 2.24 s for 999 and 24.0 s for 2,100). They bound one request's work and have no chemical basis.
- Why it matters: the caps decide which molecules the editor operations accept. The spec's size target is about 50 atoms, so the caps are far above the intended use.
- Question: Do these caps cut off any structure size that your users will need for clean-up, hydrogens, symmetry or preparation (for example peptides, small proteins' active sites or clusters)?
- Answer:

### C11. `symmetrize` with a named group: the tolerance-widening policy

- Now: `symmetrize` without a group symmetrises to the group found within the tolerance, and either way names a larger group to try, for example "already Cs; name a higher group to try, for example symmetrize C2v"; the suggestion follows the subgroup relations tabulated by Altmann and Herzig, Point-Group Theory Tables (Clarendon Press, Oxford, 1994), and names none for the highest groups (Dnh for n of 4 or more, Oh, Ih, D∞h) (`higher_group` in `src/qchem_workbench/editor/builtin/chemistry.py`; `docs/decisions.md`, "The 3D editor's own gaps"). With a named group it tries the given tolerance (0.01 bohr when none is given), then doubles it, at most 30 times and up to 1 bohr, and stops at the first tolerance at which the structure has that group. It reports the tolerance and the largest atom displacement. A tolerance outside 1e-6 to 1 bohr is refused.
- Set in: `src/qchem_workbench/chem/symmetry.py:37-42` (limits) and `:170-200` (the policy); `docs/decisions.md:863`.
- Source recorded: "this project's own and provisional until the chemist collaborator reviews it; no program's behaviour was copied". The 1 bohr upper bound is a workbench choice, "about the length of the shortest bonds".
- Why it matters: widening can move atoms by up to the final tolerance to force a requested symmetry onto a structure that does not have it, which silently changes a chemically meaningful geometry.
- Question: Is doubling the tolerance up to 1 bohr a sensible policy? Is 1 bohr too large a distortion to apply silently, and should the editor ask for confirmation above some displacement? Is the larger group the editor suggests after a plain `symmetrize` a sensible next try for each group?
- Answer:

### C12. Point-group naming and symmetry number in the editor

- Now: `pointgroup` names the group from the operations the symmetry search finds, in PySCF's spelling: two or more C3 axes give T, Td, Th, O, Oh, I or Ih; otherwise the principal axis of order n with n perpendicular C2 axes gives Dnh, Dnd or Dn by its mirror planes, and without them Cnh, Cnv, S2n or Cn; with no rotation the group is Cs, Ci or C1; linear structures are D∞h or C∞v. The symmetry number σ is the number of proper rotations. The classifier compares axes and planes with a tolerance of 1e-4. The runner's thermochemistry uses the same search at the same default tolerance, so both report the same group.
- Set in: `src/qchem_workbench/chem/symmetry.py:90-136` (`_classify`); `src/qchem_workbench/runner/symmetry.py:210-217`; `docs/decisions.md:861` and `:867`.
- Source recorded: the group definitions are described as standard, and the project checks the classifier against PySCF's names inside the engine container (`tests/engine/test_editor_point_groups.py`). The decision record marks the classifier and the PySCF spelling provisional until the chemist reviews them.
- Why it matters: the reported group and σ feed the thermochemistry correction RT ln σ.
- Question: Is the classification rule complete and correct for the molecules you expect (does it handle, for example, D2d versus D2h, S4 and the icosahedral groups correctly), and is the number of proper rotations the σ you want in the editor?
- Answer:

### C13. `replicate`: the orientation of each point group

- Now: `replicate <group>, <atoms>` applies the group's operations about the origin to atoms the researcher placed. The principal axis lies along z; a C2 axis of a D group lies along x; the vertical mirror of a Cnv group contains x; the cubic groups have their C2 axes along x, y and z (Td also takes a mirror through the plane perpendicular to (1, -1, 0)); the icosahedral groups put a C5 axis along z and a C2 axis along (0, 1, 1.618034). Group names are matched without regard to case, and rotation orders above 240, groups with more than 240 operations and builds of more than 200,000 bonds are refused.
- Set in: `src/qchem_workbench/chem/symmetry.py:228-262` (`generators`) and `:220-225` (limits); `docs/decisions.md:865`.
- Source recorded: the conventions "follow the orientations that group-theory textbooks use for the Schoenflies groups (for example Cotton, *Chemical Applications of Group Theory*, 3rd edition, Wiley, 1990)". The record says this was "not re-read for this project, so the chemist is to confirm them". The citation therefore comes from memory and has not been checked.
- Why it matters: the orientation decides where the images of a researcher's atoms are placed, so a different convention gives a different structure for the same input.
- Question: Please check the orientation of each group against Cotton or another standard reference you trust (in particular the placement of the C2 and σv axes in D, Dnd, Cnv and the cubic and icosahedral groups), and tell us if a different convention is standard.
- Answer:

### C14. `replicate`: merge threshold for coincident images

- Now: an image within 0.001 Å of an atom of the same element is not added, and a bond of a replicated atom is copied to its images when the atom at its other end has an image too (for example an atom on the axis).
- Set in: `src/qchem_workbench/chem/symmetry.py:35` (`_MERGE_ANGSTROM`) and `:300-360`; `docs/decisions.md:865`.
- Source recorded: "0.001 Å is a workbench choice, far below any bond length and above the rounding of a file written with four decimals". No other source is recorded.
- Why it matters: too large a value merges real neighbouring atoms, and too small a value leaves duplicate atoms where an image coincides with an existing atom.
- Question: Is 0.001 Å a suitable merge distance for atoms a researcher places on or near a symmetry element?
- Answer:

## D. Spectra and thermochemistry

### D1. Thermochemistry conditions: 298.15 K and 101325 Pa

- Now: the workbench computes thermochemistry at 298.15 K and 101325 Pa (1 atm) unless the job input sets `temperature_k` or `pressure_pa`. The gas-phase ideal-gas standard state applies, and the interface and exports state the conditions beside each value.
- Set in: `src/qchem_workbench/core/defaults.py:38-39`; `src/qchem_workbench/runner/frequencies.py:233-238`.
- Source recorded: the temperature as "IUPAC standard ambient temperature", and the pressure as "PySCF 2.15.1 default (`hessian.thermo.thermo` pressure, 1 atm)". The writer of this packet notes that IUPAC's standard ambient temperature and pressure convention pairs 298.15 K with 1 bar (100000 Pa); the project has not recorded that note or a decision about it.
- Why it matters: the pressure changes the translational entropy and so the Gibbs energy (the 1 atm and 1 bar standard states differ by RT ln 1.01325, about 0.008 kcal/mol in G at 298.15 K), and published values that use a different standard state need a conversion.
- Question: Should the default standard-state pressure be 1 atm or 1 bar? Should the workbench add a concentration-standard-state correction (for example 1 mol/L) for comparison with solution-phase work?
- Answer:

### D2. Thermochemistry treatment: RRHO with no low-frequency or quasi-harmonic correction

- Now: the workbench passes the harmonic frequencies to PySCF's `thermo.thermo` and reports the zero-point energy, enthalpy, entropy and Gibbs energy from the rigid-rotor harmonic-oscillator (RRHO) model, with the symmetry number from B6. It adds no low-frequency correction and no quasi-harmonic or free-rotor treatment of its own, and it applies no scale factor to the frequencies that enter the zero-point energy and thermal terms. It computes thermochemistry only for a minimum (see B5).
- Set in: `src/qchem_workbench/runner/frequencies.py:221-251`; `docs/spec.md:214` and `:303`.
- Source recorded: no source recorded for the absence of a low-frequency or quasi-harmonic treatment, and none for using unscaled frequencies in the thermal terms. The project records only that RRHO assumes a stationary minimum.
- Why it matters: low-frequency torsions and soft modes dominate the entropy error of flexible molecules, so the Gibbs energies and relative free energies of conformers and isomers depend on this choice.
- Question: Should the workbench apply a quasi-harmonic or low-frequency correction by default (and which, with which cut-off), or leave pure RRHO with a documented limit? Should the zero-point energy and thermal terms use scaled frequencies?
- Answer:

### D3. IR frequency scale factor: a published factor as the starting value

- Now: the IR tab starts with the workbench's own fitted factor for the job's method and basis set when the validation suite fitted one on the engine image that computed the result, otherwise with the first published factor for that method and basis set (see E3), and otherwise with 1 (unscaled). Each offered factor is a button with its source, the researcher can type any factor, and the tab says where the factor in use comes from, for example "Scale factor 0.9688, published by Tikhonov et al. 2024 for r2SCAN-3c (provisional)." The job set page offers the same factors and starts with the same one when every molecule of the set was computed at one level of theory, because it draws every spectrum with one factor; a set at several levels starts at 1. The factor a researcher chooses is saved with the job and used in the paper download's frequencies. The workbench has fitted no factor yet, because validation tier C has not run.
- Set in: `src/qchem_workbench/core/data/published_scale_factors.toml` (the published factors); `GET /api/v1/jobs/{job_id}/scale-factors` in `src/qchem_workbench/api/app.py`; `web/app/src/results/ScaleFactorChoice.tsx` (`startingFactor`); `web/app/src/sets/SetSpectra.tsx`; `web/app/src/chem/spectrum.ts:12` (`DEFAULT_SCALE_FACTOR = 1`, the fallback).
- Source recorded: the published factors' sources (E3), and `docs/decisions.md`, "Scale factors on the IR tab (provisional)". Starting from a published factor, ahead of the workbench's own fit, was decided for the UX pass on 2026-11-28.
- Why it matters: harmonic frequencies from these methods run several per cent above experiment, so the starting factor decides how close a researcher's first view of the spectrum is to the measured one.
- Question: Is it right to start from a published factor fitted with another program (ORCA 5 for all three offered factors) until the workbench's own factors exist? Should the tab start unscaled instead, or show a stronger warning when the factor comes from another program?
- Answer:

### D4. Spectrum line shape and how measured peaks pair with predicted modes

- Now: the predicted spectrum broadens each mode with a Lorentzian of 10 cm⁻¹ full width at half maximum, with peak heights equal to the computed intensities; the tab says that 10 cm⁻¹ is the workbench's provisional starting value, and the researcher can change it. Measured peaks pair with predicted modes one to one, closest pair first, within 60 cm⁻¹, and only with strong bands: scaled real modes between 400 and 4000 cm⁻¹ with at least 5% of the intensity of the strongest band in that range. A peak the rule leaves unpaired names the nearest real mode within 15 cm⁻¹, marked "weak". The tab presents the pairing as a reading aid and says that the researcher assigns the bands. A peak line may carry an intensity letter (vs, s, m, w, vw or br), which the workbench reads into its own column.
- Set in: `web/app/src/chem/spectrum.ts:13` (`DEFAULT_FWHM_CM1`), `:40` (`broadened`), `:148-149` (`PAIR_WINDOW_CM1`, `STRONG_FRACTION`), `:168` (`pairPeakIndices`); `src/qchem_workbench/core/spectrum_match.py` (`strong_bands`, `pair_peaks`, `peak_rows`), the service's copy of the same rule.
- Source recorded: `docs/decisions.md`, "Measured peaks saved with each job, paired one to one (provisional)". The 10 cm⁻¹ width, the 60 cm⁻¹ window, the 5% threshold and the 15 cm⁻¹ weak-row window are workbench choices with no literature source; the project lead chose 60 cm⁻¹ so that the job page and the job set's spectrum match (D8) pair the same way.
- Why it matters: the line shape decides how a predicted spectrum looks next to a measured one, and the pairing rule decides which modes a researcher sees as matched.
- Question: Are a Lorentzian of 10 cm⁻¹ FWHM, a one-to-one pairing within 60 cm⁻¹ and a 5% intensity threshold for strong bands sensible for comparing a computed gas-phase spectrum with a measured IR spectrum? Should the line shape be Gaussian, or the width differ for condensed-phase work?
- Answer:

### D5. IR intensities: method and the integration-grid limit

- Now: IR intensities come from the analytic Hessian's orbital response and the dipole derivatives, on both the CPU and the GPU. Both omit the response of the integration grid to nuclear motion. For r2SCAN-3c on water, the analytic atomic polar tensors differ from finite differences by up to 2.2e-3 au at level 3, 8.6e-4 au at level 5 and 2.8e-4 au at level 7, and they match finite differences on a frozen grid to 7e-6 au. At level 5 the water intensities are 77.261, 4.161 and 54.808 km/mol analytically against 77.232, 4.157 and 54.792 km/mol from differences. The workbench computes intensities from its own dipole derivatives, because GPU4PySCF 1.9.2 assigns ECP-reduced charges as mass indices (oxygen receives carbon's mass in vDZP), which gives wrong frequencies and intensities for any molecule with an ECP; the project reported the fault upstream.
- Set in: `src/qchem_workbench/runner/frequencies.py:21-137` and `:140-153`; `docs/decisions.md:188-223`; `docs/spec.md:348`.
- Source recorded: the project's own measurements on the water fixture (`docs/decisions.md:190-215`) and PySCF's meta-GGA grid warning. The tests assert bounds (1.2e-3 au for r2SCAN-3c at level 5, 1e-4 au for ωB97X-3c on the GPU at level 3). No chemist has judged whether these accuracies are sufficient for assigning experimental spectra. The project measured only water and a few small cases.
- Why it matters: researchers use relative intensities to identify functional groups, so an intensity error of a few per cent could change an assignment.
- Question: Are the measured intensity deviations acceptable for the workbench's use (checking a structure by IR), and do you want a larger molecule or a stricter reference before the project trusts them?
- Answer:

### D6. Dipole moments are reported about the centre of mass

- Now: the dipole moment is computed in debye about the centre of mass, using PySCF's average atomic masses, and the result records `dipole_origin = "centre_of_mass"`. A neutral molecule's dipole does not depend on the origin; an ion's does.
- Set in: `src/qchem_workbench/runner/engine.py:134-148`; `docs/decisions.md:290-292`.
- Source recorded: decided by the project lead on 2026-11-23 as "the usual reference point for reporting". The decision is not labelled provisional and no literature source is recorded.
- Why it matters: for charged species the reported dipole changes with the origin, and a comparison with literature values needs the same origin.
- Question: Is the centre of mass the right origin for ions, or should the workbench report the dipole about the centre of charge, or not report a dipole for ions?
- Answer:

### D7. Relative energies of isomers and conformers in a job set

- Now: the service compares a job set's energies, and the set page and `qcw sets show` print the same comparison. Energies are compared only within one method and basis set, between structures of one formula and charge, and Gibbs energies and enthalpies only between minima at the same temperature and pressure. The rows are ranked by ΔG when every job with a result has one, and otherwise by ΔE; the researcher can rank by E. The table gives ΔE, ΔE+ZPE, ΔG and ΔH, and Boltzmann populations at the temperature of the calculation, computed from ΔG as exp(−ΔG/RT) / Σ exp(−ΔG/RT) with R = 8.314462618 J/(mol K), with the note that they assume the isomers interconvert and reach equilibrium. Each row carries a minimum check; a lowest structure that is not a minimum is marked "lowest E (not a minimum)" and never "most stable", and a group warns when its jobs used different integration grids or effective core potentials. Structures of different multiplicity are compared, with each row naming its spin state and a warning to check that the method describes each spin state reliably.
- Set in: `src/qchem_workbench/core/isomers.py` (`compare`, `GAS_CONSTANT_J_PER_MOL_K` at `:37`); `web/app/src/sets/Ranking.tsx`; `web/app/src/api/mock/isomers.ts`, the mock's copy, tested against `tests/fixtures/isomer-comparison.json`.
- Source recorded: `docs/decisions.md`, "Job-set comparison (provisional)"; R from CODATA 2022. The ranking rules, the ΔE+ZPE and ΔH columns and the populations were set by the project lead for the UX pass, provisional until this review.
- Why it matters: researchers use this table to decide which isomer or tautomer is most stable, and the choices above can change the order of close pairs. The comparison leaves out the RT ln 2 of a chiral structure whose mirror image is a distinct isomer, the sum over conformers of one molecule (each job is one structure) and any error in the detected point group's symmetry number (RT ln σ).
- Question: Are the comparison rules (same formula and charge, same level, same conditions) and the ranking by ΔG, falling back to ΔE, the right ones? Should spin-state gaps from the offered DFT methods be shown at all without a stronger caution? Should the populations wait until conformers are summed?
- Answer:

### D8. The spectrum match score for a job set

- Now: the set page and `qcw sets match` rank a job set's molecules by how well each predicted IR spectrum matches a measured one, with a score from 0 to 1. For a measured spectrum, both spectra are put on a 2 cm⁻¹ grid from 400 to 4000 cm⁻¹ over the range the measured trace covers, the predicted one broadened with the chosen line width (D4), both scaled to 0..1 (a transmittance trace turned over as 1 − T), and the score is their cosine similarity. For a peak list, the score is the fraction of measured peaks paired with a strong band (D4's rule, within 60 cm⁻¹), times the fraction of strong bands paired, times exp(−mean |difference| / 30 cm⁻¹). The best match is named only when its score leads the next by 0.10 or more. Every ranking says that it suggests which candidate fits best and does not prove the structure, that scores from a peak list and from a spectrum file are not on one scale, and that unscaled harmonic frequencies lower the score.
- Set in: `src/qchem_workbench/core/spectrum_match.py` (`STRONG_FRACTION` at `:30`, `BEST_MARGIN` at `:31`, `match_score` at `:173`); `POST /api/v1/sets/{set_id}/spectrum-match`; `web/app/src/sets/SetSpectra.tsx`.
- Source recorded: `docs/decisions.md`, "Spectrum match score (provisional)". The cosine score, the 60 and 30 cm⁻¹ and the 0.10 margin are workbench choices with no literature source, picked so that a peak a typical scaled harmonic error away still counts.
- Why it matters: a researcher who asks "which isomer did I make?" reads this ranking, and a score that favours the wrong candidate could mislead them even with the caution.
- Question: Is a cosine similarity of broadened spectra, and a precision-times-recall score for peak lists, a reasonable aid for choosing between candidate structures? Are the 60 cm⁻¹ window, the 30 cm⁻¹ decay and the 0.10 margin sensible, and should band intensities weigh in the peak-list score?
- Answer:

## E. Reference data and validation settings

These items describe the validation suite in `src/qchem_workbench/validation`, which Plan 6 specified. The suite's reference extracts are in `src/qchem_workbench/validation/data`. The results of the first workstation run, and its open findings for review, are in `docs/evidence/2026-11-28-validation-workstation`; the items here describe the suite's data and settings and quote no result.

### E1. Shimanouchi gas-phase fundamentals (the transcribed values)

- Now: the suite holds a transcription of selected gas-phase vibrational fundamentals for 22 small molecules, from water to cyclopropane (198 fundamentals, of which 158 enter the scale-factor fit). Examples: water 3657, 1595 and 3756 cm⁻¹; ammonia 3337, 950, 3444 (doubly degenerate) and 1627 (doubly degenerate) cm⁻¹; carbon dioxide 1333, 667 (doubly degenerate) and 2349 cm⁻¹.
- Set in: `src/qchem_workbench/validation/data/shimanouchi_fundamentals.toml`.
- Source recorded: T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, 1972). The values were transcribed by eye on 2026-11-24. On the same date the project checked every row against the rendered page images and found no differences, and a script (`check-shimanouchi`) found every value in the text layer of its PDF page (`docs/decisions.md`, validation data sources). No chemist has checked the transcription.
- Why it matters: these values are the experimental reference for the fitted scale factors and the tier C error statistics.
- Question: Please spot-check the transcribed values for the molecules you know best against the printed tables, and tell us if any value or degeneracy is wrong.
- Answer:

### E2. Which fundamentals enter the fit, and how modes are paired

- Now: the fit uses only fundamentals with accuracy grades A to C (an uncertainty of 6 cm⁻¹ or less), a gas-phase value, and no comment code OC, CF or SF (estimated from an overtone or combination, calculated, or from the solid or another state). Computed and experimental modes are paired by frequency order, counting degeneracy, and the report lists every pair in its per-mode tables, so a reader can find a pair that may be wrongly ordered.
- Set in: `src/qchem_workbench/validation/shimanouchi.py:19-20` (the included grades and excluded comment codes) and `:165` (pairing by order); the grade bands (A: 0-1, B: 1-3, C: 3-6, D: 6-15, E: 15-30 cm⁻¹) are recorded in the header of `src/qchem_workbench/validation/data/shimanouchi_fundamentals.toml`.
- Source recorded: "Shimanouchi section 3.6 defines the grades; the comments mark values that were not observed directly". The inclusion rule is recorded as "a workbench choice, provisional until the chemist collaborator reviews it". The result has no mode symmetry labels, so pairing by order is a documented limit.
- Why it matters: a wrongly paired or poorly measured mode distorts the fitted factor.
- Question: Is the grade A to C cut-off sound, and should modes with Fermi resonance (FR) or overlapped bands (OV) be excluded or kept? Is pairing by frequency order acceptable for these small molecules, or do you want symmetry-labelled pairing?
- Answer:

### E3. Published frequency scale factors shown beside the workbench's own

- Now: the validation report shows these published factors, with the method labelled as the source labels it: r2SCAN-3c 0.9688 (relative 0.982); B3LYP with D3(BJ) in def2-TZVP 0.9671 (relative 0.979); and PBE0 with D3(BJ) in def2-TZVP 0.9591 (relative 0.967). The IR tab offers the same three. The Database v5 B3LYP/def2-TZVP factor (0.959) was removed on 2026-11-28 because its source is unpublished and names no program. The project found no published factor for ωB97X-3c, ωB97X-V/def2-TZVP or HF/def2-TZVP, and the report says so.
- Set in: `src/qchem_workbench/core/data/published_scale_factors.toml`. The job page offers the three factors from Tikhonov et al. 2024 (computed with ORCA 5) as starting values on the IR tab (`docs/decisions.md`, "Scale factors on the IR tab (provisional)").
- Source recorded: D. S. Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1 (fundamentals, fitted against CCCBDB experimental values), computed with ORCA 5. It was read on 2026-11-24, and the decision record notes that values extracted from the PDF "need checking by eye" (`docs/decisions.md`). No chemist has checked the numbers.
- Differences from the workbench's calculations: ORCA's B3LYP uses VWN5 local correlation and the workbench's b3lyp uses VWN-RPA (VWN3), an expected effect of about 1 cm⁻¹ or less on fundamentals, below the fit's spread (aRMSD 32 cm⁻¹); the source's D4 and D3BJ rows (0.9673 and 0.9671) show that the dispersion model does not matter at this level. The paper does not state its integration grids, RI approximations (RI-J or RIJCOSX), convergence settings, or whether the Hessians were analytic or numerical; the workbench computes B3LYP and PBE0 with exact Coulomb and exchange (no RI) on PySCF's grids, and r2SCAN-3c with RI-J as its definition requires.
- Why it matters: researchers will multiply computed frequencies by these factors to compare with experiment.
- Question: Please check each factor against its source table and confirm that the method and basis label matches what the workbench computes (for example whether a factor for "D3BJ" refers to the same dispersion model as the workbench's). Are any of these factors unsuitable to recommend?
- Answer:

### E4. How the workbench fits its own scale factor

- Now: the fit uses a least-squares factor s = Σων / Σω² over the fundamentals from E2, and a relative factor that minimises the squared relative error (Tikhonov et al. 2024, equation 5). Each distinct fundamental counts once, and only minima enter the fit. The start geometries are CCCBDB's experimental Cartesian coordinates, or the SMILES embedding for methylamine and acetaldehyde, which have none.
- Set in: `src/qchem_workbench/validation/stats.py:55` (`fit_scale_factor`) and `src/qchem_workbench/validation/tier_c.py:90` (the start geometries).
- Source recorded: Scott and Radom, J. Phys. Chem. 1996, 100, 16502 and Tikhonov et al., ChemPhysChem 2024, 25, e202400547. The report marks every fitted factor provisional until the chemist reviews it.
- Why it matters: the fitted factor becomes the workbench's recommended factor for each method.
- Question: Is this the right way to derive a scale factor (including the choice to fit fundamentals only and to start from experimental geometries), and is a fit over 22 small molecules enough to publish a factor for each method?
- Answer:

### E5. CCCBDB structure and dipole conventions

- Now: a CCCBDB geometry whose comment says `re` or `equilibrium` counts as an equilibrium structure; `r0`, `rz`, `rg` and `ra` count as vibrationally averaged; `rs` and `rm` are listed separately; any other comment counts as not stated. For dipole moments the suite uses the first configuration of the ground state and lists nonpolar molecules but leaves them out of the statistics, because a zero by symmetry says nothing about method error.
- Set in: `src/qchem_workbench/validation/cccbdb.py:113-144` (`parse_properties_page` and `structure_type`) and `src/qchem_workbench/validation/tier_c.py:173` (the nonpolar molecules).
- Source recorded: the spec asks for the equilibrium-versus-averaged distinction (`docs/spec.md:255`), and CCCBDB states it in a comment column. The mapping of comment codes to categories is a workbench choice with no further source.
- Why it matters: comparing a computed equilibrium geometry with a vibrationally averaged experimental one inflates the apparent error.
- Question: Is this classification of CCCBDB structure types right, and is the "first configuration of the ground state" the correct experimental dipole to compare with?
- Answer:

### E6. Validation tolerances

- Now: tier A0 requires CPU and GPU to agree to 1e-6 hartree in energy, 1e-5 hartree/bohr in gradient and 0.5 cm⁻¹ in frequency; Hartree-Fock energies to match Psi4 reference values to 1e-6 hartree after the nuclear repulsion matches to 1e-8 hartree; DFT energies to match Psi4 to 5e-5 hartree. Tier A1 requires per-reaction agreement with published GMTKN55 results to 0.10 kcal/mol and each subset's mean absolute deviation to within 0.02 kcal/mol. Tier B has no pass or fail threshold. The engine tests that decide whether a method runs on the GPU use their own bounds (0.5 cm⁻¹ and 0.5 km/mol, and 1e-6 hartree/bohr in the residual gradient).
- Set in: `docs/spec.md:252-255`; `src/qchem_workbench/validation/tier_a0.py:25-32` (`TOLERANCES`) and `src/qchem_workbench/validation/tier_gmtkn.py:51-52`; `docs/decisions.md`.
- Source recorded: the DFT tolerance is "based on GPU4PySCF's own published comparison with Psi4" (differences of 1e-7 to 2.2e-5 hartree). The spec marks all of them "provisional until a pilot run and a chemist's review".
- Why it matters: the tolerances decide what counts as agreement with a reference, and so what the project may claim about its results.
- Question: Are these tolerances appropriate for judging cross-engine agreement and for reproducing published DFT relative energies, and are the A1 limits too tight or too loose?
- Answer:

### E7. Choice of reference sets and functionals for tiers A1 and B

- Now: tier A1 uses r2SCAN-3c on six GMTKN55 subsets (ISO34, TAUT15, ACONF, SCONF, BUT14DIOL and Amino20x4) and PBE0-D3(BJ)/def2-QZVP on ACONF, compared with the published results pages. The published value of a reaction is the subset's `.res` reference plus the page's deviation, because the pages measure their deviations from the `.res` values; the ACONF r2SCAN-3c page's "Ref." column holds r2SCAN-3c's own results rounded to 0.01 kcal/mol, and the suite does not use it. One cell, Amino20x4 reaction 1 on the r2SCAN-3c page (−0.92 kcal/mol, contradicted by the page's own MD, MAD and RMSD rows), is recorded as a page erratum and left out of the per-reaction comparison; it stays in tier B and in the MAD. Tier B reports every offered method's deviation on those subsets (about 225 reactions) with the def2-TZVP default for the non-composite methods. The workstation profile leaves Amino20x4 out for the four def2-TZVP methods and runs PBE0-D3(BJ)/def2-QZVP on ACONF only, and the full profile runs both on every subset. The A0 set is ten small molecules and the Psi4 HF and DFT test cases listed in `data/a0.toml`.
- Set in: `src/qchem_workbench/validation/profiles.py:13-90`, `src/qchem_workbench/validation/data/a0.toml`, `src/qchem_workbench/validation/data/gmtkn55_page_errata.toml` and `docs/spec.md:253-254`.
- Source recorded: GMTKN55 (Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184) and the Psi4 test suite. On the ACONF r2SCAN-3c results page, page "Ref." minus the `.res` value equals the page's deviation on all 15 rows (reaction 15: 5.13 − 4.925 = 0.205 against 0.21), which shows that the column holds r2SCAN-3c's results; `docs/decisions.md`, "Validation reference data", gives the arithmetic for this and for the Amino20x4 erratum. The selection is a workbench choice, provisional until the chemist reviews it.
- Why it matters: the subsets decide what the project can say about relative-energy accuracy for isomers, tautomers and conformers.
- Question: Are these subsets the right ones for the workbench's isomer-ranking job, and is anything important missing (for example barrier-free reaction energies, noncovalent interactions or halogen-containing molecules)? Is it right to treat the Amino20x4 reaction 1 cell as a transcription error on the page, given that the r2SCAN-3c supporting information could not be checked?
- Answer:

### E8. Energy unit conversions (CODATA edition)

- Now: the interface converts hartree to kJ/mol with 2625.499639479 and to eV with 27.211386245981, which are CODATA 2022 values, and to kcal/mol with the exact thermochemical calorie of 4.184 J. The validation suite uses the same CODATA 2022 values, from `core/units.py`, and a test compares that file with `units.ts`. Plan 6 had proposed the CODATA 2018 value, 627.5094740630558 kcal/mol per hartree.
- Set in: `web/app/src/chem/units.ts:4-10`; `src/qchem_workbench/core/units.py:13-14`.
- Source recorded: CODATA 2022 (NIST) for both the interface and the validation suite. The difference from CODATA 2018 is far below any chemical significance.
- Why it matters: the difference does not change a chemical conclusion. It matters only so that the app and the validation report use one stated edition.
- Question: Which CODATA edition and which calorie (thermochemical 4.184 J) should the project standardise on?
- Answer:
