# Design: UV-Vis spectra, NMR chemical shifts and transition-state searches

Status: **drafted for the project lead's approval, 2026-11-28.** This document designs three features for version 1.0 of Quachem Workbench. It contains no implementation code. Each feature becomes its own implementation plan, in this order: UV-Vis spectra, then NMR chemical shifts, then transition-state searches. Every chemistry default in this document is provisional until the chemist collaborator reviews it, and each one records its source.

## Summary

- **UV-Vis spectra.** The workbench computes vertical excitation energies and oscillator strengths with linear-response TDDFT at a ground-state structure, broadens them into a spectrum, and overlays a measured spectrum or a list of measured band maxima. The provisional default is full TDDFT with CAM-B3LYP/def2-TZVP for 10 singlet states, at the structure from the ground-state method. Both engines provide TDDFT and the Tamm-Dancoff approximation (TDA). In an engine probe on 2026-11-27, every planned functional ran on both devices, and GPU and CPU excitation energies agreed to better than 1e-5 eV wherever both solvers returned the same states. Results are gas-phase values in version 1.0, because solvent models are planned for version 1.1 (spec section 5). Both engines already contain non-equilibrium PCM for TDDFT, so the project lead can choose to bring solvent forward for this feature.
- **NMR chemical shifts.** The workbench computes GIAO shielding tensors with pyscf-properties on the CPU, or with GPU4PySCF on the GPU for global hybrids, and converts them to 1H and 13C shifts. Until the validation suite has fitted the workbench's own linear regression for the default level, the shift is taken against tetramethylsilane (TMS) computed at the same level. The provisional default is B3LYP/pcSseg-2 at the r2SCAN-3c structure. The probe showed that neither engine has a meta-GGA shielding code, that GPU4PySCF has no range-separated one, and that ωB97X-3c gives an unusable absolute carbon shielding, because its vDZP basis replaces the carbon core with an effective core potential. The workbench therefore refuses those methods for NMR.
- **Transition-state searches.** The workbench searches for a first-order saddle point with geomeTRIC 1.1.1 (`transition=True`) from an analytic Hessian at the starting structure. It confirms exactly one imaginary frequency with its own frequency code, and it follows the intrinsic reaction coordinate (IRC) in both directions with geomeTRIC's IRC method. It then optimises both ends and compares them with the reactant and product. The probe found the HF/def2-SVP transition state of HCN to HNC in 6 gradient evaluations. geomeTRIC's IRC fails through PySCF's engine unless the runner builds the molecule's topology first; with that step it ran both directions in 63 evaluations. Barrier heights (ΔE‡, ΔH‡ and ΔG‡) come from a reaction job set.
- **Validation.** Each feature gets the same tiers as the existing suite: CPU-against-GPU agreement (A0), reproduction of published numbers at the same level (A1), method error against high-level theory (B) and, where gas-phase data allow, comparison with experiment (C). The reference sets are QUEST and the TDDFT benchmark of Sarkar et al. for UV-Vis; Teale et al. and DELTA50 for NMR; and the closed-shell barrier subsets of GMTKN55 for transition states.

## 1. Scope and shared design

### 1.1 What version 1.0 adds

Spec section 5 left excited states, UV-Vis spectra, transition states and reaction barriers out of version 1, because none of the four original jobs needed them and each needs its own validation. This design adds three jobs to section 2's list:

5. **Check a structure by UV-Vis.** A chemist computes the absorption spectrum of a candidate structure and compares it with the band maxima or the spectrum they measured.
6. **Check a structure by NMR.** A chemist computes the 1H and 13C shifts of one or more candidate structures and compares them with their measured shifts, to choose between isomers or to check an assignment.
7. **Find a transition state and its barrier.** A chemist builds a guess for a transition state, finds the saddle point, confirms that it connects the intended reactant and product, and gets the barrier height in kJ/mol.

The existing limits stay: closed-shell molecules, the elements of `core/elements.py`, and gas-phase results. Open-shell transition states (for example most hydrogen-abstraction reactions) and excited-state geometry optimisation stay outside version 1.0.

### 1.2 A property step after the geometry task

UV-Vis and NMR both compute a property at a fixed structure, usually with a different method from the one that optimised it. Published practice works the same way: for example, a methods section reads "TDDFT CAM-B3LYP/def2-TZVP at r2SCAN-3c geometries". The design therefore adds **property steps** to the existing tasks.

- The `[calculation]` table keeps its meaning: `task`, `method` and `basis` describe the ground-state calculation (single point, optimisation, frequencies or opt+freq).
- A `[calculation.uv_vis]` or `[calculation.nmr]` sub-table adds a property step with its own `method` and `basis`. The runner runs it at the final structure of the task: the input structure for `single-point` and `freq`, and the optimised structure for `opt` and `opt-freq`.
- A job may hold both property steps. Each runs its own SCF with its own method, because a property method rarely matches the geometry method.
- When the task includes frequencies and the structure is not a minimum, the property result is still written, and it carries the same "not a minimum" warning as the frequencies. A spectrum of a saddle point is rarely what the researcher wants.

Transition-state searches change the optimiser and its checks, so they get a new task, `ts` (section 4).

The resolver (`core/calculation.py`) resolves each sub-table the way it resolves `[calculation]`: every unset key gets a default with its source and its provisional flag, and the provenance records the result. `MethodSpec` gains capability fields that say which property steps each method supports on which device (sections 2.6, 3.7 and 4.7), with the evidence for each, in the same form as the existing `gpu_enabled` and `cpu_gradients` fields.

### 1.3 Methods available for property steps

The property steps use the methods table in `core/methods.py`, with one addition. CAM-B3LYP (Yanai, Tew and Handy, Chem. Phys. Lett. 2004, 393, 51) enters the table as a method for property steps only. The project has not validated it for geometries and frequencies, so a ground-state task refuses it. Empirical dispersion terms (D3, D4) add an energy and gradient that depend only on the nuclear positions, so they do not change excitation energies or shieldings. A property step therefore uses the base functional, and the methods paragraph names it without the dispersion suffix. For example, "B3LYP-D3(BJ)" in `[calculation.nmr]` resolves to B3LYP, and the provenance records that resolution.

### 1.4 Command line and API

- `qcw run` and `qcw jobs submit` read the new sub-tables and the `ts` task from the job file. No new commands are needed for submission.
- `qcw results show --json` gains the new result fields (section 1.5), and the published result schema gets a new version.
- `qcw results spectrum <job> --kind uv-vis|nmr --format csv|jcamp` exports the broadened UV-Vis curve, or the NMR stick list, with the settings used. The IR spectrum gains the same command.
- `qcw sets barrier <set>` prints a reaction set's barrier table (section 4.6).
- The HTTP API serves the same data under the existing result routes. The interface reads it through the generated TypeScript types, as it does now.
- `qcw methods` lists, for each method, the property steps and tasks it supports on each device, with the reason when one is refused.

### 1.5 Result schema

`Result.schema_version` moves from 1 to 2 (the decision record "Published schemas, and when their versions change" covers this). The new fields are optional, so a version-1 result still validates as version 2.

- `excited_states: ExcitedStates | None` (section 2.4).
- `nmr: NmrShieldings | None` (section 3.4).
- `stationary_point: Literal["minimum", "first-order saddle", "higher-order saddle", "not stationary"] | None`, computed from the frequencies and the residual gradient. The existing `is_minimum` stays.
- `vibrations.normal_modes`: the Cartesian displacement vectors of each mode, so that the viewer can animate the imaginary mode of a transition state and any IR mode. For 30 atoms this is 84 × 90 numbers, which is small.
- `ts_search: TsSearch | None` and `irc: Irc | None` (section 4.5).

The result validator gains these rules. Thermochemistry is reported for a minimum, or for a first-order saddle in a `ts` job, where it leaves out the imaginary mode. A property step records the structure hash it ran on, and that hash must equal the hash of `final_molecule`.

