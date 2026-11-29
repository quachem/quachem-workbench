# Chemist review packet

Quachem Workbench is an open-source application for running quantum-chemistry calculations on GPUs or CPUs, built on PySCF and GPU4PySCF. A researcher draws or imports a closed-shell organic molecule, optimises it, computes harmonic frequencies and an IR spectrum, ranks isomers by energy, and exports the results with a generated methods paragraph. Version 1 computes gas-phase values only. Every chemistry default stays provisional until a chemist reviews it, and each default records its source. This packet collects every item that needs a chemist's judgement, so that you can review them without reading the code.

Please type your answer after the `Answer:` line under each question, in this file or a copy. Write "agree" where the current value is fine and "change to ..." where it is not. A short reason helps, because the project records the reviewer's source next to each value it keeps.

Each item gives the same five facts. "Now" is what the workbench does today, with the exact value. "Set in" names the file and the function, constant or setting that holds the value. A line number in `docs/decisions.md` refers to that file when this packet was written, so the entry may have moved since. "Source recorded" is what the project cites, or "no source recorded"; a citation taken from memory or from a text the project could not read is marked as such. "Why it matters" says how the value changes a result, and "Question" is what the project needs from you.

The items are grouped by area: A (methods and basis sets), B (numerical settings), C (structure building in the 3D editor and structure preparation), D (spectra and thermochemistry) and E (reference data and validation settings). Within each group, the items most likely to change a computed result come first.

Two scope notes apply throughout. The validation suite (`src/qchem_workbench/validation`) made its first full run on 27 and 28 November 2026 on one RTX 3070, and `docs/evidence/2026-11-28-validation-workstation/README.md` reports it with the open findings for review; items D3, E3, E4, E6 and E7 quote the results that bear on them. The code also marks interface colours, remote polling intervals, PubChem request throttling and archive size limits as provisional, but they have no chemical content, so this packet leaves them out.

## A. Methods and basis sets

### A1. Default method: r2SCAN-3c

- Now: a job that names no method runs r2SCAN-3c, with its basis fixed at def2-mTZVPP and its Coulomb term fitted (RI-J) with def2-mTZVPP-RIJ. The method choice is marked provisional, and the basis and density fitting are marked as part of the method's definition. The method runs on the CPU only, because GPU4PySCF 1.9.2 raises "Only wb97x-3c is supported" for it. GPU4PySCF 1.9.2's GPU gradient also lacks the gCP term, which the project will check before it enables r2SCAN-3c on the GPU.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["method"]`); `src/qchem_workbench/core/methods.py` (`METHODS["r2scan-3c"]`); `src/qchem_workbench/runner/engine.py` (`build_scf`, which sets up PySCF's `dft3c` and the density fitting).
- Source recorded: Grimme, Hansen, Ehlert and Mewes, J. Chem. Phys. 2021, 154, 064103, and the chemistry defaults table in spec section 4. The project could not read the paper's full text (see A4), so the description "designed for accurate geometries and energies at low cost" is the spec's own summary.
- Why it matters: this method produces the energies, geometries, frequencies and spectra of every job that keeps the default.
- Question: Is r2SCAN-3c the right default for optimisations and frequencies of closed-shell organic molecules for experimental chemists, and does the combination the workbench builds (r2SCAN, D4, gCP, def2-mTZVPP, RI-J) match the published definition?
- Answer:

### A2. Default basis set for methods without a fixed basis: def2-TZVP

- Now: B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and Hartree-Fock default to def2-TZVP, and a researcher can name any basis set that PySCF or basis-set-exchange accepts. def2-SVP is used only in the CPU-against-GPU agreement tests and is not a default anywhere.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["basis"]`); the `default_basis` of each method in `src/qchem_workbench/core/methods.py`.
- Source recorded: the chemistry defaults table in spec section 4, which lists each of these methods with def2-TZVP. No literature source is recorded for choosing the triple-zeta level.
- Why it matters: the basis set sets the cost and accuracy of every non-composite calculation, and DFT geometries and frequencies shift with it.
- Question: Is def2-TZVP the right default for these four methods, in particular for B3LYP-D3(BJ) optimisations and frequencies and for Hartree-Fock? Should a smaller option such as def2-SVP be offered as a quick choice, or a larger one for single-point energies?
- Answer:

### A3. Coulomb and exchange treatment: no density fitting for most methods

- Now: B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V, Hartree-Fock and ωB97X-3c compute Coulomb and exchange exactly, with no density fitting, and the choice is marked provisional for each of them. Only r2SCAN-3c uses density fitting, as its definition requires.
- Set in: the `density_fitting` fields and their sources in `src/qchem_workbench/core/methods.py`; `src/qchem_workbench/runner/engine.py` (`build_scf`).
- Source recorded: "Workbench choice: exact Coulomb and exchange for non-composite methods; provisional". For ωB97X-3c the recorded reason is that PySCF has no dedicated auxiliary basis for vDZP (`pyscf/dft/dft3c.py`). No literature source is recorded.
- Why it matters: exact integrals remove fitting error from the energies but cost more time and memory, which limits the molecule size on an 8 GB GPU.
- Question: Is exact Coulomb and exchange the right choice for these methods at the molecule sizes the workbench targets (about 50 atoms), or should RI-J or RIJK fitting with def2/J or def2/JK auxiliary basis sets be the default for the hybrids? Does the published ωB97X-3c definition assume exact integrals?
- Answer:

### A4. r2SCAN-3c effective core potentials (the def2 ECP)

- Now: PySCF's `dft3c` setup gives r2SCAN-3c no effective core potential, so the runner assigns the def2 ECP on the CPU to every element that has one in the def2 family (Rb to Rn). basis-set-exchange holds no ECP record under def2-mTZVPP, and the runner names the potential `def2-tzvpp` because all def2 sets share one ECP. A test with HI gives 26 electrons and -298.33057570 hartree. The methods paragraph states the assignment, for example "The def2 effective core potentials replaced the core electrons of I (Peterson et al., 2003)."
- Set in: `src/qchem_workbench/runner/ecp.py` (`METHOD_ECP` and `apply_method_ecp`); `src/qchem_workbench/runner/engine.py` (`_finish_composite_ecp`); `docs/decisions.md:336`.
- Source recorded: the r2SCAN-3c paper (Grimme, Hansen, Ehlert and Mewes, J. Chem. Phys. 2021, 154, 064103) is behind a paywall and the project could not read it. The project relies on Gasevic, Stückrath, Grimme and Bursch, J. Phys. Chem. A 2022, 126, 3826, which says that "the original GTO-based r2SCAN-3c is based on a modified Ahlrichs basis set that is constructed for default use with ECPs" but does not name the ECP. The def2 ECP is therefore an inference from the Ahlrichs basis, provisional until a chemist checks it.
- Why it matters: for a molecule containing an element from Rb onward (iodine, for example), the energy is meaningless without a core potential, and a different ECP gives different results.
- Question: Does r2SCAN-3c use the def2 ECP for Rb to Rn, as the paper and its supporting information state? If it uses another potential, which one?
- Answer:

### A5. r2SCAN-3c Coulomb-fitting fallback (def2-universal-jfit)

- Now: r2SCAN-3c fits its Coulomb term with def2-mTZVPP-RIJ, which basis-set-exchange 0.12 defines only for H to Ar and Fe (19 elements). PySCF stops with a `BasisNotFoundError` for any other element, so the runner gives such an element def2-universal-jfit and keeps def2-mTZVPP-RIJ for the rest. Molecules made only of H to Ar and Fe are unchanged. A test with HBr gives -2574.73599295 hartree.
- Set in: `src/qchem_workbench/runner/ecp.py` (`r2scan_3c_auxbasis`); `src/qchem_workbench/runner/engine.py` (`build_scf`); `docs/decisions.md:336`.
- Source recorded: Weigend, Phys. Chem. Chem. Phys. 2006, 8, 1057 for def2-universal-jfit as the def2/J fitting basis. Using it for r2SCAN-3c is recorded as "a workbench decision, provisional until the chemist reviews it".
- Why it matters: without the fallback, bromine, iodine and every other element outside the 19 would fail at the first SCF, and the fitting basis changes their energies by the fitting error.
- Question: Is def2-universal-jfit an acceptable Coulomb-fitting basis for r2SCAN-3c with def2-mTZVPP for these elements, or should the workbench refuse r2SCAN-3c for them and suggest another method?
- Answer:

### A6. Effective core potentials for all other methods (`ecp = basis-defined`)