### 1.6 Provenance and the methods paragraph

Each property step adds its fully resolved settings to the provenance under its own key (`settings_uv_vis`, `settings_nmr`), with every applied default and its source. It also records the device and GPU mode it ran on, which can differ from the ground-state task, because the device rules differ per step. The methods paragraph adds one sentence per step, drafted in sections 2.7, 3.8 and 4.8, and the citation list adds the papers named there. Every result keeps the gas-phase label.

### 1.7 What runs on the GPU and the CPU

The rule from spec section 4 holds: the runner enables a step on the GPU only for a method whose GPU-against-CPU engine test passes at the pinned engine versions, and otherwise it runs the step on the CPU and records why. Each feature section lists what the engine source provides and what the probe of 2026-11-27 showed. The probe script, its output and the image ID are in `docs/evidence/2026-11-27-spectroscopy-ts-probe/`.

### 1.8 Time and memory

Each feature section gives estimates for molecules up to about 30 atoms on an 8 GB GPU. They are estimates to measure, not claims. A 30-atom organic molecule with about 15 heavy atoms has roughly 550 basis functions in def2-TZVP. The nearest measurement the project has is caffeine (24 atoms, 494 functions in def2-TZVP): a B3LYP single point took 289 s on the RTX 3070 with synchronous launches and 998 s on the CPU, with under 300 MB of GPU memory (spec section 9). Each implementation plan ends with a benchmark task that measures the times and peak memory on the development machine for a 10-, 20- and 30-atom molecule and records them in the evidence folder and the README.

## 2. UV-Vis spectra

### 2.1 What the engines provide

The findings below come from the engine image at PySCF 2.15.1, GPU4PySCF 1.9.2 and Libxc 7 (`qcw-engine:0.1.0.dev0`).

- **PySCF (CPU).** `pyscf/tdscf/rhf.py` and `rks.py` provide TDA (`mf.TDA()`) and full linear-response TDDFT (`mf.TDDFT()`, which solves the Casida equations) for LDA, GGA, meta-GGA and global and range-separated hybrids. Range separation is handled through `mol.with_range_coulomb(omega)` in `get_ab`. For VV10 nonlocal correlation, `get_ab` raises `NotImplementedError("vv10 nlc not implemented in get_ab()...")`, and `gen_tda_operation` has a `with_nlc` switch. Oscillator strengths are computed in the length gauge by default (`oscillator_strength(gauge='length')`), and a velocity-gauge form is also available. Hartree-Fock offers TDA (CIS) and TDHF, but not `TDDFT`.
- **GPU4PySCF (GPU).** `gpu4pyscf/tdscf/` provides `rhf`, `rks`, `uhf` and `uks` with TDA and TDDFT (`rks.TDA`, `rks.TDDFT`, `rks.CasidaTDDFT`). It reuses PySCF's `oscillator_strength` and `transition_dipole` (`gpu4pyscf/tdscf/rhf.py`, line 493). Its response function includes the VV10 term (`gpu4pyscf/scf/_response_functions.py`, `with_nlc=True`). It also offers analytic TDDFT gradients and derivative couplings, which this design does not use, and the TDDFT-ris approximation (`tdscf/ris.py`), which is a candidate for large molecules in a later version.
- **Solvent.** Both engines attach PCM to TDDFT. GPU4PySCF's `solvent/tdscf/pcm.py` uses non-equilibrium solvation by default for vertical excitations, and PySCF's `solvent/_attach_solvent.py` takes `TDA(equilibrium_solvation=False)` as its default.
- **Probe of 2026-11-27 (formaldehyde, def2-SVP, 5 singlets, CPU).** CAM-B3LYP, PBE0, B3LYP, ωB97X-3c and r2SCAN-3c ran with TDDFT and TDA. The first state (n→π*) came at 3.97 to 4.04 eV for the hybrids and 4.29 eV for r2SCAN-3c. With a residual tolerance of 1e-8, four TDA runs and the r2SCAN-3c TDDFT run reported unconverged roots within PySCF's default iteration limit. The workbench therefore keeps PySCF's own tolerance (section 2.3) and checks the convergence flag of every state. CAM-B3LYP TDDFT took 13.9 s after a 2.4 s SCF.
- **Probe of 2026-11-27 (GPU).** CAM-B3LYP, PBE0, B3LYP and ωB97X-3c TDDFT, the TDA of each, and Hartree-Fock TDA agreed with the CPU to at most 7.2e-6 eV in energy and 8.8e-7 in oscillator strength, with one exception. For ωB97X-3c TDA, the GPU returned a state at 9.26 eV (f = 0.001) that the CPU solver missed, so the two lists of five states differed from the fourth state on. Davidson solvers can miss a root when they request only the states they report, so the workbench computes more states than it reports (section 2.3). r2SCAN-3c is not supported on the GPU ("Only wb97x-3c is supported for now"). At a tolerance of 1e-8 the GPU marked every run as unconverged, and GPU TDA ran to its iteration limit (60 to 100 s against about 7 s for TDDFT).

### 2.2 Method and basis

| Setting | Provisional default | Source and reason |
|---|---|---|
| Method for excitations | CAM-B3LYP | Yanai, Tew and Handy, Chem. Phys. Lett. 2004, 393, 51. Global hybrids such as B3LYP and PBE0 underestimate charge-transfer and Rydberg excitations, because their exchange decays too quickly at long range, and range separation corrects this (Peach, Benfield, Helgaker and Tozer, J. Chem. Phys. 2008, 128, 044118). Experimental chemists often study push-pull dyes and conjugated systems with charge-transfer bands, and they cannot judge in advance whether a band has that character, so the default takes the safer choice. For valence excitations, PBE0 is often closer to experiment, and CAM-B3LYP tends to give higher energies (Jacquemin, Wathelet, Perpète and Adamo, J. Chem. Theory Comput. 2009, 5, 2420). PBE0 and B3LYP are offered with notes that say so. |
| Other options | PBE0, B3LYP, ωB97X-3c, Hartree-Fock (CIS and TDHF, for teaching) | PBE0 and B3LYP are the two most benchmarked global hybrids for excitations (Jacquemin et al. 2009). ωB97X-3c runs TDDFT on both devices in the probe, but its compact vDZP basis has no diffuse functions and the project has found no TDDFT benchmark of it, so its note says it is for screening. r2SCAN-3c is refused: it is a meta-GGA without exact exchange, a class that underestimates excitation energies, and it ran slowest and least reliably in the probe (44 s and unconverged roots against 9 s for PBE0). ωB97X-V is refused, because the CPU code cannot build its VV10 response (`get_ab`), so the CPU-against-GPU test cannot run. |
| Basis set | def2-TZVP | The default basis of the existing methods (spec section 4). It has no diffuse functions, which matters little for the low valence states of a UV-Vis spectrum (roughly 1.5 to 6.5 eV) and a lot for Rydberg states and anions. def2-TZVPD is offered for those, with a note. |
| Structure | The final structure of the ground-state task, usually r2SCAN-3c | The existing default method for geometries. Excitation energies depend on bond-length alternation in conjugated systems, so the chemist should review whether r2SCAN-3c structures suit this use. |

### 2.3 Calculation settings

| Setting | Key | Provisional default | Source and reason |
|---|---|---|---|
| Linear-response approximation | `approximation` | `"tddft"` (full linear response) | Full TDDFT gives oscillator strengths that obey the Thomas-Reiche-Kuhn sum rule in a complete basis, which TDA does not, and spectra are built from oscillator strengths. TDA (Hirata and Head-Gordon, Chem. Phys. Lett. 1999, 314, 291) is offered, because it is more robust near triplet instabilities and gives energies close to TDDFT. |
| Number of states | `states` | 10, computed as 13 | Enough to cover the visible and near-UV range of a medium-sized organic molecule. The result records the highest state's wavelength and warns when it is longer than the short-wavelength edge of the plotted range, because bands beyond the last state are missing from the curve. A `min_wavelength_nm` key lets the researcher ask for states down to a wavelength instead; the runner then raises the state count until the last state lies beyond it, up to a limit of 50. The solver always computes three states more than it reports (provisional, a workbench choice), because the probe showed a Davidson solver missing a root when it asked only for the reported number. |
| Spin of the states | `spin` | `"singlet"` | Spin-allowed absorption comes from singlet states. `"triplet"` and `"both"` are offered for photochemistry. Triplet states have zero oscillator strength without spin-orbit coupling, so the spectrum shows them as marks on the axis without height. |
| Convergence | `conv_tol` | 1e-5 (residual norm) | PySCF 2.15.1 default, `tdscf_rhf_TDA_conv_tol` in `pyscf/tdscf/rhf.py`. A residual of 1e-5 gives excitation energies converged to far better than 1e-4 eV, because the energy error is quadratic in the residual. The probe showed that 1e-8 is often not reached. |
| Iteration limit | `max_cycle` | PySCF 2.15.1 default | Each state's convergence flag is recorded. When any requested state is unconverged, the job fails with `excited_states_not_converged`, keeps the converged states in the failure record, and suggests a higher limit or TDA. |
| Gauge of oscillator strengths | none | length gauge | PySCF 2.15.1 default (`oscillator_strength(gauge='length')`). The chemist question in section 6 asks whether the velocity-gauge values should be shown beside them. |
| Grid level | `grid_level` | the ground-state default (3) | `dft.gen_grid.Grids.level` default in PySCF 2.15.1. |

### 2.4 Results

`ExcitedStates` records, for each state, in order of energy:

- its energy in eV and hartree and its wavelength in nm;
- its oscillator strength (dimensionless), its transition dipole in atomic units and its spin (singlet or triplet);
- its dominant orbital pairs, each with its weight and with orbitals named relative to the HOMO and LUMO (for example "HOMO−1 → LUMO, 0.82"). A pair is listed when its weight is at least 0.1 (provisional, a workbench display choice). The weights are the squared amplitudes, normalised so that the weights of a state sum to 1 for TDA; for TDDFT they are the positive X² − Y² values normalised to sum to 1 (provisional, because X² − Y² terms can be negative and normalising them as they are can give a single pair a weight above 1);
- the overlap diagnostic Λ of Peach et al. (J. Chem. Phys. 2008, 128, 044118), computed on the DFT grid from the orbital pairs and their amplitudes. For a global hybrid, a state with Λ below 0.3 gets a warning that the method underestimates excitations of this character and that CAM-B3LYP is more reliable. Peach et al. proposed that threshold for B3LYP, so the threshold is provisional;
- its convergence flag.

The result also records the settings, the device, the ground-state energy of the property step's SCF, and the structure hash.

### 2.5 Spectrum, axes and comparison with a measured spectrum

- **Broadening.** The interface broadens each state with a Gaussian on the energy axis, with a full width at half maximum of 0.3 eV (provisional, a workbench display choice that the researcher can change). The height is the molar absorption coefficient ε in L mol⁻¹ cm⁻¹, from the standard relation f = 4.319 × 10⁻⁹ ∫ ε dν̃ with ν̃ in cm⁻¹ (for example Hilborn, Am. J. Phys. 1982, 50, 982; the plan checks the constant against that source). Broadening on the energy axis keeps band shapes symmetric in energy, as absorption bands are, and the interface then replots the curve against wavelength point by point.
- **Axes.** Wavelength in nm is the default axis, because measured UV-Vis spectra are reported that way, with a switch to eV and to cm⁻¹. The default window is 190 to 800 nm.
- **Sticks.** Each state is drawn as a stick at its energy with a height proportional to its oscillator strength. A table lists every state, and hovering a stick or a row highlights the other and shows the dominant orbital pairs.
- **Measured data.** The researcher can import a JCAMP-DX UV-Vis file (the existing reader in `web/app/src/chem/jcamp.ts` gains `##XUNITS=NANOMETERS` and absorbance or molar absorptivity units), a two-column CSV of wavelength and absorbance or ε, or a typed list of band maxima with optional ε values. An absorbance trace is scaled to the height of the predicted curve, and the axis label says so. A trace in ε is drawn on the same scale.
- **Matching.** Each measured maximum is paired with the nearest computed state whose oscillator strength is at least 0.01 (provisional), and the table shows the difference in eV and nm.
- **Shift.** A uniform energy shift is offered and labelled as an empirical adjustment. It is zero by default, and the export and the methods paragraph state any shift that was used.
- **Gas-phase label.** The view states that the values are gas-phase vertical excitations, and that solvent effects and vibronic structure, which move measured band maxima, are not modelled (Jacquemin et al. 2009 discuss both effects).

### 2.6 GPU and CPU behaviour

- TDDFT and TDA for B3LYP, PBE0, CAM-B3LYP, ωB97X-3c and Hartree-Fock (CIS and TDHF) are enabled on the GPU for each method whose GPU-against-CPU engine test passes. The probe already showed agreement to 7.2e-6 eV for each of them (section 2.1), so the engine test is expected to pass for all five. The test compares the excitation energies to 1e-4 eV and the oscillator strengths to 1e-4 (provisional, to be tightened after the test has run). Until then, a method's excitation step runs on the CPU, and the provenance says why.
- The SCF of the property step reuses the device rules of the existing methods, so a B3LYP excitation step after an r2SCAN-3c optimisation can run its SCF and TDDFT on the GPU even though the optimisation ran on the CPU.
- Synchronous launches (spec section 9) apply as for any GPU DFT step.

**Time and memory (estimates to measure).** Davidson iterations for 10 states each need a set of Coulomb and exchange builds, so an excitation step costs roughly 2 to 5 SCF times. For a 30-atom molecule in def2-TZVP this suggests 10 to 25 minutes on the RTX 3070 and 30 to 80 minutes on the CPU. The trial vectors are small (60 occupied × 500 virtual orbitals × 40 vectors is about 10 MB), so GPU memory is set by the exchange build and should stay below 2 GB.

### 2.7 Methods paragraph

"Vertical excitation energies and oscillator strengths of the lowest {n} {singlet} states were computed with linear-response time-dependent density functional theory {cite:casida} (or: in the Tamm-Dancoff approximation {cite:tda}) using {CAM-B3LYP {cite:camb3lyp}} in the {def2-TZVP} basis set {cite:def2}, at the structure described above, with PySCF {version} {cite:pyscf} {and GPU4PySCF {version} {cite:gpu4pyscf}}. Oscillator strengths are in the length gauge. Spectra were broadened with Gaussian functions of {0.3} eV full width at half maximum. All values refer to the gas phase."

New citations: Casida, in Recent Advances in Density Functional Methods, Part I, ed. D. P. Chong (World Scientific, 1995), pp. 155–192; Hirata and Head-Gordon 1999; Yanai, Tew and Handy 2004; Peach et al. 2008 when a Λ warning is shown.

### 2.8 Validation

| Tier | Reference | Comparison and provisional tolerance |
|---|---|---|
| A0 | The workbench itself | GPU against CPU for each enabled method on formaldehyde, ethylene, pyridine and three more small molecules in def2-SVP: energies to 1e-4 eV, oscillator strengths to 1e-4. |
| A1 | Sarkar, Boggio-Pasqua, Loos and Jacquemin, J. Chem. Theory Comput. 2021, 17, 1117: TDDFT excitation energies and oscillator strengths with B3LYP, PBE0, CAM-B3LYP, M06-2X and ωB97X-D for the QUEST molecules | Same functional, basis and geometry. Per state: 0.02 eV in energy (published values carry two decimals) and 0.005 in oscillator strength. The plan reads the basis set, the geometries and the program from the paper and its supporting information before transcribing, including which B3LYP variant the program uses, because the variant changes excitation energies (spec section 6). |
| B | QUEST theoretical best estimates (Véril, Scemama, Caffarel, Lipparini, Boggio-Pasqua, Jacquemin and Loos, WIREs Comput. Mol. Sci. 2021, 11, e1517; data in github.com/pfloos/QUESTDB), with the earlier Thiel set for comparison (Schreiber, Silva-Junior, Sauer and Thiel, J. Chem. Phys. 2008, 128, 134110; Silva-Junior, Schreiber, Sauer and Thiel, J. Chem. Phys. 2008, 129, 104103) | Mean signed, mean absolute and root-mean-square deviation for each offered method, split into valence singlet, valence triplet, Rydberg and charge-transfer states, on QUEST's geometries. States of double-excitation character are reported separately, because linear-response TDDFT cannot describe them. No pass or fail; this tier tells users how far to trust each method, as tier B does for energies. Silva-Junior et al. report a B3LYP/TZVP mean absolute deviation of 0.27 eV for singlets and 0.44 eV for triplets against the Thiel best estimates, which sets the expected scale. |
| C | Experimental band maxima in solution, for example the set of Jacquemin et al. 2009 | Deferred until solvent models exist (version 1.1 or earlier; section 6). Comparing gas-phase vertical energies with solution band maxima would mix method error with solvent and vibronic shifts. |

The suite downloads QUEST's data at run time from a pinned commit, with a checksum and a citation in `validation/data/sources.toml`, as it does for GMTKN55.

### 2.9 Tests

- Unit: resolving `[calculation.uv_vis]` (defaults, sources, refusals for r2SCAN-3c and ωB97X-V with their reasons); the result validator for `ExcitedStates`; the methods paragraph with and without a shift; the Gaussian broadening and the ε conversion against hand-computed literal values; the wavelength and energy conversions; the JCAMP-DX UV-Vis reader against recorded files; the matching of measured maxima.
- Engine: TDDFT and TDA energies and oscillator strengths of formaldehyde in def2-SVP against literal values from a direct PySCF call; the failure path for unconverged states; GPU against CPU per method; the Λ diagnostic on a molecule with a known charge-transfer state.
- Invariants: "Every excited-states result records the structure it was computed at, and that structure is the result's final structure." "Every UV-Vis spectrum shown or exported states its broadening width and any energy shift." "A spectrum is never shown for states that did not converge."
- Validation: tiers A0, A1 and B above.
- By eye: the spectrum view, axes, overlay and table.

## 3. NMR chemical shifts

### 3.1 What the engines provide

- **pyscf-properties (CPU).** The pinned commit `4eee5a4` provides `pyscf.prop.nmr` for RHF, RKS, UHF, UKS and Dirac-HF. It uses gauge-including atomic orbitals (GIAO) by default (`gauge_orig = None`) and solves coupled-perturbed equations (`cphf = True`) for hybrid functionals. The RKS code (`prop/nmr/rks.py`) handles LDA and GGA functionals, global hybrids and range-separated hybrids (through `with_range_coulomb(omega)`). For a meta-GGA it raises `NotImplementedError('meta-GGA')`. Its exchange-correlation term has no VV10 branch, so a VV10 functional runs without the VV10 contribution to the GIAO Fock matrix. The GIAO two-electron terms use exact integrals (`int2e_ig1`), whether or not the SCF used density fitting.
- **GPU4PySCF (GPU).** `gpu4pyscf/properties/shielding.py` (`eval_shielding`) computes GIAO shielding for restricted LDA, GGA and global-hybrid functionals. It asserts `omega == 0` with the message "The module of NMR shielding does not support range-separated functional yet" and raises `NotImplementedError` for meta-GGA and VV10. It evaluates the GIAO basis functions and the one-electron magnetic integrals on the host and copies them to the GPU (`eval_gto(... coords.get())`, `mf.mol.intor(...)` for each atom), so part of its time is host time and the GPU speed-up will be smaller than for an SCF.
- **Probe of 2026-11-27 (methane, CPU).** In def2-SVP, the isotropic carbon shielding was 201.29 ppm for HF, 195.56 ppm for B3LYP, 199.17 ppm for PBE0 and 198.55 ppm for CAM-B3LYP, and the hydrogen shielding was 31.35 to 31.60 ppm. r2SCAN-3c failed with "meta-GGA". ωB97X-3c gave 4.60 ppm for carbon: the vDZP basis gives carbon an effective core potential, so the 1s electrons that dominate the diamagnetic shielding are absent. ωB97X-V ran and gave 201.98 ppm for carbon without its VV10 response term. On the GPU, B3LYP and PBE0 agreed with the CPU to 1.8e-4 and 2.2e-4 ppm. CAM-B3LYP, ωB97X-3c and ωB97X-V failed the range-separation assertion, and Hartree-Fock failed because GPU4PySCF's shielding code reads `mf._numint`, which a Hartree-Fock object lacks.

### 3.2 Method, basis and reference

| Setting | Provisional default | Source and reason |
|---|---|---|
| Method for shielding | B3LYP | A global hybrid, so the shielding runs on both engines (section 3.1). B3LYP is the functional most often used for GIAO shifts of organic molecules, so most published scaling factors exist for it, which lets the interface show them beside the workbench's own fit (Lodewyk, Siebert and Tantillo, Chem. Rev. 2012, 112, 1839, whose CHESHIRE repository lists factors for many levels). The DELTA50 benchmark (Cohen et al., Molecules 2023, 28, 2449) found WP04 best for 1H and ωB97X-D best for 13C among 73 functionals, with scaling and in chloroform. The workbench offers PBE0 and CAM-B3LYP as options, and the chemist question in section 6 asks whether a range-separated hybrid should become the 13C default even though it would run on the CPU only. |
| Refused methods | r2SCAN-3c, ωB97X-3c, ωB97X-V | r2SCAN-3c: no meta-GGA shielding code in either engine. ωB97X-3c: its effective core potentials on carbon and heavier atoms remove the core contribution to the shielding (probe: 4.6 ppm for methane carbon). ωB97X-V: neither engine includes the VV10 response. |
| Basis set | pcSseg-2 | Jensen, J. Chem. Theory Comput. 2015, 11, 132: segmented basis sets optimised for nuclear magnetic shielding, with tighter core functions than energy-optimised sets. pcSseg-2 is triple-zeta quality and is listed in basis-set-exchange 0.12 (`basis_coverage.json`). pcSseg-1 is offered for larger molecules and def2-TZVP for comparison. The plan reads the paper before the default is fixed. |
| Gauge | GIAO | The default of both engines, and the standard treatment that makes the shielding independent of the gauge origin (Ditchfield, Mol. Phys. 1974, 27, 789; Wolinski, Hinton and Pulay, J. Am. Chem. Soc. 1990, 112, 8251). |
| Shift from shielding | δ = σ(TMS) − σ, with TMS optimised and computed at the same two levels, until the workbench's own regression exists; then δ = (σ − b)/m with the fitted slope m and intercept b | Referencing to TMS computed at the same level is the definition of the shift scale and needs no fitted data. Linear scaling against experimental shifts removes much of the systematic error (Lodewyk et al. 2012). Published factors apply only to the exact geometry level, shielding level and solvent model they were fitted for, and the project has found no published factors for the workbench's default geometry level (r2SCAN-3c); the plan checks the CHESHIRE listing before relying on that. The validation suite therefore fits the workbench's own slope and intercept for each default level against DELTA50 (section 3.9), as tier C fits the frequency scale factors. The interface shows which conversion was used, and shows published factors only when their levels match. |
| Structure | The final structure of the ground-state task, usually r2SCAN-3c | The existing geometry default. |

### 3.3 Nuclei and equivalent atoms