- Now: for a method with a free basis choice, an element receives an ECP when the basis set's own definition gives it one, which the runner reads from basis-set-exchange (PySCF's `bse_predefined_ecp`) and from PySCF's own files. A third rule treats a basis with fewer contracted s functions than the element's occupied s shells as an ECP valence basis, and refuses the job when no ECP is known for that pair (for example minao for In to Xe, and def2-mTZVP and def2-mTZVPP for Cs). ωB97X-3c keeps the vDZP ECPs that PySCF's `dft3c` assigns. Other elements stay all-electron, and the result's provenance records the element-to-ECP map.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["ecp"]`); `src/qchem_workbench/runner/ecp.py` (`assign_ecp`, `lacks_valence_s` and `ecp_value`); `docs/decisions.md:332-340`.
- Source recorded: the behaviour of basis-set-exchange 0.12 and PySCF 2.15.1, "for the chemist's review". The decision record states that "nothing here has had a chemist's review of which basis and element pairs should use an ECP". The project could not determine which ECP matches minao, so it refuses that basis.
- Why it matters: a valence-only basis without its ECP gives a meaningless energy with no error message (HI in def2-SVP gave 54 electrons and -298.39 hartree before the fix), so each assignment decides whether a heavy-element result is usable.
- Question: Is "use the ECP that the basis set's own definition names" the right rule, and is the s-shell count a sound way to detect valence-only bases? Are there basis and element pairs for which the workbench should refuse the job or choose another ECP?
- Answer:

### A7. B3LYP-D3(BJ): functional variant and dispersion

- Now: the method uses PySCF's `b3lyp-d3bj`, with D3 dispersion and Becke-Johnson damping. The engine probe showed that PySCF's `b3lyp` resolves to Libxc functional 402 (`HYB_GGA_XC_B3LYP`, the VWN-RPA variant, identical to PySCF's `b3lypg`), and the provenance names the variant.
- Set in: `src/qchem_workbench/core/methods.py` (`METHODS["b3lyp-d3bj"]`); the chemistry defaults table in spec section 4.
- Source recorded: PySCF documentation and the engine probe of 2026-11-23 (`docs/evidence/2026-11-23-engine-probe`); citations for B3LYP, LYP, Libxc, D3 and BJ in `core/citations.py`. The spec says that `b3lyp5` (VWN5) "is available for reproducing results from codes that use it", but `core/methods.py` offers no such entry, so the spec and the code disagree.
- Why it matters: the VWN-RPA and VWN5 variants give slightly different energies, so comparing with published B3LYP numbers depends on the variant. The project did not record which D3(BJ) parameters the dispersion library applies to B3LYP.
- Question: Is the VWN-RPA variant acceptable as the workbench's "B3LYP", and should VWN5 be offered as a separate choice, as the spec says? Are the D3(BJ) parameters PySCF applies to B3LYP the published ones?
- Answer:

### A8. ωB97X-3c: vDZP basis, ECPs and exact integrals

- Now: the basis is fixed at vDZP (`grimme vdzp`) with the ECPs that PySCF's `dft3c` assigns per element, and Coulomb and exchange are exact. The method runs on the CPU and the GPU, which agree on water to 9e-13 hartree in energy, 4e-7 hartree/bohr in gradient and 0.2 cm⁻¹ in frequencies. On the GPU, the analytic IR tensors differ from GPU finite differences by 6.1e-5 atomic units, for a reason inside GPU4PySCF that is undiagnosed.
- Set in: `src/qchem_workbench/core/methods.py` (`METHODS["wb97x-3c"]`); `docs/decisions.md:141-156` and `:215`.
- Source recorded: Müller, Hansen and Grimme, J. Chem. Phys. 2023, 158, 014103. The project lead approved the method on 2026-11-23, before any chemist's review.
- Why it matters: this is the only range-separated hybrid on offer that runs without a GPU restriction, so the interface suggests it when a method needs a GPU that is missing.
- Question: Is the workbench's ωB97X-3c (the ωB97X-V functional without VV10, D4 dispersion, the vDZP basis and its ECPs, exact integrals) consistent with the published method, and is it appropriate as the range-separated hybrid option for organic molecules?
- Answer:

### A9. Other offered methods: PBE0-D3(BJ), ωB97X-V and Hartree-Fock

- Now: PBE0-D3(BJ)/def2-TZVP, ωB97X-V/def2-TZVP and HF/def2-TZVP are offered. ωB97X-V optimisations and frequencies need an NVIDIA GPU, because PySCF 2.15.1 has no CPU gradient for it, while its single points run on either device. The workbench sets one grid level for the whole calculation and no separate grid for the VV10 nonlocal term, so PySCF's default applies to that term.
- Set in: `src/qchem_workbench/core/methods.py` (`METHODS["pbe0-d3bj"]`, `METHODS["wb97x-v"]` and `METHODS["hf"]`); the chemistry defaults table in spec section 4.
- Source recorded: for ωB97X-V, Mardirossian and Head-Gordon, Phys. Chem. Chem. Phys. 2014, 16, 9904, added at the project lead's request. The spec says PBE0 and B3LYP are "benchmarked in GMTKN55 and covered by published frequency scale factors". Najibi and Goerigk, J. Chem. Theory Comput. 2018, 14, 5725 backs the ωB97X-V note, but the project could not read its full text (see A10).
- Why it matters: the list decides which levels of theory a researcher can choose, and the VV10 grid affects ωB97X-V energies.
- Question: Is this the right set of methods for closed-shell organics? Is anything missing that you would expect (for example a double-hybrid, MP2 or a meta-GGA hybrid), or anything you would remove? Is PySCF's default VV10 grid adequate for ωB97X-V?
- Answer:

### A10. Method caveat notes and generated methods-paragraph wording

- Now: each method carries a plain-language note, which the interface and `qcw methods` show wherever a researcher chooses a method, and a template for the generated methods paragraph. The notes read as follows.
- r2SCAN-3c: "This is the default, a fast all-round method for geometries, frequencies and energies. It runs on the CPU only for now, because the released GPU engine does not support it yet."
- B3LYP-D3(BJ): "This is the most widely used hybrid, and it is useful for comparison with published work. The workbench uses the Libxc definition with VWN-RPA correlation; some programs use VWN5 instead, which gives slightly different energies."
- PBE0-D3(BJ): "This widely used hybrid has no empirical fitting in the functional itself, which makes it a useful second opinion beside B3LYP-D3(BJ)."
- ωB97X-3c: "This range-separated hybrid runs on both the CPU and the GPU. It uses a compact basis set designed for it, which keeps it cheap. It is newer than the other options, so fewer published benchmarks use it."
- ωB97X-V: "Its developers, and an independent assessment on the GMTKN55 benchmark (Najibi and Goerigk, 2018), found it accurate and robust. Optimisations and frequencies need an NVIDIA GPU, because the CPU engine has no gradients for it, while single-point energies also run on the CPU. Without a GPU, choose ωB97X-3c."
- Hartree-Fock: "Hartree-Fock includes no electron correlation, so its energies and frequencies are less accurate than the other options. It is mainly useful for teaching and for checking results."
- Set in: the `notes` and `methods_template` fields of each method in `src/qchem_workbench/core/methods.py`.
- Source recorded: for the ωB97X-V note, the paper's abstract and the authors' follow-up paper (`docs/decisions.md:182-186`). An earlier wording ("ranks among the most accurate on the GMTKN55 benchmark") was withdrawn because the abstract did not support it; the 2018 paper is paywalled, so the project read only its abstract. No source is recorded for the other five notes or for the methods-paragraph templates.
- Why it matters: researchers choose a method from these notes and copy the paragraph into papers.
- Question: Is each note accurate and fair? Does each methods-paragraph template describe its method correctly and cite the right works?
- Answer:

### A11. Scope of version 1: closed-shell, gas phase, and excluded elements

- Now: the workbench accepts only singlet molecules with an even electron count. It excludes the d-block elements of groups 3 to 12 (Sc to Zn, Y to Cd, and Hf to Hg with La to Lu), so it rejects zinc, cadmium and mercury along with the transition metals. Every result is a gas-phase value, and the interface labels it as one. Solvent models are planned for version 1.1.
- Set in: `src/qchem_workbench/core/molecule.py` (`v1_problems`); `src/qchem_workbench/core/elements.py` (`EXCLUDED_IN_V1`).
- Source recorded: spec section 5, and an open question in the spec that asks whether Zn, Cd and Hg should be accepted. The exclusion is a scope decision with no chemical source.
- Why it matters: these rules decide which molecules a researcher can run at all, and a restricted closed-shell treatment is wrong for some species that pass the electron-count check.
- Question: Should version 1 accept Zn, Cd and Hg, and with which methods and basis sets (the def2 sets use ECPs for Cd and Hg)? Is the gas-phase label enough for tautomer and isomer rankings, where solvent can change the order?
- Answer:

### A12. The basis sets offered first, and which names count as auxiliary sets

- Now: the New job form offers six basis sets first (def2-TZVP, def2-mTZVPP, def2-QZVP, def2-SVP, def2-TZVPP and vDZP), with the method's default first and marked "(default, provisional)". "Other basis set..." searches every name the engine accepts, which are the 367 PySCF names and the basis-set-exchange names recorded from the engine image, and the chosen set is checked against the molecule's elements before submission. The search leaves out auxiliary (fitting) sets, recognised by name: FIT anywhere in the name (JFIT, JKFIT, XFIT, MP2FIT, RIFIT, and PySCF's CFIT and FIT sets such as weigendcfit and ccpvdzfit), a trailing RI or RIJ, OPTRI and CABS. Choosing one is refused with "X is an auxiliary (fitting) basis set; choose an orbital basis set such as def2-TZVPP". The form, the job page and the command line list by a plain name every setting left at its provisional default.
- Set in: `src/qchem_workbench/core/methods.py` (`BASIS_DISPLAY`, the curated list); `src/qchem_workbench/core/basis.py` (`is_auxiliary`, `check_basis_covers`); `src/qchem_workbench/core/basis_coverage.json`, written in the engine image by `scripts/basis-coverage.sh`; `src/qchem_workbench/core/defaults.py` (`SETTING_LABEL`, the plain names).
- Source recorded: `docs/decisions.md`, "The basis set list and the provisional marks on the New job form" and "Auxiliary basis sets are left out of the basis set list". The list and the name rule are the workbench's choices. The rule was checked against the names in `basis_coverage.json` and PySCF 2.15.1's alias table, where weigendcfit maps to def2-universal-jfit and ccpvdzfit to the cc-pVDZ fitting set of Bernholdt and Harrison (J. Chem. Phys. 1998, 109, 1593).
- Why it matters: occasional users will choose from the sets offered first, and a fitting set used as an orbital basis would give meaningless results.
- Question: Are these six the right basis sets to offer first for closed-shell organic molecules, and is any of them unsuitable for a method on the list? Does the name rule leave out every auxiliary set and no orbital set you know of?
- Answer:

## B. Numerical settings

### B1. DFT integration grid for r2SCAN-3c frequency jobs: level 5

- Now: r2SCAN-3c frequency and opt+freq jobs run entirely on PySCF grid level 5, while single points and plain optimisations use level 3. A `grid_level` in the job input always wins, and the methods paragraph reports the level used. On the water fixture on the CPU, a frequency job took 24.9 s at level 3 and 47.9 s at level 5, and an opt+freq job 37.7 s and 72.6 s. The analytic atomic polar tensors differ from finite differences by 2.2e-3 au at level 3 and 8.6e-4 au at level 5.
- Set in: `src/qchem_workbench/core/methods.py` (`hessian_grid_level` of r2SCAN-3c); `src/qchem_workbench/core/calculation.py` (`resolve`); `docs/decisions.md:214`; the chemistry defaults table in spec section 4.
- Source recorded: PySCF 2.15.1 (`pyscf/hessian/rks.py`, `_check_mgga_grids`) warns "MGGA Hessian is sensitive to dft grids. grids.level {grids.level} may not be dense enough." when a meta-GGA Hessian runs below level 5. The level itself is the project lead's decision of 2026-11-23, "provisional until the chemist collaborator reviews it".
- Why it matters: the grid changes the frequencies (water: 1636.55, 3869.16 and 3990.46 cm⁻¹ at level 3, and 1638.14, 3869.50 and 3991.22 cm⁻¹ at level 5) and the IR intensities. A structure optimised at level 3 and analysed at level 5 meets a slightly different surface, which the stationary-point check (B5) reports.
- Question: Is level 5 the right grid for r2SCAN-3c Hessians? Should the optimisation also run at level 5 so that both steps use one surface, or is a level above 5 warranted?
- Answer:

### B2. DFT integration grid for everything else: level 3

- Now: every other DFT task uses PySCF grid level 3. That covers B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and ωB97X-3c, including their frequency jobs, and r2SCAN-3c single points and optimisations. The workbench sets no separate grid for the VV10 term of ωB97X-V.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["grid_level"]`); `src/qchem_workbench/runner/engine.py` (`build_scf`); the chemistry defaults table in spec section 4.
- Source recorded: "PySCF 2.15.1 default (`dft.gen_grid.Grids.level`)". No chemistry source is recorded for level 3 being adequate. For the GGA hybrids the project measured IR tensor gaps against finite differences on water of 2e-6 au (B3LYP-D3(BJ)/def2-SVP) and 1.8e-5 au (ωB97X-3c).
- Why it matters: grid error enters energies, geometries and frequencies, most of all for meta-GGAs and for ωB97X-V's nonlocal term.
- Question: Is level 3 adequate for DFT optimisations and relative energies of the target molecules, or should the default be finer for some or all methods?
- Answer:

### B3. SCF convergence settings

- Now: the SCF energy threshold is 1e-9 hartree, and the SCF fails with "did not converge" after 100 cycles. The workbench sets no gradient threshold, so PySCF's default applies (the square root of the energy threshold, 3e-6 here). It runs a restricted (closed-shell) SCF and performs no stability analysis.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["scf_conv_tol"]` and `DEFAULTS["scf_max_cycle"]`); `src/qchem_workbench/runner/engine.py` (`build_scf` and `run_scf`).
- Source recorded: the threshold is "PySCF 2.15.1 default (`scf.hf.SCF.conv_tol`)". The 100-cycle limit is a workbench choice (PySCF allows 50) with no further source, and no source is recorded for omitting a stability check.
- Why it matters: a looser threshold leaves noise in gradients and Hessians, and an unconverged or unstable restricted solution gives a wrong energy with no warning.
- Question: Are 1e-9 hartree and 100 cycles appropriate? Should the workbench test the restricted solution for an instability to an unrestricted one, and what should it do when it finds one?
- Answer:

### B4. Geometry optimiser and its convergence criteria

- Now: geomeTRIC 1.1.1 optimises the geometry in at most 100 steps, with criteria of energy 1e-6 hartree, RMS gradient 3e-4 hartree/bohr, maximum gradient 4.5e-4 hartree/bohr, RMS displacement 1.2e-3 bohr and maximum displacement 1.8e-3 bohr. The job fails if any SCF along the path does not converge.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["optimizer"]`, `DEFAULTS["opt_max_steps"]` and `DEFAULTS["opt_convergence"]`); `src/qchem_workbench/runner/optimise.py` (`optimise`).
- Source recorded: geomeTRIC 1.1.1 as a required dependency of GPU4PySCF, and "PySCF 2.15.1 (`geomopt.geometric_solver.kernel` docstring; geomeTRIC defaults)" for the criteria. The spec's open questions leave the choice between geomeTRIC and pyberny to the chemist.
- Why it matters: looser criteria leave residual gradients that the stationary-point check (B5) can flag, and the optimiser's robustness decides how often jobs fail on floppy molecules.
- Question: Are these criteria tight enough for a geometry that feeds a frequency calculation, and is 100 steps enough? Which optimiser converges more reliably on organic molecules, geomeTRIC or pyberny?
- Answer:

### B5. Stationary-point check and the definition of a minimum

- Now: every frequency job computes the nuclear gradient at the Hessian's geometry, as per-atom RMS and maximum norms without grid response. Unless the RMS is strictly below 3e-4 hartree/bohr and the maximum strictly below 4.5e-4 hartree/bohr, the result carries a warning, is not marked a minimum and has no thermochemistry. Any negative frequency, with no tolerance, also marks the result "not a minimum" and removes the thermochemistry. The frequencies and intensities stay in the result. On water, an unoptimised structure gave an RMS of 4.4e-3 and was flagged, and a level-3 optimum analysed at level 5 gave 2.9e-5 and was not.
- Set in: `src/qchem_workbench/core/result.py` (`ResidualGradient.is_stationary` and `Vibrations.is_minimum`); `src/qchem_workbench/runner/frequencies.py` (`residual_gradient` and `harmonic_analysis_with_ir`); `docs/decisions.md:225-259`; the chemistry defaults table in spec section 4.
- Source recorded: the project lead's decisions of 2026-11-23, "provisional until the chemist collaborator reviews it", to warn in place of failing and to give thermochemistry only for a minimum. The per-atom norms follow geomeTRIC 1.1.1 (`OptObject.calcGradNorm`). No source is recorded for using the optimiser's thresholds as the stationary-point test, or for a zero tolerance on imaginary frequencies.
- Why it matters: this decides when a researcher receives Gibbs energies. A small imaginary frequency from a soft mode or from grid noise withholds all thermochemistry from an otherwise good result.
- Question: Should small imaginary frequencies (for example below a few tens of cm⁻¹) be tolerated, flagged or treated as real? Are the optimiser's gradient thresholds the right test for "stationary", especially for floppy molecules, given that the project measured only water? Should thermochemistry be withheld, or reported with a warning?
- Answer:

### B6. Symmetry tolerance for the point group and symmetry number: 0.01 bohr

- Now: the runner finds every symmetry operation that maps the structure onto itself within 0.01 bohr (5.29e-3 Å), symmetrises the structure, names its point group with PySCF and counts the proper rotations as the rotational symmetry number σ, which the RRHO entropy and Gibbs energy use. A distortion smaller than about the tolerance counts as symmetric (methane with one C-H bond 0.005 Å longer is treated as Td, σ = 12), and one of 0.01 Å or more does not. A job can set the tolerance as `symmetry_tolerance_bohr`. When σ cannot be found, for example for a nearly linear structure, the result keeps its frequencies and has no thermochemistry.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["symmetry_tolerance_bohr"]`); `src/qchem_workbench/runner/symmetry.py` (`symmetry_operations`, `symmetrise` and `point_group_of`); `docs/decisions.md:261-288`; the chemistry defaults table in spec section 4.
- Source recorded: NWChem's default atom-equivalence threshold for automatic symmetry detection (`autosym`, default 1d-2 in atomic units, `threquiv` in `src/geom/geom_input.F`), read from the NWChem source on 2026-11-23. The decision record rejects other documented defaults as too loose or not a single distance. PySCF's own detection uses 1e-5 bohr, which loses σ for a structure with file rounding noise and shifts G by RT ln σ (1.47 kcal/mol for methane).
- Why it matters: σ changes entropy and Gibbs energy by RT ln σ, and a researcher comparing isomers or conformers sees that directly.
- Question: Is 0.01 bohr the right tolerance, and is it acceptable to treat near-symmetric flexible molecules as symmetric? Is the number of proper rotations the right σ here, with no further correction for internal rotors or chirality?
- Answer:

## C. Structure building in the 3D editor and structure preparation

### C1. Fragment geometries compared with Allen 1987

- Now: the `fragment` command attaches one of seven groups with an idealised geometry. The bond lengths (Å) and angles below are computed from the stored coordinates.
- Methyl: C-H 1.09; H-C-H and X-C-H 109.5°.
- Trifluoromethyl: C-F 1.35; F-C-F and X-C-F 109.5°.
- Hydroxyl: O-H 0.96; X-O-H 108.5°.
- Amino: N-H 1.01; H-N-H and X-N-H 109.5° (a pyramid).
- Phenyl: aromatic C-C 1.39; aromatic C-H 1.08; every ring angle and the X-C-C angles 120.0°; bonds alternate single and double (Kekulé form).
- Carboxylic acid: C=O 1.21; C-O 1.34; O-H 0.97; O=C-O 120.0°; C-O-H 120.0°; X-C-O 120.0°.
- Nitrile: C≡N 1.16; X-C≡N 180.0°.
- Set in: `src/qchem_workbench/editor/fragments.py` (`FRAGMENTS`); `docs/decisions.md:838-840`.
- Source recorded: the values are "this project's own idealisations", rounded typical values for each bond type, taken from no program's templates or table. The record names Allen et al., J. Chem. Soc., Perkin Trans. 2, 1987, S1-S19 as the table to check them against and says they "have not yet been compared with it, which is the chemist's review".
- Why it matters: the fragment is the starting geometry for a clean-up and a quantum-chemical optimisation, so a poor value costs optimiser steps and can bias the conformer the optimiser finds.
- Question: Please compare each value with Allen et al. 1987 and mark any that are off. In particular, are a 120° C-O-H angle in the carboxylic acid and a tetrahedral amino nitrogen reasonable starting points?
- Answer:

### C2. Placement of new atoms and attached groups: bond length and angle

- Now: `add <element>, <atom>` places a new atom at the sum of the two covalent radii from its anchor, pointing away from the anchor's other bonds. With one existing bond the new atom goes at the tetrahedral angle (109.4712206°), in the plane that puts it trans to a second neighbour so that chains zigzag. With no bond it goes along +x, and with several bonds it points opposite their sum. `fragment` uses the same radius-sum rule for the bond to the attached group, whatever the bond order or hybridisation. An element with no radius entry falls back to 0.75 Å.
- Set in: `src/qchem_workbench/editor/edits.py` (`bonded_position` and `TETRAHEDRAL`); `src/qchem_workbench/editor/fragments.py` (`attach_fragment`); `docs/decisions.md:715-717`.
- Source recorded: the sum of covalent radii (see C3) and the ideal sp3 angle of valence-shell electron-pair repulsion theory. The record says that "the rule is this project's own and no program's code was used", and marks it provisional.
- Why it matters: the rule sets the starting bond lengths and angles of every drawn or attached atom, and sp2 and sp carbons also receive the sp3 angle and a single-bond radius sum.
- Question: Is a radius-sum bond length with a tetrahedral angle an acceptable starting rule before the clean-up, or should the new bond length and angle depend on the element's hybridisation or the bond order drawn?
- Answer:

### C3. Covalent radii and the 0.75 Å fallback

- Now: the editor holds one covalent radius per element from H to Rn (for example H 0.32, C 0.75, N 0.71, O 0.63 and Br 1.14 Å) and uses it for bond perception (C4) and for placing atoms (C2). The radii are the single-bond radii of Pyykkö and Atsumi, taken from the Blue Obelisk Data Repository.
- Set in: `src/qchem_workbench/editor/elements.py` (`COVALENT_RADIUS`); `src/qchem_workbench/editor/edits.py` (`bonded_position`); `src/qchem_workbench/editor/fragments.py` (`attach_fragment`).
- Source recorded: Pyykkö and Atsumi, Chem. Eur. J. 2009, 15, 186 (single-bond radii), through the Blue Obelisk Data Repository `elements.xml` at commit `abff999b6bc6a893252eed7df0fae52ddfeed9dd` (`docs/decisions.md:692`). The project copied the values from the repository and has not checked them against the paper. The 0.75 Å fallback has no source recorded.
- Why it matters: every perceived bond and every placed atom depends on these radii.
- Question: Are single-bond radii the right basis for both perceiving bonds and placing atoms? Please spot-check the radii of the elements you use most.
- Answer:

### C4. Bond perception: 0.45 Å tolerance and 0.4 Å minimum

- Now: a single bond joins two atoms that are more than 0.4 Å apart and closer than the sum of their covalent radii plus 0.45 Å. The rule creates only single bonds, and the researcher changes orders by hand. It does no valence-based pruning, so overlapping atoms can show extra bonds until the researcher fixes them.
- Set in: `src/qchem_workbench/editor/structure.py` (`BOND_TOLERANCE_ANGSTROM`, `MIN_BOND_ANGSTROM` and `perceive_bonds`); `docs/decisions.md:711-713`.
- Source recorded: the rule in Open Babel's `ConnectTheDots` (`src/mol.cpp`, read 2026-11-24: `cutoff = SQUARE(rad[j] + rad[k] + 0.45)` and `if (d2 < 0.16)`). The project took only the rule, used its own radii, and marks it provisional.
- Why it matters: the perceived bonds feed formal-charge assignment (C5), the RDKit checks (C6), the force-field clean-up (C7) and hydrogen placement (C8), so a wrong bond gives a wrong chemistry report.
- Question: Is 0.45 Å a sound tolerance with these radii for organic molecules, including strained rings, hydrogen-bonded contacts and long bonds in the heavier main-group elements? Should the rule prune bonds that exceed an atom's valence?
- Answer:

### C5. Formal-charge assignment from bonds and total charge

- Now: an editor structure stores bonds and a total charge, while RDKit needs a charge on each atom. The rule gives +1 to an N, P, O or S atom with one bond more than its lowest usual valence, and -1 to a B atom with four bonds. Any remaining structure charge goes, one unit at a time, to atoms with one bond fewer than their lowest usual valence: negative charges to O, then S, N and C, and positive charges to C. The valences are RDKit's periodic-table valence lists, and the chemistry check (C6) reports a structure the rule cannot explain.
- Set in: `src/qchem_workbench/chem/rdmol.py` (`_ONIUM`, `_NEGATIVE_ORDER` and `formal_charges`); `docs/decisions.md:852`.
- Source recorded: no source recorded. The decision record calls the rule provisional "until the chemist collaborator reviews it" and gives as examples ammonium, hydronium, a nitro nitrogen, tetrafluoroborate, hydroxide, carboxylate, a nitro oxygen and a carbocation.
- Why it matters: the assigned charges decide which valences RDKit accepts, which force-field types the clean-up uses and where `addh` puts hydrogens.
- Question: Does the rule give the right formal charges for the charged and zwitterionic organic species researchers are likely to draw (for example sulfoxides, phosphates, quaternary ammoniums, nitro groups and carbanions)? Which cases need a different rule?
- Answer:

### C6. Chemistry checks shown after every edit

- Now: after every command the service reports, for each structure, RDKit's `DetectChemistryProblems` findings (such as an atom with more bonds than its valence allows), atoms with unpaired electrons that the multiplicity does not account for, and a structure charge that the atoms' charges do not add up to. The editor shows these findings but never refuses an edit because of them, and it allows hypervalent atoms, such as a fragment attached to a saturated atom.
- Set in: `src/qchem_workbench/chem/editing.py` (`chemistry_problems` and `_find_problems`); `docs/decisions.md:855` and `:842`.
- Source recorded: none beyond RDKit's own detector. The decision record marks the rules provisional until the chemist reviews them.
- Why it matters: these checks are the only guard against an invalid structure before a job is submitted, and they decide what the editor calls a problem.
- Question: Do these checks flag the problems that matter for organic molecules, and do they miss any common error (for example wrong aromaticity, impossible stereo, or an unrealistic charge separation)?
- Answer:

### C7. Force-field clean-up: MMFF94 or UFF, 2000 steps

- Now: `clean` minimises with MMFF94 when RDKit has parameters for every atom and with UFF otherwise, for at most 2000 steps, holding fixed any atoms the researcher names. It refuses a structure of more than 500 atoms (see C10). Structure preparation (C9) makes the same choice and does not check the minimiser's status, because the quantum-chemical optimisation refines the geometry afterwards.
- Set in: `src/qchem_workbench/chem/editing.py` (`clean`, `CLEAN_MAX_STEPS` and `CLEAN_MAX_ATOMS`); `src/qchem_workbench/chem/smiles.py` (`molecule_from_smiles`); `src/qchem_workbench/chem/prepare.py` (`FORCE_FIELD_ITERATIONS` and `_from_rdkit`); `docs/decisions.md:625` and `:853`.
- Source recorded: Halgren, J. Comput. Chem. 1996, 17, 490-519 (MMFF94); Rappe et al., J. Am. Chem. Soc. 1992, 114, 10024-10035 (UFF); and PyMOL's `clean`, which also uses MMFF94 (`pymolwiki.org/index.php/Clean`, read 2026-11-25). The 2000-step limit has no source recorded.
- Why it matters: the clean-up gives every drawn molecule its starting geometry, and the optimiser may reach a different conformer from a different start.
- Question: Are MMFF94 with a UFF fallback and a 2000-step limit appropriate for preparing starting geometries of organic molecules, including charged species and heavier main-group elements? Should the workbench warn when it uses UFF?
- Answer:

### C8. Hydrogen placement: `addh` and hydrogens missing from a file

- Now: `addh` lets RDKit fill each atom's usual valence, given the formal charges from C5, and places the new hydrogens from the existing geometry (`Chem.AddHs(mol, addCoords=True)`), all with single bonds. When an imported file with 3D coordinates leaves hydrogens off some heavy atoms, the preparation step adds them the same way and warns the researcher to check the structure.
- Set in: `src/qchem_workbench/chem/editing.py` (`add_hydrogens`); `src/qchem_workbench/chem/prepare.py` (`_from_rdkit`); `docs/decisions.md:854` and `:628`.
- Source recorded: none beyond RDKit's behaviour. The decision record marks the rule provisional.
- Why it matters: the hydrogen positions seed the geometry of every molecule drawn heavy atoms first, and a wrong valence assumption adds the wrong number of hydrogens.
- Question: Is RDKit's default hydrogen placement acceptable as a starting geometry, and are there atom types (for example hypervalent sulfur or phosphorus, or charged centres) where it adds the wrong number of hydrogens?
- Answer:

### C9. 3D structure from a SMILES string or 2D sketch: ETKDGv3, fixed seed, one conformer

- Now: a SMILES string, or a structure whose z coordinates are all below 1e-4 Å (treated as a flat sketch), is embedded in 3D with RDKit's ETKDGv3 and the fixed random seed 20261123, so the same input always gives the same geometry. The workbench keeps the first conformer that embeds, runs no conformer search, and then applies the force-field clean-up (C7). It refuses a structure with an odd electron count or any radical, and refuses a stated charge that contradicts the formal charge in the input.
- Set in: `src/qchem_workbench/chem/prepare.py` (`PREPARATION_DEFAULTS`, `_is_flat` and `_from_rdkit`); `src/qchem_workbench/chem/smiles.py` (`EMBED_SEED`); `docs/decisions.md:620-628`.
- Source recorded: Wang, Witek, Landrum and Riniker, J. Chem. Inf. Model. 2020, 60, 2044-2058 for ETKDGv3. The seed, the single conformer and the flatness threshold are recorded as "workbench choices, provisional" with no further source.
- Why it matters: for a flexible molecule the starting conformer decides which minimum the optimiser finds, and isomer energy rankings depend on it. The preparation text tells researchers that ranking conformers needs a conformer search.
- Question: Is a single seeded ETKDGv3 conformer an acceptable starting geometry for the workbench's four jobs? Should the workbench generate several conformers and optimise the lowest, or warn about flexible molecules (for example by counting rotatable bonds)?
- Answer:

### C10. Size caps on chemistry operations: 500, 300, 3000 and 20,000 atoms

- Now: `clean` and `addh` refuse a structure of more than 500 atoms, the symmetry commands (`pointgroup`, `symmetrize` and `replicate`) refuse more than 300, and structure preparation accepts at most 300 atoms, hydrogens included. The service checks the chemistry of a scene within a budget of 3000 atoms per answer, so a larger structure is checked only while it is the active one. A scene holds at most 20,000 atoms.
- Set in: `src/qchem_workbench/chem/editing.py` (`CLEAN_MAX_ATOMS`); `src/qchem_workbench/chem/symmetry.py` (`MAX_SYMMETRY_ATOMS`); `src/qchem_workbench/chem/prepare.py` (`MAX_ATOMS`); `src/qchem_workbench/api/editor.py` (`CHECK_BUDGET_ATOMS`); `src/qchem_workbench/editor/structure.py` (`MAX_ATOMS`); `docs/decisions.md:694-709`, `:856-857` and `:867`.
- Source recorded: workbench choices based on timings on the development machine (MMFF94 clean-up of water clusters took 0.55 s for 498 atoms, 2.24 s for 999 and 24.0 s for 2,100). They bound the work of one request and have no chemical basis.
- Why it matters: the caps decide which molecules the editor operations accept. The spec's size target is about 50 atoms, far below the caps.
- Question: Do these caps cut off any structure size your users will need for clean-up, hydrogens, symmetry or preparation (for example peptides, active sites of small proteins, or clusters)?
- Answer:

### C11. `symmetrize` with a named group: the tolerance-widening policy

- Now: `symmetrize` without a group symmetrises to the group found within the tolerance. With or without a group, it suggests a larger group to try, for example "already Cs; name a higher group to try, for example symmetrize C2v". The suggestion follows the subgroup relations tabulated by Altmann and Herzig, Point-Group Theory Tables (Clarendon Press, Oxford, 1994), and is omitted for the highest groups (Dnh for n of 4 or more, Oh, Ih and D∞h). With a named group, `symmetrize` tries the given tolerance (0.01 bohr by default), then doubles it, at most 30 times and up to 1 bohr, and stops at the first tolerance at which the structure has that group. It reports the tolerance and the largest atom displacement, and refuses a tolerance outside 1e-6 to 1 bohr.
- Set in: `src/qchem_workbench/chem/symmetry.py` (`MIN_TOLERANCE_BOHR`, `MAX_SYMMETRIZE_TOLERANCE_BOHR`, `MAX_WIDENING_STEPS` and `symmetrize`); `higher_group` in `src/qchem_workbench/editor/builtin/chemistry.py`; `docs/decisions.md:863` and `docs/decisions.md`, "The 3D editor's own gaps".
- Source recorded: "this project's own and provisional until the chemist collaborator reviews it; no program's behaviour was copied". The 1 bohr upper bound is a workbench choice, "about the length of the shortest bonds".
- Why it matters: widening can move atoms by up to the final tolerance to force a requested symmetry onto a structure that lacks it, which silently changes a chemically meaningful geometry.
- Question: Is doubling the tolerance up to 1 bohr a sensible policy, or is 1 bohr too large a distortion to apply silently, so that the editor should ask for confirmation above some displacement? Is the group the editor suggests after a plain `symmetrize` a sensible next try for each group?
- Answer:

### C12. Point-group naming and symmetry number in the editor

- Now: `pointgroup` names the group, in PySCF's spelling, from the operations the symmetry search finds. Two or more C3 axes give T, Td, Th, O, Oh, I or Ih. Otherwise a principal axis of order n with n perpendicular C2 axes gives Dnh, Dnd or Dn by its mirror planes, and without them the group is Cnh, Cnv, S2n or Cn. With no rotation the group is Cs, Ci or C1, and linear structures are D∞h or C∞v. The symmetry number σ is the number of proper rotations. The classifier compares axes and planes with a tolerance of 1e-4, and the runner's thermochemistry uses the same search at the same default tolerance, so both report the same group.
- Set in: `src/qchem_workbench/chem/symmetry.py` (`_classify`); `src/qchem_workbench/runner/symmetry.py` (`point_group_of`); `docs/decisions.md:861` and `:867`.
- Source recorded: the group definitions are described as standard, and the engine test `tests/engine/test_editor_point_groups.py` checks the classifier against PySCF's names inside the engine container. The decision record marks the classifier and the spelling provisional until the chemist reviews them.
- Why it matters: the reported group and σ feed the thermochemistry correction RT ln σ.
- Question: Is the classification rule complete and correct for the molecules you expect (for example D2d against D2h, S4 and the icosahedral groups), and is the number of proper rotations the σ you want in the editor?
- Answer:

### C13. `replicate`: the orientation of each point group

- Now: `replicate <group>, <atoms>` applies the group's operations about the origin to atoms the researcher placed. The principal axis lies along z, a C2 axis of a D group along x, and the vertical mirror of a Cnv group contains x. The cubic groups have their C2 axes along x, y and z, and Td also takes a mirror through the plane perpendicular to (1, -1, 0). The icosahedral groups put a C5 axis along z and a C2 axis along (0, 1, 1.618034). Group names are matched without regard to case. The command refuses rotation orders above 240, groups of more than 240 operations and builds of more than 200,000 bonds.
- Set in: `src/qchem_workbench/chem/symmetry.py` (`generators`, `MAX_ORDER`, `MAX_OPERATIONS` and `MAX_REPLICATE_BONDS`); `docs/decisions.md:865`.
- Source recorded: the conventions "follow the orientations that group-theory textbooks use for the Schoenflies groups (for example Cotton, *Chemical Applications of Group Theory*, 3rd edition, Wiley, 1990)". The record says this was "not re-read for this project, so the chemist is to confirm them", so the citation comes from memory and is unchecked.
- Why it matters: the orientation decides where the images of the researcher's atoms go, so another convention gives another structure for the same input.
- Question: Please check each group's orientation against Cotton or another standard reference you trust, in particular the C2 and σv axes in D, Dnd, Cnv and the cubic and icosahedral groups, and tell us if a different convention is standard.
- Answer:

### C14. `replicate`: merge threshold for coincident images

- Now: an image within 0.001 Å of an atom of the same element is not added. A bond of a replicated atom is copied to its images when the atom at its other end has an image too (for example an atom on the axis).
- Set in: `src/qchem_workbench/chem/symmetry.py` (`_MERGE_ANGSTROM` and `replicate`); `docs/decisions.md:865`.
- Source recorded: "0.001 Å is a workbench choice, far below any bond length and above the rounding of a file written with four decimals". No other source is recorded.
- Why it matters: too large a value merges real neighbouring atoms, and too small a value leaves duplicate atoms where an image coincides with an existing one.
- Question: Is 0.001 Å a suitable merge distance for atoms placed on or near a symmetry element?
- Answer:

## D. Spectra and thermochemistry

### D1. Thermochemistry conditions: 298.15 K and 101325 Pa

- Now: thermochemistry is computed at 298.15 K and 101325 Pa (1 atm) unless the job input sets `temperature_k` or `pressure_pa`. The gas-phase ideal-gas standard state applies, and the interface and exports state the conditions beside each value.
- Set in: `src/qchem_workbench/core/defaults.py` (`DEFAULTS["temperature_k"]` and `DEFAULTS["pressure_pa"]`); `src/qchem_workbench/runner/frequencies.py` (`rrho_thermochemistry`).
- Source recorded: the temperature as "IUPAC standard ambient temperature", and the pressure as "PySCF 2.15.1 default (`hessian.thermo.thermo` pressure, 1 atm)". The writer of this packet notes that IUPAC's standard ambient temperature and pressure pairs 298.15 K with 1 bar (100000 Pa); the project has recorded neither that note nor a decision about it.
- Why it matters: the pressure changes the translational entropy and so the Gibbs energy. The 1 atm and 1 bar standard states differ by RT ln 1.01325, about 0.008 kcal/mol in G at 298.15 K, and published values in another standard state need a conversion.
- Question: Should the default standard-state pressure be 1 atm or 1 bar? Should the workbench add a concentration standard-state correction (for example 1 mol/L) for comparison with solution-phase work?
- Answer:

### D2. Thermochemistry treatment: RRHO with no low-frequency or quasi-harmonic correction

- Now: the workbench passes the harmonic frequencies to PySCF's `thermo.thermo` and reports the zero-point energy, enthalpy, entropy and Gibbs energy of the rigid-rotor harmonic-oscillator (RRHO) model, with the symmetry number from B6. It adds no low-frequency, quasi-harmonic or free-rotor treatment, applies no scale factor to the frequencies in the zero-point energy and thermal terms, and computes thermochemistry only for a minimum (see B5).
- Set in: `src/qchem_workbench/runner/frequencies.py` (`rrho_thermochemistry`); spec section 4, "Chemistry defaults", and spec section 7.
- Source recorded: none for leaving out a low-frequency or quasi-harmonic treatment, and none for using unscaled frequencies in the thermal terms. The project records only that RRHO assumes a stationary minimum.
- Why it matters: low-frequency torsions and soft modes dominate the entropy error of flexible molecules, so the relative free energies of conformers and isomers depend on this choice.
- Question: Should the workbench apply a quasi-harmonic or low-frequency correction by default (which one, with which cut-off), or keep pure RRHO as a documented limit? Should the zero-point energy and thermal terms use scaled frequencies?
- Answer:

### D3. IR frequency scale factor: a published factor as the starting value

- Now: the IR tab starts with the workbench's own fitted factor for the job's method and basis set when the validation suite fitted one on the engine image that computed the result. Otherwise it starts with the first published factor for that method and basis set (see E3), and failing that with 1 (unscaled). Each offered factor is a button with its source, the researcher can type any factor, and the tab says where the factor in use comes from, for example "Scale factor 0.9688, published by Tikhonov et al. 2024 for r2SCAN-3c (provisional)." The job set page offers the same factors and starts with the same one when every molecule in the set was computed at one level of theory, because it draws every spectrum with one factor; a set at several levels starts at 1. The chosen factor is saved with the job and used in the paper download's frequencies. The first workstation run fitted a factor for each method (see E4), but the app does not offer them yet: `report --scale-factors` writes them to `src/qchem_workbench/core/data/frequency_scale_factors.json` only from a run with no failed section, and that run kept one failed tier A0 job.
- Set in: `src/qchem_workbench/core/data/published_scale_factors.toml` (the published factors); `src/qchem_workbench/core/scale_factors.py` (`SCALE_FACTORS_FILE`, the fitted factors); `GET /api/v1/jobs/{job_id}/scale-factors` in `src/qchem_workbench/api/app.py`; `web/app/src/chem/startingFactor.ts`; `web/app/src/results/ScaleFactorChoice.tsx`; `web/app/src/sets/SetSpectra.tsx`; `web/app/src/chem/spectrum.ts` (`DEFAULT_SCALE_FACTOR = 1`, the fallback).
- Source recorded: the published factors' sources (E3), and `docs/decisions.md`, "Scale factors on the IR tab (provisional)". Starting from a published factor, ahead of the workbench's own fit, was decided for the UX pass on 2026-11-28.
- Why it matters: harmonic frequencies from these methods run several per cent above experiment, so the starting factor decides how close a researcher's first view of the spectrum is to the measured one.
- Question: Is it right to start from a published factor fitted with another program (ORCA 5 for all three offered factors) until the workbench offers its own? Should the tab start unscaled instead, or show a stronger warning when the factor comes from another program?
- Answer:

### D4. Spectrum line shape and how measured peaks pair with predicted modes

- Now: the predicted spectrum broadens each mode with a Lorentzian of 10 cm⁻¹ full width at half maximum, with peak heights equal to the computed intensities. The tab says that 10 cm⁻¹ is the workbench's provisional starting value, and the researcher can change it. Measured peaks pair with predicted modes one to one, closest pair first, within 60 cm⁻¹, and only with strong bands, which are scaled real modes between 400 and 4000 cm⁻¹ with at least 5% of the intensity of the strongest band in that range. A peak left unpaired names the nearest real mode within 15 cm⁻¹, marked "weak". The tab presents the pairing as a reading aid and says that the researcher assigns the bands. A peak line may carry an intensity letter (vs, s, m, w, vw or br), which the workbench reads into its own column.
- Set in: `web/app/src/chem/spectrum.ts` (`DEFAULT_FWHM_CM1`, `broadened`, `PAIR_WINDOW_CM1`, `STRONG_FRACTION`, `WEAK_WINDOW_CM1` and `pairPeakIndices`); `src/qchem_workbench/core/spectrum_match.py` (`strong_bands`, `pair_peaks` and `peak_rows`), the service's copy of the same rule.
- Source recorded: `docs/decisions.md`, "Measured peaks saved with each job, paired one to one (provisional)". The 10 cm⁻¹ width, the 60 cm⁻¹ window, the 5% threshold and the 15 cm⁻¹ weak-row window are workbench choices with no literature source. The project lead chose 60 cm⁻¹ so that the job page and the job set's spectrum match (D8) pair the same way.
- Why it matters: the line shape decides how a predicted spectrum looks beside a measured one, and the pairing rule decides which modes a researcher sees as matched.
- Question: Are a 10 cm⁻¹ FWHM Lorentzian, one-to-one pairing within 60 cm⁻¹ and a 5% threshold for strong bands sensible for comparing a computed gas-phase spectrum with a measured IR spectrum? Should the line shape be Gaussian, or the width differ for condensed-phase work?
- Answer:

### D5. IR intensities: method and the integration-grid limit

- Now: IR intensities come from the analytic Hessian's orbital response and the dipole derivatives, on the CPU and the GPU, and both omit the response of the integration grid to nuclear motion. For r2SCAN-3c on water, the analytic atomic polar tensors differ from finite differences by up to 2.2e-3 au at level 3, 8.6e-4 au at level 5 and 2.8e-4 au at level 7, and they match finite differences on a frozen grid to 7e-6 au. At level 5 the water intensities are 77.261, 4.161 and 54.808 km/mol analytically, against 77.232, 4.157 and 54.792 km/mol from finite differences. The workbench computes intensities from its own dipole derivatives because GPU4PySCF 1.9.2 uses ECP-reduced charges as mass indices (oxygen receives carbon's mass in vDZP), which gives wrong frequencies and intensities for any molecule with an ECP. The project reported that bug upstream as pyscf/gpu4pyscf#1074.
- Set in: `src/qchem_workbench/runner/frequencies.py` (`hessian_and_dipole_derivatives`, `_cpu_dipole_derivatives` and `_gpu_dipole_derivatives`); `docs/decisions.md:188-223`; the GPU memory limit of the IR intensities in spec section 9.
- Source recorded: the project's own measurements on the water fixture (`docs/decisions.md:190-215`) and PySCF's meta-GGA grid warning. The tests assert bounds of 1.2e-3 au for r2SCAN-3c at level 5 and 1e-4 au for ωB97X-3c on the GPU at level 3. The project measured only water and a few small cases, and no chemist has judged whether these accuracies are enough to assign experimental spectra.
- Why it matters: researchers use relative intensities to identify functional groups, so an intensity error of a few per cent could change an assignment.
- Question: Are these intensity deviations acceptable for checking a structure by IR, and do you want a larger molecule or a stricter reference checked before the project trusts them?
- Answer:

### D6. Dipole moments are reported about the centre of mass

- Now: the dipole moment is computed in debye about the centre of mass with PySCF's average atomic masses, and the result records `dipole_origin = "centre_of_mass"`. A neutral molecule's dipole does not depend on the origin, but an ion's does.
- Set in: `src/qchem_workbench/runner/engine.py` (`centre_of_mass_bohr` and `scf_properties`); `docs/decisions.md:290-292`.
- Source recorded: the project lead's decision of 2026-11-23, as "the usual reference point for reporting". It is not labelled provisional, and no literature source is recorded.
- Why it matters: a charged species' dipole changes with the origin, and a comparison with literature values needs the same origin.
- Question: Is the centre of mass the right origin for ions, or should the workbench use the centre of charge, or report no dipole for ions?
- Answer:

### D7. Relative energies of isomers and conformers in a job set

- Now: the service compares a job set's energies, and the set page and `qcw sets show` print the same comparison. Energies are compared only within one method and basis set and between structures of one formula and charge, and Gibbs energies and enthalpies only between minima at the same temperature and pressure. The rows are ranked by ΔG when every job with a result has one and otherwise by ΔE, and the researcher can rank by E. The table gives ΔE, ΔE+ZPE, ΔG and ΔH, and Boltzmann populations at the temperature of the calculation, computed from ΔG as exp(−ΔG/RT) / Σ exp(−ΔG/RT) with R = 8.314462618 J/(mol K) and a note that they assume the isomers interconvert and reach equilibrium. Each row carries a minimum check. A lowest structure that is not a minimum is marked "lowest E (not a minimum)" and never "most stable", and a group warns when its jobs used different integration grids or ECPs. Structures of different multiplicity are compared, each row names its spin state, and a warning asks the researcher to check that the method describes each spin state reliably.
- Set in: `src/qchem_workbench/core/isomers.py` (`compare` and `GAS_CONSTANT_J_PER_MOL_K`); `web/app/src/sets/Ranking.tsx`; `web/app/src/api/mock/isomers.ts`, the mock's copy, tested against `tests/fixtures/isomer-comparison.json`.
- Source recorded: `docs/decisions.md`, "Job-set comparison (provisional)"; R from CODATA 2022. The project lead set the ranking rules, the ΔE+ZPE and ΔH columns and the populations for the UX pass, provisional until this review.
- Why it matters: researchers use this table to decide which isomer or tautomer is most stable, and these choices can change the order of close pairs. The comparison leaves out RT ln 2 for a chiral structure whose mirror image is a distinct isomer, the sum over conformers of one molecule (each job is one structure), and any error in the symmetry number of the detected point group (RT ln σ).
- Question: Are the comparison rules (same formula and charge, same level, same conditions) and the ranking by ΔG, falling back to ΔE, the right ones? Should spin-state gaps from the offered DFT methods be shown at all without a stronger caution? Should the populations wait until conformers are summed?
- Answer:

### D8. The spectrum match score for a job set

- Now: the set page and `qcw sets match` rank a job set's molecules by how well each predicted IR spectrum matches a measured one, with a score from 0 to 1. For a measured spectrum, both spectra are put on a 2 cm⁻¹ grid from 400 to 4000 cm⁻¹ over the range the measured trace covers, the predicted one broadened with the chosen line width (D4), and both scaled to 0..1, with a transmittance trace turned over as 1 − T. The score is their cosine similarity. For a peak list, the score is the fraction of measured peaks paired with a strong band (D4's rule, within 60 cm⁻¹), times the fraction of strong bands paired, times exp(−mean |difference| / 30 cm⁻¹). The best match is named only when its score leads the next by 0.10 or more. Every ranking says that it suggests which candidate fits best and does not prove the structure, that peak-list and spectrum-file scores are on different scales, and that unscaled harmonic frequencies lower the score.
- Set in: `src/qchem_workbench/core/spectrum_match.py` (`STRONG_FRACTION`, `BEST_MARGIN` and `match_score`); `POST /api/v1/sets/{set_id}/spectrum-match`; `web/app/src/sets/SetSpectra.tsx`.
- Source recorded: `docs/decisions.md`, "Spectrum match score (provisional)". The cosine score, the 60 and 30 cm⁻¹ and the 0.10 margin are workbench choices with no literature source, picked so that a peak a typical scaled harmonic error away still counts.
- Why it matters: a researcher asking "which isomer did I make?" reads this ranking, and a score that favours the wrong candidate could mislead them despite the caution.
- Question: Are a cosine similarity of broadened spectra, and a precision-times-recall score for peak lists, reasonable aids for choosing between candidate structures? Are the 60 cm⁻¹ window, the 30 cm⁻¹ decay and the 0.10 margin sensible, and should band intensities weigh in the peak-list score?
- Answer:

## E. Reference data and validation settings

These items describe the validation suite in `src/qchem_workbench/validation`, which Plan 6 specified, and its reference extracts in `src/qchem_workbench/validation/data`. Where the first workstation run (`docs/evidence/2026-11-28-validation-workstation`) bears on a setting, the item quotes its result, and the run's README lists every open finding.

### E1. Shimanouchi gas-phase fundamentals (the transcribed values)

- Now: the suite holds a transcription of selected gas-phase vibrational fundamentals for 22 small molecules, from water to cyclopropane: 198 fundamentals, of which 158 enter the scale-factor fit. Examples are water 3657, 1595 and 3756 cm⁻¹; ammonia 3337, 950, 3444 (doubly degenerate) and 1627 (doubly degenerate) cm⁻¹; and carbon dioxide 1333, 667 (doubly degenerate) and 2349 cm⁻¹.
- Set in: `src/qchem_workbench/validation/data/shimanouchi_fundamentals.toml`.
- Source recorded: T. Shimanouchi, Tables of Molecular Vibrational Frequencies, Consolidated Volume I, NSRDS-NBS 39 (National Bureau of Standards, 1972). The values were transcribed by eye on 2026-11-24. On the same date the project checked every row against the rendered page images and found no differences, and the `check-shimanouchi` script found every value in the text layer of its PDF page (`docs/decisions.md`, validation data sources). No chemist has checked the transcription. The run flagged two values for review: carbon dioxide mode 1 is a deperturbed Fermi-resonance value (comment FR), and allene mode 4 is printed as 865 cm⁻¹ in the gas IR column for a b1 mode, which is IR-inactive in D2d. Both are kept as printed and enter the fit for every method.
- Why it matters: these values are the experimental reference for the fitted scale factors and the tier C error statistics.
- Question: Please spot-check the transcribed values for the molecules you know best against the printed tables, and tell us if any value or degeneracy is wrong. Should the carbon dioxide and allene values stay in the fit?
- Answer:

### E2. Which fundamentals enter the fit, and how modes are paired

- Now: the fit uses only fundamentals with accuracy grades A to C (an uncertainty of 6 cm⁻¹ or less), a gas-phase value, and no comment code OC, CF or SF (estimated from an overtone or combination, calculated, or measured in the solid or another state). Computed and experimental modes are paired by frequency order, counting degeneracy, and the report lists every pair in its per-mode tables so that a reader can find a pair that may be wrongly ordered.
- Set in: `src/qchem_workbench/validation/shimanouchi.py` (`INCLUDED_GRADES`, `EXCLUDED_NOTES` and `match_by_order`); the grade bands (A: 0-1, B: 1-3, C: 3-6, D: 6-15, E: 15-30 cm⁻¹) are recorded in the header of `src/qchem_workbench/validation/data/shimanouchi_fundamentals.toml`.
- Source recorded: "Shimanouchi section 3.6 defines the grades; the comments mark values that were not observed directly". The inclusion rule is "a workbench choice, provisional until the chemist collaborator reviews it". The result has no mode symmetry labels, so pairing by order is a documented limit.
- Why it matters: a wrongly paired or poorly measured mode distorts the fitted factor.
- Question: Is the cut-off at grade C sound, and should modes with Fermi resonance (FR) or overlapped bands (OV) be excluded or kept? Is pairing by frequency order acceptable for these small molecules, or do you want symmetry-labelled pairing?
- Answer:

### E3. Published frequency scale factors shown beside the workbench's own