- The runner computes the full shielding tensor of every atom, because the cost is shared across atoms. The result stores the isotropic value, the tensor and its anisotropy for each atom.
- The interface converts 1H and 13C to shifts. Other nuclei show shieldings only. 15N, 19F and 31P shifts can follow once a reference compound for each (for example nitromethane, CFCl₃ and 85% H₃PO₄) and a validation set exist.
- Chemically equivalent atoms are averaged. The workbench groups atoms by topological symmetry with RDKit's canonical ranking without tie-breaking, and it always averages the three hydrogens of a methyl group, which rotate quickly at room temperature. Topological symmetry also groups diastereotopic hydrogens, which can have different shifts, so the table lets the researcher split any group, and the default grouping is a chemist question (section 6).
- Spin-spin coupling constants are not computed in version 1.0, so the 1H spectrum is a stick spectrum without multiplets. pyscf-properties has a coupling module (`prop/ssc`), which a later version can assess.

### 3.4 Results

`NmrShieldings` records, for each atom, the isotropic shielding in ppm, the 3 × 3 tensor, the anisotropy, and, for 1H and 13C, the shift with the conversion that produced it (TMS at the same level with the TMS job's ID, or the fitted regression with its slope, intercept and source). It also records the settings, the device, the structure hash and the equivalence groups.

The TMS reference is an ordinary job, which the workbench creates on demand at the same geometry and shielding levels and reuses for every later job at those levels. A shift result names the exact TMS result it used.

### 3.5 Conformers

Shifts of flexible molecules depend on the conformer population. Version 1.0 handles this through job sets:

- An **NMR conformer set** is a job set whose jobs are conformers of one molecule at the same levels. The set's view shows each conformer's shifts and the Boltzmann-weighted average. The weights come from the Gibbs energies when every conformer has frequencies and is a minimum, and otherwise from the electronic energies, at 298.15 K (provisional; the same temperature default as thermochemistry). The view states which energies were used.
- The researcher builds the conformers in the 3D editor, with its bond-rotation tool, or imports them. Version 1.0 has no automatic conformer search, which is a documented limit. RDKit can generate conformers (ETKDG with force-field ranking), and section 6 asks the project lead whether to add that to the NMR plan.
- An **NMR candidate set** compares several candidate structures (isomers or diastereomers) against one list of measured shifts, and ranks them by mean absolute error and by the largest error for each nucleus. The DP4 method (Smith and Goodman, J. Am. Chem. Soc. 2010, 132, 12946) and its successor DP4+ give assignment probabilities, but their error distributions were fitted at specific levels of theory, so the workbench does not apply them at its own levels. Section 6 asks whether to fit DP4-style parameters in the validation suite.

### 3.6 Display and comparison with measured shifts

- A stick spectrum on a ppm axis that runs from high to low, as measured spectra do: 1H from 12 to 0 ppm and 13C from 220 to 0 ppm by default. Each stick's height is the number of equivalent atoms it stands for.
- A table of atoms (index, element, equivalence group, shielding, shift), linked to the structure view, where selecting a row highlights the atoms.
- Measured shifts can be typed or pasted as a list, optionally with an atom number for each value, or read from a JCAMP-DX NMR peak table. With atom numbers, each measured shift is compared with its assigned atom. Without them, the computed and measured shifts of each nucleus are sorted and paired in order, a common practice whose limits the view states. The table shows each difference, the mean absolute error and the largest error.
- The view labels the values as gas-phase shieldings and says that measured shifts depend on the solvent.

### 3.7 GPU and CPU behaviour

- GIAO shielding for B3LYP and PBE0 runs on the GPU when the GPU-against-CPU engine test passes. The test compares the isotropic shieldings to 1e-3 ppm (provisional); the probe found 2.2e-4 ppm or less. CAM-B3LYP shielding runs on the CPU only, because GPU4PySCF 1.9.2 asserts that range separation is unsupported, and Hartree-Fock shielding runs on the CPU only, because GPU4PySCF's code fails for a Hartree-Fock object.
- The SCF of the shielding step follows the device rules of its method.

**Time and memory (estimates to measure).** The coupled-perturbed equations have three perturbations (the magnetic field directions), which need roughly 10 to 20 exchange builds, and the one-electron magnetic integrals are computed per atom on the host. For a 30-atom molecule in pcSseg-2 this suggests 1 to 3 SCF times on the CPU. GPU4PySCF's host-side integrals will limit its speed-up, which the benchmark task measures. GPU memory holds the GIAO basis values of one grid block at a time and the perturbed density matrices (3 × 550² values), so it should stay below 2 GB.

### 3.8 Methods paragraph

"NMR shielding tensors were computed with gauge-including atomic orbitals {cite:ditchfield} {cite:wolinski} using {B3LYP} in the {pcSseg-2} basis set {cite:pcsseg}, at the structure described above, with {pyscf-properties at commit 4eee5a4 / GPU4PySCF {version}}. Chemical shifts were obtained {relative to tetramethylsilane computed at the same level / from the linear regression δ = (σ − {b})/{m} fitted by the workbench against the DELTA50 data set {cite:delta50}}. {Shifts were Boltzmann-averaged over {n} conformers using {Gibbs/electronic} energies at {T} K.} All values refer to the gas phase."

### 3.9 Validation

| Tier | Reference | Comparison and provisional tolerance |
|---|---|---|
| A0 | The workbench itself | GPU against CPU for each enabled method on methane, ethylene, benzene, acetone and two more molecules in pcSseg-1: isotropic shieldings to 1e-3 ppm. |
| A1 | Teale, Lutnæs, Helgaker, Tozer and Gauss, J. Chem. Phys. 2013, 138, 024111: DFT shieldings for many functionals on a fixed set of small molecules and geometries | Same functional, basis and geometry where the paper gives them. The tolerance is set after a pilot run, with 0.05 ppm for hydrogen and 0.5 ppm for carbon proposed. The plan reads the paper's basis sets and geometries before transcription. |
| B | The CCSD(T) shieldings of Teale et al. 2013 | Mean signed, mean absolute and root-mean-square deviation of each offered method's absolute shieldings, per nucleus. No pass or fail. |
| C | DELTA50 (Cohen et al., Molecules 2023, 28, 2449): experimental 1H and 13C shifts of 50 rigid organic molecules in CDCl₃, with a separate probe set of 20 compounds | The workbench fits its own slope and intercept for each default geometry and shielding level on the 50 molecules, reports the fit's RMSD and its leave-one-out RMSD, and reports the error on the probe set as an out-of-sample check. DELTA50 reports probe-set RMSDs of 0.07 to 0.19 ppm for 1H and 0.5 to 2.9 ppm for 13C with its best methods, which sets the expected scale. The data are measured in solution and the workbench computes gas-phase values, so the fit absorbs part of the solvent effect, and the report says so. |

### 3.10 Tests

- Unit: resolving `[calculation.nmr]` (defaults, sources, refusals with reasons); the shift conversions with literal values; equivalence grouping on literal molecules (methyl groups, a para-disubstituted benzene, a diastereotopic CH₂); Boltzmann weights with literal energies; the sorted and assigned matching; the result validator.
- Engine: methane and acetone shieldings in def2-SVP against literal values from a direct pyscf-properties call; GPU against CPU per method; the TMS reference job being reused for later jobs at the same levels.
- Invariants: "Every chemical shift records the reference or regression that produced it." "A shift is never computed from a TMS reference at a different level." "Every shift shown or exported is labelled as a gas-phase value."
- Validation: tiers A0, A1, B and C above.
- By eye: the spectrum, the table and the structure highlighting.

## 4. Transition-state searches

### 4.1 What the engines provide

- **geomeTRIC 1.1.1.** `transition=True` searches for a first-order saddle point with a partitioned rational-function step, following the conventions of Bofill (1998) (`geometric/step.py`), and it updates the Hessian with the Murtagh-Sargent-Powell and Bofill scheme (`get_hessian_update_msp`) instead of BFGS. With `transition=True`, the default trust radius is 0.01 Å and the maximum 0.03 Å (`params.py`). geomeTRIC needs a Hessian at the first step (`hessian = 'first'`), which it otherwise builds by finite differences of gradients. PySCF's interface (`pyscf/geomopt/geometric_solver.py`, `_make_hessian`) instead computes the analytic Hessian when it is given `hessian=True` and passes it to geomeTRIC as a file. `irc=True` runs the intrinsic reaction coordinate with the method of Gonzalez and Schlegel (J. Phys. Chem. 1990, 94, 5523; cited in `geometric/optimize.py`), in both directions by default (`irc_direction = 'both'`). It starts along the imaginary mode, stops with an `IRCError` when the starting structure has no imaginary mode or more than one, and switches to an optimisation at each end. geomeTRIC 1.1.1 also contains a nudged elastic band module (`geometric/neb.py`, command `geometric-neb`), and the PySCF interface accepts geomeTRIC constraints, which allow relaxed scans.
- **Probe of 2026-11-27 (HCN to HNC, HF/def2-SVP, CPU).** From a guess with hydrogen closer to carbon, the search converged in 6 gradient evaluations (4 s) in each of the TRIC, delocalised and Cartesian coordinate systems, to the same energy (−92.721401 hartree) and one imaginary frequency of 1199.7i cm⁻¹. From a poorer guess with hydrogen midway between the two atoms, it did not converge in 100 steps and ended with the gradient stuck near 0.016 hartree/bohr. A guess near the saddle point matters, which section 4.2 addresses. geomeTRIC's IRC failed through PySCF's engine at `optimize.py` line 1291 with "AttributeError: 'super' object has no attribute 'molecules'", because the molecule from PySCF's custom engine has no topology built. When the runner builds the topology (`M.build_topology()`) before the IRC starts, the IRC ran in both directions in 63 gradient evaluations (27 s) and ended at HCN (−92.801389 hartree). The plan reports the failure upstream and keeps the topology step, covered by an engine test, until a fixed release passes that test.

### 4.2 How the researcher provides a guess

1. **A structure from the 3D editor.** The researcher builds the guess, for example by setting a forming and a breaking bond to intermediate lengths with the editor's distance command. This is the main route, and it needs no new engine code.
2. **A relaxed scan.** The researcher chooses one or two internal coordinates (a distance, angle or dihedral) and a range. The workbench runs a constrained optimisation at each point with geomeTRIC constraints, shows the energy profile, and offers the highest point as the guess for a `ts` job. Scans are robust and widely understood, and they also serve other uses, such as rotation barriers.
3. **Interpolation between a reactant and a product.** This needs both structures with the same atoms in the same order, which the workbench checks. geomeTRIC 1.1.1's nudged elastic band builds its chain through an engine object, and the plan tests whether PySCF's custom engine can drive it. If the test passes, the climbing image becomes the guess. If it fails, the route waits for an upstream fix and the limit is documented. Ordering the atoms of two separately drawn structures to match is left to the researcher in version 1.0, and the interface shows the atom numbers to help.

### 4.3 The search and its checks

A `ts` job runs these steps:

1. An SCF and an analytic Hessian at the guess. When the Hessian has no negative eigenvalue, the job continues, because geomeTRIC's partitioned step can climb along the lowest mode, but the result states that the guess was not near a saddle point.
2. geomeTRIC with `transition=True`, using the analytic Hessian from step 1, the same convergence thresholds as optimisations (`opt_convergence`) and `opt_max_steps` (default 100). For an optimisation that does not converge, the job fails with `ts_search_not_converged`, keeps the last structure and its trajectory, and suggests a scan or a better guess.
3. A frequency calculation at the final structure with the existing frequency code (analytic Hessian, IR intensities, residual gradient on the same grid). The stationary-point classification follows:
   - **first-order saddle:** exactly one imaginary frequency and a residual gradient below the thresholds. This is the only case presented as a transition state;
   - **higher-order saddle:** more than one imaginary frequency. The result is never presented as a transition state, and it suggests displacing along the second imaginary mode and searching again;
   - **minimum** or **not stationary:** never presented as a transition state, with the same explanation as for frequency jobs.
4. Small spurious imaginary frequencies from grid noise can appear beside the real one. An imaginary frequency below 50i cm⁻¹ (provisional, a workbench choice for the chemist's review) still counts, so the structure is still not a first-order saddle, but the message says that a finer grid may remove it.
5. With `irc = true`, the IRC in both directions from the saddle point, reusing the Hessian from step 3, with the topology step from section 4.1. The runner records every IRC point from the step callback, because PySCF's interface returns only the last structure.
6. A full optimisation of both IRC end points with the job's ground-state method, followed by a bonding comparison. The workbench perceives bonds from distances with the existing bond perception (`docs/decisions.md`, "Bond perception") and compares each end's bond list with the reactant and the product of the reaction set, when the job belongs to one. The result states one of: "connects the reactant and the product", "end points differ from the reactant or product" (naming the bonds that differ), or "not checked".

The interface shows the imaginary mode as an animation in the 3D viewer, because the first check a chemist makes is whether the mode moves the atoms of the reaction. The IRC appears as an energy profile with a slider that steps the structure along the path.

### 4.4 Settings

| Setting | Key | Provisional default | Source and reason |
|---|---|---|---|
| Method and basis | `method`, `basis` | the ground-state defaults (r2SCAN-3c) | The barrier needs the same level for reactant, transition state and product. r2SCAN-3c's GMTKN55 results include the barrier subsets (section 4.9). |
| Grid level | `grid_level` | the method's Hessian grid level for the whole job (level 5 for r2SCAN-3c) | Spec section 4: a meta-GGA Hessian below level 5 may be unreliable (PySCF 2.15.1, `_check_mgga_grids`), and a `ts` job computes Hessians. |
| Initial Hessian | none | analytic, at the guess | PySCF 2.15.1 `_make_hessian`. An analytic Hessian costs about as much as 3N gradients but has no finite-difference noise. |
| Hessian updates | none | geomeTRIC's MSP/Bofill update | geomeTRIC 1.1.1 default for `transition=True`. Recomputing the Hessian every few steps would need geomeTRIC's finite-difference route; the plan measures whether an analytic recomputation after a failed search helps enough to offer it. |
| Trust radius | none | 0.01 Å, maximum 0.03 Å | geomeTRIC 1.1.1 defaults for `transition=True`. |
| Coordinate system | none | TRIC | geomeTRIC 1.1.1 default (Wang and Song, J. Chem. Phys. 2016, 144, 214108). geomeTRIC switches the IRC to delocalised internal coordinates for a single molecule itself (`optimize.py`, line 1291). |
| IRC | `irc` | `true` | Confirming the connection is part of a correct result. The IRC costs roughly 30 to 60 gradients per direction in the probe's scale. A researcher can turn it off. |
| Imaginary-frequency noise threshold | none | 50i cm⁻¹ | Workbench choice, provisional. |

### 4.5 Results

- `stationary_point` (section 1.5) and the frequencies, normal modes, IR intensities and residual gradient of the existing `Vibrations` model.
- `ts_search`: the starting Hessian's negative eigenvalue count, the trajectory (energy and gradient per step, as for optimisations), the convergence flag and the final structure.
- `irc`: the points of each direction (structure, energy, and path length in mass-weighted bohr), the optimised end points with their energies, and the bonding comparison with its verdict.
- Thermochemistry at a first-order saddle, from the existing RRHO code with the imaginary mode left out, as is standard for transition-state theory.

### 4.6 Barrier heights

A **reaction set** is a job set whose jobs carry roles: one or more reactants, one transition state, and optionally one or more products and pre-reaction complexes. Its view shows a table and an energy diagram:

- ΔE‡ (electronic, with zero-point correction when frequencies exist), ΔH‡ and ΔG‡ in kJ/mol (kcal/mol as an option), each forward and reverse when products are given, and the reaction energies.
- For a bimolecular step, the gas-phase standard state of 1 atm changes the result by RT ln(24.46) per unit change in molecularity (7.9 kJ/mol at 298.15 K, from the molar volume of an ideal gas at 1 atm) when compared with a 1 mol/L standard state. The view states the standard state and offers the 1 mol/L value. The default (1 atm, consistent with the existing thermochemistry) is provisional.
- An Eyring rate constant k = (k_B T/h) exp(−ΔG‡/RT) and the corresponding half-life of a first-order step (Eyring, J. Chem. Phys. 1935, 3, 107), with a transmission coefficient of 1 and an optional Wigner tunnelling correction (Wigner, Z. Phys. Chem. B 1932, 19, 203). The view states that tunnelling and recrossing are otherwise neglected.
- The set refuses to compute a barrier from jobs at different methods, basis sets or grid levels, or from a transition state that is not a first-order saddle, and it says which job is the cause.

### 4.7 GPU and CPU behaviour

The search uses gradients and Hessians, so it follows the existing rules exactly: r2SCAN-3c runs on the CPU, the other methods run on the GPU where the GPU-against-CPU tests pass, and ωB97X-V needs a GPU. No new GPU capability is needed. The GPU dipole-derivative memory limit of spec section 9 applies to the frequency step.

**Time and memory (estimates to measure).** A search from a reasonable guess takes about as many gradients as an optimisation (10 to 50), plus two Hessians (at the guess and at the saddle point) and, with the IRC, roughly 30 to 60 gradients per direction plus two end-point optimisations. For a 30-atom molecule with r2SCAN-3c on the CPU, where an opt+freq job takes on the order of hours, a full `ts` job with IRC is expected to take about 2 to 4 times as long. GPU memory is set by the Hessian, as for frequency jobs.

### 4.8 Methods paragraph

"The transition state was located with geomeTRIC {version} {cite:geometric} using a partitioned rational-function optimisation {cite:bofill} started from an analytic Hessian, and was characterised by a single imaginary frequency of {ν}i cm⁻¹. {The intrinsic reaction coordinate was followed in both directions {cite:gonzalez-schlegel}, and its end points were optimised and found to correspond to the reactant and product.} Gibbs energies were computed in the rigid-rotor harmonic-oscillator approximation at {T} K and {p}, omitting the imaginary mode at the transition state. {Rate constants were estimated from transition-state theory {cite:eyring}.} All values refer to the gas phase."

The paragraph states only what the result contains: without an IRC it says the connection was not checked.

### 4.9 Validation

| Tier | Reference | Comparison and provisional tolerance |
|---|---|---|
| A1 | GMTKN55 barrier subsets at their published geometries: BHPERI, BHROT27, INV24, PX13, WCPT18, and the reactions of BH76 and BHDIV10 whose every species is closed-shell according to the subsets' `CHARGE_MULTIPLICITY` files (for example the HCN/HNC and SN2 reactions of BH76). Published per-reaction results for r2SCAN-3c and PBE0 from the GMTKN55 results pages. | 0.10 kcal/mol per reaction and 0.02 kcal/mol in each subset's mean absolute deviation, the existing tier A1 rule. The archives download over HTTP with recorded checksums, as for the existing subsets (all seven answered on 2026-11-27). The primary references of each subset are cited from the GMTKN55 paper (Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184). |
| B | The same subsets' reference barriers (high-level theory) | Mean signed, mean absolute and root-mean-square deviation per method. No pass or fail. |
| Search | The same subsets' transition-state structures | From each reference saddle point displaced by a fixed, recorded distortion, the search must converge, find exactly one imaginary frequency, and, with the IRC, connect structures whose bonding matches the subset's reactant and product. The report gives the success rate per subset and the barrier at the workbench's own saddle point. Tolerances are set after a pilot run. |
| C | none | Experimental activation energies include tunnelling, solvent and kinetic-model effects, so the barrier tiers compare with high-level theory, as GMTKN55 does. |

### 4.10 Tests

- Unit: the stationary-point classification with literal frequency lists and gradients; the reaction set's barrier arithmetic, standard-state correction, Eyring constant and Wigner correction against hand-computed values; the refusal of mixed levels; the bonding comparison on literal structures; the result validator for thermochemistry at a saddle point.
- Engine: the HCN to HNC transition state with HF/def2-SVP from the probe's guess, against literal energy and frequency values; the IRC with the topology step reaching both HCN and HNC; the IRC failing without the topology step at the pinned geomeTRIC version, so the test notices when an upstream fix arrives; a relaxed scan along a bond.
- Invariants: "A structure is presented as a transition state only when it has exactly one imaginary frequency and a stationary residual gradient." "A barrier is computed only from jobs at the same method, basis set and grid level." "Thermochemistry at a transition state leaves out the imaginary mode." "A transition state is described as connecting a reactant and a product only after an IRC and an end-point comparison have shown it."
- Validation: tiers A1, B and the search tier above.
- By eye: the mode animation, the IRC profile and slider, and the reaction diagram.

## 5. Changes to the specification

When the project lead approves this design, `docs/spec.md` changes as follows:

- Section 2 adds jobs 5, 6 and 7 (section 1.1).
- Section 4's data model adds property steps, reaction sets, NMR conformer and candidate sets, and the new result fields.
- Section 4's chemistry defaults table adds the provisional defaults of sections 2.2, 2.3, 3.2 and 4.4, each with its source.
- Section 5 moves excited states, UV-Vis spectra, transition states and reaction barriers into scope for closed-shell molecules.
- Section 6 adds the validation tiers of sections 2.8, 3.9 and 4.9.
- Section 7's invariants add those of sections 2.9, 3.10 and 4.10, and two existing invariants change wording: "An optimisation that ends with imaginary frequencies is never presented as a minimum" stays, and "Thermochemistry is reported only for a result that is a minimum" becomes "Thermochemistry is reported only for a minimum, or for a first-order saddle point in a transition-state job, where it leaves out the imaginary mode."
- `docs/chemist-review.md` gains the questions of section 6.

## 6. Open questions

### For the chemist collaborator

1. Is CAM-B3LYP/def2-TZVP the right default for UV-Vis spectra of organic molecules, given that PBE0 is often closer for valence excitations? Should the interface suggest a functional from the Λ diagnostic?
2. Is full TDDFT or TDA the better default, and should velocity-gauge oscillator strengths be shown beside the length-gauge values?
3. Are r2SCAN-3c structures suitable for excitation energies of conjugated molecules, or should the UV-Vis default use a hybrid geometry?
4. Is a 0.3 eV Gaussian width a sensible default for comparison with measured spectra, and is a labelled uniform shift acceptable?
5. Should the 13C default be a range-separated hybrid (for example CAM-B3LYP, or ωB97X-D if it can be added, which DELTA50 ranked best), even though it runs on the CPU only?
6. Is pcSseg-2 the right default basis for shieldings, and should 1H and 13C use different levels, as DELTA50 recommends?
7. How should equivalent nuclei be grouped by default, in particular diastereotopic CH₂ hydrogens and slowly rotating groups?
8. Should the workbench fit DP4-style error distributions at its own levels for isomer assignment?
9. Is 50i cm⁻¹ a sensible threshold for calling an extra imaginary frequency likely grid noise?
10. Should transition-state thermochemistry use a quasi-harmonic treatment of low modes (for example Grimme, Chem. Eur. J. 2012, 18, 9955) instead of plain RRHO? The same question applies to all thermochemistry.
11. Which standard state should barrier tables use by default for bimolecular steps, 1 atm or 1 mol/L?
12. Is the bonding comparison of IRC end points enough to say that a transition state connects a reactant and a product, or is a geometry comparison also needed?

### For the project lead

1. **Solvent for UV-Vis.** Measured UV-Vis spectra are almost always in solution, and both engines already provide non-equilibrium PCM for TDDFT. Bringing PCM forward into the UV-Vis plan makes the comparison with measured spectra more meaningful and enables tier C for UV-Vis, but it moves part of version 1.1's solvent work (validation data, the gas-phase invariant and labels) into this plan. The alternative keeps version 1.0 gas phase only, as the spec decided.
2. **Conformer generation for NMR.** Adding RDKit conformer generation (ETKDG with force-field ranking) to the NMR plan would let a researcher get Boltzmann-averaged shifts of a flexible molecule without building each conformer by hand. RDKit is already a dependency, so no new dependency is needed, but it adds scope.
3. **Interpolation for transition-state guesses.** The NEB route depends on whether geomeTRIC's NEB runs with PySCF's engine, which the plan tests. The editor and the relaxed scan cover the common case either way.
4. **The geomeTRIC IRC workaround.** The runner builds the molecule's topology before an IRC, which is a two-line step outside geomeTRIC, covered by an engine test that notices an upstream fix. The plan reports the failure upstream with the probe's reproduction.

## 7. Evidence

The engine probe of 2026-11-27 is in `docs/evidence/2026-11-27-spectroscopy-ts-probe/`. It holds the probe scripts, their full output on the CPU and on the RTX 3070, and the engine image ID. The probe checks what each engine supports and is not a validation run. Every capability this design relies on is stated again in an engine test in the implementation plans, and the design makes no accuracy claim beyond the published values it cites.

## 8. References

- Bofill, J. M. Updated Hessian matrix and the restricted step method for locating transition structures. J. Comput. Chem. 1994, 15, 1. (Hessian update; geomeTRIC's step follows Bofill, Int. J. Quantum Chem. 1998, as cited in `geometric/step.py`.)
- Casida, M. E. Time-dependent density functional response theory for molecules. In Recent Advances in Density Functional Methods, Part I; Chong, D. P., Ed.; World Scientific, 1995; pp 155–192.
- Cohen, R. D.; Wood, J. S.; Lam, Y.-H.; Buevich, A. V.; Sherer, E. C.; Reibarkh, M.; Williamson, R. T.; Martin, G. E. DELTA50: A Highly Accurate Database of Experimental 1H and 13C NMR Chemical Shifts Applied to DFT Benchmarking. Molecules 2023, 28, 2449.
- Ditchfield, R. Self-consistent perturbation theory of diamagnetism. Mol. Phys. 1974, 27, 789.
- Eyring, H. The activated complex in chemical reactions. J. Chem. Phys. 1935, 3, 107.
- Goerigk, L.; Hansen, A.; Bauer, C.; Ehrlich, S.; Najibi, A.; Grimme, S. Phys. Chem. Chem. Phys. 2017, 19, 32184.
- Gonzalez, C.; Schlegel, H. B. Reaction path following in mass-weighted internal coordinates. J. Phys. Chem. 1990, 94, 5523.
- Grimme, S. Supramolecular binding thermodynamics by dispersion-corrected density functional theory. Chem. Eur. J. 2012, 18, 9955.
- Hilborn, R. C. Einstein coefficients, cross sections, f values, dipole moments, and all that. Am. J. Phys. 1982, 50, 982.
- Hirata, S.; Head-Gordon, M. Time-dependent density functional theory within the Tamm-Dancoff approximation. Chem. Phys. Lett. 1999, 314, 291.
- Jacquemin, D.; Wathelet, V.; Perpète, E. A.; Adamo, C. Extensive TD-DFT Benchmark: Singlet-Excited States of Organic Molecules. J. Chem. Theory Comput. 2009, 5, 2420.
- Jensen, F. Segmented contracted basis sets optimized for nuclear magnetic shielding. J. Chem. Theory Comput. 2015, 11, 132.
- Lodewyk, M. W.; Siebert, M. R.; Tantillo, D. J. Computational prediction of 1H and 13C chemical shifts. Chem. Rev. 2012, 112, 1839.
- Peach, M. J. G.; Benfield, P.; Helgaker, T.; Tozer, D. J. Excitation energies in density functional theory: an evaluation and a diagnostic test. J. Chem. Phys. 2008, 128, 044118.
- Sarkar, R.; Boggio-Pasqua, M.; Loos, P.-F.; Jacquemin, D. Benchmarking TD-DFT and Wave Function Methods for Oscillator Strengths and Excited-State Dipole Moments. J. Chem. Theory Comput. 2021, 17, 1117.
- Schreiber, M.; Silva-Junior, M. R.; Sauer, S. P. A.; Thiel, W. Benchmarks for electronically excited states: CASPT2, CC2, CCSD, and CC3. J. Chem. Phys. 2008, 128, 134110.
- Silva-Junior, M. R.; Schreiber, M.; Sauer, S. P. A.; Thiel, W. Benchmarks for electronically excited states: Time-dependent density functional theory and density functional theory based multireference configuration interaction. J. Chem. Phys. 2008, 129, 104103.
- Smith, S. G.; Goodman, J. M. Assigning Stereochemistry to Single Diastereoisomers by GIAO NMR Calculation: The DP4 Probability. J. Am. Chem. Soc. 2010, 132, 12946.
- Teale, A. M.; Lutnæs, O. B.; Helgaker, T.; Tozer, D. J.; Gauss, J. Benchmarking density-functional theory calculations of NMR shielding constants and spin-rotation constants using accurate coupled-cluster calculations. J. Chem. Phys. 2013, 138, 024111.
- Véril, M.; Scemama, A.; Caffarel, M.; Lipparini, F.; Boggio-Pasqua, M.; Jacquemin, D.; Loos, P.-F. QUESTDB: A database of highly accurate excitation energies for the electronic structure community. WIREs Comput. Mol. Sci. 2021, 11, e1517.
- Wang, L.-P.; Song, C. Geometry optimization made simple with translation and rotation coordinates. J. Chem. Phys. 2016, 144, 214108.
- Wigner, E. Über das Überschreiten von Potentialschwellen bei chemischen Reaktionen. Z. Phys. Chem. B 1932, 19, 203.
- Wolinski, K.; Hinton, J. F.; Pulay, P. Efficient implementation of the gauge-independent atomic orbital method for NMR chemical shift calculations. J. Am. Chem. Soc. 1990, 112, 8251.
- Yanai, T.; Tew, D. P.; Handy, N. C. A new hybrid exchange-correlation functional using the Coulomb-attenuating method (CAM-B3LYP). Chem. Phys. Lett. 2004, 393, 51.

Citations taken from the project's reading rather than from the full text are checked against the papers in each implementation plan's first task, as the project's earlier citation checks did (`docs/decisions.md`, "Citation check"). The full texts read for this design were the engine sources at the pinned versions; the papers were confirmed by their abstracts and bibliographic records.

## Decisions on the open questions

Decided on 2026-11-28 by Claude for the project lead, who delegated technical and chemistry calls; each chemistry choice stays provisional until the chemist collaborator reviews it.

- Solvent for UV-Vis: the UV-Vis plan includes the PCM solvent model now, because measured UV-Vis spectra are almost always recorded in solution and both engines already support PCM for excitation calculations. Gas phase remains available, the result states which was used, and the experimental comparison tier becomes possible.
- Conformers for NMR: the NMR plan generates conformers with RDKit, which the workbench already depends on, and weights them by Boltzmann population at the computed level, so that a researcher does not have to build each conformer by hand.
- Transition-state guesses: the editor and relaxed-scan routes are built first; interpolation between reactant and product (NEB) is added only if the planned test shows geomeTRIC's NEB working with PySCF's engine.
- IRC: the topology-building workaround is kept and covered by an engine test. A report of the crash to geomeTRIC upstream is drafted for the project lead's approval before it is posted.