- Now: the validation report shows three published factors, each with the method labelled as its source labels it: r2SCAN-3c 0.9688 (relative 0.982), B3LYP with D3(BJ) in def2-TZVP 0.9671 (relative 0.979), and PBE0 with D3(BJ) in def2-TZVP 0.9591 (relative 0.967). The IR tab offers the same three (D3). The Database v5 B3LYP/def2-TZVP factor (0.959) was removed on 2026-11-28 because its source is unpublished and names no program. The project found no published factor for ωB97X-3c, ωB97X-V/def2-TZVP or HF/def2-TZVP, and the report says so. In the first workstation run, the workbench's fitted factors agree with these three to 0.0018 or better: r2SCAN-3c 0.9670, B3LYP-D3(BJ)/def2-TZVP 0.9665 and PBE0-D3(BJ)/def2-TZVP 0.9595.
- Set in: `src/qchem_workbench/core/data/published_scale_factors.toml`; `docs/decisions.md`, "Scale factors on the IR tab (provisional)".
- Source recorded: D. S. Tikhonov et al., ChemPhysChem 2024, 25, e202400547, Table 1 (fundamentals, fitted against CCCBDB experimental values), computed with ORCA 5. The project read it on 2026-11-24, and the decision record notes that values extracted from the PDF "need checking by eye" (`docs/decisions.md`). No chemist has checked the numbers.
- Differences from the workbench's calculations: ORCA's B3LYP uses VWN5 local correlation and the workbench's b3lyp uses VWN-RPA (VWN3), which is expected to change fundamentals by about 1 cm⁻¹ or less, below the fit's spread (aRMSD 32 cm⁻¹). The source's D4 and D3BJ rows (0.9673 and 0.9671) show that the dispersion model does not matter at this level. The paper does not state its integration grids, RI approximations (RI-J or RIJCOSX), convergence settings, or whether its Hessians were analytic or numerical. The workbench computes B3LYP and PBE0 with exact Coulomb and exchange (no RI) on PySCF's grids, and r2SCAN-3c with RI-J as its definition requires.
- Why it matters: researchers multiply computed frequencies by these factors to compare with experiment.
- Question: Please check each factor against its source table and confirm that its method and basis label matches what the workbench computes (for example whether a factor for "D3BJ" refers to the same dispersion model as the workbench's). Are any of these factors unsuitable to recommend?
- Answer:

### E4. How the workbench fits its own scale factor

- Now: the fit uses a least-squares factor s = Σων / Σω² over the fundamentals from E2, and a relative factor that minimises the squared relative error (Tikhonov et al. 2024, equation 5). Each distinct fundamental counts once, and only minima enter the fit. The start geometries are CCCBDB's experimental Cartesian coordinates, or the SMILES embedding for methylamine and acetaldehyde, which have none. In the first workstation run, ωB97X-3c/vDZP gave 0.9374 (relative 0.9465) over 158 fundamentals, with an RMS of 34.7 cm⁻¹ after scaling. That is the lowest factor of the DFT methods, and its unscaled MAD of 112.2 cm⁻¹ is almost twice that of the other DFT methods (59.1 to 78.6 cm⁻¹); no published ωB97X-3c factor was found to compare it with.
- Set in: `src/qchem_workbench/validation/stats.py` (`fit_scale_factor`); `src/qchem_workbench/validation/tier_c.py` (`_start`, the start geometries).
- Source recorded: Scott and Radom, J. Phys. Chem. 1996, 100, 16502 and Tikhonov et al., ChemPhysChem 2024, 25, e202400547. The report marks every fitted factor provisional until the chemist reviews it.
- Why it matters: the fitted factor becomes the workbench's recommended factor for each method.
- Question: Is this the right way to derive a scale factor, including fitting fundamentals only and starting from experimental geometries, and is a fit over 22 small molecules enough to publish a factor for each method? Is the low ωB97X-3c factor plausible for that method, or a sign of a problem?
- Answer:

### E5. CCCBDB structure and dipole conventions

- Now: a CCCBDB geometry whose comment says `re` or `equilibrium` counts as an equilibrium structure, `r0`, `rz`, `rg` and `ra` count as vibrationally averaged, `rs` and `rm` are listed separately, and any other comment counts as not stated. For dipole moments the suite uses the first configuration of the ground state, and it lists nonpolar molecules but leaves them out of the statistics, because a zero by symmetry says nothing about method error.
- Set in: `src/qchem_workbench/validation/cccbdb.py` (`parse_properties_page` and `structure_type`); `src/qchem_workbench/validation/tier_c.py` (the nonpolar molecules).
- Source recorded: the spec asks for the equilibrium-versus-averaged distinction (section 6, tier C), and CCCBDB states it in a comment column. The mapping of comment codes to categories is a workbench choice with no further source.
- Why it matters: comparing a computed equilibrium geometry with a vibrationally averaged experimental one inflates the apparent error.
- Question: Is this classification of CCCBDB structure types right, and is the first configuration of the ground state the correct experimental dipole to compare with?
- Answer:

### E6. Validation tolerances

- Now: tier A0 requires CPU and GPU to agree to 1e-6 hartree in energy, 1e-5 hartree/bohr in gradient and 0.5 cm⁻¹ in frequency. It requires Hartree-Fock energies to match Psi4 reference values to 1e-6 hartree after the nuclear repulsion matches to 1e-8 hartree, and DFT energies to match Psi4 to 5e-5 hartree. Tier A1 requires per-reaction agreement with published GMTKN55 results to 0.10 kcal/mol, and each subset's mean absolute deviation within 0.02 kcal/mol. Tier B has no pass or fail threshold. The engine tests that decide whether a method runs on the GPU use their own bounds: 0.5 cm⁻¹, 0.5 km/mol and 1e-6 hartree/bohr in the residual gradient. In the first workstation run, 7 of the 40 tier A0 frequency comparisons exceed 0.5 cm⁻¹, each figure being the largest difference over a molecule's modes. For B3LYP-D3(BJ) they are acetylene 1.150, formaldehyde 0.566 and formic acid 0.554 cm⁻¹; for PBE0-D3(BJ), hydrogen cyanide 0.504 and formic acid 0.992 cm⁻¹; and for ωB97X-3c, acetylene 0.556 and ethylene 1.074 cm⁻¹, the last in the mode near 3176 cm⁻¹. Hartree-Fock frequencies agree to 0.009 cm⁻¹, and in the same jobs energies agree to 3.1e-11 hartree or better and gradients to 4.7e-6 hartree/bohr or better.
- Set in: spec section 6, "Validation tiers"; `src/qchem_workbench/validation/tier_a0.py` (`TOLERANCES`); `src/qchem_workbench/validation/tier_gmtkn.py` (`A1_REACTION_TOLERANCE_KCAL` and `A1_MAD_TOLERANCE_KCAL`); `docs/decisions.md`.
- Source recorded: the DFT tolerance is "based on GPU4PySCF's own published comparison with Psi4", which found differences of 1e-7 to 2.2e-5 hartree. The spec marks all of them "provisional until a pilot run and a chemist's review".
- Why it matters: the tolerances decide what counts as agreement with a reference, and so what the project may claim about its results.
- Question: Are these tolerances appropriate for cross-engine agreement and for reproducing published DFT relative energies, and are the A1 limits too tight or too loose? Given the run's results, is 0.5 cm⁻¹ the right CPU-to-GPU frequency tolerance for the DFT methods, or should it be looser?
- Answer:

### E7. Choice of reference sets and functionals for tiers A1 and B

- Now: tier A1 compares r2SCAN-3c on six GMTKN55 subsets (ISO34, TAUT15, ACONF, SCONF, BUT14DIOL and Amino20x4), and PBE0-D3(BJ)/def2-QZVP on ACONF, with the published results pages. A reaction's published value is the subset's `.res` reference plus the page's deviation, because the pages measure their deviations from the `.res` values; the ACONF r2SCAN-3c page's "Ref." column holds r2SCAN-3c's own results rounded to 0.01 kcal/mol, and the suite does not use it. One cell, Amino20x4 reaction 1 (ALA_xag to ALA_xac) on the r2SCAN-3c page, shows a deviation of −0.92 kcal/mol that the page's own MD, MAD and RMSD rows contradict. It is recorded as a page erratum and left out of the per-reaction comparison, but stays in tier B and in the MAD; the workbench's deviation for that reaction is −0.013 kcal/mol. Tier B reports every offered method's deviation on those subsets (about 225 reactions), with def2-TZVP for the non-composite methods. The workstation profile leaves Amino20x4 out for the four def2-TZVP methods and runs PBE0-D3(BJ)/def2-QZVP on ACONF only, and the full profile runs both on every subset. The A0 set is ten small molecules and the Psi4 HF and DFT test cases listed in `data/a0.toml`. In the first workstation run all seven A1 comparisons pass.
- Set in: `src/qchem_workbench/validation/profiles.py` (`SMALL_SUBSETS`, `ALL_SUBSETS` and the profiles); `src/qchem_workbench/validation/data/a0.toml`; `src/qchem_workbench/validation/data/gmtkn55_page_errata.toml`; spec section 6, "Validation tiers".
- Source recorded: GMTKN55 (Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184) and the Psi4 test suite. On the ACONF r2SCAN-3c results page, the page's "Ref." minus the `.res` value equals the page's deviation on all 15 rows (reaction 15: 5.13 − 4.925 = 0.205 against 0.21), which shows that the column holds r2SCAN-3c's results. `docs/decisions.md`, "Validation reference data", gives the arithmetic for this and for the Amino20x4 erratum. The selection is a workbench choice, provisional until the chemist reviews it.
- Why it matters: the subsets decide what the project can say about relative-energy accuracy for isomers, tautomers and conformers.
- Question: Are these subsets the right ones for the workbench's isomer-ranking job, and is anything important missing (for example barrier-free reaction energies, noncovalent interactions or halogen-containing molecules)? Is it right to treat the Amino20x4 reaction 1 cell as a transcription error on the page, given that the r2SCAN-3c supporting information could not be checked?
- Answer:

### E8. Energy unit conversions (CODATA edition)

- Now: the interface converts hartree to kJ/mol with 2625.499639479 and to eV with 27.211386245981, the CODATA 2022 values, and to kcal/mol with the thermochemical calorie of exactly 4.184 J. The validation suite takes the same values from `core/units.py`, and a test compares that file with `units.ts`. Plan 6 had proposed the CODATA 2018 value, 627.5094740630558 kcal/mol per hartree.
- Set in: `web/app/src/chem/units.ts` (`HARTREE_TO_KJ_PER_MOL`, `HARTREE_TO_KCAL_PER_MOL` and `HARTREE_TO_EV`); `src/qchem_workbench/core/units.py` (the same constants and `KCAL_TO_KJ`).
- Source recorded: CODATA 2022 (NIST) for both the interface and the validation suite. The difference from CODATA 2018 is far below chemical significance.
- Why it matters: the difference changes no chemical conclusion. It matters only so that the app and the validation report use one stated edition.
- Question: Which CODATA edition and which calorie (thermochemical 4.184 J) should the project standardise on?
- Answer:
