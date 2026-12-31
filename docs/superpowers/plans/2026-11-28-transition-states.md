# Transition-State Searches Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A researcher builds a transition-state guess in the 3D editor or takes the highest point of a relaxed scan, submits a `ts` job, and the workbench finds the first-order saddle point with geomeTRIC from an analytic Hessian, confirms exactly one imaginary frequency, follows the intrinsic reaction coordinate in both directions, optimises both ends and compares them with the researcher's reactant and product, and reports ΔE‡, ΔH‡ and ΔG‡ with rate constants in a reaction set, with the imaginary mode animated in the 3D view, an IRC profile with a slider, a reaction energy diagram, a methods paragraph, exports, command-line access, and validation against the closed-shell barrier subsets of GMTKN55 together with a search success-rate benchmark from perturbed guesses.

**Architecture:** Two new ground-state tasks, `ts` and `scan`, each with a sub-table resolved with sources and provisional flags (`core/ts_settings.py`). The runner computes the analytic Hessian at the guess with the existing frequency code, writes it to a file and passes it to geomeTRIC 1.1.1 with `transition=True` (`runner/ts.py`); it then runs the existing frequency step at the saddle, classifies the stationary point, follows the IRC through geomeTRIC with the molecule's topology built first (`runner/irc.py`), and optimises both ends. Relaxed scans run one constrained optimisation per grid point with geomeTRIC `$set` constraints (`runner/scan.py`). Everything that compares results with other results runs on the host: the end-point comparison by bonding graph and RMSD (`chem/compare.py`, RDKit), the barrier table with standard-state, quasi-RRHO, Eyring and Wigner arithmetic (`core/kinetics.py`, `core/reaction_sets.py`), and the reaction set records. The interface gets a Transition state tab, a Scan tab, a reaction set view, two New job sections and two editor buttons.

**Tech Stack:** Python 3.12, pydantic, Typer, FastAPI, RDKit (already an `app` dependency), pytest (service, CLI, validation); PySCF 2.15.1, GPU4PySCF 1.9.2 and geomeTRIC 1.1.1 in the engine image; React 19, Vitest and Testing Library (interface); the `@qcw/editor` workspace package (3D editor); Astro Starlight (website docs, separate repository).

## When this plan starts

This plan starts **after the NMR plan (`docs/superpowers/plans/2026-11-28-nmr.md`) is complete on `main`**, which itself started after the UV-Vis plan and the UX pass were merged. Before Task 1, check:

```bash
git pull --rebase
test -f src/qchem_workbench/runner/nmr.py && test -f src/qchem_workbench/core/nmr_sets.py \
  && test -f src/qchem_workbench/runner/property_scf.py && test -f web/app/src/results/NmrView.tsx \
  && test -f web/app/src/editor/EditorDialog.tsx && test -f src/qchem_workbench/api/sets.py \
  && grep -q '"nmr"' src/qchem_workbench/storage/records.py && echo ready
```

If any check fails, stop and tell the developer; do not start this plan on a tree without the NMR plan's sets and the UX pass's editor dialog.

### What this plan takes from the UV-Vis plan, the NMR plan and the UX pass

Transition-state searches depend on these components. Where this plan names one, read the merged code first and use its actual names when they differ from the names those plans gave.

| Component | From | How this plan uses it |
|---|---|---|
| `Result.schema_version` and the reader that accepts earlier versions; the schema-version sentence in `docs/decisions.md` | UV-Vis Task 6, NMR Task 7 | `ts_search`, `irc`, `scan` and `Vibrations.normal_modes` are optional fields; Task 8 decides whether the version rises, with NMR Task 7's rule. |
| The sub-table pattern: a request model on `CalculationRequest`, its own resolver with sources, `ResolvedCalculation.<step>`, `provisional_defaults()` with a prefix, `Provenance.settings_<step>` | UV-Vis Task 5, NMR Task 6 | `[calculation.ts]` and `[calculation.scan]`, `resolve_ts()`, `resolve_scan()`, `ResolvedCalculation.ts` and `.scan`, `Provenance.settings_ts` and `settings_scan`. |
| `choose_device()`, one launch mode per job, the property-step hooks in `runner/run.py` `_execute` | UV-Vis Task 9, NMR Task 9 | `ts` and `scan` are ground-state tasks and use `choose_device()` unchanged; Task 13 adds their branches to `_execute` and refuses property steps on them. |
| `methods_paragraph(result, ...)` and its citation keys | UV-Vis Task 11, NMR Task 13 | Task 16 adds the TS, IRC and scan sentences. |
| `storage/annotations.py` and its atomic writes | UX pass Task 32, NMR Task 16 | `ReactionSetAnnotations` (the researcher's display choices for a reaction set). |
| `JobSetRecord.schema_version` 2, `JobSetRecord.kind`, `SubmissionRequest.nmr_set`, `api/sets.py`, `NmrSetView.tsx` | NMR Task 15, 22; UX pass Tasks 19 to 26 | `kind = "reaction"`, `JobSetRecord.reaction`, `SubmissionRequest.reaction_set`, the reaction routes in `api/sets.py`, `ReactionSetView.tsx`. |
| `core/isomers.py` (R, CODATA 2018 = 8.314462618 J mol⁻¹ K⁻¹, exact since the 2019 SI) and `core/units.py` (`HARTREE_TO_KJ_PER_MOL = 2625.499639479`, CODATA 2022) | UX pass Task 23, Plan 6 | Every barrier and rate. |
| `StructureSlot` with atom numbers, highlighted atoms and atom clicks | NMR Task 20 | Task 25 adds the mode animation and the highlighted reaction-coordinate atoms. |
| The editor page, its message protocol (`qcw:editor-open`, `qcw:editor-use`) and `EditorDialog` | UX pass Tasks 38, 39 | Task 23 adds the reaction-coordinate command and the editor page's two buttons. |
| `buildJobInput(calc, molecules, steps)` and the New job form sections (`UvVisStep.tsx`, `NmrStep.tsx`) | UV-Vis Task 16, NMR Task 22 | `TsStep.tsx` and `ScanStep.tsx`. |
| `JobSpec.make(tier, label, molecule, uv_vis=None, nmr=None, **calculation)` and the tier registration in `validation/suite.py`, `profiles.py`, `report.py` | UV-Vis Task 17, NMR Task 23 | `JobSpec.make(..., ts=..., scan=...)` and tiers `"ts-barriers"` and `"ts-search"`. |
| `validation/tier_gmtkn.py`, `validation/gmtkn55.py` | Plan 6 | Tiers A1 and B on the barrier subsets reuse the loader, the results-page parser and the A1 tolerances. |
| The probe runner pattern (`scripts/uvvis-probe.sh`, the machine-wide GPU lock) | UV-Vis Task 2 | `scripts/ts-probe.sh`. |
| Stand-in blocks from the stub executor and the mock seed | UV-Vis Task 13, NMR Task 18 | Stand-in TS, IRC and scan results and a reaction set in the demo. |
| The paper bundle (`storage/paper.py`) | UX pass Task 35 | The IRC path, the imaginary mode and the barrier table in the bundle. |
| `editor/structure.py` `perceive_bonds(elements, coordinates)` (docs/decisions.md, "Bond perception") | Plan 5a | The bonding graph of IRC ends, reactants and products. |

## Requirements this plan follows

- Design: `docs/superpowers/specs/2026-11-28-spectroscopy-and-transition-states-design.md`, sections 1 (shared design) and 4 (transition-state searches), and its section "Decisions on the open questions": guesses from the 3D editor and relaxed scans are built first; interpolation (NEB) is added only if a planned test shows geomeTRIC's NEB working with PySCF's engine; the IRC keeps the topology-building workaround with an engine test; a report of the crash to geomeTRIC is drafted for the developer's approval and is not posted by this plan.
- Probe evidence: `docs/evidence/2026-11-27-spectroscopy-ts-probe/` (README, `probe.py`, `probe_ts.py`, `probe-cpu.txt`, `probe-ts-cpu.txt`).
- `CLAUDE.md` (hard constraints and working agreements), `docs/spec.md`, `docs/decisions.md`, `RELEASING.md`.

### What the probe showed (the literal values this plan uses)

All from `probe-ts-cpu.txt` and `probe-cpu.txt`, HF/def2-SVP on the CPU, SCF `conv_tol` 1e-10, geomeTRIC 1.1.1 defaults for `transition=True`.

- Guess `C 0 0 0; N 1.18 0 0; H 0.40 1.13 0` (Å, `probe_ts.py` `GUESS`): the search converged in 6 gradient evaluations in TRIC, DLC and Cartesian coordinates, to −92.72140066 hartree (−92.72140062 in Cartesians), with frequencies 1199.7i, 2267.3 and 2902.4 cm⁻¹ (TRIC). The starting Hessian had one negative eigenvalue (−1.11204e-01) and geomeTRIC's harmonic analysis at the guess gave 1077.641i cm⁻¹.
- Guess `C 0 0 0; N 1.18 0 0; H 0.59 1.05 0` (`probe.py` `HCN_TS_GUESS`, hydrogen midway): not converged in 100 steps; the RMS gradient stayed near 0.016 hartree/bohr (last step: −92.7590488899 hartree).
- IRC without the topology step: `AttributeError: 'super' object has no attribute 'molecules'` at `geometric/optimize.py` line 1291 (`if params.irc and len(M.molecules) == 1 and coordsys == 'tric':`), reached through `pyscf/geomopt/geometric_solver.py` line 162.
- IRC with `M.build_topology()` after `get_molecule_engine`: 63 gradient evaluations (27.2 s) for both directions. The forward direction ended at −92.7858171779 hartree (HNC; RMS gradient 2.721e-4), the backward direction at −92.8013889099 hartree (HCN), and the final structure was HCN.
- From these: ΔE‡(HCN → HNC) = (−92.72140066 + 92.8013889099) × 2625.499639479 = 210.009 kJ/mol; ΔE‡(HNC → HCN) = 169.126 kJ/mol; ΔE(HCN → HNC) = 40.884 kJ/mol (computed on 2026-11-28 with `core/units.py`'s constant).

### Points this plan settles that the design left open

1. **Thermochemistry for barriers** (design chemist question 10; provisional). The barrier table reports ΔG‡ in the rigid-rotor harmonic-oscillator approximation (RRHO), consistent with the existing thermochemistry and the methods paragraph, and shows the quasi-RRHO value beside it: Grimme's interpolation of the vibrational entropy between a harmonic oscillator and a free rotor (Grimme, Chem. Eur. J. 2012, 18, 9955) with ω₀ = 100 cm⁻¹, α = 4 and B_av = 1e-44 kg m², computed on the host from the stored frequencies. The researcher chooses which one the diagram, the rate and the export use, and the choice is saved with the set. Quasi-RRHO changes only the entropy; the enthalpy stays RRHO.
2. **Standard state** (chemist question 11; provisional). The default is the gas-phase 1 atm standard state of the existing thermochemistry (its `pressure_pa`), and 1 mol/L is offered. Each species' Gibbs energy changes by RT ln(c° RT/p) with c° = 1 mol/L, which is 7.92587 kJ/mol at 298.15 K and 101325 Pa (R = 8.314462618 J mol⁻¹ K⁻¹). A step whose molecularity changes by Δn (transition state minus reactants) changes by Δn times that, so a bimolecular barrier falls by 7.926 kJ/mol in the 1 mol/L standard state.
3. **Rates.** Eyring with a transmission coefficient of 1 by default; the Wigner correction κ = 1 + (hc|ν‡|/k_BT)²/24 is offered and off by default. The view states that tunnelling beyond Wigner and recrossing are neglected.
4. **The imaginary-frequency noise threshold** of 50i cm⁻¹ (chemist question 9; provisional) changes only the message: every imaginary frequency counts toward the classification, and when every imaginary frequency except the largest is smaller than 50i cm⁻¹, the message says a finer integration grid may remove them.
5. **Where `stationary_point` is stored.** It is a computed field of `Vibrations`, beside `is_minimum`, because both come from the frequencies and the residual gradient; `Result` forbids unknown fields, so a computed field there would make results unreadable. Every reader finds it at `result.vibrations.stationary_point`.
6. **The Hessian is computed once per structure.** The runner computes the analytic Hessian at the guess with the existing frequency code (so the guess's negative-eigenvalue count and lowest frequencies are recorded), writes it in geomeTRIC's Hessian file format and passes `hessian="file:<path>"`; at the saddle it reuses the frequency step's Hessian for the IRC. Task 2 confirms that this route reproduces the probe's search.
7. **Hessian restarts.** The design asked whether a fresh analytic Hessian after a failed search helps enough to offer it. `[calculation.ts] hessian_restarts` (default 0, provisional) restarts a search that did not converge from its last structure with a new analytic Hessian, up to that many times. The search tier (Task 29) measures how many failed searches one restart recovers, and Task 29 sets the default from that measurement with the rule it states.
8. **IRC problems do not fail the job.** A saddle point is a valid result on its own. When an IRC direction does not reach a minimum within `irc_max_steps`, or an end-point optimisation does not converge, the `irc` block records it and the verdict is "not checked" with the reason; the job completes. Only a search that does not converge fails the job (`ts_search_not_converged`).
9. **End-point comparison** (chemist question 12; provisional). The workbench perceives bonds with the existing rule, splits each structure into fragments (connected components), and compares the element-labelled bonding graphs of an IRC end with those of the reaction set's reactants or products as multisets of canonical RDKit keys. That comparison gives the verdict. It also reports an RMSD for each matched fragment from RDKit's `GetBestRMS` (all atoms, symmetry-aware); when the bonding matches but an RMSD exceeds 0.5 Å (provisional), a note says that the end has the same bonding in another conformation.
10. **The comparison runs on the host** in a reaction set, against the final structures of the set's reactant and product jobs. A `ts` job outside a reaction set shows its IRC ends with their formulas and bonds and says that no reactant or product was given to compare with.
11. **Relaxed scans** cover one or two coordinates (distance in Å, angle or dihedral in degrees), with 2 to 51 points per coordinate and at most 441 points in all (provisional limits). Each point is a constrained optimisation with a geomeTRIC `$set` constraint, started from the previous point's optimised structure; a two-coordinate scan visits the grid in serpentine order so that each point starts from a neighbour. A point that does not converge is recorded as such, and the scan continues from its last structure. The guess of a one-coordinate scan is the highest converged point, with a warning when it is at either end of the range. The guesses of a two-coordinate scan are its discrete saddle points (a maximum along one coordinate and a minimum along the other among the converged neighbours), lowest first.
12. **Atom numbers** in job files, the command line and the interface are 1-based, as in the 3D editor and in geomeTRIC's constraint files; stored settings keep them 1-based and say so.
13. **Property steps** (`[calculation.uv_vis]`, `[calculation.nmr]`) are refused on `ts` and `scan` jobs with "A property step runs at a minimum, so add it to the reactant or product job." A scan has no single final structure, and a spectrum of a saddle point is rarely what the researcher wants (design section 1.2).
14. **Reaction sets** can be submitted from one job file whose molecules carry roles (the reactants and products run as `opt-freq`, the guess as `ts`, all at the job file's level), or assembled from finished jobs. A barrier is refused when the members differ in method, basis set, grid level, density fitting, temperature or pressure, or when the transition-state job's structure is not a first-order saddle, and the refusal names the job.
15. **Command names.** `qcw jobs ts`, `qcw jobs irc`, `qcw jobs scan`, `qcw jobs scan-guess`, `qcw jobs mode`, `qcw sets reaction-submit`, `qcw sets reaction-create` and `qcw sets barrier` (the design's `qcw sets barrier` keeps its name; the `qcw results` group does not exist, UV-Vis plan settled point 5).

### What stays open (reported, not settled here)

- **The programs behind the barrier subsets.** The existing decision record says GMTKN55's reference values and DFT results were computed with TURBOMOLE and ORCA, while the reference barriers of BH76, BHPERI, BHDIV10, PX13 and WCPT18 come from earlier papers (for example the W1 and W2-F12 values of Karton, Radom and co-workers, and the QCISD/MG3 geometries of Truhlar's database for BH76), whose authors may have used other programs, Gaussian among them. Task 1 reads each subset's primary references and records the program behind its energies and geometries, so the validation report can state that provenance. Published values are cited reference data whatever program produced them (docs/principles.md, "Independent identity"), so all seven subsets are used.
- **NEB.** Whether geomeTRIC 1.1.1's nudged elastic band runs through PySCF's engine (Task 2); Task 15 has a branch for each outcome.
- **The upstream report.** Task 3 drafts it; posting needs the developer's approval and is outside this plan.
- The chemist questions 9 to 12 of design section 6; every chemistry default in this plan is provisional.
- Open-shell transition states (most hydrogen abstractions, and therefore most of BH76) stay outside version 1.0, as the design says.

## Global Constraints

Copied from the design (sections 1 and 4 and its decisions) and from `CLAUDE.md`. Every task's requirements include this section.

- **Engine versions:** PySCF 2.15.1, GPU4PySCF 1.9.2, geomeTRIC 1.1.1, Libxc 7 with the `libxc-host-memory` patch record, in the engine image built from `container/engine/Dockerfile`. No engine version changes in this plan.
- **No new dependencies.** geomeTRIC is already in the image; RDKit is already in the `app` extra. A task that finds it needs a new Python or npm runtime dependency stops and asks the developer: "I'd like to add X because it gives us Y", and waits for a yes.
- **Closed-shell molecules only**, the elements of `core/elements.py`, gas phase (design section 1.1).
- **Method and basis of a `ts` or `scan` job:** the ground-state defaults (r2SCAN-3c), provisional; the same level for reactant, transition state and product.
- **Grid level of a `ts` job:** the method's Hessian grid level for the whole job (level 5 for r2SCAN-3c; PySCF 2.15.1 `_check_mgga_grids`), provisional. A `scan` job uses the general default (3), because it computes no Hessian.
- **Search:** geomeTRIC 1.1.1 `transition=True` (partitioned rational-function step after Bofill; MSP/Bofill Hessian update `get_hessian_update_msp`), TRIC coordinates (Wang and Song, J. Chem. Phys. 2016, 144, 214108), trust radius 0.01 Å and maximum 0.03 Å (geomeTRIC 1.1.1 `params.py` defaults for `transition=True`), the job's `opt_convergence` thresholds and `opt_max_steps` (100), an analytic initial Hessian. All provisional.
- **Classification:** first-order saddle = exactly one imaginary frequency and a stationary residual gradient; higher-order saddle = more than one; minimum = none; not stationary = residual gradient above the thresholds. Only a first-order saddle is presented as a transition state. Noise threshold for the message: **50i cm⁻¹** (provisional).
- **IRC:** geomeTRIC 1.1.1 `irc=True` (Gonzalez and Schlegel, J. Phys. Chem. 1990, 94, 5523), both directions, `irc = true` by default, `irc_max_steps = 300` (provisional; the probe's HCN IRC took 63 evaluations), the topology step before the IRC, and a full optimisation of each end with the job's method.
- **Thermochemistry at a first-order saddle** in a `ts` job uses the existing RRHO code with the imaginary mode left out; never at a higher-order saddle.
- **Barrier arithmetic:** `HARTREE_TO_KJ_PER_MOL = 2625.499639479` (`core/units.py`); R = 8.314462618 J mol⁻¹ K⁻¹; k_B = 1.380649e-23 J K⁻¹ and h = 6.62607015e-34 J s (exact, SI 2019); hc/k_B = 1.4387768775039338 cm K; settled points 1 to 3 for quasi-RRHO, the standard state and the rates. kcal/mol as an option with 4.184 kJ/kcal.
- **Scans:** settled point 11.
- **GPU rule (spec section 4):** `ts` and `scan` use gradients and Hessians, so they follow the existing device rules exactly (r2SCAN-3c on the CPU, ωB97X-V on a GPU, the others on the GPU where their tests pass). No capability is stated for the GPU path until Task 14's engine test shows it. Synchronous launches (spec section 9) apply.
- **Evidence:** a capability is stated only after a test or benchmark shows it, and the statement names it (CLAUDE.md). Probe numbers are used as literal expected values only for the same settings.
- **Published reference data are cited whatever program produced them.** The project never runs Gaussian. The plan uses published reference energies and geometries computed with any program, each with its source, and Task 1 records the program behind each as provenance (docs/principles.md, "Independent identity").
- **Engine tests run in the engine image on the local GPU** with `bash scripts/engine-tests.sh <paths> -v` (it takes the machine-wide GPU lock). **Never on a rented GPU**: any rented-GPU run needs the developer's explicit approval first, and the $2 per-run cap of the cloud setup applies even then.
- **Validation is a deliverable** (CLAUDE.md): tiers A1, B and the search tier ship with this plan, with results recorded in `docs/evidence/` and the README.
- **The upstream report is a draft.** No task posts an issue, comment or pull request to geomeTRIC or any other project.
- **Voice rules** for every interface text, command-line message, doc and commit message: keep the true actor (the researcher or the workbench); literal verbs for software ("is saved in", never "lives in"); no staged antitheses; complete sentences; no performative candor. No project jargon in the interface ("tier A1", "documented limit", raw setting names outside the job-file help).
- **Tests** cover numbers, data handling, job state and security; layout and wording are checked by eye. Each test is named for one behaviour and its outcome, with visible fixtures and literal expected values. New guarantees go into `tests/invariants/test_invariants.py` and `web/app/src/invariants/invariants.test.tsx` with plain-English names.
- **Interface budget:** `MAIN_JS_BUDGET` in `web/app/scripts/check-bundle.mjs` for the interface page and the editor page's own budget (UX pass Task 38); the new views load lazily like the other result screens. Each web task records "interface N bytes" (and "editor M bytes" when the editor changes) from `npm run build` in its commit message.
- **API changes:** regenerate `docs/api/openapi.json` (`python -m uv run --extra app python -m qchem_workbench.api.openapi docs/api/openapi.json`), run `npm run gen:api` in `web/app`, update `web/app/src/api/port.ts`, `http.ts` and `mock/mockApi.ts`, add routes to `ROUTES` in `tests/unit/test_api_contract.py`, and regenerate `docs/schemas` (`python -m uv run --extra app qcw schemas --write docs/schemas`). A new CLI command or option needs `python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json` and an entry in `cli/coverage.py`.
- **Git:** work on `main`; other agents commit to `main` (the UX pass agent works on branch `ux-pass` in `../qwb-wt-ux`), so run `git pull --rebase` before each push. Commits carry the configured identity (`esot321c <86281023+esot321c@users.noreply.github.com>`) with no co-author trailer and no "Generated with" footer. Commit after each task (standing go-ahead); ask the developer before pushing, except the final task's push. Leave `docs/superpowers/specs/2026-11-28-md-docking-proteins-design.md` alone if it is still untracked.

## Commands used in every task

- Host tests: `python -m uv run --extra app pytest tests/unit tests/invariants -q` (one test: add the file path and `-k <name>`).
- Validation unit tests: `python -m uv run --extra app --extra validation pytest tests/validation -q`.
- Engine tests (engine image, local GPU, machine-wide lock): `bash scripts/engine-tests.sh tests/engine/<file>.py -v`.
- Interface tests: `npm test` in `web/app` and in `web/editor` (one file: `npx vitest run src/path/file.test.ts`); build and bundle check: `npm run build` in `web`.
- Lint: `python -m uv run --extra app ruff check src tests scripts` and `npm run typecheck` in `web/app` and `web/editor`.

## File structure

| File | Responsibility |
|---|---|
| `src/qchem_workbench/core/kinetics.py` (create) | Pure arithmetic: standard-state correction, Eyring rate and half-life, Wigner factor, quasi-RRHO entropy, unit conversion. |
| `tests/fixtures/barrier-arithmetic.json` (create) | Literal cases read by pytest and Vitest. |
| `src/qchem_workbench/core/stationary.py` (create) | `classify_stationary_point()`, the noise message, the guess note. |
| `src/qchem_workbench/core/paths.py` (create) | Mass-weighted path length, IRC direction split, scan grids and serpentine order, the scan guess and two-coordinate saddle candidates. |
| `src/qchem_workbench/chem/compare.py` (create) | Fragments, bonding-graph keys, best RMSD, `compare_end()`. |
| `src/qchem_workbench/core/ts_settings.py` (create) | `TsRequest`, `ScanRequest`, `ScanCoordinateRequest`, `resolve_ts()`, `resolve_scan()`, `TS_DEFAULTS`, `SCAN_DEFAULTS`, `check_scan_atoms()`. |
| `src/qchem_workbench/core/calculation.py` (modify) | `Task.TS`, `Task.SCAN`, `CalculationRequest.ts` and `.scan`, `ResolvedCalculation.ts` and `.scan`, the Hessian grid for `ts`, property-step refusal. |
| `src/qchem_workbench/core/result.py` (modify) | `Vibrations.normal_modes` and `stationary_point`, `TsSearch`, `IrcPoint`, `IrcEnd`, `Irc`, `ScanCoordinate`, `ScanPoint`, `Scan`, `Result.ts_search`, `.irc`, `.scan`, `Thermochemistry.excluded_imaginary_cm1`, `Provenance.settings_ts` and `settings_scan`, validator rules, failure reasons. |
| `src/qchem_workbench/core/progress.py` (modify) | Stages `ts_hessian`, `ts_search`, `irc`, `irc_ends`, `scan`. |
| `src/qchem_workbench/runner/frequencies.py` (modify) | Normal modes in `Vibrations`; thermochemistry at a first-order saddle without the imaginary mode. |
| `src/qchem_workbench/runner/hessian_file.py` (create) | Write a Hessian in geomeTRIC's file format. |
| `src/qchem_workbench/runner/ts.py` (create) | The search: Hessian at the guess, geomeTRIC `transition=True`, restarts, the trajectory, the failure. |
| `src/qchem_workbench/runner/irc.py` (create) | The topology step, the IRC, its points and directions, the end-point optimisations. |
| `src/qchem_workbench/runner/scan.py` (create) | Constraint files, one constrained optimisation per point, achieved values. |
| `src/qchem_workbench/runner/neb.py` (create only if Task 2 shows NEB working) | The interpolation route. |
| `src/qchem_workbench/runner/run.py` (modify) | `ts` and `scan` branches in `_execute`; kept fields of a failed search. |
| `src/qchem_workbench/core/methods_text.py`, `core/citations.py`, `api/summary.py` (modify) | Sentences, citations and warnings. |
| `src/qchem_workbench/core/reaction_sets.py` (create) | Barrier table, level checks, IRC verdict against the set, energy diagram levels. |
| `src/qchem_workbench/storage/records.py`, `storage/annotations.py`, `jobs/manager.py`, `core/inputfile.py` (modify) | `ReactionMember`, `ReactionSetInfo`, `JobSetRecord.kind = "reaction"`, `ReactionSetAnnotations`, `MoleculeSpec.role`, reaction set submission. |
| `src/qchem_workbench/api/ts.py` (create), `api/sets.py`, `api/app.py`, `api/models.py` (modify) | TS, IRC, scan and mode routes; reaction set routes. |
| `src/qchem_workbench/cli/job_cmds.py`, `cli/main.py`, `cli/documents.py`, `cli/coverage.py` (modify) | The commands of settled point 15. |
| `src/qchem_workbench/executors/stub.py` (modify) | Stand-in TS, IRC and scan blocks. |
| `src/qchem_workbench/editor/builtin/reaction.py` (create), `editor/state.py`, `editor/builtin/__init__.py` (modify) | The `reaction_coordinate` and `clear_reaction_coordinate` commands and the coordinate in the editor state. |
| `web/editor/src/ui/MoleculeEditor.tsx`, `web/editor/src/view/viewer.ts` (modify) | Drawing the marked coordinate. |
| `web/app/src/editorPage/main.tsx`, `protocol.ts` (modify) | "Use as transition-state guess" and "Scan this coordinate". |
| `web/app/src/chem/reaction.ts` (create) | The interface twin of `core/kinetics.py`, mode displacement, diagram levels. |
| `web/app/src/structure/StructureSlot.tsx` (modify) | Mode animation and highlighted coordinate atoms. |
| `web/app/src/results/TsView.tsx`, `ScanView.tsx`, `web/app/src/sets/ReactionSetView.tsx`, `web/app/src/submit/TsStep.tsx`, `ScanStep.tsx` (create) | The two result tabs, the set view and the New job sections. |
| `src/qchem_workbench/validation/ts_barriers.py`, `validation/ts_search.py` (create); `validation/data/ts_subsets.toml`, `ts_search.toml` (create) | Tiers A1 and B on the barrier subsets, and the search tier. |
| `scripts/ts-probe.sh`, `scripts/ts-benchmark.sh` (create) | The probe and the benchmark, local GPU only. |
| `docs/evidence/2026-11-28-geometric-irc-report/` (create) | The draft upstream report and its reproduction. |

---

## Task 1: Check the citations and the programs behind every barrier subset before any data is used

The design's citations came from abstracts and bibliographic records (design section 8). This task reads each source, records the program behind every number and every geometry the plan uses as provenance, and confirms that each subset's files can be downloaded before Tasks 28 and 29 rely on them.

**Files:**
- Modify: `docs/decisions.md` (new section "Transition-state references and their programs")
- Modify: `src/qchem_workbench/validation/data/sources.toml` (the barrier subsets' archives, charge files and results pages)
- Create: `src/qchem_workbench/validation/data/ts_subsets.toml`
- Test: `tests/unit/test_validation_sources.py`

**Interfaces:**
- Produces: `ts_subsets.toml` with one `[subset.<NAME>]` table per subset: `use = true|false`, `reason` (one sentence), `energies_program`, `geometries_program`, `primary_references` (list of DOIs), `reactions_excluded` (list of 1-based reaction indices whose files Task 1 finds incomplete, empty by default), `results_pages` (the GMTKN55 functional folders whose per-reaction results exist for it, from `r2SCAN-3c` and `PBE0`). Tasks 28 and 29 read only subsets with `use = true`.

- [ ] **Step 1: Read and record the barrier subsets.** For each of BHPERI, BH76, BHDIV10, BHROT27, INV24, PX13 and WCPT18, read the GMTKN55 subset page and the primary references it names (Goerigk et al., Phys. Chem. Chem. Phys. 2017, 19, 32184, doi:10.1039/C7CP04913G, Table 1 and its references, and the SI `si_gmtkn55.pdf`), and record under "Transition-state references and their programs": the number of reactions; the primary paper of the reference energies with its DOI and the program it names for them; the primary paper of the geometries, the method that optimised them and the program; and whether GMTKN55 re-optimised or re-computed either. Expected starting points, to confirm from the full texts and never to copy: BH76 combines HTBH38 and NHTBH38 (Zhao, Lynch and Truhlar, J. Phys. Chem. A 2004, 108, 2715; Zhao, González-García and Truhlar, J. Phys. Chem. A 2005, 109, 2012) with QCISD/MG3 geometries; BHPERI and BHDIV10 cite W1-F12 or W2-F12 references by Karton, Goerigk and co-workers; PX13 and WCPT18 cite W2-F12 references by Karton, O'Reilly, Pattison, Chan and Radom; BHROT27 and INV24 are GMTKN55 additions with their own references.
- [ ] **Step 2: Record the decision for each subset.** Every subset is used (`use = true`) with the reason "Published reference values, cited with their primary references." A subset is left out (`use = false`) only when the GMTKN55 site does not serve its archive or charge file, with the reason "The GMTKN55 site does not serve <file>." The program behind a subset's energies or geometries is recorded in `energies_program` and `geometries_program` and never excludes it. When a paper does not name its program, record "program not stated in <paper>, <section>". When some reactions of a subset have incomplete files, list them in `reactions_excluded` and say why in `reason`. If any subset is left out, tell the developer with the table; Tasks 2 to 27 continue meanwhile.
- [ ] **Step 3: Read and record the method citations.** Confirm title, journal, volume, first page and year against the publisher's page, and record each: Bofill, J. Comput. Chem. 1994, 15, 1, and the Bofill 1998 paper that `geometric/step.py` cites (read its docstring in the engine image for the exact reference); Gonzalez and Schlegel, J. Phys. Chem. 1990, 94, 5523; Wang and Song, J. Chem. Phys. 2016, 144, 214108; Eyring, J. Chem. Phys. 1935, 3, 107; Wigner, Z. Phys. Chem. B 1932, 19, 203; Grimme, Chem. Eur. J. 2012, 18, 9955 (read the full text and confirm ω₀ = 100 cm⁻¹, α = 4, B_av = 1e-44 kg m² and the formulas of settled point 1; if any differs, use the paper's value and recompute Task 4's fixture); Henkelman, Uberuaga and Jónsson, J. Chem. Phys. 2000, 113, 9901 (climbing-image NEB, needed only if Task 15 takes the NEB branch).
- [ ] **Step 4: Measure the files.** For each subset with `use = true`, download `<NAME>.tar`, `CHARGE_MULTIPLICITY_<NAME>.txt` and the pages `results/<NAME>/r2SCAN-3c/result.html` and `results/<NAME>/PBE0/result.html` over HTTP from `http://www.thch.uni-bonn.de/tc.old/downloads/GMTKN/GMTKN55/` (as for the existing subsets), compute each SHA-256 with `python -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" <file>`, and add a `[[file]]` entry per file in the existing form. A results page that does not exist is left out, and `results_pages` says so.
- [ ] **Step 5: Write the failing tests**

```python
# tests/unit/test_validation_sources.py (add)
import tomllib
from pathlib import Path

TS_SUBSETS = Path(__file__).parents[2] / "src/qchem_workbench/validation/data/ts_subsets.toml"
NAMES = ("BHPERI", "BH76", "BHDIV10", "BHROT27", "INV24", "PX13", "WCPT18")


def test_every_barrier_subset_has_a_recorded_decision_with_its_programs():
    data = tomllib.loads(TS_SUBSETS.read_text("utf-8"))["subset"]
    assert set(data) == set(NAMES)
    for name in NAMES:
        entry = data[name]
        assert isinstance(entry["use"], bool) and entry["reason"].strip()
        assert entry["energies_program"].strip() and entry["geometries_program"].strip()


def test_a_barrier_subset_is_left_out_only_when_the_gmtkn55_site_does_not_serve_its_files():
    data = tomllib.loads(TS_SUBSETS.read_text("utf-8"))["subset"]
    for name, entry in data.items():
        if not entry["use"]:
            assert entry["reason"].startswith("The GMTKN55 site does not serve"), name


def test_every_used_barrier_subset_has_its_archive_and_charge_file_with_checksums():
    sources = load_sources()
    data = tomllib.loads(TS_SUBSETS.read_text("utf-8"))["subset"]
    for name in (n for n, e in data.items() if e["use"]):
        for key in (f"gmtkn55/{name}.tar", f"gmtkn55/CHARGE_MULTIPLICITY_{name}.txt"):
            assert len(sources[key].sha256) == 64, key
```

Use the file's existing loader in place of `load_sources` (read the file first).

- [ ] **Step 6: Run the tests (FAIL: the file does not exist), write `ts_subsets.toml` from Steps 1 and 2 and the sources from Step 4, run them (PASS) and commit**

```bash
git add docs/decisions.md src/qchem_workbench/validation/data/sources.toml src/qchem_workbench/validation/data/ts_subsets.toml tests/unit/test_validation_sources.py
git commit -m "Record the programs behind the reference barriers and geometries of the seven GMTKN55 barrier subsets as provenance, add their archives with checksums, and check the transition-state method citations"
```

## Task 2: Probe the routes this plan relies on, in the engine image on the local GPU

The probe of 2026-11-27 ran the search and the IRC through `geometric_solver.kernel`. This plan passes its own Hessian file, reads geomeTRIC's path, runs constrained optimisations and tries NEB, so this probe shows what each route does before any runner code relies on it.

**Files:**
- Create: `docs/evidence/2026-11-28-ts-probe/probe_ts2.py`, `README.md`, `probe-gpu.txt`
- Create: `scripts/ts-probe.sh`

**Interfaces:**
- Produces: the evidence Tasks 9 to 15 cite, recorded in `docs/decisions.md` under "Transition-state engine routes": (a) whether `hessian="file:<path>"` with the workbench's Hessian reproduces the probe's 6-evaluation search, and the file format PySCF's `_make_hessian` writes; (b) what `geometric.optimize.run_optimizer` returns for an IRC (its type, its frames, their energies, the order of the two directions, whether rejected IRC steps appear), and whether `maxiter` counts both directions together; (c) whether PySCF's `thermo.thermo` drops imaginary modes itself, and the shape and normalisation of `norm_mode`; (d) the achieved value of a `$set` distance, angle and dihedral after a constrained optimisation; (e) whether geomeTRIC's NEB runs with PySCF's engine; (f) a TS search on the GPU.

- [x] **Step 1: Write the probe script**

```python
# docs/evidence/2026-11-28-ts-probe/probe_ts2.py
"""Transition-state routes probe for the TS plan (2026-11-28). Runs in the engine image. Not a
validation run. HF/def2-SVP, SCF conv_tol 1e-9."""
import inspect, os, sys, tempfile, time, traceback, warnings
import numpy as np
warnings.filterwarnings("ignore")
import geometric.optimize
from pyscf import gto, scf
from pyscf.geomopt import geometric_solver
from pyscf.hessian import thermo

GUESS = "C 0 0 0\nN 1.18 0 0\nH 0.40 1.13 0"   # probe_ts.py GUESS
TS = "C -0.0198 0.1311 0\nN 1.1066 -0.1692 0\nH 0.4931 1.1684 0"   # probe-ts-cpu.txt, TRIC search
WATER = "O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692"
H2O2 = "O 0 0.7375 -0.0528\nO 0 -0.7375 -0.0528\nH 0.8190 0.8170 0.4220\nH -0.8190 -0.8170 0.4220"
LOG_INI = os.path.join(os.path.dirname(geometric_solver.__file__), "log.ini")


def rhf(atom, gpu=False):
    mol = gto.M(atom=atom, basis="def2-svp", verbose=0)
    if gpu:
        from gpu4pyscf import scf as gscf
        mf = gscf.RHF(mol)
    else:
        mf = scf.RHF(mol)
    mf.conv_tol = 1e-9
    return mf


def flat_hessian(mf):
    mf.kernel()
    h = mf.Hessian().kernel()
    h = h.get() if hasattr(h, "get") else h
    n = mf.mol.natm
    return h.transpose(0, 2, 1, 3).reshape(3 * n, 3 * n), h


def section(title):
    print(f"\n=== {title} ===", flush=True)


def dihedral(c, i, j, k, l):
    b0, b1, b2 = c[i] - c[j], c[k] - c[j], c[l] - c[k]
    n1, n2 = np.cross(b0, b1), np.cross(b1, b2)
    return np.degrees(np.arctan2(np.dot(np.cross(n1, n2), b1 / np.linalg.norm(b1)), np.dot(n1, n2)))


if __name__ == "__main__":
    gpu = "--gpu" in sys.argv
    section("(a) PySCF _make_hessian and kernel sources")
    print(inspect.getsource(geometric_solver._make_hessian)[:2500])
    print("\n".join(l for l in inspect.getsource(geometric_solver.kernel).splitlines()
                    if "hessian" in l or "run_optimizer" in l or "engine" in l))
    section("(a) TS search from a Hessian file written by the probe")
    flat, _ = flat_hessian(rhf(GUESS))
    path = os.path.join(tempfile.mkdtemp(), "guess.hess")
    np.savetxt(path, flat)
    evals = []
    conv, m = geometric_solver.kernel(rhf(GUESS), transition=True, hessian=f"file:{path}", maxsteps=100,
                                      callback=lambda env: evals.append((float(env["energy"]), sorted(env))))
    print(f"converged={conv} evaluations={len(evals)} E={evals[-1][0]:.8f}")
    print("callback keys:", evals[0][1])
    section("(b) IRC through run_optimizer with the topology built: what it returns")
    original = geometric.optimize.get_molecule_engine

    def patched(**kw):
        M, eng = original(**kw)
        M.build_topology()
        return M, eng

    geometric.optimize.get_molecule_engine = patched
    try:
        flat_ts, _ = flat_hessian(rhf(TS))
        hpath = os.path.join(tempfile.mkdtemp(), "ts.hess")
        np.savetxt(hpath, flat_ts)
        mf_ts = rhf(TS)
        engine = geometric_solver.PySCFEngine(mf_ts)
        work = tempfile.mkdtemp()
        print("PySCFEngine signature:", inspect.signature(geometric_solver.PySCFEngine.__init__))
        progress = geometric.optimize.run_optimizer(customengine=engine, input=os.path.join(work, "irc"),
                                                    irc=True, hessian=f"file:{hpath}", maxiter=300, logIni=LOG_INI)
        print("returned type:", type(progress).__name__, "frames:", len(progress))
        print("energies:", [round(e, 7) for e in progress.qm_energies])
        print("files written:", sorted(os.listdir(work)))
        for name in sorted(os.listdir(work)):
            if name.endswith(".xyz"):
                print(name, "first lines:", open(os.path.join(work, name)).read()[:400])
    except Exception:
        traceback.print_exc()
    finally:
        geometric.optimize.get_molecule_engine = original
    section("(c) thermo.thermo with an imaginary mode, and norm_mode")
    mf_ts = rhf(TS)
    mf_ts.kernel()
    modes = thermo.harmonic_analysis(mf_ts.mol, mf_ts.Hessian().kernel(), imaginary_freq=False)
    print("freq_wavenumber:", np.round(modes["freq_wavenumber"], 2))
    every = thermo.thermo(mf_ts, modes["freq_au"], 298.15, 101325)
    real = thermo.thermo(mf_ts, modes["freq_au"][modes["freq_au"] > 0], 298.15, 101325)
    print("ZPE all modes:", every["ZPE"], "ZPE real only:", real["ZPE"])
    nm = np.asarray(modes["norm_mode"])
    print("norm_mode shape:", nm.shape, "norms:", np.round(np.linalg.norm(nm.reshape(nm.shape[0], -1), axis=1), 6))
    section("(d) $set constraints")
    cases = (("distance", WATER, "distance 1 2 1.05", lambda c: np.linalg.norm(c[0] - c[1])),
             ("angle", WATER, "angle 2 1 3 95.0", lambda c: np.degrees(np.arccos(
                 np.dot(c[1] - c[0], c[2] - c[0]) / np.linalg.norm(c[1] - c[0]) / np.linalg.norm(c[2] - c[0])))),
             ("dihedral", H2O2, "dihedral 3 1 2 4 150.0", lambda c: dihedral(c, 2, 0, 1, 3)))
    for name, atom, line, measure in cases:
        cpath = os.path.join(tempfile.mkdtemp(), "constraints.txt")
        with open(cpath, "w") as fh:
            fh.write("$set\n" + line + "\n")
        try:
            conv, mc = geometric_solver.kernel(rhf(atom), constraints=cpath, maxsteps=100)
            print(f"{name}: converged={conv} target {line.split()[-1]} achieved {measure(mc.atom_coords(unit='Angstrom')):.5f}")
        except Exception as exc:
            print(f"{name}: FAILED {type(exc).__name__}: {exc}")
    section("(e) geomeTRIC NEB with PySCF's engine")
    try:
        import geometric.neb as neb
        print("geometric.neb names:", [n for n in dir(neb) if not n.startswith("_")])
        print(inspect.getsource(neb)[:200])
        # Section (e) is completed in Step 3 from the names printed above.
    except Exception as exc:
        print(f"NEB FAILED {type(exc).__name__}: {exc}")
        traceback.print_exc(limit=6)
    if gpu:
        section("(f) TS search on the GPU")
        t0 = time.perf_counter()
        conv, mg = geometric_solver.kernel(rhf(GUESS, gpu=True), transition=True, hessian=True, maxsteps=100)
        print(f"gpu converged={conv} {time.perf_counter() - t0:.1f}s")
```

- [x] **Step 2: Write the runner script** (copy `scripts/uvvis-probe.sh`, change the output folder to `docs/evidence/2026-11-28-ts-probe`, the lock owner to `ts-probe`, and the command to `python -I $out/probe_ts2.py --gpu`).
- [x] **Step 3: Run it** with `bash scripts/ts-probe.sh`. Every section prints its finding or a `FAILED` line. Then complete section (e): read `geometric/neb.py` in the image (`python -c "import geometric.neb, inspect; print(inspect.getsource(geometric.neb))"` inside the container), find the function the `geometric-neb` command calls and how it builds its engine, and add to section (e) a call that builds a chain of 7 images between HCN (`C 0 0 0; N 1.156 0 0; H -1.065 0 0`) and HNC (`C 1.17 0 0; N 0 0 0; H -0.995 0 0`) with `PySCFEngine(rhf(...))` as the engine, climbing image on, at most 50 cycles, and prints "NEB ran" with the climbing image's energy, or the exception. Run the probe again.
- [x] **Step 4: Write the README** in the form of `docs/evidence/2026-11-27-spectroscopy-ts-probe/README.md` (machine, image ID, one finding per section, each with the line of `probe-gpu.txt` it comes from), and record in `docs/decisions.md`, "Transition-state engine routes", the route each later task takes:
  - **Hessian file.** "Route A" when (a) converged in 6 evaluations to −92.72140066 ± 1e-6 hartree: `runner/hessian_file.py` writes the Cartesian Hessian as `_make_hessian` does (quote its lines). Otherwise "route B": the search passes `hessian=True`, the guess's Hessian is computed twice, and the cost is listed in the README's limits.
  - **Path source.** "Progress" when `run_optimizer` returns a molecule holding the IRC frames and energies: Task 11 calls `run_optimizer` with `PySCFEngine` and reads them, and the direction split follows what (b) printed. Otherwise "callback": Task 11 records points from the callback, and the README states the rule that drops rejected steps from the observed output.
  - **`maxiter`.** Whether it counts both IRC directions together, quoted from (b).
  - **Imaginary modes in `thermo.thermo`.** Quote (c). Task 9 removes the imaginary mode before calling `thermo.thermo` either way.
  - **Normal modes.** The shape and normalisation of `norm_mode` from (c), which Task 8 documents in `Vibrations.normal_modes`.
  - **Constraints.** The achieved values from (d). Task 12 uses `$set` as it is when each achieved value is within 1e-3 Å or 0.1° of its target; otherwise record the differences, and Task 12 passes geomeTRIC's `enforce = 0.1` and checks again in its engine test.
  - **NEB.** "Works" (the chain optimised and printed "NEB ran") or "fails" with the exception. Task 15 takes the matching branch.
  - **GPU.** Whether (f) converged, and in how many evaluations.
- [x] **Step 5: Commit**

```bash
git add docs/evidence/2026-11-28-ts-probe scripts/ts-probe.sh docs/decisions.md
git commit -m "Probe the Hessian-file route, geomeTRIC's returned IRC path, thermochemistry with an imaginary mode, constrained optimisations, NEB through PySCF's engine and a GPU search, for the transition-state plan"
```

## Task 3: Draft the upstream report of the IRC crash, for the developer's approval

The design's decision keeps the topology workaround and asks for a report to geomeTRIC drafted for the developer's approval before it is posted. This task writes the draft and a minimal reproduction, and posts nothing.

**Files:**
- Create: `docs/evidence/2026-11-28-geometric-irc-report/README.md`, `draft-issue.md`, `repro.py`, `repro-output.txt`

**Interfaces:**
- Produces: the draft and the reproduction that Task 11's engine test and the final report name.

- [x] **Step 1: Write the reproduction**

```python
# docs/evidence/2026-11-28-geometric-irc-report/repro.py
"""Minimal reproduction: geomeTRIC 1.1.1 IRC through a custom engine (PySCF 2.15.1)."""
from pyscf import gto, scf
from pyscf.geomopt import geometric_solver

# HF/def2-SVP saddle point of HCN <-> HNC from the workbench's probe of 2026-11-27 (TRIC search).
TS = "C -0.0198 0.1311 0\nN 1.1066 -0.1692 0\nH 0.4931 1.1684 0"
mf = scf.RHF(gto.M(atom=TS, basis="def2-svp", verbose=0))
geometric_solver.kernel(mf, irc=True, hessian=True, maxsteps=50)
```

- [x] **Step 2: Run it** in the engine image (`docker run --rm -v "$PWD/docs/evidence/2026-11-28-geometric-irc-report:/r" <image> python -I /r/repro.py > docs/evidence/2026-11-28-geometric-irc-report/repro-output.txt 2>&1`, with the image from `qcw engine status`), and check that the output ends with the `AttributeError` at `geometric/optimize.py` line 1291.
- [x] **Step 3: Write `draft-issue.md`** for the geomeTRIC issue tracker, following the voice rules. Title: "IRC with a custom engine fails at optimize.py:1291 because the molecule has no topology". Body: the versions (geomeTRIC 1.1.1, PySCF 2.15.1, Python 3.12, Linux container); the reproduction above; the traceback from `repro-output.txt`; the cause as the probe found it (the molecule that `get_molecule_engine` returns for a custom engine has no topology built, so `M.molecules` falls through to `Molecule.__getattr__` at `molecule.py` line 1322); the workaround the workbench uses (calling `M.build_topology()` on that molecule before `run_optimizer` continues) and that with it both directions ran in 63 evaluations and ended at the two minima; and a question asking whether building the topology for custom engines in `get_molecule_engine`, or guarding the check at line 1291, is the fix the maintainers prefer. The draft offers no pull request.
- [x] **Step 4: Write the README**: what the folder holds, the date, and the sentence "This report is a draft for the developer's approval. It has not been posted." Add to `docs/decisions.md`, "Transition-state engine routes": "The IRC crash is drafted as an upstream report in docs/evidence/2026-11-28-geometric-irc-report/draft-issue.md for the developer to approve before it is posted. The topology step stays until the engine test test_the_irc_fails_without_the_topology_step_at_geometric_1_1_1 fails at a newer geomeTRIC, which shows the fix has arrived (Task 11)."
- [x] **Step 5: Commit**

```bash
git add docs/evidence/2026-11-28-geometric-irc-report docs/decisions.md
git commit -m "Draft the geomeTRIC report of the IRC crash through a custom engine, with a minimal reproduction, for the developer to approve before it is posted"
```

## Task 4: Barrier, rate and quasi-RRHO arithmetic in Python, with one fixture shared with the interface

**Files:**
- Create: `src/qchem_workbench/core/kinetics.py`, `tests/fixtures/barrier-arithmetic.json`
- Test: `tests/unit/test_kinetics.py`

**Interfaces:**
- Produces (used by Tasks 17, 20 and 22; Task 22's TypeScript twin uses the same names in camelCase):
  - Constants `R_J_PER_MOL_K = 8.314462618`, `K_B = 1.380649e-23`, `H_PLANCK = 6.62607015e-34`, `C_LIGHT = 299792458.0`, `HC_OVER_KB_CM_K` (= 1.4387768775039338), `B_AV_KG_M2 = 1e-44`, `QRRHO_W0_CM1 = 100.0`, `QRRHO_ALPHA = 4`, `STANDARD_CONCENTRATION_MOL_M3 = 1000.0`.
  - `standard_state_shift_kj_mol(temperature_k: float, pressure_pa: float) -> float`: RT ln(c° RT / p), the change of one species' Gibbs energy from the pressure standard state to 1 mol/L.
  - `eyring_rate_per_s(delta_g_kj_mol: float, temperature_k: float, kappa: float = 1.0) -> float` and `half_life_s(rate_per_s: float) -> float` (ln 2 / k).
  - `wigner_kappa(imaginary_cm1: float, temperature_k: float) -> float` (takes the magnitude).
  - `harmonic_entropy_j_mol_k(frequency_cm1, temperature_k)`, `free_rotor_entropy_j_mol_k(frequency_cm1, temperature_k)`, `qrrho_weight(frequency_cm1)`, and `qrrho_entropy_correction_j_mol_k(frequencies_cm1: Sequence[float], temperature_k: float) -> float` = Σ over real modes of [w S_V + (1 − w) S_R − S_V]; imaginary (negative) frequencies are skipped.

- [x] **Step 1: Write the fixture.** Every value below was computed on 2026-11-28 with the formulas of this task in Python 3.13 (`math` only).

```json
{
  "source": "Literal values from core/kinetics.py and web/app/src/chem/reaction.ts (R = 8.314462618 J/(mol K), kB = 1.380649e-23 J/K, h = 6.62607015e-34 J s, c = 299792458 m/s; quasi-RRHO after Grimme, Chem. Eur. J. 2012, 18, 9955)",
  "standard_state": [{"temperature_k": 298.15, "pressure_pa": 101325.0, "shift_kj_mol": 7.92587021575574}],
  "eyring": [
    {"delta_g_kj_mol": 80.0, "temperature_k": 298.15, "rate_per_s": 0.05996094108818976, "half_life_s": 11.559978345577893},
    {"delta_g_kj_mol": 100.0, "temperature_k": 298.15, "rate_per_s": 1.8794035111543023e-05, "half_life_s": 36881.23260630839}
  ],
  "kbt_over_h_per_s": {"temperature_k": 298.15, "value": 6212437991620.116},
  "wigner": [
    {"imaginary_cm1": 1199.7, "temperature_k": 298.15, "kappa": 2.396533467817564},
    {"imaginary_cm1": 500.0, "temperature_k": 298.15, "kappa": 1.2425749993904183}
  ],
  "qrrho": {
    "temperature_k": 298.15,
    "modes": [
      {"frequency_cm1": 50.0, "weight": 0.058823529411764705, "harmonic": 20.155941671479574, "rotor": 14.824481212878633},
      {"frequency_cm1": 100.0, "weight": 0.5, "harmonic": 14.452864283284777, "rotor": 11.944071287128974},
      {"frequency_cm1": 500.0, "weight": 0.998402555910543, "harmonic": 2.7535883615500696, "rotor": 5.254196430087629},
      {"frequency_cm1": 1500.0, "weight": 0.999980247303757, "harmonic": 0.04924095986472451, "rotor": 0.6871661845192417}
    ],
    "harmonic_total_j_mol_k": 37.41163527617915,
    "qrrho_total_j_mol_k": 31.1434008229168,
    "correction_j_mol_k": -6.268234453262348,
    "gibbs_change_kj_mol": 1.868874102240169
  },
  "barrier_hcn_hnc": {"source": "docs/evidence/2026-11-27-spectroscopy-ts-probe/probe-ts-cpu.txt, HF/def2-SVP",
    "ts_hartree": -92.72140066, "hcn_hartree": -92.8013889099, "hnc_hartree": -92.7858171779,
    "forward_kj_mol": 210.00912127500027, "reverse_kj_mol": 169.12554452294205, "reaction_kj_mol": 40.883576752058225},
  "bimolecular": {"g_a_hartree": -100.0, "g_b_hartree": -50.0, "g_ts_hartree": -149.97,
    "delta_g_1atm_kj_mol": 78.764989184373, "delta_g_1molar_kj_mol": 70.83911896861726}
}
```

The quasi-RRHO `gibbs_change_kj_mol` is −T × correction / 1000. The bimolecular case uses stand-in energies chosen for a round difference (0.03 hartree), not computed energies; its 1 mol/L value is the 1 atm value plus Δn × 7.92587021575574 with Δn = 1 − 2 = −1.

- [x] **Step 2: Write the failing tests**

```python
# tests/unit/test_kinetics.py
import json
from pathlib import Path

import pytest

from qchem_workbench.core.kinetics import (eyring_rate_per_s, free_rotor_entropy_j_mol_k, half_life_s,
                                           harmonic_entropy_j_mol_k, qrrho_entropy_correction_j_mol_k,
                                           qrrho_weight, standard_state_shift_kj_mol, wigner_kappa)
from qchem_workbench.core.units import HARTREE_TO_KJ_PER_MOL

F = json.loads((Path(__file__).parents[1] / "fixtures" / "barrier-arithmetic.json").read_text("utf-8"))


def test_one_species_gains_7_926_kj_mol_from_1_atm_to_1_mol_per_litre_at_298_15_k():
    case = F["standard_state"][0]
    assert standard_state_shift_kj_mol(case["temperature_k"], case["pressure_pa"]) == pytest.approx(case["shift_kj_mol"], rel=1e-12)


@pytest.mark.parametrize("case", F["eyring"], ids=lambda c: f"{c['delta_g_kj_mol']} kJ/mol")
def test_the_eyring_rate_and_half_life_match_the_literal_values(case):
    k = eyring_rate_per_s(case["delta_g_kj_mol"], case["temperature_k"])
    assert k == pytest.approx(case["rate_per_s"], rel=1e-12)
    assert half_life_s(k) == pytest.approx(case["half_life_s"], rel=1e-12)


def test_a_transmission_coefficient_multiplies_the_rate():
    assert eyring_rate_per_s(80.0, 298.15, kappa=2.0) == pytest.approx(2 * 0.05996094108818976, rel=1e-12)


@pytest.mark.parametrize("case", F["wigner"], ids=lambda c: str(c["imaginary_cm1"]))
def test_the_wigner_factor_depends_on_the_size_of_the_imaginary_frequency_only(case):
    assert wigner_kappa(case["imaginary_cm1"], case["temperature_k"]) == pytest.approx(case["kappa"], rel=1e-12)
    assert wigner_kappa(-case["imaginary_cm1"], case["temperature_k"]) == pytest.approx(case["kappa"], rel=1e-12)


@pytest.mark.parametrize("mode", F["qrrho"]["modes"], ids=lambda m: str(m["frequency_cm1"]))
def test_each_mode_has_the_literal_weight_and_entropies(mode):
    t = F["qrrho"]["temperature_k"]
    assert qrrho_weight(mode["frequency_cm1"]) == pytest.approx(mode["weight"], rel=1e-12)
    assert harmonic_entropy_j_mol_k(mode["frequency_cm1"], t) == pytest.approx(mode["harmonic"], rel=1e-10)
    assert free_rotor_entropy_j_mol_k(mode["frequency_cm1"], t) == pytest.approx(mode["rotor"], rel=1e-10)


def test_the_quasi_rrho_correction_skips_the_imaginary_mode():
    q = F["qrrho"]
    freqs = [-1199.7] + [m["frequency_cm1"] for m in q["modes"]]
    assert qrrho_entropy_correction_j_mol_k(freqs, q["temperature_k"]) == pytest.approx(q["correction_j_mol_k"], rel=1e-10)


def test_the_hcn_to_hnc_barrier_from_the_probe_is_210_009_kj_mol():
    b = F["barrier_hcn_hnc"]
    assert (b["ts_hartree"] - b["hcn_hartree"]) * HARTREE_TO_KJ_PER_MOL == pytest.approx(b["forward_kj_mol"], rel=1e-12)
```

- [x] **Step 3: Run them** (`python -m uv run --extra app pytest tests/unit/test_kinetics.py -q`): FAIL with `ModuleNotFoundError: No module named 'qchem_workbench.core.kinetics'`.
- [x] **Step 4: Implement**

```python
# src/qchem_workbench/core/kinetics.py
"""Barrier, rate and quasi-RRHO arithmetic for reaction sets (pure functions, no engine).

R, k_B and h are exact in the SI since 2019 (CODATA 2018 lists the same values); c is exact.
Quasi-RRHO after Grimme, Chem. Eur. J. 2012, 18, 9955: the vibrational entropy of each real
mode is interpolated between a harmonic oscillator and a free rotor with the weight
w = 1 / (1 + (w0/w)^alpha), w0 = 100 cm^-1, alpha = 4, and the rotor's moment of inertia is
limited by B_av = 1e-44 kg m^2 (provisional; docs/decisions.md, "Reaction sets"). The interface
computes the same values in web/app/src/chem/reaction.ts, and both read
tests/fixtures/barrier-arithmetic.json.
"""

import math
from collections.abc import Sequence

R_J_PER_MOL_K = 8.314462618
K_B = 1.380649e-23
H_PLANCK = 6.62607015e-34
C_LIGHT = 299792458.0
HC_OVER_KB_CM_K = H_PLANCK * C_LIGHT / K_B * 100
B_AV_KG_M2 = 1e-44
QRRHO_W0_CM1 = 100.0
QRRHO_ALPHA = 4
STANDARD_CONCENTRATION_MOL_M3 = 1000.0  # 1 mol/L


def standard_state_shift_kj_mol(temperature_k: float, pressure_pa: float) -> float:
    """G(1 mol/L) - G(pressure_pa) of one ideal-gas species, in kJ/mol."""
    rt = R_J_PER_MOL_K * temperature_k
    return rt * math.log(STANDARD_CONCENTRATION_MOL_M3 * rt / pressure_pa) / 1000.0


def eyring_rate_per_s(delta_g_kj_mol: float, temperature_k: float, kappa: float = 1.0) -> float:
    return kappa * K_B * temperature_k / H_PLANCK * math.exp(
        -delta_g_kj_mol * 1000.0 / (R_J_PER_MOL_K * temperature_k))


def half_life_s(rate_per_s: float) -> float:
    return math.log(2.0) / rate_per_s


def wigner_kappa(imaginary_cm1: float, temperature_k: float) -> float:
    u = HC_OVER_KB_CM_K * abs(imaginary_cm1) / temperature_k
    return 1.0 + u * u / 24.0


def harmonic_entropy_j_mol_k(frequency_cm1: float, temperature_k: float) -> float:
    x = HC_OVER_KB_CM_K * frequency_cm1 / temperature_k
    return R_J_PER_MOL_K * (x / math.expm1(x) - math.log(1.0 - math.exp(-x)))


def free_rotor_entropy_j_mol_k(frequency_cm1: float, temperature_k: float) -> float:
    nu = frequency_cm1 * 100.0 * C_LIGHT
    mu = H_PLANCK / (8.0 * math.pi ** 2 * nu)
    mu_eff = mu * B_AV_KG_M2 / (mu + B_AV_KG_M2)
    return R_J_PER_MOL_K * (0.5 + math.log(math.sqrt(
        8.0 * math.pi ** 3 * mu_eff * K_B * temperature_k / H_PLANCK ** 2)))


def qrrho_weight(frequency_cm1: float) -> float:
    return 1.0 / (1.0 + (QRRHO_W0_CM1 / frequency_cm1) ** QRRHO_ALPHA)


def qrrho_entropy_correction_j_mol_k(frequencies_cm1: Sequence[float], temperature_k: float) -> float:
    total = 0.0
    for f in frequencies_cm1:
        if f <= 0:
            continue  # an imaginary mode has no vibrational entropy at a saddle point
        w = qrrho_weight(f)
        s_v = harmonic_entropy_j_mol_k(f, temperature_k)
        total += w * s_v + (1.0 - w) * free_rotor_entropy_j_mol_k(f, temperature_k) - s_v
    return total
```

- [x] **Step 5: Run them** (PASS) and **commit**

```bash
git add src/qchem_workbench/core/kinetics.py tests/fixtures/barrier-arithmetic.json tests/unit/test_kinetics.py
git commit -m "Add the standard-state, Eyring, Wigner and quasi-RRHO arithmetic for barriers, with a fixture of literal values shared with the interface"
```

## Task 5: Classify stationary points, and compare structures by bonding graph and RMSD

**Files:**
- Create: `src/qchem_workbench/core/stationary.py`, `src/qchem_workbench/chem/compare.py`
- Test: `tests/unit/test_stationary.py`, `tests/unit/test_compare.py`

**Interfaces:**
- Produces:
  - `StationaryPoint = Literal["minimum", "first-order saddle", "higher-order saddle", "not stationary"]`.
  - `classify_stationary_point(frequencies_cm1: Sequence[float], is_stationary: bool) -> StationaryPoint` (a negative frequency is imaginary).
  - `NOISE_THRESHOLD_CM1 = 50.0` with the source "Workbench choice, provisional; design 2026-11-28 section 4.3 and chemist question 9".
  - `stationary_message(frequencies_cm1, is_stationary) -> str | None`: None for a first-order saddle, a minimum or a structure that is not stationary (the caller uses the existing residual-gradient warning for that); for a higher-order saddle, "This structure has {n} imaginary frequencies ({list}), so it is a higher-order saddle point and not a transition state. Displace it along the second imaginary mode and search again.", followed, when every imaginary frequency except the largest is below 50i cm⁻¹, by " The smaller ones ({list}) may come from integration-grid noise, and a finer grid (a higher grid_level) may remove them." Frequencies are written as `1199.7i` with one decimal and the list ends with ` cm⁻¹`.
  - `Fragment(atoms: tuple[int, ...], key: str, formula: str)` and `fragments(elements, coordinates_angstrom) -> tuple[Fragment, ...]`: connected components of `perceive_bonds`, ordered by their first atom; `key` is RDKit's canonical SMILES of the element-labelled graph with every bond single and no implicit hydrogens, built without sanitising; `formula` in Hill order.
  - `bond_set(elements, coordinates) -> frozenset[tuple[int, int]]` (0-based, i < j).
  - `best_rmsd(mol_a: Molecule, atoms_a, mol_b: Molecule, atoms_b) -> float` (RDKit `rdMolAlign.GetBestRMS` of the two fragments, all atoms).
  - `EndComparison(same_bonding: bool, compared_with: Literal["reactant", "product"], job_ids: tuple[str, ...], rmsd_angstrom: tuple[float, ...], unmatched_end: tuple[str, ...], unmatched_reference: tuple[str, ...], note: str | None)` (a frozen pydantic model, so results and API documents can carry it) and `compare_end(end: Molecule, references: Sequence[tuple[str, Molecule, int]], compared_with) -> EndComparison`, where each reference is `(job_id, molecule, count)`. The end's fragment keys and the references' fragment keys, each repeated `count` times, are compared as multisets; `same_bonding` is their equality; each matched fragment gets an RMSD, in the order of the end's fragments; unmatched fragments are listed by formula; `note` is "The bonding matches, but fragment {formula} differs by an RMSD of {r:.2f} Å, so this end may be another conformation." when any RMSD exceeds `CONFORMATION_NOTE_RMSD_ANGSTROM = 0.5` (provisional).

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_stationary.py
from qchem_workbench.core.stationary import classify_stationary_point, stationary_message

TS = [-1199.7, 2267.3, 2902.4]   # probe-ts-cpu.txt, HF/def2-SVP saddle point of HCN <-> HNC


def test_one_imaginary_frequency_at_a_stationary_structure_is_a_first_order_saddle():
    assert classify_stationary_point(TS, True) == "first-order saddle"
    assert stationary_message(TS, True) is None


def test_two_imaginary_frequencies_make_a_higher_order_saddle():
    assert classify_stationary_point([-1199.7, -320.0, 2267.3], True) == "higher-order saddle"


def test_a_small_second_imaginary_frequency_still_counts_and_the_message_suggests_a_finer_grid():
    freqs = [-1199.7, -30.0, 2267.3]
    assert classify_stationary_point(freqs, True) == "higher-order saddle"
    message = stationary_message(freqs, True)
    assert "2 imaginary frequencies (1199.7i, 30.0i cm⁻¹)" in message and "finer grid" in message


def test_a_second_imaginary_frequency_above_50i_gets_no_grid_suggestion():
    assert "finer grid" not in stationary_message([-1199.7, -60.0, 2267.3], True)


def test_no_imaginary_frequency_at_a_stationary_structure_is_a_minimum():
    assert classify_stationary_point([2267.3, 2902.4], True) == "minimum"


def test_a_structure_with_a_large_residual_gradient_is_not_stationary_whatever_its_frequencies():
    assert classify_stationary_point(TS, False) == "not stationary"
```

```python
# tests/unit/test_compare.py
import pytest

from qchem_workbench.chem.compare import bond_set, compare_end, fragments
from qchem_workbench.core.molecule import Molecule


def mol(elements, coords):
    return Molecule(elements=tuple(elements), coordinates_angstrom=tuple(tuple(map(float, c)) for c in coords),
                    charge=0, multiplicity=1)


HCN = mol("CNH", [(0, 0, 0), (1.156, 0, 0), (-1.065, 0, 0)])
HNC = mol("CNH", [(1.17, 0, 0), (0, 0, 0), (-0.995, 0, 0)])
H2_A = mol("HH", [(0, 0, 0), (0.74, 0, 0)])
H2_B = mol("HH", [(0, 0, 0), (0.84, 0, 0)])


def test_hcn_and_hnc_have_different_bonds_with_the_same_atom_order():
    assert bond_set(HCN.elements, HCN.coordinates_angstrom) == frozenset({(0, 1), (0, 2)})
    assert bond_set(HNC.elements, HNC.coordinates_angstrom) == frozenset({(0, 1), (1, 2)})


def test_an_end_that_is_hnc_matches_an_hnc_product_and_not_an_hcn_reactant():
    assert compare_end(HNC, [("job-p", HNC, 1)], "product").same_bonding is True
    c = compare_end(HNC, [("job-r", HCN, 1)], "reactant")
    assert c.same_bonding is False and c.unmatched_end == ("CHN",) and c.unmatched_reference == ("CHN",)


def test_two_hydrogen_molecules_0_1_angstrom_apart_in_length_have_an_rmsd_of_0_05_angstrom():
    c = compare_end(H2_A, [("job-h2", H2_B, 1)], "reactant")
    assert c.same_bonding is True and c.rmsd_angstrom == pytest.approx((0.05,), abs=1e-6)


def test_an_end_with_two_fragments_matches_two_reactant_jobs_in_any_order():
    far = mol("CNHHH", [(0, 0, 0), (1.156, 0, 0), (-1.065, 0, 0), (10, 0, 0), (10.74, 0, 0)])
    assert [f.formula for f in fragments(far.elements, far.coordinates_angstrom)] == ["CHN", "H2"]
    assert compare_end(far, [("job-h2", H2_A, 1), ("job-hcn", HCN, 1)], "reactant").same_bonding is True


def test_a_reference_counted_twice_needs_two_matching_fragments():
    two_h2 = mol("HHHH", [(0, 0, 0), (0.74, 0, 0), (10, 0, 0), (10.74, 0, 0)])
    assert compare_end(two_h2, [("job-h2", H2_A, 2)], "reactant").same_bonding is True
    assert compare_end(two_h2, [("job-h2", H2_A, 1)], "reactant").same_bonding is False
```

Read `core/molecule.py` and change the keyword names in `mol()` to the model's own if they differ (the coordinates stay). The second assertion of the HCN case works because both graphs have formula CHN but different canonical keys (C bonded to N and H against N bonded to C and H).

- [x] **Step 2: Run them (FAIL), Step 3: implement.** `fragments()` builds an `RWMol` with one atom per element (`SetNoImplicit(True)`, `SetNumExplicitHs(0)`), adds single bonds from `perceive_bonds`, splits it with `Chem.GetMolFrags(mol, asMols=False, sanitizeFrags=False)`, and takes `Chem.MolToSmiles(sub, canonical=True)` of each fragment's sub-molecule built the same way (no sanitisation, so unusual valences at a saddle point are kept). `best_rmsd()` builds each fragment's molecule with a conformer from its coordinates and calls `rdMolAlign.GetBestRMS(probe, ref)`. `compare_end()` pairs fragments by key in the end's order, taking each reference fragment once per count. **Step 4: run them (PASS) and commit**

```bash
git add src/qchem_workbench/core/stationary.py src/qchem_workbench/chem/compare.py tests/unit/test_stationary.py tests/unit/test_compare.py
git commit -m "Classify stationary points with the noise-threshold message, and compare IRC ends with reactants and products by fragment bonding graphs and RMSD"
```

## Task 6: Path lengths, scan grids and scan guesses

**Files:**
- Create: `src/qchem_workbench/core/paths.py`
- Test: `tests/unit/test_paths.py`

**Interfaces:**
- Produces:
  - `mass_weighted_step(a_bohr: Sequence[Sequence[float]], b_bohr, masses_amu: Sequence[float]) -> float` = sqrt(Σᵢ mᵢ |bᵢ − aᵢ|²), in bohr amu^½, and `cumulative_path(frames_bohr, masses_amu) -> list[float]`, which starts at 0.
  - `scan_values(start: float, stop: float, points: int, kind: Literal["distance", "angle", "dihedral"]) -> tuple[float, ...]`: evenly spaced; a dihedral value is wrapped into (−180, 180].
  - `serpentine(shape: tuple[int, ...]) -> tuple[tuple[int, ...], ...]`: the visiting order of a one- or two-coordinate grid.
  - `scan_guess_1d(energies: Sequence[float | None]) -> tuple[int | None, str | None]`: the index of the highest energy that is not None, with the warning "The highest point is at the end of the scan range, so the barrier may lie outside it. Extend the range and scan again." when it is the first or last point; `(None, "No point of the scan converged.")` when every energy is None.
  - `scan_saddles_2d(energies: Sequence[Sequence[float | None]]) -> tuple[tuple[int, int], ...]`: interior points whose four neighbours all have energies and that are a maximum along one coordinate and a minimum along the other, lowest first.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_paths.py
import pytest

from qchem_workbench.core.paths import (cumulative_path, mass_weighted_step, scan_guess_1d, scan_saddles_2d,
                                        scan_values, serpentine)

M_H = 1.00782503223  # amu, the mass of 1H that PySCF uses


def test_a_hydrogen_atom_moved_0_1_bohr_travels_0_100390_bohr_amu_half():
    assert mass_weighted_step([[0, 0, 0]], [[0.1, 0, 0]], [M_H]) == pytest.approx(0.10039048920241399, rel=1e-12)


def test_the_path_adds_up_its_steps_from_zero():
    frames = [[[0, 0, 0]], [[0.1, 0, 0]], [[0.2, 0, 0]]]
    assert cumulative_path(frames, [M_H]) == pytest.approx([0.0, 0.10039048920241399, 0.20078097840482798], rel=1e-12)


def test_eleven_distance_points_from_1_to_2_angstrom_are_0_1_apart():
    assert scan_values(1.0, 2.0, 11, "distance") == pytest.approx((1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2.0))


def test_a_dihedral_scan_across_180_degrees_wraps_its_values():
    assert scan_values(150.0, 210.0, 3, "dihedral") == pytest.approx((150.0, 180.0, -150.0))


def test_a_two_coordinate_grid_is_visited_in_serpentine_order():
    assert serpentine((2, 3)) == ((0, 0), (0, 1), (0, 2), (1, 2), (1, 1), (1, 0))


def test_the_guess_of_a_one_coordinate_scan_is_its_highest_converged_point():
    assert scan_guess_1d([-1.0, -0.9, None, -0.95, -1.1]) == (1, None)


def test_a_maximum_at_the_end_of_the_range_comes_with_a_warning():
    index, warning = scan_guess_1d([-1.0, -0.9, -0.8])
    assert index == 2 and "end of the scan range" in warning


def test_the_centre_of_a_saddle_shaped_grid_is_its_saddle_point():
    assert scan_saddles_2d([[0.0, 5.0, 0.0], [3.0, 4.0, 3.0], [0.0, 5.0, 0.0]]) == ((1, 1),)


def test_a_grid_with_a_missing_neighbour_has_no_saddle_there():
    assert scan_saddles_2d([[0.0, 5.0, 0.0], [3.0, 4.0, None], [0.0, 5.0, 0.0]]) == ()
```

In the saddle case the centre's column (5, 4, 5) has its minimum at the centre and its row (3, 4, 3) its maximum.

- [x] **Step 2: Run them (FAIL), Step 3: implement** (pure Python without numpy, so the host and the runner share it), **Step 4: run them (PASS) and commit**

```bash
git add src/qchem_workbench/core/paths.py tests/unit/test_paths.py
git commit -m "Add mass-weighted IRC path lengths, scan grids with wrapped dihedrals and serpentine order, and the guesses of one- and two-coordinate scans"
```

## Task 7: Resolve the `ts` and `scan` tasks and their sub-tables

**Files:**
- Create: `src/qchem_workbench/core/ts_settings.py`
- Modify: `src/qchem_workbench/core/calculation.py`, `src/qchem_workbench/core/defaults.py` (nothing moves; the new defaults are kept in `ts_settings.py` beside their resolver, as UV-Vis and NMR keep theirs), the host-side check that already runs `check_basis_covers` before a job is written (read `docs/decisions.md`, "Basis-set names and element coverage are checked on the host before a job is written", for its place), `src/qchem_workbench/core/paths.py` (`measure()`), `src/qchem_workbench/validation/geometry.py` (imports `distance`, `angle_degrees` and `dihedral_degrees` from `core/paths.py` instead of defining them)
- Test: `tests/unit/test_ts_settings.py`, `tests/unit/test_calculation.py`

**Interfaces:**
- Produces:

```python
# core/calculation.py
class Task(StrEnum):
    SINGLE_POINT = "single-point"; OPT = "opt"; FREQ = "freq"; OPT_FREQ = "opt-freq"
    TS = "ts"; SCAN = "scan"
CalculationRequest.ts: TsRequest | None = None
CalculationRequest.scan: ScanRequest | None = None
ResolvedCalculation.ts: dict[str, ResolvedSetting] | None = None
ResolvedCalculation.scan: dict[str, ResolvedSetting] | None = None
_HESSIAN_TASKS = (Task.FREQ, Task.OPT_FREQ, Task.TS)

# core/ts_settings.py
class TsRequest(BaseModel):          # extra="forbid"
    irc: bool | None = None
    irc_max_steps: int | None = Field(default=None, ge=10, le=2000)
    hessian_restarts: int | None = Field(default=None, ge=0, le=3)
class ScanCoordinateRequest(BaseModel):   # extra="forbid"
    kind: Literal["distance", "angle", "dihedral"]
    atoms: tuple[int, ...]           # 1-based: 2, 3 or 4 distinct atoms by kind
    start: float
    stop: float
    points: int = Field(ge=2, le=51)
class ScanRequest(BaseModel):        # extra="forbid"
    coordinates: list[ScanCoordinateRequest] = Field(min_length=1, max_length=2)
TS_DEFAULTS: dict[str, Default]      # irc, irc_max_steps, hessian_restarts
TS_FIXED: dict[str, ResolvedSetting] # origin "method": ts_optimizer, ts_coordinate_system, ts_initial_hessian,
                                     # ts_hessian_update, ts_trust_radius_angstrom, imaginary_noise_threshold_cm1
SCAN_FIXED: dict[str, ResolvedSetting]  # scan_constraint ("$set"), scan_start ("previous point"), scan_order ("serpentine")
MAX_SCAN_POINTS = 441
def resolve_ts(request: TsRequest | None) -> dict[str, ResolvedSetting]
def resolve_scan(request: ScanRequest) -> dict[str, ResolvedSetting]   # one setting "coordinates" (user) plus SCAN_FIXED
def check_scan_atoms(molecule: Molecule, scan: dict[str, ResolvedSetting]) -> None   # SettingError naming the atom

# core/paths.py (moved here from validation/geometry.py, unchanged)
def distance(a, b) -> float; def angle_degrees(a, b, c) -> float; def dihedral_degrees(a, b, c, d) -> float
def measure(kind: str, atoms_1based: Sequence[int], coordinates_angstrom) -> float
```

The defaults and their sources:

| Key | Value | Source (all provisional) |
|---|---|---|
| `irc` | `true` | Design 2026-11-28 section 4.4: confirming the connection is part of a correct result. |
| `irc_max_steps` | 300 | Workbench choice; the HCN to HNC IRC of the probe of 2026-11-27 took 63 evaluations for both directions (docs/evidence/2026-11-27-spectroscopy-ts-probe). |
| `hessian_restarts` | 0 | Workbench choice; the search tier measures how many failed searches one restart recovers (Task 29). |
| `ts_optimizer` | "geomeTRIC 1.1.1, transition=True (partitioned rational-function step after Bofill)" | geomeTRIC 1.1.1 `geometric/step.py`; design section 4.1. |
| `ts_hessian_update` | "MSP/Bofill" | geomeTRIC 1.1.1 default for `transition=True` (`get_hessian_update_msp`). |
| `ts_initial_hessian` | "analytic, at the guess" | PySCF 2.15.1 analytic Hessians; design section 4.4. |
| `ts_coordinate_system` | "tric" | geomeTRIC 1.1.1 default (Wang and Song, J. Chem. Phys. 2016, 144, 214108). |
| `ts_trust_radius_angstrom` | `{"initial": 0.01, "maximum": 0.03}` | geomeTRIC 1.1.1 `params.py` defaults for `transition=True`. |
| `imaginary_noise_threshold_cm1` | 50.0 | Workbench choice; design section 4.3 and chemist question 9. |

Rules:
- `task = "ts"` accepts an optional `[calculation.ts]`; `task = "scan"` requires `[calculation.scan]` ("A scan job needs a [calculation.scan] section that names the coordinate to scan."). Any other task with either sub-table is refused ("[calculation.ts] belongs to a job with task = \"ts\".", and the same for scan).
- A `ts` or `scan` job with `[calculation.uv_vis]` or `[calculation.nmr]` is refused with settled point 13's sentence.
- A coordinate needs 2 atoms for a distance, 3 for an angle and 4 for a dihedral, all distinct and at least 1 ("A dihedral needs four different atoms; this one names 1, 2, 2, 4."). A distance range lies within 0.3 to 10 Å, an angle range within 1 to 179 degrees; a dihedral may take any values, which `scan_values` wraps. The total number of points is at most 441 ("This scan has 2601 points; a scan can have at most 441. Use fewer points per coordinate.").
- `check_scan_atoms` refuses an atom number above the molecule's atom count ("Atom 9 is not in this molecule, which has 3 atoms.").
- `measure()` takes 1-based atom numbers, as the job file does.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_ts_settings.py
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.errors import SettingError
from qchem_workbench.core.paths import measure
from qchem_workbench.core.ts_settings import check_scan_atoms

WATER = ((0, 0, 0.1173), (0, 0.7572, -0.4692), (0, -0.7572, -0.4692))
SCAN_OH = {"coordinates": [{"kind": "distance", "atoms": [1, 2], "start": 0.9, "stop": 1.1, "points": 3}]}


def test_a_ts_job_resolves_irc_on_with_300_steps_and_no_restarts_each_provisional():
    calc = resolve(CalculationRequest(task=Task.TS))
    assert {k: calc.ts[k].value for k in ("irc", "irc_max_steps", "hessian_restarts")} == {
        "irc": True, "irc_max_steps": 300, "hessian_restarts": 0}
    assert all(calc.ts[k].provisional for k in ("irc", "irc_max_steps", "hessian_restarts"))
    assert calc.ts["imaginary_noise_threshold_cm1"].value == 50.0


def test_a_ts_job_with_r2scan_3c_uses_the_hessian_grid_level_5():
    assert resolve(CalculationRequest(task=Task.TS)).value("grid_level") == 5


def test_a_scan_job_keeps_the_grid_level_3_because_it_computes_no_hessian():
    assert resolve(CalculationRequest(task=Task.SCAN, scan=SCAN_OH)).value("grid_level") == 3


def test_a_scan_job_without_its_section_is_refused_with_the_reason():
    with pytest.raises(SettingError, match=r"\[calculation.scan\]"):
        resolve(CalculationRequest(task=Task.SCAN))


def test_a_ts_section_on_an_opt_job_is_refused():
    with pytest.raises(SettingError, match='task = "ts"'):
        resolve(CalculationRequest(task=Task.OPT, ts={"irc": False}))


def test_a_property_step_on_a_ts_job_is_refused_with_the_reason():
    with pytest.raises(SettingError, match="runs at a minimum"):
        resolve(CalculationRequest(task=Task.TS, nmr={}))


def test_a_dihedral_with_a_repeated_atom_is_refused_naming_the_atoms():
    bad = {"coordinates": [{"kind": "dihedral", "atoms": [1, 2, 2, 4], "start": 0, "stop": 180, "points": 7}]}
    with pytest.raises(SettingError, match="1, 2, 2, 4"):
        resolve(CalculationRequest(task=Task.SCAN, scan=bad))


def test_a_scan_with_more_than_441_points_is_refused():
    big = {"coordinates": [{"kind": "distance", "atoms": [1, 2], "start": 1, "stop": 2, "points": 51},
                           {"kind": "distance", "atoms": [2, 3], "start": 1, "stop": 2, "points": 51}]}
    with pytest.raises(SettingError, match="2601 points"):
        resolve(CalculationRequest(task=Task.SCAN, scan=big))


def test_an_atom_number_beyond_the_molecule_is_refused(water):
    calc = resolve(CalculationRequest(task=Task.SCAN, scan={"coordinates": [
        {"kind": "distance", "atoms": [1, 9], "start": 1, "stop": 2, "points": 3}]}))
    with pytest.raises(SettingError, match="Atom 9 is not in this molecule, which has 3 atoms"):
        check_scan_atoms(water, calc.scan)


def test_the_water_o_h_distance_and_angle_are_measured_with_1_based_atoms():
    assert measure("distance", (1, 2), WATER) == pytest.approx(0.9577755948028744, rel=1e-12)
    assert measure("angle", (2, 1, 3), WATER) == pytest.approx(104.47983881836642, rel=1e-12)
```

Use the `water` fixture from `tests/conftest.py` (read it; if it has another name, use that). The values were computed with Python's `math` on 2026-11-28 for the coordinates above.

- [x] **Step 2: Run them (FAIL), Step 3: implement** in the UV-Vis and NMR resolvers' pattern (read `core/uvvis.py` and `core/nmr_step.py` first), add the keys to `provisional_defaults()` with the prefixes `ts.` and `scan.`, move the three geometry functions and run the existing validation geometry tests to show nothing changed, **Step 4: run the host suite (PASS), regenerate `docs/schemas`, and commit**

```bash
git add src/qchem_workbench/core src/qchem_workbench/validation/geometry.py src/qchem_workbench/jobs tests docs/schemas
git commit -m "Resolve the ts and scan tasks with their sub-tables, defaults and sources, use the Hessian grid for ts jobs, and refuse property steps and malformed scan coordinates"
```

## Task 8: The transition-state, IRC and scan blocks in the result

**Files:**
- Modify: `src/qchem_workbench/core/result.py`, `src/qchem_workbench/core/progress.py`, `docs/decisions.md` (the schema sentence, if the version changes)
- Modify: `tests/helpers.py` (builders `ts_result()`, `scan_result()`)
- Test: `tests/unit/test_result_ts.py`, `tests/invariants/test_invariants.py`

**Interfaces:**
- Produces:

```python
FailureReason += "ts_search_not_converged", "scan_not_converged"

class Vibrations:                       # existing model, two additions
    # Cartesian displacements of each mode, one row per atom, in the order of frequencies_cm1, as
    # PySCF 2.15.1 thermo.harmonic_analysis returns norm_mode (normalisation recorded in
    # docs/decisions.md, "Transition-state engine routes"). None in results written before them.
    normal_modes: tuple[tuple[tuple[float, float, float], ...], ...] | None = None
    @computed_field
    @property
    def stationary_point(self) -> StationaryPoint: ...   # classify_stationary_point(frequencies, residual_gradient.is_stationary)

class Thermochemistry:                  # one addition
    # The imaginary frequency (cm^-1, negative) left out of the vibrational terms at a first-order
    # saddle in a ts job; None otherwise.
    excluded_imaginary_cm1: float | None = None

class TsSearch(BaseModel):              # frozen, extra="forbid"
    guess_molecule_hash: str
    guess_imaginary_count: int = Field(ge=0)               # imaginary frequencies of the projected Hessian at the guess
    guess_lowest_frequencies_cm1: tuple[float, ...]         # the three lowest, imaginary ones negative
    converged: bool
    restarts: int = Field(ge=0)
    trajectory: tuple[OptimisationStep, ...]
    hessian_route: Literal["file", "pyscf"]                 # Task 2, route A or B
    guess_source: Literal["structure", "interpolation"] = "structure"

class IrcPoint(BaseModel):              # frozen, extra="forbid"
    direction: Literal["forward", "backward"]
    path_bohr_amu: float = Field(ge=0)                      # distance from the saddle point along this direction
    energy_hartree: float
    coordinates_angstrom: tuple[tuple[float, float, float], ...]

class IrcEnd(BaseModel):                # frozen, extra="forbid"
    direction: Literal["forward", "backward"]
    last_energy_hartree: float
    optimised: Molecule | None
    optimised_energy_hartree: float | None
    optimisation_converged: bool | None
    fragments: tuple[str, ...]                              # formulas of the optimised end (or the last IRC point)
    bonds: tuple[tuple[int, int], ...]                      # 0-based, of the same structure
    problem: str | None = None

class Irc(BaseModel):                   # frozen, extra="forbid"
    points: tuple[IrcPoint, ...]
    ends: tuple[IrcEnd, IrcEnd]                             # forward, backward
    evaluations: int = Field(ge=0)
    topology_step: bool
    problem: str | None = None

class ScanCoordinate(BaseModel):        # frozen, extra="forbid"
    kind: Literal["distance", "angle", "dihedral"]
    atoms: tuple[int, ...]                                  # 1-based
    values: tuple[float, ...]
    unit: Literal["angstrom", "degree"]

class ScanPoint(BaseModel):             # frozen, extra="forbid"
    grid_index: tuple[int, ...]
    targets: tuple[float, ...]
    achieved: tuple[float, ...] | None
    energy_hartree: float | None
    converged: bool
    steps: int = Field(ge=0)
    coordinates_angstrom: tuple[tuple[float, float, float], ...] | None

class Scan(BaseModel):                  # frozen, extra="forbid"
    coordinates: tuple[ScanCoordinate, ...] = Field(min_length=1, max_length=2)
    points: tuple[ScanPoint, ...]                           # in visiting (serpentine) order
    guess_point: int | None                                 # index into points
    guess_warning: str | None
    saddle_points: tuple[int, ...] = ()                     # two-coordinate scans: indices into points, lowest first

Result.ts_search: TsSearch | None = None
Result.irc: Irc | None = None
Result.scan: Scan | None = None
Provenance.settings_ts: dict[str, ResolvedSetting] | None = None
Provenance.settings_scan: dict[str, ResolvedSetting] | None = None

# core/progress.py
Stage = Literal["scf", "optimisation", "final_scf", "hessian", "ir_intensities",
                "ts_hessian", "ts_search", "irc", "irc_ends", "scan"]
```

Validator rules added to `Result._consistent`:
1. Thermochemistry needs a minimum, or a first-order saddle in a `ts` job whose `excluded_imaginary_cm1` equals that saddle's imaginary frequency; `excluded_imaginary_cm1` is None everywhere else. The thermochemistry-warning rule widens the same way.
2. `normal_modes`, when present, has one mode per frequency and one row per atom of `final_molecule`.
3. `ts_search` and `irc` appear only in `ts` jobs; `scan` only in `scan` jobs; a completed `ts` job has `ts_search` with `converged` True and has vibrations; `irc` needs vibrations whose `stationary_point` is "first-order saddle".
4. A scan has as many points as the product of its coordinates' value counts, each point's coordinates have one row per atom of `final_molecule`, and `guess_point` names a converged point.
5. `optimisation_trajectory` stays None in `ts` and `scan` jobs (the search keeps its own trajectory in `ts_search`).

Schema version: apply NMR Task 7's rule (read `CHANGELOG.md` and `git tag`): if a release since the NMR plan published the current version, raise it by one, add `Literal[...]` for the new number to the reader, and add the sentence "Version <n> adds the transition-state, IRC and scan blocks" to the decision record; otherwise keep it. Say which in the commit message.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_result_ts.py
import pytest
from pydantic import ValidationError

from tests.helpers import scan_result, ts_result


def test_one_imaginary_frequency_at_a_stationary_structure_reads_as_a_first_order_saddle():
    assert ts_result(frequencies=(-1199.7, 2267.3, 2902.4)).vibrations.stationary_point == "first-order saddle"


def test_thermochemistry_at_a_first_order_saddle_in_a_ts_job_leaves_out_the_imaginary_mode():
    r = ts_result(frequencies=(-1199.7, 2267.3, 2902.4), thermochemistry=True)
    assert r.thermochemistry.excluded_imaginary_cm1 == -1199.7


def test_thermochemistry_at_a_higher_order_saddle_is_refused():
    with pytest.raises(ValidationError, match="first-order saddle"):
        ts_result(frequencies=(-1199.7, -320.0, 2902.4), thermochemistry=True)


def test_thermochemistry_at_a_saddle_outside_a_ts_job_is_refused():
    with pytest.raises(ValidationError, match="minimum"):
        ts_result(frequencies=(-1199.7, 2267.3, 2902.4), thermochemistry=True, task="freq")


def test_an_irc_at_a_higher_order_saddle_is_refused():
    with pytest.raises(ValidationError, match="IRC"):
        ts_result(frequencies=(-1199.7, -320.0, 2902.4), irc=True)


def test_normal_modes_need_one_row_per_atom():
    with pytest.raises(ValidationError, match="one row per atom"):
        ts_result(frequencies=(-1199.7, 2267.3, 2902.4), mode_rows=2)


def test_a_scan_needs_as_many_points_as_its_grid():
    with pytest.raises(ValidationError, match="3 points"):
        scan_result(values=(0.9, 1.0, 1.1), energies=(-76.0, -76.1))


def test_a_scan_guess_must_be_a_converged_point():
    with pytest.raises(ValidationError, match="converged"):
        scan_result(values=(0.9, 1.0, 1.1), energies=(-76.0, None, -76.2), guess_point=1)


def test_a_result_written_before_these_blocks_still_reads(v1_result_json):
    ...  # read the literal version-1 result document of tests/fixtures (the existing fixture) and expect no error
```

Write the last test fully with the existing version-1 result fixture (read `tests/unit/test_result_and_bundle.py` for its name). `ts_result(...)` builds a three-atom HCN result in a `ts` job (task, method `hf`, basis `def2-svp`, grid None) with a stationary residual gradient of 1e-5 hartree/bohr on each atom, normal modes of three rows each unless `mode_rows` is given, the given frequencies (default `(-1199.7, 2267.3, 2902.4)`), an energy (default −92.72140066), a `TsSearch` with two steps, and with `irc=True` an `Irc` of two points per direction with ends at the HCN and HNC literals of Task 5; `scan_result(...)` builds a water `scan` job with one distance coordinate. Write both in `tests/helpers.py` with literal values.

```python
# tests/invariants/test_invariants.py (add)
def test_a_structure_is_presented_as_a_transition_state_only_with_exactly_one_imaginary_frequency_and_a_stationary_gradient():
    from qchem_workbench.core.stationary import classify_stationary_point
    for freqs, stationary, expected in (((-1199.7, 2267.3), True, True), ((-1199.7, -30.0), True, False),
                                        ((-1199.7, 2267.3), False, False), ((2267.3,), True, False)):
        assert (classify_stationary_point(freqs, stationary) == "first-order saddle") is expected


def test_thermochemistry_at_a_transition_state_leaves_out_the_imaginary_mode():
    r = ts_result(frequencies=(-1199.7, 2267.3, 2902.4), thermochemistry=True)
    assert r.thermochemistry.excluded_imaginary_cm1 == r.vibrations.frequencies_cm1[0] < 0
```

- [x] **Step 2: Run them (FAIL), Step 3: implement** the models and rules, **Step 4: regenerate** `docs/schemas` and the OpenAPI document, run the host suite (PASS), and **commit**

```bash
git add src/qchem_workbench/core tests docs/schemas docs/api docs/decisions.md
git commit -m "Add normal modes, the stationary-point classification, the TS search, IRC and scan blocks to the result, and allow thermochemistry at a first-order saddle in a ts job without the imaginary mode"
```

## Task 9: Normal modes and thermochemistry at a first-order saddle in the frequency code

**Files:**
- Modify: `src/qchem_workbench/runner/frequencies.py`
- Test: `tests/engine/test_engine_frequencies.py`, `tests/unit/test_frequencies_saddle.py`

**Interfaces:**
- Produces: `vibrational_analysis(...)` fills `Vibrations.normal_modes` from `modes["norm_mode"]` for every frequency job; `harmonic_analysis_with_ir(mf, calc, device, progress=None, *, saddle_allowed: bool = False, return_hessian: bool = False)` returns, as a fourth element when `return_hessian` is True, the (natm, natm, 3, 3) Hessian it computed (Task 13 passes it to the IRC), and returns RRHO thermochemistry with `excluded_imaginary_cm1` when `saddle_allowed` is True and the structure is a first-order saddle, by passing only the positive entries of `freq_au` to `rrho_thermochemistry`, whatever `thermo.thermo` does with imaginary modes itself (Task 2 recorded it). `Task.TS` jobs call it with `saddle_allowed=True`; every other caller keeps the default.
- Produces: `real_mode_frequencies_au(freq_au) -> np.ndarray` (the positive real entries), so the unit test needs no engine.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_frequencies_saddle.py
import numpy as np

from qchem_workbench.runner.frequencies import real_mode_frequencies_au


def test_the_imaginary_mode_is_left_out_of_the_frequencies_thermochemistry_uses():
    # PySCF returns an imaginary mode as a negative real number when imaginary_freq=False.
    assert real_mode_frequencies_au(np.array([-0.005466, 0.010330, 0.013224])).tolist() == [0.010330, 0.013224]
```

```python
# tests/engine/test_engine_frequencies.py (add)
def test_a_water_frequency_job_records_three_normal_modes_of_three_atoms(make_bundle, water):
    r = run_and_read(make_bundle(water, task="freq", method="hf", basis="def2-svp", device="cpu"))
    modes = r.vibrations.normal_modes
    assert len(modes) == 3 and all(len(m) == 3 for m in modes)
    assert r.vibrations.stationary_point == "not stationary" or r.vibrations.stationary_point == "minimum"
```

Use the file's existing helper that runs a bundle and reads its result (read the file; `run_and_read` stands for it). The water fixture is not optimised at HF/def2-SVP, so the second line accepts either classification; Task 10's engine test checks a saddle point.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the host tests and `bash scripts/engine-tests.sh tests/engine/test_engine_frequencies.py -v` (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench/runner/frequencies.py tests
git commit -m "Record normal modes in every frequency result, and compute thermochemistry at a first-order saddle of a ts job from its real modes only"
```

## Task 10: The transition-state search in the engine

**Files:**
- Create: `src/qchem_workbench/runner/hessian_file.py`, `src/qchem_workbench/runner/ts.py`
- Test: `tests/engine/test_engine_ts.py`, `tests/unit/test_hessian_file.py`

**Interfaces:**
- Consumes: `build_scf`, `run_scf`, `to_numpy` (`runner/engine.py`); `step_callback` (`runner/optimise.py`); Task 2's route record.
- Produces:
  - `write_hessian(path: Path, hessian: np.ndarray) -> None`: takes PySCF's (natm, natm, 3, 3) Hessian, writes the (3N, 3N) Cartesian matrix in hartree/bohr² with `numpy.savetxt`, as `_make_hessian` does (route A). The unit test checks the layout.
  - `guess_analysis(mf) -> tuple[np.ndarray, int, tuple[float, ...]]`: the Hessian at the guess (natm, natm, 3, 3), the number of imaginary frequencies of PySCF's projected harmonic analysis, and its three lowest frequencies.
  - `search_ts(molecule, calc, device, progress, fields) -> Molecule`: SCF and Hessian at the guess (`progress.stage("ts_hessian")`), geomeTRIC with `transition=True`, `hessian="file:<path>"` (route A; `hessian=True` under route B), `maxsteps=opt_max_steps`, `assert_convergence=True`, the `opt_convergence` thresholds and `step_callback` into a trajectory list (`progress.stage("ts_search")`); on non-convergence with restarts left, a new Hessian at the last structure and a new search whose trajectory continues the step numbering; `fields["ts_search"]` is a `TsSearch` from the start (so a failure keeps it). It raises `CalculationFailed("ts_search_not_converged", ...)` with `partial_molecule` set to the last structure and the suggestions "Run a relaxed scan along the bond that forms or breaks, and start from its highest point.", "Build a guess closer to the saddle point in the 3D editor, for example by setting the forming and breaking bonds to intermediate lengths.", "Set hessian_restarts = 1 in [calculation.ts] to restart from the last structure with a fresh Hessian."
  - The temporary Hessian file is written in a `tempfile.TemporaryDirectory()` and removed after the search.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_hessian_file.py
import numpy as np

from qchem_workbench.runner.hessian_file import write_hessian


def test_the_hessian_file_is_the_3n_by_3n_cartesian_matrix_in_atom_major_order(tmp_path):
    h = np.zeros((2, 2, 3, 3))
    h[0, 1, 2, 0] = 7.0   # atom 0 z, atom 1 x
    write_hessian(tmp_path / "h.txt", h)
    flat = np.loadtxt(tmp_path / "h.txt")
    assert flat.shape == (6, 6) and flat[2, 3] == 7.0 and np.count_nonzero(flat) == 1
```

```python
# tests/engine/test_engine_ts.py
import pytest

from qchem_workbench.core.molecule import Molecule

GUESS = Molecule.from_xyz("3\nHCN TS guess (probe_ts.py)\nC 0 0 0\nN 1.18 0 0\nH 0.40 1.13 0\n", charge=0, multiplicity=1)
MIDWAY = Molecule.from_xyz("3\nHCN TS guess (probe.py)\nC 0 0 0\nN 1.18 0 0\nH 0.59 1.05 0\n", charge=0, multiplicity=1)


def test_the_hcn_to_hnc_saddle_point_is_found_from_the_probe_guess(make_bundle):
    # Literal values: docs/evidence/2026-11-27-spectroscopy-ts-probe/probe-ts-cpu.txt (HF/def2-SVP, TRIC).
    r = run_and_read(make_bundle(GUESS, task="ts", method="hf", basis="def2-svp", device="cpu", ts={"irc": False}))
    assert r.status == "completed"
    assert r.energy_hartree == pytest.approx(-92.72140066, abs=1e-6)
    assert r.vibrations.stationary_point == "first-order saddle"
    assert r.vibrations.frequencies_cm1 == pytest.approx((-1199.7, 2267.3, 2902.4), abs=0.5)
    assert r.ts_search.guess_imaginary_count == 1 and r.ts_search.converged
    assert len(r.ts_search.trajectory) <= 10
    assert r.thermochemistry.excluded_imaginary_cm1 == pytest.approx(-1199.7, abs=0.5)
    assert r.irc is None


def test_a_search_from_the_midway_guess_fails_and_keeps_its_last_structure_and_trajectory(make_bundle):
    # probe-cpu.txt: from this guess the search did not converge in 100 steps, so it cannot in 20.
    r = run_and_read(make_bundle(MIDWAY, task="ts", method="hf", basis="def2-svp", device="cpu",
                                 opt_max_steps=20, ts={"irc": False}))
    assert (r.status, r.failure.reason) == ("failed", "ts_search_not_converged")
    assert r.final_molecule.content_hash != MIDWAY.content_hash
    assert r.ts_search.converged is False and len(r.ts_search.trajectory) >= 20
```

`run_and_read` is the engine tests' helper from Task 9. Check `Molecule.from_xyz`'s signature in `core/molecule.py`.

- [x] **Step 2: Run them (FAIL), Step 3: implement**, with the Task 13 branch of `_execute` written in a minimal form so the engine test can run a bundle (Task 13 completes it). **Step 4: run** the host tests and `bash scripts/engine-tests.sh tests/engine/test_engine_ts.py -v` (PASS). **Step 5: commit**

```bash
git add src/qchem_workbench/runner tests
git commit -m "Search for transition states with geomeTRIC from the workbench's own analytic Hessian at the guess, with Hessian restarts and the failure that keeps the last structure, shown on HCN to HNC"
```

## Task 11: The IRC in both directions, with the topology step, and the optimised ends

**Files:**
- Create: `src/qchem_workbench/runner/irc.py`
- Test: `tests/engine/test_engine_irc.py`, `tests/unit/test_irc_split.py`

**Interfaces:**
- Consumes: Task 2's path-source record, `write_hessian`, `optimise` (`runner/optimise.py`), `cumulative_path` (Task 6), `fragments` and `bond_set` (Task 5).
- Produces:
  - `topology_built()`: a context manager that wraps `geometric.optimize.get_molecule_engine` so that the molecule it returns has `build_topology()` called, and restores the original on exit, also after an exception. Its docstring cites `docs/evidence/2026-11-27-spectroscopy-ts-probe` (the crash at `optimize.py` line 1291) and the draft report of Task 3.
  - `split_directions(frames: Sequence[tuple[float, list]], ...) -> tuple[list, list]`: the rule Task 2 recorded for turning geomeTRIC's output into the forward and backward points, in order from the saddle; a pure function, so its unit test uses literal frames.
  - `run_irc(ts_molecule, calc, device, hessian, progress, *, build_topology: bool = True) -> Irc`: geomeTRIC `irc=True` from the saddle point with its Hessian (`progress.stage("irc")`), `maxiter = irc_max_steps`, the `opt_convergence` thresholds; points with path lengths in bohr amu^½ from PySCF's masses (`mf.mol.atom_mass_list()`); `Irc.problem` = "The IRC stopped after {n} steps before both directions reached a minimum." when it used all its steps; then a full optimisation of each direction's last point with the job's method (`progress.stage("irc_ends")`), each end's fragments and bonds from its optimised structure, or from its last IRC point with `problem` = "The optimisation of this end did not converge." Exceptions from the IRC other than the topology crash are caught, logged to the engine log, and recorded in `Irc.problem` with the exception's class and message, with empty points; the saddle-point result stays.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_irc_split.py
def test_the_two_directions_are_split_where_the_path_returns_to_the_saddle_point():
    ...
```

Write this test from Task 2's recorded output: take the first three energies of each direction from `docs/evidence/2026-11-28-ts-probe/probe-gpu.txt` (for the HCN IRC: forward −92.7214006591, −92.7224038302, −92.7253926987 ...; backward −92.7214006591, −92.7219013923, −92.7240857679 ..., as `probe-ts-cpu.txt` printed them), arrange them as geomeTRIC returned them, and assert that `split_directions` gives the two lists in order from the saddle point.

```python
# tests/engine/test_engine_irc.py
import geometric
import pytest

from qchem_workbench.runner.irc import run_irc
from .test_engine_ts import GUESS

HCN_E, HNC_E = -92.8013889099, -92.7858171779   # probe-ts-cpu.txt, last IRC energies of each direction


def test_the_irc_from_the_hcn_saddle_point_ends_at_hcn_and_at_hnc(make_bundle):
    r = run_and_read(make_bundle(GUESS, task="ts", method="hf", basis="def2-svp", device="cpu"))
    ends = {e.direction: e for e in r.irc.ends}
    assert sorted(e.optimised_energy_hartree for e in ends.values()) == pytest.approx(sorted((HCN_E, HNC_E)), abs=2e-5)
    assert {frozenset(map(tuple, e.bonds)) for e in ends.values()} == {
        frozenset({(0, 1), (0, 2)}), frozenset({(0, 1), (1, 2)})}
    assert r.irc.topology_step and r.irc.problem is None and r.irc.evaluations <= 120
    assert all(e.fragments == ("CHN",) for e in ends.values())


def test_the_irc_fails_without_the_topology_step_at_geometric_1_1_1(hcn_saddle):
    # When this test fails at a newer geomeTRIC, the upstream fix has arrived: remove the topology step
    # (docs/evidence/2026-11-28-geometric-irc-report).
    assert geometric.__version__ == "1.1.1"
    molecule, calc, hessian = hcn_saddle
    with pytest.raises(AttributeError, match="'super' object has no attribute 'molecules'"):
        run_irc(molecule, calc, "cpu", hessian, None, build_topology=False)
```

Write the `hcn_saddle` fixture in `tests/engine/conftest.py`: it runs the first test's `ts` job with `irc = false` once per session and returns the saddle structure, its resolved calculation and its Hessian (recomputed with `mf.Hessian().kernel()` at that structure). In `run_irc`, the topology crash is the one exception that is re-raised when `build_topology=False`, so the test sees it; with `build_topology=True` it cannot occur.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the host tests and `bash scripts/engine-tests.sh tests/engine/test_engine_irc.py -v` (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench/runner/irc.py tests
git commit -m "Follow the IRC in both directions with geomeTRIC after building the molecule's topology, record the path and optimise both ends, with an engine test that notices an upstream fix of the crash"
```

## Task 12: Relaxed scans in the engine

**Files:**
- Create: `src/qchem_workbench/runner/scan.py`
- Test: `tests/unit/test_scan_constraints.py`, `tests/engine/test_engine_scan.py`

**Interfaces:**
- Consumes: `scan_values`, `serpentine`, `scan_guess_1d`, `scan_saddles_2d`, `measure` (Tasks 6, 7); `step_callback`.
- Produces:
  - `constraint_text(coordinates: Sequence[ScanCoordinate], targets: Sequence[float]) -> str`: geomeTRIC's `$set` block with 1-based atoms and four decimals, for example `"$set\ndistance 1 2 1.1000\n"`.
  - `run_scan(molecule, calc, device, progress) -> Scan`: for each grid point in serpentine order, a constrained optimisation from the previous point's optimised structure (`progress.stage("scan")` once, and the callback's optimisation steps per point), `maxsteps=opt_max_steps`; a point that does not converge keeps its last structure and energy with `converged = False`; a point whose SCF fails gets `energy_hartree = None`, `coordinates_angstrom = None`, and the next point starts from the last structure that has coordinates. `achieved` is measured from each point's structure. The guess comes from `scan_guess_1d` or `scan_saddles_2d` (the first saddle, when any). When no point converged, `run_scan` raises `CalculationFailed("scan_not_converged", "No point of the scan converged.", suggestions=["Check the coordinate's atoms and range.", "Increase opt_max_steps."])`.
  - Under Task 2's constraint record, `enforce = 0.1` is passed when the record says so.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_scan_constraints.py
from qchem_workbench.core.result import ScanCoordinate
from qchem_workbench.runner.scan import constraint_text

OH = ScanCoordinate(kind="distance", atoms=(1, 2), values=(0.9, 1.0, 1.1), unit="angstrom")
HOOH = ScanCoordinate(kind="dihedral", atoms=(3, 1, 2, 4), values=(90.0, 120.0, 150.0), unit="degree")


def test_a_distance_point_becomes_one_set_line_with_1_based_atoms():
    assert constraint_text([OH], [1.1]) == "$set\ndistance 1 2 1.1000\n"


def test_a_two_coordinate_point_sets_both_coordinates():
    assert constraint_text([OH, HOOH], [0.9, 150.0]) == "$set\ndistance 1 2 0.9000\ndihedral 3 1 2 4 150.0000\n"
```

```python
# tests/engine/test_engine_scan.py
import pytest

H2O2 = "4\nH2O2\nO 0 0.7375 -0.0528\nO 0 -0.7375 -0.0528\nH 0.8190 0.8170 0.4220\nH -0.8190 -0.8170 0.4220\n"


def test_an_o_h_distance_scan_reaches_its_targets_and_warns_that_the_maximum_is_at_the_end(make_bundle, water):
    r = run_and_read(make_bundle(water, task="scan", method="hf", basis="def2-svp", device="cpu", scan={
        "coordinates": [{"kind": "distance", "atoms": [1, 2], "start": 0.9, "stop": 1.1, "points": 3}]}))
    assert [p.achieved[0] for p in r.scan.points] == pytest.approx([0.9, 1.0, 1.1], abs=1e-3)
    assert all(p.converged for p in r.scan.points)
    # The HF/def2-SVP O-H minimum lies near 0.95 Å, so 1.1 Å is the highest point and the guess.
    assert r.scan.guess_point == 2 and "end of the scan range" in r.scan.guess_warning
    assert r.final_molecule.content_hash == molecule_hash(r.scan.points[2])


def test_a_dihedral_scan_of_hydrogen_peroxide_reaches_each_dihedral_within_0_1_degree(make_bundle):
    from qchem_workbench.core.molecule import Molecule
    m = Molecule.from_xyz(H2O2, charge=0, multiplicity=1)
    r = run_and_read(make_bundle(m, task="scan", method="hf", basis="def2-svp", device="cpu", scan={
        "coordinates": [{"kind": "dihedral", "atoms": [3, 1, 2, 4], "start": 90, "stop": 150, "points": 3}]}))
    assert [p.achieved[0] for p in r.scan.points] == pytest.approx([90.0, 120.0, 150.0], abs=0.1)
```

`molecule_hash(point)` builds a `Molecule` from the point's coordinates with the final molecule's elements and returns its `content_hash`; write it in the test file.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the host tests and `bash scripts/engine-tests.sh tests/engine/test_engine_scan.py -v` (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench/runner/scan.py tests
git commit -m "Run relaxed scans of one or two coordinates as constrained geomeTRIC optimisations in serpentine order, record each point's achieved value and energy, and choose the guess"
```

## Task 13: Run `ts` and `scan` jobs, and keep what a failed search reached

**Files:**
- Modify: `src/qchem_workbench/runner/run.py`, `src/qchem_workbench/executors/local.py` (`wants_gpu` covers `ts` and `scan` the way it covers `opt`), `src/qchem_workbench/core/progress.py` (`_STAGE_TEXT` for the new stages), `src/qchem_workbench/jobs/manager.py` (calls `check_scan_atoms` with the other host-side checks)
- Test: `tests/unit/test_runner_run.py`, `tests/unit/test_progress.py`, `tests/unit/test_job_manager.py`

**Interfaces:**
- Produces in `_execute`:
  - `Task.TS`: `search_ts` → final SCF → `harmonic_analysis_with_ir(..., saddle_allowed=True)` → when `irc` is on and the structure is a first-order saddle, `run_irc` with the frequency step's Hessian (the frequency code returns it beside the vibrations for this caller) → `fields["irc"]`. When `irc` is on and the structure is not a first-order saddle, the IRC is skipped and `fields["irc"]` stays None; Task 16's warning explains it.
  - `Task.SCAN`: `run_scan` → `fields["scan"]`, `fields["final_molecule"]` = the guess point's structure (or the last point with coordinates), `fields["energy_hartree"]` = its energy; no final SCF, because each point's energy comes from its own converged SCF.
  - The kept fields of a failed result add `"ts_search"` and `"scan"`.
  - `Provenance.settings_ts = bundle.calculation.ts` and `settings_scan = bundle.calculation.scan`.
  - `_STAGE_TEXT`: "Hessian at the starting structure", "Searching for the saddle point", "Following the reaction path", "Optimising the ends of the reaction path", "Scanning".

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_runner_run.py (add)
def test_a_failed_ts_search_keeps_its_trajectory_and_last_structure(monkeypatch, tmp_path, water):
    moved = water.with_coordinates([(x + 0.01, y, z) for x, y, z in water.coordinates_angstrom])

    def fake_execute(bundle, device, fields, progress):
        fields["ts_search"] = ts_search_block(converged=False, steps=3)
        raise CalculationFailed("ts_search_not_converged", "not converged", partial_molecule=moved)

    monkeypatch.setattr(run_module, "_execute", fake_execute)
    result = run_bundle_for(tmp_path, water, task="ts", method="hf", basis="def2-svp", device="cpu")
    assert (result.status, result.failure.reason) == ("failed", "ts_search_not_converged")
    assert result.final_molecule.content_hash == moved.content_hash
    assert len(result.ts_search.trajectory) == 3 and result.vibrations is None


def test_a_scan_result_records_its_resolved_scan_settings(monkeypatch, tmp_path, water):
    ...  # fake _execute fills fields["scan"] with scan_result's block; expect provenance.settings_scan["coordinates"]
```

```python
# tests/unit/test_job_manager.py (add)
def test_a_scan_naming_an_atom_beyond_the_molecule_is_refused_before_a_bundle_is_written(manager_env, water):
    with pytest.raises(SettingError, match="Atom 4 is not in this molecule"):
        manager_env.submit_toml(SCAN_JOB.replace("atoms = [1, 2]", "atoms = [1, 4]"), water)
```

Write the second runner test fully; `ts_search_block` builds a literal `TsSearch` in `tests/helpers.py`; `SCAN_JOB` is a literal job file in the test module. Use the job-manager tests' real fixture and helper names.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the host suite and `bash scripts/engine-tests.sh tests/engine/test_engine_ts.py tests/engine/test_engine_irc.py tests/engine/test_engine_scan.py tests/engine/test_engine_run_bundle.py -v` (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench tests
git commit -m "Run ts jobs through search, frequencies and IRC and scan jobs through their grid, report their stages, check scan atoms before a job is written, and keep what a failed search reached"
```

## Task 14: The search and the IRC on the GPU against the CPU

The design says the search needs no new GPU capability, because it uses gradients and Hessians that already run on the GPU. The workbench states that only after a test shows it.

**Files:**
- Create: `tests/engine/test_engine_ts_gpu.py`, `docs/evidence/2026-11-28-ts-gpu-agreement/README.md`, `engine-tests.txt`

**Interfaces:**
- Produces: the evidence the docs cite for "transition-state searches run on the GPU".

- [ ] **Step 1: Write the tests** (marked `gpu`)

```python
# tests/engine/test_engine_ts_gpu.py
import pytest

from .test_engine_ts import GUESS

pytestmark = pytest.mark.gpu


@pytest.mark.parametrize("method,basis", [("hf", "def2-svp"), ("b3lyp-d3bj", "def2-svp")])
def test_a_gpu_ts_search_and_irc_reach_the_cpu_saddle_point_and_ends(make_bundle, method, basis):
    cpu, gpu = (run_and_read(make_bundle(GUESS, task="ts", method=method, basis=basis, device=d)) for d in ("cpu", "gpu"))
    assert gpu.provenance.device == "gpu"
    assert gpu.energy_hartree == pytest.approx(cpu.energy_hartree, abs=1e-6)
    assert gpu.vibrations.frequencies_cm1[0] == pytest.approx(cpu.vibrations.frequencies_cm1[0], abs=1.0)
    assert sorted(e.optimised_energy_hartree for e in gpu.irc.ends) == pytest.approx(
        sorted(e.optimised_energy_hartree for e in cpu.irc.ends), abs=1e-5)
    print(f"{method}/{basis}: dE {gpu.energy_hartree - cpu.energy_hartree:.2e} hartree, "
          f"d nu {gpu.vibrations.frequencies_cm1[0] - cpu.vibrations.frequencies_cm1[0]:.2f} cm-1")
```

The tolerances (1e-6 hartree for the saddle, 1 cm⁻¹ for the imaginary frequency, 1e-5 hartree for the ends) are provisional; the GPU-against-CPU Hessian agreement in `docs/decisions.md` ("GPU Hartree-Fock and PBE0-D3(BJ) checked against the CPU") sets their scale. Read the method key for B3LYP-D3(BJ) in `core/methods.py`.

- [ ] **Step 2: Run them on the local GPU**: `bash scripts/engine-tests.sh tests/engine/test_engine_ts_gpu.py -v -s 2>&1 | tee docs/evidence/2026-11-28-ts-gpu-agreement/engine-tests.txt`.
- [ ] **Step 3: Write the README** (image ID, GPU, launch mode, a table of method × device with the saddle energy, the imaginary frequency, the end energies, evaluations and wall time, and the printed differences). A failing case is a finding: record it, keep the tolerance, and add to `docs/decisions.md` ("Transition-state engine routes") that `ts` jobs with that method run on the CPU until it passes, and add a rule beside `cpu_cannot_run` in `runner/device.py` that chooses the CPU for that method's `ts` task under `device = "auto"`, refuses `device = "gpu"` for it, and names the failing test in both messages.
- [ ] **Step 4: Commit**

```bash
git add tests/engine/test_engine_ts_gpu.py docs/evidence/2026-11-28-ts-gpu-agreement docs/decisions.md src/qchem_workbench/runner/device.py
git commit -m "Compare GPU and CPU transition-state searches and IRCs for HF and B3LYP-D3(BJ) on HCN to HNC, and record the evidence"
```

## Task 15: Interpolation between reactant and product, as Task 2's NEB finding allows

Take the branch that matches the "NEB" line Task 2 recorded in `docs/decisions.md`.

**Files (works branch):**
- Create: `src/qchem_workbench/runner/neb.py`
- Modify: `src/qchem_workbench/core/ts_settings.py` (`TsRequest.guess: Literal["structure", "interpolate"] | None`, `TsRequest.product_xyz: str | None`), `src/qchem_workbench/core/inputfile.py` (`product_file` in `[calculation.ts]`, read on the host into `product_xyz` like other referenced files), `src/qchem_workbench/runner/run.py`
- Test: `tests/unit/test_ts_settings.py`, `tests/engine/test_engine_neb.py`

**Files (fails branch):**
- Modify: `src/qchem_workbench/core/ts_settings.py` (refuse `guess = "interpolate"`), `README.md` (limits list), `docs/decisions.md`
- Create: `docs/evidence/2026-11-28-geometric-irc-report/draft-issue-neb.md`
- Test: `tests/unit/test_ts_settings.py`

**Interfaces (works branch):**
- `guess = "interpolate"` needs `product_xyz` (or `product_file`) with the same elements in the same order as the job's molecule ("The product has atoms in another order: atom 2 is N in the reactant and C in the product. Number the atoms of both structures the same way; the 3D editor shows the numbers."). Defaults: `neb_images = 7` and climbing image on (geomeTRIC 1.1.1 defaults as Task 2 read them; provisional).
- `run_neb(reactant, product, calc, device, progress) -> tuple[Molecule, tuple[float, ...]]`: the climbing image and the chain's energies, with the call Task 2's section (e) used; `search_ts` then starts from the climbing image, and `TsSearch.guess_source = "interpolation"`.

- [x] **Step 1 (works): Write the failing tests**

```python
# tests/unit/test_ts_settings.py (add)
def test_interpolation_with_a_product_in_another_atom_order_is_refused_naming_the_atom():
    with pytest.raises(SettingError, match="atom 2 is N in the reactant and C in the product"):
        check_interpolation(HCN, product_xyz="3\n\nN 0 0 0\nC 1.17 0 0\nH -0.995 0 0\n")
```

```python
# tests/engine/test_engine_neb.py
def test_interpolation_from_hcn_to_hnc_finds_the_same_saddle_point(make_bundle):
    hnc = "3\nHNC\nC 1.17 0 0\nN 0 0 0\nH -0.995 0 0\n"
    r = run_and_read(make_bundle(HCN, task="ts", method="hf", basis="def2-svp", device="cpu",
                                 ts={"guess": "interpolate", "product_xyz": hnc, "irc": False}))
    assert r.ts_search.guess_source == "interpolation"
    assert r.energy_hartree == pytest.approx(-92.72140066, abs=1e-6)
    assert r.vibrations.stationary_point == "first-order saddle"
```

`HCN` is `C 0 0 0; N 1.156 0 0; H -1.065 0 0`; write it in the test files.

- [x] **Step 2 (works): Run (FAIL), implement, run** the host tests and `bash scripts/engine-tests.sh tests/engine/test_engine_neb.py -v` (PASS), and **commit** with the message "Offer interpolation between reactant and product with geomeTRIC's climbing-image NEB as a transition-state guess, shown on HCN to HNC".
- [x] **Step 1 (fails): Write the failing test**

```python
def test_interpolation_is_refused_with_the_reason():
    with pytest.raises(SettingError, match="nudged elastic band"):
        resolve(CalculationRequest(task=Task.TS, ts={"guess": "interpolate"}))
```

- [x] **Step 2 (fails): Implement the refusal** with "Interpolation between a reactant and a product is not available yet, because geomeTRIC 1.1.1's nudged elastic band did not run with PySCF's engine in the workbench's test (docs/evidence/2026-11-28-ts-probe). Build a guess in the 3D editor or from a relaxed scan instead." Add the limit to the README's limits list, write `draft-issue-neb.md` beside Task 3's draft (same form, with Task 2's section (e) as its reproduction and traceback, and the sentence "This report is a draft for the developer's approval. It has not been posted."), record the decision, run the host tests (PASS) and **commit** with the message "Refuse interpolation guesses with the reason, list the limit, and draft the geomeTRIC NEB report for the developer's approval".

## Task 16: The methods paragraph, citations and warnings for `ts` and `scan` jobs

**Files:**
- Modify: `src/qchem_workbench/core/methods_text.py`, `src/qchem_workbench/core/citations.py`, `src/qchem_workbench/api/summary.py`
- Test: `tests/unit/test_methods_text.py`, `tests/unit/test_summary.py`, `tests/invariants/test_invariants.py`

**Interfaces:**
- Produces:
  - Citation keys `geometric` (Wang and Song 2016, if not already present), `bofill`, `gonzalez-schlegel`, `eyring`, `wigner`, `grimme-qrrho`, and `neb` (only on the works branch of Task 15), each with the text Task 1 checked.
  - The TS sentences (design section 4.8), written only from what the result contains: "The transition state was located with geomeTRIC {version} {cite:geometric} using a partitioned rational-function optimisation {cite:bofill} started from an analytic Hessian, and was characterised by a single imaginary frequency of {ν}i cm⁻¹." Then one of: "The intrinsic reaction coordinate was followed in both directions {cite:gonzalez-schlegel}, and both ends were optimised." (the reaction set's paragraph, Task 17, adds "and found to correspond to the reactant and product" only when its verdict says so); "The intrinsic reaction coordinate was not followed, so the connection to a reactant and product was not checked."; or "The intrinsic reaction coordinate was followed, but {Irc.problem}". For a ts job's thermochemistry: "Thermochemical corrections were computed in the rigid-rotor harmonic-oscillator approximation at {T} K and {p}, omitting the imaginary mode at the transition state."
  - The scan sentence: "A relaxed scan of the {distance between atoms 1 and 2 | angle 2-1-3 | dihedral 3-1-2-4} from {start} to {stop} {Å|°} in {n} points was computed with geomeTRIC {version} {cite:geometric}, each point optimised with that coordinate held fixed." (two sentences for a two-coordinate scan's grid).
  - Summary warnings (`api/summary.py`), plain language: the higher-order-saddle message of Task 5; "The starting structure had no imaginary frequency, so it was not near a saddle point, and the search climbed along the lowest mode. Check that the result is the transition state you expected." (`guess_imaginary_count == 0`); "The IRC was not run, because this structure is not a first-order saddle point."; the `Irc.problem` and each end's `problem`; the scan's `guess_warning`.

- [x] **Step 1: Write the failing tests** with Task 8's builders and literal expected sentences, for example:

```python
def test_a_ts_paragraph_states_the_imaginary_frequency_and_both_irc_ends():
    text = methods_paragraph(ts_result(frequencies=(-1199.7, 2267.3, 2902.4), irc=True, thermochemistry=True))
    assert "single imaginary frequency of 1199.7i cm⁻¹" in text
    assert "followed in both directions" in text and "omitting the imaginary mode" in text
    assert "correspond to the reactant and product" not in text


def test_a_ts_paragraph_without_an_irc_says_the_connection_was_not_checked():
    assert "was not checked" in methods_paragraph(ts_result(frequencies=(-1199.7, 2267.3, 2902.4)))


def test_a_scan_paragraph_names_the_coordinate_range_and_points():
    text = methods_paragraph(scan_result(values=(0.9, 1.0, 1.1), energies=(-76.0, -76.02, -76.01)))
    assert "relaxed scan of the distance between atoms 1 and 2 from 0.9 to 1.1 Å in 3 points" in text


def test_a_guess_without_an_imaginary_frequency_gets_a_warning():
    assert any("not near a saddle point" in w for w in summary_warnings(ts_result(frequencies=(-1199.7, 2267.3, 2902.4), guess_imaginary=0)))
```

```python
# tests/invariants/test_invariants.py (add)
def test_a_methods_paragraph_never_says_a_transition_state_connects_a_reactant_and_product_by_itself():
    for irc in (False, True):
        assert "correspond to the reactant and product" not in methods_paragraph(
            ts_result(frequencies=(-1199.7, 2267.3, 2902.4), irc=irc))
```

Read the real names of `methods_paragraph` and the summary-warnings function in the UV-Vis and NMR versions of these files, and add the builders' `guess_imaginary` argument in Task 8's helpers.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the host suite (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench/core src/qchem_workbench/api/summary.py tests
git commit -m "Write the methods sentences, citations and plain-language warnings of ts and scan jobs from what each result contains"
```

## Task 17: The barrier table of a reaction set

**Files:**
- Create: `src/qchem_workbench/core/reaction_sets.py`
- Modify: `src/qchem_workbench/storage/records.py` (`ReactionMember`, `ReactionSetInfo`; `JobSetRecord` itself changes in Task 18), `docs/decisions.md` (new section "Reaction sets": settled points 1 to 3, 9, 10 and 14, with the rules below)
- Test: `tests/unit/test_reaction_sets.py`, `tests/invariants/test_invariants.py`

**Interfaces:**
- Produces:

```python
# storage/records.py
Role = Literal["reactant", "product", "ts", "reactant-complex", "product-complex"]
class ReactionMember(BaseModel):     # frozen, extra="forbid"
    job_id: str
    role: Role
    count: int = Field(default=1, ge=1, le=4)   # stoichiometric count, for example 2 for a dimerisation
class ReactionSetInfo(BaseModel):    # frozen, extra="forbid"
    members: tuple[ReactionMember, ...] = Field(min_length=2)

# core/reaction_sets.py
class Choices(BaseModel):            # frozen, extra="forbid"
    thermo: Literal["rrho", "qrrho"] = "rrho"
    standard_state: Literal["1atm", "1M"] = "1atm"
    wigner: bool = False
class EnergyRow(BaseModel):          # all values in kJ/mol; views convert to kcal/mol
    quantity: Literal["E", "E+ZPE", "H", "G (RRHO)", "G (quasi-RRHO)"]
    forward_kj: float | None
    reverse_kj: float | None
    reaction_kj: float | None
    forward_from_complex_kj: float | None = None
class Rate(BaseModel):
    direction: Literal["forward", "reverse"]
    k: float
    unit: Literal["s^-1", "L mol^-1 s^-1"]
    half_life_s: float | None
    kappa: float
class DiagramLevel(BaseModel):
    role: Role
    label: str                       # "Reactants", "Transition state", "Products", "Reactant complex", "Product complex"
    relative_kj: float               # the chosen quantity (G when every member has it, otherwise E), reactants at 0
class Connection(BaseModel):
    verdict: Literal["connects", "differs", "partly checked", "not checked"]
    text: str
    forward: EndComparison | None
    backward: EndComparison | None
class MemberRow(BaseModel):
    job_id: str; name: str; role: Role; count: int; state: str
    stationary_point: str | None; energy_hartree: float | None
class BarrierTable(BaseModel):
    set_id: str; choices: Choices; members: tuple[MemberRow, ...]
    rows: tuple[EnergyRow, ...]; rates: tuple[Rate, ...]; imaginary_cm1: float | None
    diagram: tuple[DiagramLevel, ...]; diagram_quantity: Literal["E", "G (RRHO)", "G (quasi-RRHO)"] | None
    connection: Connection; refusal: str | None; warnings: tuple[str, ...]; notes: tuple[str, ...]
    temperature_k: float | None; pressure_pa: float | None; methods_sentences: str

def barrier_table(set_id: str, members: Sequence[tuple[ReactionMember, Result | None, str, str]],
                  choices: Choices) -> BarrierTable        # each member: (member, result, job name, job state)
```

Rules of `barrier_table`:
1. **Shape.** Exactly one `ts` member and at least one `reactant`; otherwise `refusal` = "A reaction set needs one transition state and at least one reactant."
2. **Unfinished and failed members.** A member whose job has not finished gives the warning "{name} has not finished; the barrier will appear when it has." and no rows. A failed member gives `refusal` = "{name} failed, so no barrier can be computed from this set."
3. **Same level.** Every member's `method`, `basis`, `grid_level` and `density_fitting` settings equal the transition state's; otherwise `refusal` = "{name} ran with {setting} {value} and the transition state with {ts value}, so a barrier from them would mix two levels of theory. Run {name} again with {setting} = {ts value}." (for grid levels this is the common case of a reactant optimised without frequencies, so the message says what to set). For H and G rows, `temperature_k` and `pressure_pa` must also match; otherwise the H and G rows are left out with the warning "{name} has thermochemistry at {T} K and {p} Pa and the transition state at {T'} K and {p'} Pa, so only the electronic barrier is shown."
4. **A transition state that is a transition state.** The `ts` member's `vibrations.stationary_point` must be "first-order saddle"; otherwise `refusal` = "{name} is a {stationary point}, not a first-order saddle point, so it is not a transition state." (with Task 5's message appended for a higher-order saddle).
5. **Rows.** E = E_TS − Σ count·E_reactants (and against the products for the reverse; reaction = Σ products − Σ reactants). "E+ZPE", "H", "G (RRHO)" and "G (quasi-RRHO)" appear only when every member has thermochemistry; otherwise the warning "Not every structure has frequencies, so only the electronic barrier is shown." The quasi-RRHO Gibbs energy of a member is its RRHO Gibbs energy minus T × `qrrho_entropy_correction_j_mol_k(frequencies, T)` / 1000 in kJ/mol (Task 4). `forward_from_complex_kj` is filled when a reactant complex is a member.
6. **Standard state.** With `standard_state = "1M"`, each G value of a species gains `standard_state_shift_kj_mol(T, p)` (Task 4), so the forward barrier changes by (1 − n_R) times it, the reverse by (1 − n_P) and the reaction energy by (n_P − n_R), where n_R and n_P are the summed counts of reactants and products. The note says "Gibbs energies refer to the {1 atm | 1 mol/L} standard state at {T} K." E, E+ZPE and H rows do not change.
7. **Rates.** From the chosen G row (RRHO or quasi-RRHO), with κ = `wigner_kappa(imaginary, T)` when `wigner` is on and 1 otherwise. A unimolecular direction gives k in s⁻¹ and a half-life. A bimolecular direction gives k in L mol⁻¹ s⁻¹ only in the 1 mol/L standard state, with no half-life and the note "The half-life of a bimolecular step depends on the concentrations, so it is not shown."; in the 1 atm standard state its rate is left out with the note "Choose the 1 mol/L standard state to see the rate constant of this bimolecular step." The note "Tunnelling and recrossing are neglected (transmission coefficient 1)." or "Tunnelling is included only through the Wigner correction (κ = {κ:.2f}), and recrossing is neglected." always accompanies a rate.
8. **Connection.** No IRC on the TS result → "not checked", "The IRC was not run, so the connection to the reactants and products was not checked." An IRC with a `problem` → "not checked" with that problem. Otherwise each optimised end is compared with `compare_end` against the reactant side (the reactants with their counts, or a reactant complex when one is a member and the end matches it) and the product side. One end matching each side → "connects", "The IRC connects this transition state to the reactants and to the products." With no product members and one end matching the reactants → "partly checked", "One end of the IRC matches the reactants. No product was given, so the other end was not compared." Otherwise → "differs", "The ends of the IRC do not match the {reactants|products}: the end has {formulas} where {the reactants|the products} have {formulas}." with any conformation notes added.
9. **Methods sentences** (appended to the transition state's paragraph by the set's export): "Barriers were computed from the {electronic energies | electronic energies and Gibbs energies at {T} K} of the structures in this set{, with Gibbs energies in the 1 mol/L standard state}." Only with verdict "connects": "The intrinsic reaction coordinate was followed in both directions {cite:gonzalez-schlegel}, and its end points were optimised and found to correspond to the reactant and product." With quasi-RRHO: "Vibrational entropies use the quasi-RRHO treatment of Grimme {cite:grimme-qrrho} with a 100 cm⁻¹ cut-off." With rates: "Rate constants were estimated from transition-state theory {cite:eyring}{ with the Wigner tunnelling correction {cite:wigner}}." Every paragraph ends with "All values refer to the gas phase."

- [x] **Step 1: Write the failing tests** (literal results built with Task 8's builders and the fixture of Task 4)

```python
# tests/unit/test_reaction_sets.py
import json
from pathlib import Path

import pytest

from qchem_workbench.core.kinetics import eyring_rate_per_s
from qchem_workbench.core.reaction_sets import Choices, barrier_table
from qchem_workbench.storage.records import ReactionMember
from tests.helpers import minimum_result, ts_result

F = json.loads((Path(__file__).parents[1] / "fixtures" / "barrier-arithmetic.json").read_text("utf-8"))
B = F["barrier_hcn_hnc"]


def hcn_set(product=True, thermo=False, **ts_kwargs):
    # With thermo, every member gets thermochemistry whose Gibbs energy equals its electronic energy
    # (zero-point energy 0), so the G barriers equal the E barriers and the rates are easy to check.
    g = (lambda e: e) if thermo else (lambda e: None)
    ts_kwargs.setdefault("frequencies", (-1199.7, 2267.3, 2902.4))
    members = [(ReactionMember(job_id="r", role="reactant"), minimum_result("HCN", B["hcn_hartree"], gibbs=g(B["hcn_hartree"])), "HCN", "completed"),
               (ReactionMember(job_id="t", role="ts"), ts_result(energy=B["ts_hartree"], irc=True, gibbs=g(B["ts_hartree"]), **ts_kwargs), "TS", "completed")]
    if product:
        members.append((ReactionMember(job_id="p", role="product"), minimum_result("HNC", B["hnc_hartree"], gibbs=g(B["hnc_hartree"])), "HNC", "completed"))
    return members


def test_the_hcn_to_hnc_barriers_are_210_009_forward_and_169_126_reverse_kj_mol():
    [e] = [r for r in barrier_table("s", hcn_set(), Choices()).rows if r.quantity == "E"]
    assert (e.forward_kj, e.reverse_kj, e.reaction_kj) == pytest.approx((B["forward_kj_mol"], B["reverse_kj_mol"], B["reaction_kj_mol"]), rel=1e-10)


def test_an_irc_whose_ends_are_hcn_and_hnc_connects_the_reactant_and_the_product():
    c = barrier_table("s", hcn_set(), Choices()).connection
    assert c.verdict == "connects"


def test_an_irc_ending_at_a_product_other_than_the_one_given_differs_and_says_where():
    members = hcn_set()
    members[2] = (members[2][0], minimum_result("H2", -1.1), "H2", "completed")
    c = barrier_table("s", members, Choices()).connection
    assert c.verdict == "differs" and "products" in c.text


def test_a_set_without_a_product_is_only_partly_checked():
    assert barrier_table("s", hcn_set(product=False), Choices()).connection.verdict == "partly checked"


def test_a_reactant_at_another_grid_level_is_refused_naming_the_job_and_the_setting():
    members = hcn_set()
    members[0] = (members[0][0], minimum_result("HCN", B["hcn_hartree"], grid_level=3), "HCN", "completed")
    t = barrier_table("s", members, Choices())
    assert t.rows == () and "HCN ran with grid_level 3" in t.refusal


def test_a_higher_order_saddle_is_refused_as_a_transition_state():
    t = barrier_table("s", hcn_set(frequencies=(-1199.7, -320.0, 2902.4)), Choices())
    assert "not a first-order saddle point" in t.refusal


def test_a_bimolecular_barrier_falls_by_7_926_kj_mol_in_the_1_mol_per_litre_standard_state():
    bi = F["bimolecular"]
    members = [(ReactionMember(job_id="a", role="reactant"), minimum_result("A", -100.0, gibbs=bi["g_a_hartree"]), "A", "completed"),
               (ReactionMember(job_id="b", role="reactant"), minimum_result("B", -50.0, gibbs=bi["g_b_hartree"]), "B", "completed"),
               (ReactionMember(job_id="t", role="ts"), ts_result(energy=-150.0, gibbs=bi["g_ts_hartree"]), "TS", "completed")]
    g_atm = next(r for r in barrier_table("s", members, Choices()).rows if r.quantity == "G (RRHO)")
    g_1m = next(r for r in barrier_table("s", members, Choices(standard_state="1M")).rows if r.quantity == "G (RRHO)")
    assert g_atm.forward_kj == pytest.approx(bi["delta_g_1atm_kj_mol"], rel=1e-10)
    assert g_1m.forward_kj == pytest.approx(bi["delta_g_1molar_kj_mol"], rel=1e-10)


def test_a_bimolecular_rate_needs_the_1_mol_per_litre_standard_state():
    ...  # the same members: Choices() gives no rate and the note; Choices(standard_state="1M") gives unit "L mol^-1 s^-1"


def test_the_wigner_correction_multiplies_the_rate_by_kappa():
    plain = barrier_table("s", hcn_set(thermo=True), Choices()).rates[0]
    tunnel = barrier_table("s", hcn_set(thermo=True), Choices(wigner=True)).rates[0]
    assert tunnel.k / plain.k == pytest.approx(F["wigner"][0]["kappa"], rel=1e-9)


def test_the_forward_rate_at_a_210_kj_mol_barrier_is_the_eyring_value():
    rate = barrier_table("s", hcn_set(thermo=True), Choices()).rates[0]
    assert rate.unit == "s^-1" and rate.k == pytest.approx(eyring_rate_per_s(B["forward_kj_mol"], 298.15), rel=1e-9)
```

Write the bimolecular-rate test fully. Add to `tests/helpers.py`: `minimum_result(formula_or_name, energy, *, gibbs=None, grid_level=None)` (a completed `opt-freq` result at HF/def2-SVP with a stationary minimum; HCN, HNC and H2 use Task 5's literal structures, A and B any two closed-shell molecules; when `gibbs` is given, thermochemistry at 298.15 K and 101325 Pa with that Gibbs energy and zero-point energy 0), and `ts_result(..., energy=..., gibbs=...)` (Task 8's builder with its IRC ends at Task 5's HCN and HNC structures). Use the HCN-to-HNC imaginary frequency −1199.7 cm⁻¹ for the Wigner case, which the fixture's first `wigner` entry uses.

```python
# tests/invariants/test_invariants.py (add)
def test_a_barrier_is_computed_only_from_jobs_at_the_same_method_basis_set_and_grid_level():
    for change in ({"grid_level": 3}, {"method": "pbe0-d3bj"}, {"basis": "def2-tzvp"}):
        members = hcn_set()
        members[0] = (members[0][0], minimum_result("HCN", -92.8013889099, **change), "HCN", "completed")
        assert barrier_table("s", members, Choices()).rows == ()


def test_a_transition_state_is_described_as_connecting_a_reactant_and_a_product_only_after_an_irc_and_an_end_point_comparison():
    no_irc = hcn_set()
    no_irc[1] = (no_irc[1][0], ts_result(energy=-92.72140066, irc=False), "TS", "completed")
    t = barrier_table("s", no_irc, Choices())
    assert t.connection.verdict == "not checked" and "correspond to the reactant and product" not in t.methods_sentences
```

Extend `minimum_result` with `method` and `basis` keyword arguments for the invariant, and import `hcn_set` from the unit test module or move it into `tests/helpers.py`.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the host suite (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench/core/reaction_sets.py src/qchem_workbench/storage/records.py tests docs/decisions.md
git commit -m "Compute a reaction set's barrier table: electronic, ZPE-corrected, enthalpy and RRHO and quasi-RRHO Gibbs barriers, the standard state, Eyring and Wigner rates, the level checks and the IRC verdict"
```

## Task 18: Reaction sets: records, submission, routes and saved choices

**Files:**
- Modify: `src/qchem_workbench/storage/records.py` (`JobSetRecord.kind`, `JobSetRecord.reaction`), `src/qchem_workbench/core/inputfile.py` (`MoleculeSpec.role`, `MoleculeSpec.count`), `src/qchem_workbench/jobs/manager.py` (`SubmissionRequest.reaction_set`), `src/qchem_workbench/storage/annotations.py` (`ReactionSetAnnotations`), `src/qchem_workbench/api/sets.py`, `src/qchem_workbench/api/models.py`, `src/qchem_workbench/storage/paper.py`, `docs/schemas` and `docs/api/openapi.json` (regenerated)
- Test: `tests/unit/test_api_reaction_sets.py`, `tests/unit/test_storage.py`, `tests/unit/test_inputfile.py`, `tests/unit/test_paper.py`

**Interfaces:**
- Produces:
  - `JobSetRecord.kind: Literal["plain", "nmr", "reaction"]`; `JobSetRecord.reaction: ReactionSetInfo | None` (required when `kind == "reaction"`, absent otherwise). The record's schema version follows NMR Task 15's: a new `kind` value is a new value in an open list, so the version stays (decision record "Published schemas, and when their versions change"); say so in the commit message.
  - `MoleculeSpec.role: Role | None = None` and `MoleculeSpec.count: int = 1`; an ordinary submission with a role is refused with "A molecule with a role belongs to a reaction set. Submit this file with qcw sets reaction-submit, or remove the role."
  - `POST /api/v1/sets/reaction` with `ReactionSetIn {project_id, name, job_input: str, target, after, priority}`: the job file has `[calculation]` without `task`, an optional `[calculation.ts]`, and one `[[molecule]]` per member with its `role` (and `count`). The service submits each reactant, product and complex as `opt-freq` and the transition-state guess as `ts`, at the job file's level, named "{set name}: {molecule name}", in one `JobSetRecord(kind="reaction")` → `ReactionSetSubmissionOut {set_id, jobs}`. Refusals (422): `task` in `[calculation]` ("A reaction set chooses each job's task from its role, so leave task out of [calculation]."), no `ts` molecule or more than one ("A reaction set needs exactly one molecule with role = \"ts\"."), no reactant ("A reaction set needs at least one molecule with role = \"reactant\"."), a molecule without a role ("Every molecule of a reaction set needs a role: reactant, product, ts, reactant-complex or product-complex.").
  - `POST /api/v1/sets/reaction/from-jobs` with `ReactionFromJobsIn {project_id, name, members: [{job_id, role, count}]}` → the set, for jobs that already exist in the project in any state (404 for a job that is not in the project).
  - `GET /api/v1/sets/{set_id}/reaction?thermo=&standard_state=&wigner=` → `BarrierTable` (Task 17); without query parameters it uses the saved choices; 404 for a set that is not a reaction set.
  - `GET`/`PUT /api/v1/sets/{set_id}/reaction-annotations` → `ReactionSetAnnotations {schema_version: 1, choices: Choices, unit: "kj" | "kcal", updated_at}`, saved beside the set record (`sets/<set id>-reaction.json`, the NMR set annotations' pattern) with the UX pass's atomic write.
  - The paper bundle of a reaction set adds `barriers.csv` (one row per quantity: forward, reverse and reaction in kJ/mol and kcal/mol, with the standard state, the thermochemistry choice and the temperature in a header comment) and the set's methods sentences; the paper bundle of a `ts` job adds `irc.csv` and `imaginary-mode.xyz` (Task 19's exports).

- [x] **Step 1: Write the failing tests**, for example:

```python
# tests/unit/test_api_reaction_sets.py
HCN_SET = """[calculation]
method = "hf"
basis = "def2-svp"

[[molecule]]
name = "HCN"
role = "reactant"
xyz = "3\\n\\nC 0 0 0\\nN 1.156 0 0\\nH -1.065 0 0"

[[molecule]]
name = "TS guess"
role = "ts"
xyz = "3\\n\\nC 0 0 0\\nN 1.18 0 0\\nH 0.40 1.13 0"

[[molecule]]
name = "HNC"
role = "product"
xyz = "3\\n\\nC 1.17 0 0\\nN 0 0 0\\nH -0.995 0 0"
"""


def test_a_reaction_set_runs_its_reactant_and_product_as_opt_freq_and_its_guess_as_ts(api_env):
    out = api_env.client.post("/api/v1/sets/reaction", json={"project_id": PROJECT, "name": "HCN isomerisation",
                                                             "job_input": HCN_SET}).json()
    record = api_env.storage.job_set(out["set_id"])
    tasks = {m.role: api_env.manager.view(m.job_id).spec.calculation.task for m in record.reaction.members}
    assert record.kind == "reaction" and tasks == {"reactant": "opt-freq", "ts": "ts", "product": "opt-freq"}


def test_a_reaction_set_with_two_transition_states_is_refused(api_env):
    twice = HCN_SET.replace('role = "product"', 'role = "ts"')
    r = api_env.client.post("/api/v1/sets/reaction", json={"project_id": PROJECT, "name": "x", "job_input": twice})
    assert r.status_code == 422 and "exactly one molecule with role" in r.json()["detail"]


def test_a_reaction_set_with_a_task_in_its_calculation_is_refused(api_env):
    r = api_env.client.post("/api/v1/sets/reaction", json={"project_id": PROJECT, "name": "x",
                                                           "job_input": HCN_SET.replace("[calculation]\n", '[calculation]\ntask = "opt"\n')})
    assert r.status_code == 422 and "leave task out" in r.json()["detail"]


def test_the_barrier_route_uses_the_saved_choices_unless_the_query_overrides_them(api_env_with_finished_reaction_set):
    env = api_env_with_finished_reaction_set
    env.client.put(f"/api/v1/sets/{env.set_id}/reaction-annotations", json={"choices": {"thermo": "qrrho"}, "unit": "kcal"})
    assert env.client.get(f"/api/v1/sets/{env.set_id}/reaction").json()["choices"]["thermo"] == "qrrho"
    assert env.client.get(f"/api/v1/sets/{env.set_id}/reaction?thermo=rrho").json()["choices"]["thermo"] == "rrho"


def test_an_ordinary_submission_with_a_role_is_refused(api_env):
    r = api_env.client.post("/api/v1/jobs", json={"project_id": PROJECT, "job_input": HCN_SET.replace(
        "[calculation]\n", '[calculation]\ntask = "opt"\n')})
    assert r.status_code == 422 and "reaction-submit" in r.json()["detail"]
```

Read the NMR set tests (`tests/unit/test_api_nmr_sets.py`) for the fixture names and the job-submission route's real path and body, and write `api_env_with_finished_reaction_set` on top of them: it settles the three jobs of `HCN_SET` with Task 17's literal results through the stub executor's result-writing helper. Add to `test_storage.py` "a version of the job set record written by the NMR plan still reads" with a literal NMR set record.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: regenerate** the OpenAPI document and the schemas, add the routes to `ROUTES` in `tests/unit/test_api_contract.py`, run `npm run gen:api` in `web/app`, and run the host suite (PASS). **Step 5: commit**

```bash
git add src/qchem_workbench tests docs web/app/src/api/schema.d.ts
git commit -m "Add reaction sets: submit reactants, products and a transition-state guess from one job file or assemble finished jobs, serve the barrier table with saved choices, and add barriers to the paper bundle"
```

## Task 19: Routes and exports for transition states, IRC paths, modes and scans

**Files:**
- Create: `src/qchem_workbench/api/ts.py`, `src/qchem_workbench/core/ts_exports.py`
- Modify: `src/qchem_workbench/api/app.py`, `src/qchem_workbench/api/models.py`, `docs/api/openapi.json`
- Test: `tests/unit/test_ts_exports.py`, `tests/unit/test_api_ts.py`

**Interfaces:**
- Produces:
  - `mode_frames(molecule: Molecule, mode: Sequence[Sequence[float]], frames: int = 20, max_displacement_angstrom: float = 0.3) -> str`: a multi-frame XYZ text in which frame k is the structure displaced by sin(2πk/frames) × s × mode, with s scaling the mode so that its largest atom displacement is `max_displacement_angstrom` (0.3 Å, a display choice, provisional), and each comment line "mode {index}, frame {k + 1} of {frames}".
  - `irc_csv(result) -> str`: header `direction,path_bohr_amu,energy_hartree,relative_kj_mol`, one row per point from the backward end to the forward end (the backward path written with negative path lengths, the saddle at 0), energies relative to the saddle point.
  - `irc_xyz(result) -> str`: the same points as frames.
  - `scan_csv(result) -> str`: header with one column per coordinate (`distance_1_2_angstrom`, `dihedral_3_1_2_4_degree`, ...), then `energy_hartree,relative_kj_mol,converged`, in grid order; relative energies are to the lowest converged point.
  - `GET /api/v1/jobs/{job_id}/ts` → `TsOut {stationary_point, imaginary_cm1, message, guess_imaginary_count, trajectory, irc: {points: [{direction, signed_path_bohr_amu, relative_kj_mol, atoms index}], ends: [...], problem}, standalone_note}`. `standalone_note` = "This transition state is not part of a reaction set, so its IRC ends were not compared with a reactant and a product." when the job belongs to no reaction set.
  - `GET /api/v1/jobs/{job_id}/mode?index=0&frames=20` (XYZ, `text/plain`), `GET /api/v1/jobs/{job_id}/irc?format=csv|xyz`, `GET /api/v1/jobs/{job_id}/scan?format=json|csv` (`ScanOut {coordinates, points: [{grid_index, targets, achieved, relative_kj_mol, converged}], guess_point, guess_warning, saddle_points}`).
  - `POST /api/v1/jobs/{job_id}/ts-from-scan` with `TsFromScanIn {point: int | None = None, irc: bool = True, target: str | None, priority: int | None}` → the submitted job's `JobOut`. The new job is named "{scan job name}, transition-state search from point {k + 1}", in the same project, with the scan's method, basis, charge and multiplicity, and its own resolved grid level. 409 when the scan job has not completed ("The scan has not finished."); 422 when the point did not converge ("Point {k + 1} of the scan did not converge, so it cannot be used as a guess.").

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/test_ts_exports.py
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.ts_exports import mode_frames

H2 = Molecule(elements=("H", "H"), coordinates_angstrom=((0.0, 0.0, 0.0), (0.74, 0.0, 0.0)), charge=0, multiplicity=1)


def test_a_four_frame_mode_animation_moves_the_largest_atom_by_0_3_angstrom_at_its_peak():
    text = mode_frames(H2, [[0.5, 0, 0], [-0.5, 0, 0]], frames=4)
    assert len(text.strip().splitlines()) == 16
    assert "mode 0, frame 2 of 4" in text
    # frame 2: sin(pi/2) = 1, so atom 1 moves +0.3 and atom 2 moves -0.3
    assert "H 0.300000 0.000000 0.000000\nH 0.440000 0.000000 0.000000" in text
    # frame 4: sin(3 pi/2) = -1
    assert "H -0.300000 0.000000 0.000000\nH 1.040000 0.000000 0.000000" in text
```

```python
# tests/unit/test_api_ts.py (key cases)
def test_the_ts_route_reports_the_saddle_point_and_its_irc_relative_to_the_saddle(api_env_with_ts):
    out = api_env_with_ts.client.get(f"/api/v1/jobs/{api_env_with_ts.job_id}/ts").json()
    assert out["stationary_point"] == "first-order saddle" and out["imaginary_cm1"] == -1199.7
    assert min(p["relative_kj_mol"] for p in out["irc"]["points"]) < 0 and "not part of a reaction set" in out["standalone_note"]


def test_a_ts_search_from_an_unconverged_scan_point_is_refused(api_env_with_scan):
    r = api_env_with_scan.client.post(f"/api/v1/jobs/{api_env_with_scan.job_id}/ts-from-scan", json={"point": 1})
    assert r.status_code == 422 and "Point 2 of the scan did not converge" in r.json()["detail"]


def test_a_ts_search_from_the_scan_guess_runs_at_the_scans_level(api_env_with_scan):
    out = api_env_with_scan.client.post(f"/api/v1/jobs/{api_env_with_scan.job_id}/ts-from-scan", json={}).json()
    spec = api_env_with_scan.manager.view(out["job_id"]).spec
    assert spec.calculation.task == "ts" and spec.calculation.value("method") == "hf"
```

Add `irc_csv` and `scan_csv` tests with literal two-point results from Task 8's builders and the exact expected text. Write `api_env_with_ts` and `api_env_with_scan` with Task 8's builders (the scan's second point unconverged).

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: regenerate** the OpenAPI document, add the routes to `ROUTES`, run `npm run gen:api` and the host suite (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench tests docs web/app/src/api/schema.d.ts
git commit -m "Serve the transition state, IRC path, imaginary-mode animation and scan of a job with CSV and XYZ exports, and submit a transition-state search from a scan point"
```

## Task 20: The transition-state and reaction-set commands

**Files:**
- Modify: `src/qchem_workbench/cli/job_cmds.py`, `src/qchem_workbench/cli/main.py` (`qcw methods`), `src/qchem_workbench/cli/documents.py`, `src/qchem_workbench/cli/coverage.py`, `docs/cli-reference.json` (regenerated)
- Test: `tests/unit/test_cli_jobs.py`, `tests/unit/test_cli.py`

**Interfaces:**
- Produces:
  - `qcw jobs ts JOB [--json]`: the stationary point and its message, the imaginary frequency, the guess's imaginary-frequency count, the search steps, the IRC ends (formula, energy relative to the saddle in kJ/mol, bonds that differ between the ends) and the standalone note. `--json` prints `qcw.ts.v1` (the route's document).
  - `qcw jobs irc JOB --format csv|xyz [--out FILE]` and `qcw jobs mode JOB [--index N] [--frames N] [--out FILE]` (XYZ for any viewer).
  - `qcw jobs scan JOB [--json] [--format csv --out FILE]`: a table of points (targets, achieved, ΔE in kJ/mol, converged), the guess and its warning, and the saddle points of a two-coordinate scan.
  - `qcw jobs scan-guess JOB [--point N] [--out FILE] [--submit [--no-irc] [--target T] [--priority P]]`: writes the guess point's XYZ, or, with `--submit`, submits the transition-state search through `POST /jobs/{id}/ts-from-scan` and prints the new job's ID. `N` is 1-based.
  - `qcw sets reaction-submit JOBFILE --project PROJECT [--name NAME] [--target T] [--dry-run]`: submits a reaction set; `--dry-run` prints each molecule's role and the task it would run as, without submitting.
  - `qcw sets reaction-create --project PROJECT --name NAME --reactant JOB [--reactant JOB ...] --ts JOB [--product JOB ...] [--reactant-complex JOB] [--product-complex JOB]` (a repeated option counts a job twice).
  - `qcw sets barrier SET [--thermo rrho|qrrho] [--standard-state 1atm|1M] [--wigner] [--kcal] [--json]`: the member table, the energy rows (forward, reverse, reaction), the rates, the connection verdict, warnings, notes and refusal. `--json` prints `qcw.barrier.v1`.
  - `qcw methods` gains a line per method saying whether `ts` and `scan` jobs run on the GPU, with the reason when they do not (from Task 14's record and the existing device rules).

- [x] **Step 1: Write the failing tests**, for example:

```python
# tests/unit/test_cli_jobs.py (add)
def test_jobs_ts_prints_the_saddle_point_and_its_imaginary_frequency(cli_env_with_ts):
    out = cli_env_with_ts.run(["jobs", "ts", cli_env_with_ts.job_id])
    assert "first-order saddle point" in out and "1199.7i cm⁻¹" in out and "not part of a reaction set" in out


def test_sets_barrier_prints_the_hcn_to_hnc_barrier_in_kj_mol(cli_env_with_reaction_set):
    out = cli_env_with_reaction_set.run(["sets", "barrier", cli_env_with_reaction_set.set_id])
    assert re.search(r"E\s+210\.0\s+169\.1\s+40\.9", out) and "connects this transition state" in out


def test_sets_barrier_in_kcal_mol_divides_by_4_184(cli_env_with_reaction_set):
    out = cli_env_with_reaction_set.run(["sets", "barrier", cli_env_with_reaction_set.set_id, "--kcal"])
    assert re.search(r"E\s+50\.19\s+40\.42\s+9\.77", out)


def test_scan_guess_with_submit_prints_the_new_job(cli_env_with_scan):
    out = cli_env_with_scan.run(["jobs", "scan-guess", cli_env_with_scan.job_id, "--submit"])
    assert "Submitted" in out and "transition-state search from point 3" in out


def test_reaction_submit_dry_run_lists_roles_and_tasks_without_submitting(cli_env, tmp_path):
    path = tmp_path / "hcn.toml"; path.write_text(HCN_SET, encoding="utf-8")
    out = cli_env.run(["sets", "reaction-submit", str(path), "--project", cli_env.project, "--dry-run"])
    assert "HCN: reactant, runs as opt-freq" in out and "TS guess: ts, runs as ts" in out
    assert cli_env.api_get("/sets")["items"] == []
```

Check the kcal literals: 210.009 / 4.184 = 50.19, 169.126 / 4.184 = 40.42, 40.884 / 4.184 = 9.77. Adjust the regular expressions to the table layout once written, keeping the literal values; the kJ/mol table prints one decimal and the kcal/mol table two. Write the fixtures on the API fixtures of Tasks 18 and 19, and import `HCN_SET` from Task 18's test module.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: regenerate** the CLI reference, add the commands to `cli/coverage.py`, run the host suite (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench/cli docs/cli-reference.json tests
git commit -m "Add qcw jobs ts, irc, mode, scan and scan-guess, qcw sets reaction-submit, reaction-create and barrier, and the ts and scan lines of qcw methods"
```

## Task 21: Stand-in transition states, scans and a reaction set for the stub target and the demo

**Files:**
- Modify: `src/qchem_workbench/executors/stub.py`, `web/app/src/api/mock/results.json`, `web/app/src/api/mock/seed.ts`, `web/app/src/api/mock/mockApi.ts`
- Test: `tests/unit/test_stub_engine.py`, `web/app/src/api/mock/mockApi.test.ts`

**Interfaces:**
- Produces: `stub_result()` for a `ts` job writes the final molecule equal to the guess, frequencies with the first one −1000.0 cm⁻¹ and the others 500.0 + 100.0 × k, normal modes of unit displacement on the first atom along x, a `TsSearch` of two steps, and, with `irc` on, an `Irc` of three points per direction whose ends are the guess displaced by ±0.1 Å along the mode, with energies −0.01 and −0.02 hartree below the saddle; for a `scan` job it writes each grid point at its target with energy −1.0 + 0.01 × sin(π i / (n − 1)) hartree, so the middle point is highest. Every stub result keeps the stub marker, so every view labels it as stand-in values. The mock seeds one finished `ts` job ("HCN to HNC, transition state"), one finished `scan` job ("HCN, C–H scan"), and one reaction set ("HCN isomerisation") with its reactant, transition state and product finished, and answers the TS, scan and reaction routes from them with the service's rules (the mock's barrier arithmetic uses `web/app/src/chem/reaction.ts` from Task 22, and the shared fixture keeps it equal to the service).

- [x] **Step 1: Write the failing test**

```python
def test_a_stub_scan_has_its_highest_point_in_the_middle(stub_bundle_scan):
    r = stub_result(stub_bundle_scan, FIXED_TIME)
    assert is_stub(r) and r.scan.guess_point == 2 and [round(p.energy_hartree, 6) for p in r.scan.points] == [-1.0, -0.992929, -0.99, -0.992929, -1.0]
```

`stub_bundle_scan` is water with a five-point O–H distance scan; the energies are −1.0 + 0.01 × sin(π i / 4) for i = 0 to 4 (0, 0.707107, 1, 0.707107, 0 times 0.01). Add a `ts` case asserting the first frequency −1000.0 and that the result validates.

- [x] **Step 2: Run (FAIL), Step 3: implement, Step 4: run** the host tests and `npm test` (PASS), **Step 5: commit**

```bash
git add src/qchem_workbench/executors/stub.py tests web/app/src/api/mock
git commit -m "Write stand-in transition states and scans from the stub target and seed a transition state, a scan and a reaction set in the demo"
```

## Task 22: The barrier and mode arithmetic in the interface

**Files:**
- Create: `web/app/src/chem/reaction.ts`, `web/app/src/chem/reaction.test.ts`

**Interfaces:**
- Produces (camelCase twins of Task 4, read by the mock and the views): `standardStateShiftKjMol(t, p)`, `eyringRatePerS(dg, t, kappa = 1)`, `halfLifeS(k)`, `wignerKappa(nu, t)`, `qrrhoWeight(nu)`, `harmonicEntropyJMolK(nu, t)`, `freeRotorEntropyJMolK(nu, t)`, `qrrhoEntropyCorrectionJMolK(freqs, t)`, and:
  - `modeScale(mode: Vec3[], maxDisplacementAngstrom = 0.3): number` and `displaced(xyz: Vec3[], mode: Vec3[], scale: number, phase: number): Vec3[]` (xyz + sin(phase) × scale × mode), the same rule as Task 19's `mode_frames`.
  - `diagramPoints(levels: { relative_kj: number }[], width: number, height: number, pad = 24): { x0: number; x1: number; y: number }[]`: one horizontal bar per level, evenly spaced, with the highest level at `pad` and the lowest at `height - pad`.
  - `formatEnergy(kj: number, unit: "kj" | "kcal"): string` (one decimal in kJ/mol, two in kcal/mol, 4.184 kJ/kcal).

- [x] **Step 1: Write the failing tests**

```ts
// web/app/src/chem/reaction.test.ts
import fixture from "../../../../tests/fixtures/barrier-arithmetic.json";
import { diagramPoints, displaced, eyringRatePerS, formatEnergy, halfLifeS, modeScale, qrrhoEntropyCorrectionJMolK,
  standardStateShiftKjMol, wignerKappa } from "./reaction";

it("gives one species 7.926 kJ/mol from 1 atm to 1 mol/L at 298.15 K", () => {
  expect(standardStateShiftKjMol(298.15, 101325)).toBeCloseTo(fixture.standard_state[0]!.shift_kj_mol, 10);
});

it.each(fixture.eyring)("matches the Eyring rate for $delta_g_kj_mol kJ/mol", (c) => {
  const k = eyringRatePerS(c.delta_g_kj_mol, c.temperature_k);
  expect(k / c.rate_per_s).toBeCloseTo(1, 12);
  expect(halfLifeS(k) / c.half_life_s).toBeCloseTo(1, 12);
});

it.each(fixture.wigner)("matches the Wigner factor for $imaginary_cm1 cm-1", (c) => {
  expect(wignerKappa(-c.imaginary_cm1, c.temperature_k)).toBeCloseTo(c.kappa, 12);
});

it("matches the quasi-RRHO correction and skips the imaginary mode", () => {
  const q = fixture.qrrho;
  expect(qrrhoEntropyCorrectionJMolK([-1199.7, ...q.modes.map((m) => m.frequency_cm1)], q.temperature_k)).toBeCloseTo(q.correction_j_mol_k, 9);
});

it("scales a mode so that its largest atom moves 0.3 angstrom at the peak of the animation", () => {
  const mode = [[0.5, 0, 0], [-0.5, 0, 0]] as const;
  const s = modeScale(mode as never);
  expect(s).toBeCloseTo(0.6, 12);
  expect(displaced([[0, 0, 0], [0.74, 0, 0]], mode as never, s, Math.PI / 2)).toEqual([[0.3, 0, 0], [0.44, 0, 0]].map((p) => p.map((v) => expect.closeTo(v, 12))));
});

it("draws the highest level at the top padding and the lowest at the bottom", () => {
  const pts = diagramPoints([{ relative_kj: 0 }, { relative_kj: 210.0 }, { relative_kj: 40.9 }], 300, 200);
  expect(pts.map((p) => p.y)).toEqual([176, 24, expect.closeTo(176 - (40.9 / 210) * 152, 9)]);
});

it("formats 210.009 kJ/mol as 210.0 kJ/mol and as 50.19 kcal/mol", () => {
  expect(formatEnergy(210.00912127500027, "kj")).toBe("210.0 kJ/mol");
  expect(formatEnergy(210.00912127500027, "kcal")).toBe("50.19 kcal/mol");
});
```

Check how `web/app` imports JSON from `tests/fixtures` in the UV-Vis and NMR twins (`uvvis.test.ts`, `nmr.test.ts`) and use the same path or alias.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** `npx vitest run src/chem/reaction.test.ts` (PASS), **Step 5: commit**

```bash
git add web/app/src/chem/reaction.ts web/app/src/chem/reaction.test.ts
git commit -m "Add the interface's barrier, rate, quasi-RRHO, mode-animation and energy-diagram arithmetic, checked against the fixture shared with the service"
```

## Task 23: Pick the reaction coordinate in the 3D editor and send a guess or a scan to a job

**Files:**
- Create: `src/qchem_workbench/editor/builtin/reaction.py`
- Modify: `src/qchem_workbench/editor/state.py` (`EditorState.reaction_coordinate`), `src/qchem_workbench/editor/builtin/__init__.py` (register the commands), `src/qchem_workbench/api/editor_models.py` (`EditorStateOut.reaction_coordinate`), `web/editor/src/view/viewer.ts` (`ViewHighlights.coordinate`), `web/editor/src/ui/MoleculeEditor.tsx`, `web/app/src/editorPage/main.tsx`, `web/app/src/editorPage/protocol.ts`, `web/app/src/editor/EditorDialog.tsx`, `docs/decisions.md` ("3D editor conventions and their sources": the new commands)
- Test: `tests/unit/editor/test_reaction_coordinate.py`, `web/editor/src/view/viewer.test.ts`, `web/app/src/editorPage/protocol.test.ts`, `web/app/src/editor/EditorDialog.test.tsx`

**Interfaces:**
- Produces:
  - `reaction_coordinate` (alias `rc`): "Mark the reaction coordinate: two atoms for a distance, three for an angle, four for a dihedral." Usage `reaction_coordinate <atom>, <atom>[, <atom>[, <atom>]]`, example `rc 1, 3`. The atoms are prompted in order, as `distance`, `angle` and `dihedral` prompt them (the selection is sorted, so it cannot carry the order). The message names the coordinate and its current value: "reaction coordinate: distance 1-3, 1.1300 Å". It changes no coordinates, so it uses the kind that the display commands use (read `editor/builtin/view.py`).
  - `clear_reaction_coordinate` (alias `rcclear`): removes the mark.
  - `EditorState.reaction_coordinate: tuple[int, ...] | None` (0-based inside the editor, as the selection is). An edit that removes any of its atoms clears it, in `with_structure`, the way the selection keeps only atoms that still exist.
  - `EditorStateOut.reaction_coordinate: { kind: "distance" | "angle" | "dihedral"; atoms: number[] (1-based); value: number } | null`.
  - The viewer draws the marked atoms with a dashed line through them in the palette's `focus` colour.
  - The editor page's bar gains "Use as transition-state guess" and "Scan this coordinate" beside "Use this structure". The second is enabled only when a coordinate is marked, and its tooltip otherwise says "Mark the coordinate with the reaction_coordinate command first." Both post `qcw:editor-use` with `purpose: "ts-guess" | "scan"` and, for a scan, `coordinate: { kind, atoms (1-based), value }`. `isEditorMessage` accepts `purpose` only from that list and `coordinate` only with 2 to 4 positive integer atoms that match its kind.
  - `EditorDialog`'s `onUse` receives `{ xyz, log, name, purpose, coordinate }`.

- [x] **Step 1: Write the failing tests**

```python
# tests/unit/editor/test_reaction_coordinate.py
def test_two_atoms_mark_a_distance_and_report_its_length(editor_session_hcn):
    out = editor_session_hcn.run("rc 1, 3")
    assert out.message == "reaction coordinate: distance 1-3, 1.0650 Å"
    assert out.state.reaction_coordinate == (0, 2)


def test_deleting_a_marked_atom_clears_the_reaction_coordinate(editor_session_hcn):
    editor_session_hcn.run("rc 1, 3")
    assert editor_session_hcn.run("remove 3").state.reaction_coordinate is None


def test_clear_reaction_coordinate_removes_the_mark(editor_session_hcn):
    editor_session_hcn.run("rc 1, 2, 3")
    assert editor_session_hcn.run("rcclear").state.reaction_coordinate is None
```

`editor_session_hcn` opens an editor session on `C 0 0 0; N 1.156 0 0; H -1.065 0 0` through the editor tests' existing session fixture (read `tests/unit/editor/` for it, and the real name of the delete command); the C–H distance is 1.065 Å.

```ts
// web/app/src/editorPage/protocol.test.ts (add)
it.each([
  [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, purpose: "scan", coordinate: { kind: "distance", atoms: [1, 3], value: 1.065 } }, true],
  [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, purpose: "scan", coordinate: { kind: "angle", atoms: [1, 3], value: 1 } }, false],
  [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, purpose: "delete-everything" }, false],
  [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, purpose: "ts-guess" }, true],
])("reads %j as an editor message: %s", (data, ok) => {
  expect(isEditorMessage(data)).toBe(ok);
});
```

Add to `viewer.test.ts`: "draws a dashed line through the marked atoms" (the scene gains one line object with the marked atoms' positions; read the file's existing assertions on the three.js scene for the pattern). Add to `EditorDialog.test.tsx`: "hands the purpose and the coordinate to the form".

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the host tests, `npm test` in `web/editor` and `web/app`, and `npm run build` in `web` (PASS; record both bundle figures), **Step 5: commit**

```bash
git add src/qchem_workbench/editor src/qchem_workbench/api/editor_models.py web/editor web/app/src/editorPage web/app/src/editor tests docs/decisions.md
git commit -m "Mark a reaction coordinate in the 3D editor and send the structure to a job as a transition-state guess or a scan of that coordinate (interface N bytes; editor M bytes)"
```

## Task 24: Transition-state, scan and reaction-set sections in the New job form

**Files:**
- Create: `web/app/src/submit/TsStep.tsx`, `web/app/src/submit/ScanStep.tsx`, `web/app/src/submit/TsStep.test.tsx`, `web/app/src/submit/ScanStep.test.tsx`
- Modify: `web/app/src/screens/SubmitScreen.tsx` (the task choices "Transition state" and "Relaxed scan", and the "Reaction set" mode), `web/app/src/submit/jobInput.ts` (`buildJobInput` writes `[calculation.ts]` and `[calculation.scan]`, and roles), `web/app/src/submit/draft.ts` (`DraftMolecule.role`, `DraftMolecule.count`), `web/app/src/submit/jobInput.test.ts`

**Interfaces:**
- Produces:
  - The task list gains "Transition state (ts)" and "Relaxed scan (scan)", each with a one-line help: "Find the saddle point between a reactant and a product, starting from a guess you built." and "Optimise the structure at a series of fixed values of one or two coordinates, to find a guess for a transition state or a rotation barrier."
  - `TsStep`: "Follow the reaction path in both directions (IRC)" (checked by default, with the help "The workbench optimises both ends and, in a reaction set, compares them with your reactant and product."), and a "Restart once with a fresh Hessian if the search does not converge" checkbox (off), which writes `hessian_restarts = 1`.
  - `ScanStep`: one or two coordinate rows (kind, atom numbers, start, stop, points), each checked as the resolver checks it, with the same messages (Task 7), and the total point count shown ("21 points"). A coordinate from the editor fills the first row: a distance from its value to its value + 1.0 Å in 11 points, an angle from its value − 30° to its value + 30° in 13 points, a dihedral from its value through a full turn in 12 points of 30° (display defaults, provisional).
  - The "Reaction set" mode shows a role selector (reactant, transition-state guess, product, reactant complex, product complex) and a count beside each molecule, hides the task choice ("Reactants and products run as optimisations with frequencies; the guess runs as a transition-state search."), and submits through `POST /sets/reaction`.
  - From the editor: `purpose = "ts-guess"` sets the task to `ts` and the molecule's XYZ; `purpose = "scan"` sets the task to `scan` and fills `ScanStep` from the coordinate.

- [x] **Step 1: Write the failing tests**

```ts
// web/app/src/submit/jobInput.test.ts (add)
it("writes a scan section with 1-based atoms", () => {
  const toml = buildJobInput({ task: "scan", method: "hf", basis: "def2-svp" },
    [{ name: "water", source: { kind: "xyz", xyz: "3\n\nO 0 0 0\nH 0 0 1\nH 0 1 0" }, charge: null }],
    { scan: { coordinates: [{ kind: "distance", atoms: [1, 2], start: 0.9, stop: 1.1, points: 3 }] } });
  expect(toml).toContain('[calculation.scan]\ncoordinates = [{ kind = "distance", atoms = [1, 2], start = 0.9, stop = 1.1, points = 3 }]\n');
});

it("writes a ts section only when a setting differs from its default", () => {
  const toml = buildJobInput({ task: "ts", method: null, basis: null }, [WATER], { ts: { irc: false } });
  expect(toml).toContain("[calculation.ts]\nirc = false\n");
  expect(buildJobInput({ task: "ts", method: null, basis: null }, [WATER], { ts: {} })).not.toContain("[calculation.ts]");
});

it("writes each molecule's role and count in a reaction set and leaves out the task", () => {
  const toml = buildJobInput({ task: null, method: "hf", basis: "def2-svp" },
    [{ ...WATER, role: "reactant", count: 2 }, { ...WATER, name: "guess", role: "ts" }], {});
  expect(toml).not.toContain("task =");
  expect(toml).toContain('role = "reactant"\ncount = 2');
  expect(toml).toContain('role = "ts"');
});
```

```tsx
// web/app/src/submit/ScanStep.test.tsx
it("fills the first coordinate from the editor's marked distance", () => {
  render(<ScanStep value={{ coordinates: [] }} atomCount={3} fromEditor={{ kind: "distance", atoms: [1, 3], value: 1.065 }} onChange={onChange} />);
  expect(onChange).toHaveBeenLastCalledWith({ coordinates: [{ kind: "distance", atoms: [1, 3], start: 1.065, stop: 2.065, points: 11 }] });
});

it("says which atom is missing when an atom number is beyond the molecule", async () => {
  render(<ScanStep value={{ coordinates: [{ kind: "distance", atoms: [1, 4], start: 1, stop: 2, points: 3 }] }} atomCount={3} onChange={() => {}} />);
  expect(screen.getByText("Atom 4 is not in this molecule, which has 3 atoms.")).toBeInTheDocument();
});

it("counts the points of a two-coordinate scan", () => {
  render(<ScanStep value={{ coordinates: [D(11), D(21)] }} atomCount={3} onChange={() => {}} />);
  expect(screen.getByText("231 points")).toBeInTheDocument();
});
```

Read `buildJobInput`'s signature after the NMR plan (it takes every property step) and pass the new sections the way it passes those; `WATER` and `D(points)` are literal helpers in the test files. Add `TsStep.test.tsx`: "turning off the IRC writes irc = false" and "the restart checkbox writes hessian_restarts = 1".

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** `npm test` and `npm run build` (PASS), and check the form by eye in the demo (`qcw start --demo`), **Step 5: commit**

```bash
git add web/app/src/submit web/app/src/screens/SubmitScreen.tsx
git commit -m "Add transition-state and relaxed-scan sections and a reaction-set mode with roles to the New job form, filled from the 3D editor's guess or coordinate (interface N bytes)"
```

## Task 25: The Transition state tab: the imaginary mode in the 3D view and the IRC path

**Files:**
- Create: `web/app/src/results/TsView.tsx`, `web/app/src/results/TsView.test.tsx`
- Modify: `web/app/src/structure/StructureSlot.tsx` (`motion` and `coordinate` props), `web/app/src/results/ResultPanels.tsx` (the tab, loaded lazily, for `ts` jobs; "Show" on each row of the IR tab's mode table), `web/app/src/api/port.ts`, `http.ts`, `mock/mockApi.ts` (the TS routes)
- Test: `web/app/src/structure/StructureSlot.test.tsx`, `web/app/src/invariants/invariants.test.tsx`

**Interfaces:**
- Produces:
  - `StructureSlot` props `motion?: { mode: Vec3[]; playing: boolean; amplitudeAngstrom: number }` (the slot draws `displaced(xyz, mode, modeScale(mode, amplitude), phase)` with the phase advanced by `requestAnimationFrame` at one cycle per 1.5 s while `playing`) and `coordinate?: number[]` (0-based atoms drawn with a dashed line). With `prefers-reduced-motion: reduce`, the animation starts paused and the view says "Animation is paused because your system asks for reduced motion. Press Play to start it."
  - `TsView`: a heading with the stationary point in plain words ("First-order saddle point: one imaginary frequency, 1199.7i cm⁻¹" or the message of Task 5 for a higher-order saddle, and the residual-gradient warning for a structure that is not stationary); the structure with the imaginary mode animated, Play/Pause, an amplitude slider (0.1 to 0.6 Å, default 0.3) and "Download animation (XYZ)"; the search's steps (energy and gradient per step, the optimisation-steps component of the UX pass); and, with an IRC, the path chart (x: path in bohr amu^½ from the backward end through the saddle at 0 to the forward end; y: energy relative to the saddle point in kJ/mol or kcal/mol), a slider that steps through the points and shows each point's structure in the slot, both ends with their formulas, energies and the bonds that differ between them, the verdict from the reaction set when the job is in one (with a link to the set) or the standalone note, and "Download path (CSV)" and "Download path (XYZ)".
  - The IR tab's mode table gains "Show", which animates that mode in the slot with the same controls.

- [x] **Step 1: Write the failing tests**

```tsx
// web/app/src/results/TsView.test.tsx
it("names the saddle point and its imaginary frequency", async () => {
  renderWithApi(<TsView jobId={TS_JOB} />, mockApiWithSeed());
  expect(await screen.findByText(/First-order saddle point: one imaginary frequency, 1000.0i cm⁻¹/)).toBeInTheDocument();
});

it("shows the structure and the relative energy of the IRC point the slider is on", async () => {
  renderWithApi(<TsView jobId={TS_JOB} />, mockApiWithSeed());
  const slider = await screen.findByRole("slider", { name: "Point on the reaction path" });
  fireEvent.change(slider, { target: { value: "0" } });
  expect(screen.getByText("−26.3 kJ/mol")).toBeInTheDocument();
});

it("starts the mode animation paused when the system asks for reduced motion", async () => {
  mockMatchMedia({ "(prefers-reduced-motion: reduce)": true });
  renderWithApi(<TsView jobId={TS_JOB} />, mockApiWithSeed());
  expect(await screen.findByRole("button", { name: "Play" })).toBeInTheDocument();
});
```

The stand-in IRC of Task 21 puts the backward end 0.01 hartree below the saddle, which is −26.25499639479 kJ/mol, shown as −26.3; point 0 of the slider is the backward end. Use the UX pass's test helpers for rendering with the mock and for `matchMedia` (read `web/app/src/test/`).

```tsx
// web/app/src/invariants/invariants.test.tsx (add)
it("never labels a structure as a transition state unless it is a first-order saddle point", async () => {
  for (const job of [HIGHER_ORDER_JOB, NOT_STATIONARY_JOB]) {
    renderWithApi(<TsView jobId={job} />, mockApiWithSeed());
    expect(await screen.findByRole("heading", { level: 2 })).not.toHaveTextContent(/transition state|First-order saddle/i);
    cleanup();
  }
});
```

Seed the two extra jobs in the mock for this invariant (a stub `ts` job whose frequencies start −1000.0, −300.0, and one with a residual gradient above the thresholds).

- [x] **Step 2: Run them (FAIL), Step 3: implement** (the chart follows the SVG chart and crosshair pattern of the IR and UV-Vis views after the UX pass), **Step 4: run** `npm test` and `npm run build` (PASS), and check the animation, the slider and both downloads by eye in the demo, **Step 5: commit**

```bash
git add web/app/src
git commit -m "Add the Transition state tab: the imaginary mode animated in the 3D view, the search steps, the IRC path with a slider and both ends, and the IR tab's mode animation (interface N bytes)"
```

## Task 26: The Scan tab, and a transition-state search from its highest point

**Files:**
- Create: `web/app/src/results/ScanView.tsx`, `web/app/src/results/ScanView.test.tsx`
- Modify: `web/app/src/results/ResultPanels.tsx` (the tab, lazily, for `scan` jobs), `web/app/src/api/port.ts`, `http.ts`, `mock/mockApi.ts`

**Interfaces:**
- Produces: `ScanView`. For one coordinate: the energy profile (x: the coordinate in Å or degrees; y: relative energy), converged points filled and unconverged points hollow with the tooltip "This point did not converge.", the guess marked, and the guess warning. For two coordinates: a grid of cells coloured on a sequential scale of relative energy (the theme's sequential tokens), with unconverged cells hatched and the saddle points marked. Selecting a point or cell shows its structure, its targets and achieved values. Buttons: "Search for a transition state from this point" (calls `POST /jobs/{id}/ts-from-scan` with the point, then opens the new job), "Open in New job" (the point's structure as a draft with task `ts`), and "Download scan (CSV)". Both buttons are disabled for an unconverged point with the reason as their tooltip.

- [x] **Step 1: Write the failing tests**

```tsx
// web/app/src/results/ScanView.test.tsx
it("starts a transition-state search from the highest point by default", async () => {
  const api = mockApiWithSeed();
  const post = vi.spyOn(api, "tsFromScan");
  renderWithApi(<ScanView jobId={SCAN_JOB} />, api);
  fireEvent.click(await screen.findByRole("button", { name: "Search for a transition state from this point" }));
  expect(post).toHaveBeenCalledWith(SCAN_JOB, { point: 2, irc: true });
});

it("disables the search for a point that did not converge and says why", async () => {
  renderWithApi(<ScanView jobId={SCAN_WITH_FAILED_POINT} />, mockApiWithSeed());
  fireEvent.click(await screen.findByRole("button", { name: "Point 2" }));
  const button = screen.getByRole("button", { name: "Search for a transition state from this point" });
  expect(button).toBeDisabled();
  expect(button).toHaveAccessibleDescription("This point did not converge.");
});
```

Use the port method name Task 19's route gets in `port.ts`; seed `SCAN_WITH_FAILED_POINT` in the mock.

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** `npm test` and `npm run build` (PASS), and check both layouts by eye in the demo, **Step 5: commit**

```bash
git add web/app/src
git commit -m "Add the Scan tab with the energy profile or energy grid, the guess and saddle points, and a transition-state search from any converged point (interface N bytes)"
```

## Task 27: The reaction set view: energy diagram, barrier table and choices

**Files:**
- Create: `web/app/src/sets/ReactionSetView.tsx`, `web/app/src/sets/ReactionSetView.test.tsx`
- Modify: `web/app/src/screens/SetScreen.tsx` (shows `ReactionSetView` for a set of kind `reaction`, lazily), `web/app/src/api/port.ts`, `http.ts`, `mock/mockApi.ts`
- Test: `web/app/src/invariants/invariants.test.tsx`

**Interfaces:**
- Produces: `ReactionSetView`: the members (name, role, count, state, stationary point, a link to each job); the energy diagram (one bar per level: reactants at 0, the reactant complex, the transition state, the product complex, the products; labelled with the chosen quantity and the value, drawn with `diagramPoints`); the table (rows E, E+ZPE, H, G (RRHO), G (quasi-RRHO); columns forward barrier, reverse barrier, reaction energy, and "from the reactant complex" when there is one); the rates with their units, half-lives and the tunnelling note; the connection verdict; warnings, notes and any refusal (a refusal replaces the diagram and the table with its text); the choices (Gibbs energies: RRHO or quasi-RRHO; standard state: 1 atm or 1 mol/L; Wigner tunnelling correction; units: kJ/mol or kcal/mol), saved with `PUT /sets/{id}/reaction-annotations` when changed; "Copy methods text" and "Download barriers (CSV)". A labelled line under the table says "Values refer to the gas phase."

- [x] **Step 1: Write the failing tests**

```tsx
// web/app/src/sets/ReactionSetView.test.tsx
it("shows the forward barrier in kcal/mol when the researcher chooses kcal/mol and saves the choice", async () => {
  const api = mockApiWithSeed();
  const put = vi.spyOn(api, "putReactionAnnotations");
  renderWithApi(<ReactionSetView setId={REACTION_SET} />, api);
  fireEvent.click(await screen.findByRole("radio", { name: "kcal/mol" }));
  expect(within(screen.getByRole("row", { name: /^E / })).getByText(/kcal\/mol/)).toBeInTheDocument();
  expect(put).toHaveBeenLastCalledWith(REACTION_SET, expect.objectContaining({ unit: "kcal" }));
});

it("replaces the diagram and the table with the refusal when the levels differ", async () => {
  renderWithApi(<ReactionSetView setId={MIXED_LEVEL_SET} />, mockApiWithSeed());
  expect(await screen.findByText(/ran with grid_level 3 and the transition state with 5/)).toBeInTheDocument();
  expect(screen.queryByRole("img", { name: "Energy diagram" })).not.toBeInTheDocument();
});
```

```tsx
// web/app/src/invariants/invariants.test.tsx (add)
it("states the standard state wherever a Gibbs barrier is shown", async () => {
  renderWithApi(<ReactionSetView setId={REACTION_SET} />, mockApiWithSeed());
  expect(await screen.findByText(/standard state/)).toBeInTheDocument();
});
```

Seed `MIXED_LEVEL_SET` in the mock (a reactant at grid level 3).

- [x] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** `npm test` and `npm run build` (PASS), and check the diagram and the table by eye in the demo, **Step 5: commit**

```bash
git add web/app/src
git commit -m "Add the reaction set view: the energy diagram, the barrier table, rates, the IRC verdict and saved choices of Gibbs treatment, standard state, tunnelling and units (interface N bytes)"
```

## Task 28: Validation tiers A1 and B on the closed-shell barrier subsets

**Files:**
- Create: `src/qchem_workbench/validation/ts_barriers.py`
- Modify: `src/qchem_workbench/validation/profiles.py` (`GmtknPlan.closed_shell_only`, `BARRIER_SUBSETS`), `validation/tier_gmtkn.py` (the closed-shell filter and `reactions_excluded`), `validation/suite.py` (tier `"ts-barriers"`), `validation/report.py`
- Test: `tests/validation/test_ts_barriers.py`, `tests/validation/test_profiles.py`

**Interfaces:**
- Consumes: `ts_subsets.toml` (Task 1); `load_subset`, `parse_charges`, `parse_results_page`, `A1_REACTION_TOLERANCE_KCAL`, `A1_MAD_TOLERANCE_KCAL` (existing).
- Produces:
  - `BARRIER_SUBSETS: tuple[str, ...]`: the subsets with `use = true`, read from `ts_subsets.toml` at import.
  - `closed_shell_reactions(reactions: list[Reaction], charges: dict[str, tuple[int, int]], excluded: Sequence[int] = ()) -> list[Reaction]`: the reactions whose every system has multiplicity 1, without the excluded indices, in their original order with their original indices.
  - `GmtknPlan.closed_shell_only: bool = False`; tier A1 and B code applies `closed_shell_reactions` when it is True, and a subset's MAD is compared with the published MAD only when every reaction of the subset is closed-shell (otherwise the report gives the MAD over the closed-shell reactions without a comparison, with the sentence "The published MAD covers open-shell reactions that the workbench does not compute, so it is not compared.").
  - Tier `"ts-barriers"`: A1 reproduces the r2SCAN-3c results pages (and the PBE0-D3(BJ)/def2-QZVP pages where `results_pages` lists PBE0), single points at the published geometries, 0.10 kcal/mol per reaction (the existing rule); B reports MD, MAD and RMSD of each method's barriers against the subsets' references, per subset and pooled over all closed-shell barriers, with no pass or fail.
  - Profiles: `smoke` runs r2SCAN-3c A1 on the first closed-shell reaction of the used subset with the fewest atoms; `workstation` runs r2SCAN-3c and ωB97X-3c on every closed-shell reaction of every used subset, and B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and Hartree-Fock in def2-TZVP on the subsets whose largest system has 26 atoms or fewer (the existing size rule); `full` adds the PBE0-D3(BJ)/def2-QZVP reproduction and every subset for the def2-TZVP methods.
  - Report section "Barrier heights" with the citation of each subset's primary references and the program Task 1 recorded, and the count of closed-shell reactions used out of each subset's total.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validation/test_ts_barriers.py
from qchem_workbench.validation.gmtkn55 import Reaction
from qchem_workbench.validation.ts_barriers import closed_shell_reactions

CHARGES = {"hcn": (0, 1), "hnc": (0, 1), "hcnts": (0, 1), "h": (0, 2), "h2": (0, 1), "hhhts": (0, 2),
           "f-": (-1, 1), "ch3f": (0, 1), "fch3fts": (-1, 1)}
REACTIONS = [
    Reaction(1, ("hcnts", "hcn"), (1, -1), 48.2),
    Reaction(2, ("hcnts", "hnc"), (1, -1), 33.0),
    Reaction(3, ("hhhts", "h", "h2"), (1, -1, -1), 9.6),
    Reaction(4, ("fch3fts", "f-", "ch3f"), (1, -1, -1), -0.6),
]


def test_reactions_with_an_open_shell_system_are_left_out_and_the_others_keep_their_indices():
    assert [r.index for r in closed_shell_reactions(REACTIONS, CHARGES)] == [1, 2, 4]


def test_an_anion_with_multiplicity_1_is_closed_shell():
    assert 4 in [r.index for r in closed_shell_reactions(REACTIONS, CHARGES)]


def test_excluded_reactions_are_left_out():
    assert [r.index for r in closed_shell_reactions(REACTIONS, CHARGES, excluded=(2,))] == [1, 4]


def test_the_published_mad_is_not_compared_for_a_subset_with_open_shell_reactions(fake_gmtkn_run):
    section = fake_gmtkn_run(REACTIONS, CHARGES)
    assert section["mad_compared"] is False and "covers open-shell reactions" in section["mad_note"]
```

The system names and values above are stand-ins for the test, not GMTKN55's. Write `fake_gmtkn_run` in `tests/validation/conftest.py` on the existing tier-A1 test helpers (read `tests/validation/test_tier_gmtkn.py`). Add to `test_profiles.py`: the smoke profile runs exactly one barrier reaction, and `BARRIER_SUBSETS` holds only subsets with `use = true`.

- [ ] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the validation unit tests (PASS), then the smoke profile on the local GPU: `python -m uv run --extra app python -m qchem_workbench.validation run --profile smoke --tiers ts-barriers`.
- [ ] **Step 5: Run the workstation profile** for this tier on the local machine (`--profile workstation --tiers ts-barriers`, over several sessions if needed; the suite resumes), write `docs/evidence/2026-11-28-ts-validation/README.md` with the A1 table (per subset: reactions, largest difference, MAD against published MAD, pass or fail) and the B table, and add a "Barrier heights" line to the README's validation section naming the evidence. A failing reaction is a finding: record it with the job folder and do not change the tolerance.
- [ ] **Step 6: Commit**

```bash
git add src/qchem_workbench/validation tests/validation docs/evidence/2026-11-28-ts-validation README.md
git commit -m "Validate barrier heights on the closed-shell reactions of the GMTKN55 barrier subsets: tier A1 against the published r2SCAN-3c and PBE0 results and tier B against the reference barriers"
```

## Task 29: The search tier: success rate from perturbed guesses, and the Hessian-restart default

**Files:**
- Create: `src/qchem_workbench/validation/ts_search.py`, `src/qchem_workbench/validation/data/ts_search.toml`
- Modify: `src/qchem_workbench/validation/jobs.py` (`JobSpec.make(..., ts=None, scan=None)`; `input_toml()` writes `[calculation.ts]` and `[calculation.scan]`; `key()` covers them), `validation/suite.py` (tier `"ts-search"`), `validation/profiles.py`, `validation/report.py`, `src/qchem_workbench/core/ts_settings.py` (the `hessian_restarts` default and source, Step 6)
- Test: `tests/validation/test_ts_search.py`, `tests/validation/test_jobs.py`

**Interfaces:**
- Produces:
  - `ts_search.toml` (provisional, a workbench choice; the header says so and cites design section 4.9):

```toml
# Perturbations of the search tier. Every perturbation starts from the baseline saddle point: the
# saddle point the workbench finds at the tier's level from the subset's reference transition-state
# structure. RMS is over every Cartesian component, after removing the net translation.
[[perturbation]]
name = "noise-0.05"
kind = "noise"
rms_angstrom = 0.05
seed = 20261128

[[perturbation]]
name = "noise-0.10"
kind = "noise"
rms_angstrom = 0.10
seed = 20261129

[[perturbation]]
name = "mode-plus"
kind = "mode"
max_displacement_angstrom = 0.15
sign = 1

[[perturbation]]
name = "mode-minus"
kind = "mode"
max_displacement_angstrom = 0.15
sign = -1

[success]
same_saddle_kcal_mol = 0.1   # provisional until the pilot run (Step 5)
```

  - `perturb_noise(molecule: Molecule, rms_angstrom: float, seed: int) -> Molecule`: draws one standard normal number per Cartesian component with `random.Random(seed).gauss(0.0, 1.0)` in atom order and x, y, z order, subtracts each axis's mean, scales the displacements to the RMS, and adds them.
  - `perturb_mode(molecule, mode, max_displacement_angstrom, sign) -> Molecule`: displaces along the mode scaled so that its largest atom moves `max_displacement_angstrom`.
  - `SearchOutcome(reaction_key, perturbation, converged, stationary_point, energy_difference_kcal_mol, ends_match_baseline, ends_match_reference, success, recovered_by_restart)`, where success = converged, a first-order saddle, |ΔE| to the baseline saddle ≤ `same_saddle_kcal_mol`, and, with the IRC, ends whose bonding matches the baseline's ends (`compare_end`). `ends_match_reference` compares the ends with the subset's reactant and product structures (each transition-state system's sides come from the reactions of the `.res` file that contain it; a subset with one side, such as rotation or inversion barriers, compares one end).
  - `run_ts_search(run, subsets, level, perturbations) -> dict`: for each closed-shell transition-state system (`closed_shell_reactions`), a baseline `ts` job (IRC on) from the reference structure; a baseline that does not reach a first-order saddle is reported as such and its system is left out of the rates; then one `ts` job per perturbation, and for each one that did not succeed, one more with `hessian_restarts = 1` from the same guess, which fills `recovered_by_restart`. The section reports the success rate per subset and per perturbation, the recovered fraction, the evaluations and wall time per search, and the barrier at the workbench's own saddle point beside the tier B value.
  - Profiles: `smoke`: one transition state, the two noise perturbations, r2SCAN-3c; `workstation`: every closed-shell transition state of 12 atoms or fewer with r2SCAN-3c on the CPU, and every one of 20 atoms or fewer with B3LYP-D3(BJ)/def2-SVP on the GPU if Task 14 passed for it; `full`: every closed-shell transition state at both levels.

- [ ] **Step 1: Write the failing tests**

```python
# tests/validation/test_ts_search.py
import pytest

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation.ts_search import perturb_mode, perturb_noise

HCN = Molecule(elements=("C", "N", "H"), coordinates_angstrom=((0.0, 0.0, 0.0), (1.156, 0.0, 0.0), (-1.065, 0.0, 0.0)),
               charge=0, multiplicity=1)


def test_noise_with_seed_20261128_moves_hcn_to_the_literal_coordinates():
    # Computed on 2026-11-28 with Python 3.13's random.Random(20261128).gauss.
    moved = perturb_noise(HCN, 0.05, 20261128).coordinates_angstrom
    assert moved == pytest.approx(((-0.0261111118, 0.0284355938, 0.0043367808),
                                   (1.0786764528, -0.0108069857, -0.0461922302),
                                   (-0.961565341, -0.0176286081, 0.0418554494)), abs=1e-9)


def test_noise_keeps_the_centroid_and_has_the_requested_rms():
    moved = perturb_noise(HCN, 0.05, 20261128).coordinates_angstrom
    d = [m - o for a, b in zip(moved, HCN.coordinates_angstrom) for m, o in zip(a, b)]
    assert sum(d[0::3]) == pytest.approx(0.0, abs=1e-12)
    assert (sum(x * x for x in d) / len(d)) ** 0.5 == pytest.approx(0.05, rel=1e-12)


def test_a_mode_perturbation_moves_the_largest_atom_by_0_15_angstrom_in_the_chosen_direction():
    h2 = Molecule(elements=("H", "H"), coordinates_angstrom=((0.0, 0.0, 0.0), (0.74, 0.0, 0.0)), charge=0, multiplicity=1)
    moved = perturb_mode(h2, [[0.5, 0, 0], [-0.5, 0, 0]], 0.15, -1).coordinates_angstrom
    assert moved == pytest.approx(((-0.15, 0.0, 0.0), (0.89, 0.0, 0.0)), abs=1e-12)


def test_a_perturbed_search_that_reaches_another_saddle_is_not_a_success(fake_run_ts):
    section = run_ts_search(fake_run_ts(baseline=-92.72140066, perturbed=-92.70), SUBSETS, LEVEL, PERTURBATIONS[:1])
    [row] = section["outcomes"]
    assert row["success"] is False and row["energy_difference_kcal_mol"] == pytest.approx(13.4291, abs=1e-3)
```

Check the last literal: (−92.70 + 92.72140066) × 2625.499639479 / 4.184 = 13.42912 kcal/mol (computed on 2026-11-28). Import `run_ts_search` with the perturbation functions, and write `fake_run_ts`, `SUBSETS`, `LEVEL` and `PERTURBATIONS` in `tests/validation/conftest.py` with Task 8's builders. Python's `random.Random` gives the same sequence for a given seed on Windows, macOS and Linux, so the noise literal holds on every operating system that runs the host tests. Add to `tests/validation/test_jobs.py`: "the job file of a search-tier job has the ts sub-table after the calculation", with the literal expected TOML.

- [ ] **Step 2: Run them (FAIL), Step 3: implement, Step 4: run** the validation unit tests (PASS) and the smoke profile on the local GPU (`--profile smoke --tiers ts-search`).
- [ ] **Step 5: Pilot run and tolerances.** Run the workstation profile's r2SCAN-3c part on the used subset with the most closed-shell transition states (`--profile workstation --tiers ts-search --subsets <NAME>`). Look at the energy differences of the perturbed searches that returned to the baseline's ends: if they all lie below 0.01 kcal/mol, keep `same_saddle_kcal_mol = 0.1`; otherwise set it to ten times their largest value, record the distribution in `docs/evidence/2026-11-28-ts-search/pilot.md`, and change the comment in `ts_search.toml` to cite the pilot.
- [ ] **Step 6: The Hessian-restart default.** From the pilot and the full workstation run, compute the fraction of failed searches that one restart recovered and the median extra time. Rule (provisional): when one restart recovers at least a quarter of the failures, set the `hessian_restarts` default to 1, with the source "Search tier, docs/evidence/2026-11-28-ts-search: one restart recovered {n} of {m} failed searches at a median extra cost of {t} s"; otherwise keep 0 with the same source wording. Run the host suite after the change.
- [ ] **Step 7: Run the rest of the workstation profile**, write `docs/evidence/2026-11-28-ts-search/README.md` (machine, image, levels, the success-rate table per subset and perturbation, the recovered fraction, evaluations and times, every failure with its job folder and its stationary point), add a "Transition-state searches" line to the README's validation section naming the evidence, and **commit**

```bash
git add src/qchem_workbench/validation src/qchem_workbench/core/ts_settings.py tests/validation docs/evidence/2026-11-28-ts-search README.md
git commit -m "Measure the transition-state search success rate from noise and mode perturbations of each closed-shell barrier subset's saddle points, set the same-saddle tolerance from a pilot run and the Hessian-restart default from the recovered failures"
```

## Task 30: Measure time and memory for reactions of about 10, 20 and 30 atoms

Design sections 1.8 and 4.7 ask for measured times: a `ts` job with IRC is expected to take about 2 to 4 times as long as an opt+freq job, and GPU memory is set by the Hessian.

**Files:**
- Create: `scripts/ts-benchmark.sh`, `docs/evidence/2026-11-28-ts-benchmark/README.md`, `results.json`

**Interfaces:**
- Produces: for three reactions, each started from its product built from SMILES: the cyclobutene ring opening (`C1=CCC1`, 10 atoms; scan the C3–C4 bond from 1.55 to 2.60 Å in 11 points), the Diels–Alder reaction of butadiene with acrolein (`O=CC1CC=CCC1`, 18 atoms; scan the C7–C8 bond from 1.55 to 3.00 Å in 11 points) and the Diels–Alder reaction of 2,3-dimethylbutadiene with methyl acrylate (`COC(=O)C1CC(C)=C(C)CC1`, 28 atoms; scan the C11–C12 bond from 1.55 to 3.00 Å in 11 points): the wall time of the product's `opt-freq` job, the scan, the `ts` job's stages (Hessian at the guess, search, frequencies, IRC, end optimisations, from the progress file), the number of gradient evaluations, the stationary point found and the IRC verdict, and peak GPU memory, with r2SCAN-3c on the CPU and B3LYP-D3(BJ)/def2-SVP on the GPU (if Task 14 passed for it). The atom numbers are 1-based heavy-atom positions in SMILES order, which the workbench's SMILES pipeline keeps before the hydrogens; the script prints the scanned atoms' elements and checks that they are bonded in the product before it submits anything.

- [ ] **Step 1: Write the script**: it writes each job file, runs `qcw run` for the product (`opt-freq`) and the scan on the local target, takes the guess with `qcw jobs scan-guess JOB --submit`, waits for the `ts` job, reads the stage times from each job's progress file and the provenance, and samples `nvidia-smi --query-gpu=memory.used --format=csv,noheader -lms 500` during GPU runs. Local GPU only.
- [ ] **Step 2: Run it** (`bash scripts/ts-benchmark.sh`), **write the README** (machine, image, launch mode, a table of times, evaluations and peak memory per reaction and level, the outcome of each search, and a comparison with the design's estimates stating which held), add a line to the README's performance section naming the evidence, and **commit**

```bash
git add scripts/ts-benchmark.sh docs/evidence/2026-11-28-ts-benchmark README.md
git commit -m "Measure the time and GPU memory of scans, transition-state searches and IRCs for 10-, 18- and 28-atom reactions on the CPU and the local GPU"
```

## Task 31: Bring the specification, the chemist review and the decisions up to date

**Files:**
- Modify: `docs/spec.md`, `docs/chemist-review.md`, `docs/decisions.md`
- Test: `tests/invariants/test_decision_links.py` (runs as it is)

- [ ] **Step 1: Edit `docs/spec.md`** as design section 5 says, for the transition-state part: section 2 adds job 7 ("Find a transition state and its barrier"); section 4's data model adds the `ts` and `scan` tasks with their sub-tables, `ts_search`, `irc`, `scan`, `Vibrations.normal_modes` and `stationary_point`, and reaction sets with roles; section 4's chemistry defaults table adds every default of Task 7 and settled points 1 to 4, 9 and 11, each with its source and provisional mark; section 5 moves transition states and reaction barriers into scope for closed-shell molecules, with interpolation stated as Task 15 found; section 6 adds tiers A1 and B on the barrier subsets Task 1 kept and the search tier; section 7 adds the invariants of Tasks 8, 16, 17, 25 and 27, and changes "Thermochemistry is reported only for a result that is a minimum" to "Thermochemistry is reported only for a minimum, or for a first-order saddle point in a transition-state job, where it leaves out the imaginary mode."
- [ ] **Step 2: Add the chemist questions** 9 to 12 of design section 6 to `docs/chemist-review.md`, with this plan's provisional answers (settled points 1 to 4 and 9), and these: whether the quasi-RRHO cut-off of 100 cm⁻¹ suits loose transition states; whether 0.5 Å is the right RMSD for the conformation note; whether the scan's default editor ranges suit typical reactions; whether Hessian restarts should be on by default if Task 29 found them useful.
- [ ] **Step 3: Check `docs/decisions.md`** holds the sections this plan added ("Transition-state references and their programs", "Transition-state engine routes", "Reaction sets") and, if the version changed in Task 8, the schema sentence; that the upstream drafts are described as unposted; run the host suite (PASS).
- [ ] **Step 4: Commit**

```bash
git add docs/spec.md docs/chemist-review.md docs/decisions.md
git commit -m "Bring the specification up to date for transition-state searches, relaxed scans and reaction sets, and add the transition-state questions to the chemist review"
```

## Task 32: Docs, website docs, changelog and CLI reference

**Files (app repository):**
- Modify: `README.md` (features, the `ts` and `scan` jobs, reaction sets, the validation and performance lines, the limits list: open-shell transition states, interpolation as Task 15 found, the topology step while the upstream fix is pending; one line per paragraph or list item), `docs/guides/` (add `transition-states.md` if the UV-Vis and NMR plans added guides there), `examples/` (add `examples/ts-hcn-isomerisation.toml` and `examples/scan-cyclobutene.toml`), `CHANGELOG.md` ("Unreleased"), `docs/cli-reference.json` (regenerated)
- Test: `tests/unit/test_inputfile.py` (`test_every_example_job_file_parses`)

**Files (website repository, `quachem-website`):**
- Create: `src/content/docs/docs/find-a-transition-state.md`
- Modify: `astro.config.mjs` (sidebar entry "Finding a transition state" after the NMR entry), `src/content/docs/docs/index.md`, `src/content/docs/docs/writing-up-results.md` (the TS, IRC, scan and barrier sentences and the exports), `src/content/docs/docs/command-line-and-agents.md` (the commands and the `[calculation.ts]` and `[calculation.scan]` sub-tables), `src/content/docs/docs/3d-editor.md` or the page that documents the editor's commands (the `reaction_coordinate` commands and the two buttons), `src/content/docs/docs/developers/validation.md` (the barrier tiers and the search tier), `src/pages/roadmap.astro` (transition states move from planned to available in the next release)

**Interfaces:**
- Consumes: everything above. Every capability stated in these pages names its test or evidence, as RELEASING.md step 4 asks.

- [ ] **Step 1: Write the example job files**

```toml
# examples/ts-hcn-isomerisation.toml
# A reaction set for HCN -> HNC: the reactant and product are optimised with frequencies, the
# guess is searched for a transition state with an IRC, and the barrier table compares them.
# Submit with: qcw sets reaction-submit examples/ts-hcn-isomerisation.toml --project PROJECT
[calculation]
method = "hf"
basis = "def2-svp"

[[molecule]]
name = "HCN"
role = "reactant"
xyz = "3\n\nC 0 0 0\nN 1.156 0 0\nH -1.065 0 0"

[[molecule]]
name = "Transition-state guess"
role = "ts"
xyz = "3\n\nC 0 0 0\nN 1.18 0 0\nH 0.40 1.13 0"

[[molecule]]
name = "HNC"
role = "product"
xyz = "3\n\nC 1.17 0 0\nN 0 0 0\nH -0.995 0 0"
```

```toml
# examples/scan-cyclobutene.toml
# Stretch the C3-C4 bond of cyclobutene from 1.55 to 2.60 A to find a guess for its ring opening.
# Submit with: qcw run examples/scan-cyclobutene.toml, then qcw jobs scan-guess JOB --submit
[calculation]
task = "scan"

[calculation.scan]
coordinates = [{ kind = "distance", atoms = [3, 4], start = 1.55, stop = 2.60, points = 11 }]

[[molecule]]
name = "cyclobutene"
smiles = "C1=CCC1"
```

HF/def2-SVP in the first example matches the probe's evidence and runs in seconds; its comment line tells the researcher that the default method is r2SCAN-3c when they leave `method` out.

- [ ] **Step 2: Write the website page** `find-a-transition-state.md` in the style of the IR, UV-Vis and NMR pages: frontmatter `title: Finding a transition state`, `description: Find the saddle point between a reactant and a product, check that it connects them, and get the barrier.`; sections "Build a guess" (in the 3D editor: set the forming and breaking bonds to intermediate lengths, mark the reaction coordinate with `rc`, and choose "Use as transition-state guess"; or run a relaxed scan and start from its highest point), "Run the search" (the New job form's Transition state section, the IRC option, the reaction-set mode with roles), "Read the result" (first-order saddle and what the other classifications mean, the animated imaginary mode, the IRC path and its ends), "Barriers and rates" (the reaction set page, RRHO and quasi-RRHO, the standard state with the 7.9 kJ/mol example, Eyring rates, the Wigner correction, what is neglected), "When the search does not converge" (the suggestions of Task 10, the Hessian restart), "From the command line" (`qcw sets reaction-submit examples/ts-hcn-isomerisation.toml --project P`, `qcw sets barrier SET`, `qcw jobs ts JOB`, `qcw jobs irc JOB --format xyz --out irc.xyz`, `qcw run examples/scan-cyclobutene.toml`, `qcw jobs scan-guess JOB --submit`), and "How far to trust the numbers" (one paragraph per validation tier, each with its result and a link to the evidence on GitHub, and the GPU agreement of Task 14). Follow the voice rules.
- [ ] **Step 3: Regenerate the CLI reference** (`python -m uv run --extra app python scripts/cli_reference.py docs/cli-reference.json`) and **write the CHANGELOG entry** under "Unreleased" in the existing style: the `ts` and `scan` tasks and their defaults (provisional), the search from an analytic Hessian, the classification with the noise message, the IRC with optimised ends and the topology step, interpolation as Task 15 found, reaction sets with barrier tables, standard states, quasi-RRHO, Eyring and Wigner, the editor's reaction coordinate, the Transition state and Scan tabs and the reaction set view, the commands, the schema versions, the GPU evidence, and the validation tiers with their evidence folders.
- [ ] **Step 4: Run every check**: in the app repository `python -m uv run --extra app pytest -q`, `python -m uv run --extra app ruff check`, `npm test` and `npm run build`; in the website repository `npm run build`, `npm run check-links` and `npm run check-docs` (against the app's `main` as `scripts/check-docs.mjs` allows; if it has no local override, record in the commit message that the check passes once `APP_REF` names the release with these commands, and leave `APP_REF` unchanged, as RELEASING.md step 9 sets it at release time). `docs/chemist-review.md` changed in Task 31, so `npm run chemistry-review` regenerates the website's chemistry review page at release time (RELEASING.md step 9); do not regenerate it from an untagged packet.
- [ ] **Step 5: Commit and push both repositories**

```bash
# app repository
git add README.md docs examples CHANGELOG.md tests/unit/test_inputfile.py
git commit -m "Document transition-state searches, relaxed scans and reaction sets in the README, the guides, two example job files and the changelog, and regenerate the CLI reference"
git pull --rebase && git push

# website repository
cd ../quachem-website
git add astro.config.mjs src
git commit -m "Add the transition-state guide and the transition-state parts of the command-line, write-up, editor, validation and roadmap pages"
git pull --rebase && git push
```

## Deviations recorded during implementation (2026-12-21)

The plan was written before the NMR plan, which has not merged; this branch adapts to `main` as it is.

- **Start condition.** The branch starts from `main` without the NMR plan. Property-step refusal covers `[calculation.uv_vis]` only; `[calculation.nmr]` joins it when NMR merges. Reaction-set records and routes (Task 18) wait for the NMR plan's set machinery, so `ReactionMember` is defined in `core/reaction_sets.py` for now, and `storage/records.py` is unchanged.
- **Hessian route.** PySCF 2.15.1's `geometric_solver.kernel` recomputes the Hessian and overwrites any `hessian="file:<path>"` it is given (`_make_hessian`). The search and the IRC therefore call geomeTRIC's `run_optimizer` with PySCF's `PySCFEngine` directly (`runner/geometric_call.py`), which is route A without the second Hessian.
- **IRC path.** Read from geomeTRIC 1.1.1's source before the probe ran: the returned path runs from the forward end through the saddle point to the backward end (`reset_irc` reverses it), rejected steps are dropped, and `maxiter` counts each direction. When the backward direction runs out of steps geomeTRIC raises and returns nothing, so the runner reads the path file it wrote. `split_directions` takes the saddle point's index, found as the frame closest to the saddle structure.
- **RDKit in the engine.** The engine image has no RDKit, so the runner finds an IRC end's fragments and formulas with a pure-Python component search (`chem/compare.py`, `components`, `fragment_formulas`); the RDKit keys and RMSD run on the host only.
- **Scan points.** Each point's energy is an SCF at the structure geomeTRIC returns, because the last evaluated energy can belong to a rejected trial step. A two-coordinate scan without an interior saddle point has no guess and says so.
- **Stub values.** The stand-in ts job draws its imaginary frequency and IRC energies from the job's seeded random values like the other stand-in values, in place of the fixed −1000 cm⁻¹ and ±0.01/0.02 hartree of Task 21.
- **Routes.** `GET /jobs/{job_id}/scan` serves JSON and `GET /jobs/{job_id}/scan-csv` the CSV, in place of one route with a format parameter, so each route has one response type. `POST /jobs/{job_id}/ts-from-scan` returns a `SubmissionOut`, as `rerun` does. The route models live in `api/ts.py`.
- **Validation status.** `ts` and `scan` jobs carry the notes "Transition-state searches are unvalidated" and "Relaxed scans are unvalidated" (`core/validation_status.py`) until the tiers of Tasks 28 and 29 run.
- **Grid level in barrier checks.** Two Hartree-Fock members are not compared by grid level, because Hartree-Fock uses no grid.

**Progress on 2026-12-23.** The branch merges the NMR branch, so both features share result schema version 3 and job-set record version 2.

- Done: Tasks 2 to 13, 15 (the "fails" branch: interpolation is refused), 16 to 22, and the parts of 24 to 27 listed here. Task 2's probe ran on the GPU machine (`docs/evidence/2026-11-28-ts-probe`). The geomeTRIC IRC report is posted as leeping/geomeTRIC#256.
- Reaction sets (Task 18): submitted from one job file with roles (`POST /sets/reaction`, `qcw sets reaction-submit`); the barrier table (`GET /sets/{id}/reaction`, `qcw sets barrier`) with choices saved with the set (`reaction-annotations`, `qcw sets reaction-choices`). Left: assembling a set from jobs that already exist (`from-jobs`), because the storage creates a set only with its jobs.
- The interface: the Transition state tab (classification, animated imaginary mode, IRC chart with a slider, the ends), the Scan tab (points, chart, a search from a chosen point), the reaction set's barrier table, diagram and choices, and the New job form's ts and scan sections. Left: Task 23's editor command `reaction_coordinate` and the editor page's two buttons; the edited structure reaches the New job form through "Edit as a new structure" meanwhile. The demo seeds a reaction set, a ts job and a scan.
- Exports: the paper download adds the IRC path, the imaginary mode and the scan. Left: `barriers.csv` in a reaction set's download.
- Left to run elsewhere (no engine work on the developer's machine): `tests/engine/test_engine_ts_gpu.py` on a GPU (Task 14), and the CPU engine files `test_engine_ts.py`, `test_engine_irc.py`, `test_engine_scan.py`, `test_engine_frequencies.py` and `test_engine_symmetry.py` in a freshly built image. The first four of the TS files passed on 2026-12-21 against an earlier image with the branch's sources; frequencies and symmetry have not run since their monkeypatch change.
- Not done: Task 1 (the programs behind the barrier subsets need the primary references' full texts), Tasks 28 and 29 (they need Task 1's data and GPU runs), Task 30 (timing runs), Task 31's chemist-review entries are added (D14 to D18) but the spec section is not rewritten, and the website page of Task 32.

**Tasks 23 to 27 finished on 2026-12-24** (branch `barriers-in-browser`). First versions of 24 to 27 were in 0.9.0, so this work fills their gaps and follows the restyled interface. Differences from the task texts:

- **Assembled sets (Task 18's leftover).** `POST /sets/reaction/from-jobs`, `qcw sets reaction-create` and "Compute a barrier from finished jobs" on the project page make a reaction set from finished jobs. A set that no barrier can be computed from is refused when it is made, with the barrier table's reason.
- **Task 23.** The dialog's own row of buttons holds the two new ones, because Use this structure is there. The editor sends `qcw:editor-coordinate` when the mark changes. `onUse` receives one `purpose` (`{task: "ts"}` or `{task: "scan", coordinate}`), as the form uses it. The viewer draws the dashes as thin cylinders, because browsers draw WebGL lines one pixel wide. Any edit that removes or renumbers atoms clears the mark.
- **Task 24.** The ts and scan steps are together in `submit/TsScanStep.tsx`. The mode is called "Reaction barrier", and the roles are in a table in the Calculation section. A guess handed over from the editor takes the guess's role when that mode is open. `scanOfMark` in `submit/jobInput.ts` keeps angles between 1° and 179°.
- **Task 25.** `results/ModeAnimation.tsx` animates a mode, and `StructureSlot` gained only a `fit` prop that keeps the scale steady. The Transition state and Scan tabs show kJ/mol only; the reaction set offers kcal/mol. The selected point's value is shown under the chart in place of a hover tooltip.
- **Task 27.** The choices, the diagram and the table are as planned. The diagram has no product-complex level, because `BarrierTable.diagram` does not give one.
- **Still left.** `barriers.csv` in a reaction set's paper download; the set page offers the same table as a CSV.

## Self-review notes

- Design section 4 coverage: engines and probe (Tasks 2, 10, 11, 14); guesses from the editor (Task 23), relaxed scans (Tasks 6, 12, 26) and interpolation only as the planned test allows (Tasks 2, 15); the search and its checks with the analytic Hessian, the Hessian update, classification and the 50i cm⁻¹ message (Tasks 5, 9, 10); the IRC in both directions with the topology step, its engine test and the end optimisation (Task 11); end-point comparison by bonding and RMSD against the reactant and product (Tasks 5, 17); settings (Task 7); results (Task 8); barrier heights with RRHO and quasi-RRHO, the standard state, Eyring and Wigner (Tasks 4, 17, 18, 27); GPU and CPU behaviour (Task 14); time and memory (Task 30); methods paragraph (Tasks 16, 17); validation tiers A1, B and the search tier (Tasks 1, 28, 29); tests and invariants (each task). The design's open questions: NEB (Task 15), the upstream report drafted and not posted (Task 3, and Task 15's fails branch). Design section 1 for transition states: the `ts` task (Task 7), `stationary_point` and `normal_modes` (Tasks 8, 9), the validator's thermochemistry rule (Task 8), the provenance keys (Tasks 8, 13), `qcw sets barrier` (Task 20).
- Names used across tasks: `standard_state_shift_kj_mol`, `eyring_rate_per_s`, `half_life_s`, `wigner_kappa`, `qrrho_entropy_correction_j_mol_k` (Task 4); `classify_stationary_point`, `stationary_message`, `NOISE_THRESHOLD_CM1`, `fragments`, `bond_set`, `best_rmsd`, `EndComparison`, `compare_end` (Task 5); `mass_weighted_step`, `cumulative_path`, `scan_values`, `serpentine`, `scan_guess_1d`, `scan_saddles_2d` (Task 6); `TsRequest`, `ScanRequest`, `ScanCoordinateRequest`, `resolve_ts`, `resolve_scan`, `check_scan_atoms`, `measure` (Task 7); `TsSearch`, `IrcPoint`, `IrcEnd`, `Irc`, `ScanCoordinate`, `ScanPoint`, `Scan`, `Thermochemistry.excluded_imaginary_cm1` (Task 8); `real_mode_frequencies_au`, `harmonic_analysis_with_ir(..., saddle_allowed, return_hessian)` (Task 9); `write_hessian`, `guess_analysis`, `search_ts` (Task 10); `topology_built`, `split_directions`, `run_irc` (Task 11); `constraint_text`, `run_scan` (Task 12); `ReactionMember`, `ReactionSetInfo`, `Choices`, `barrier_table`, `BarrierTable` (Task 17); `ReactionSetAnnotations` (Task 18); `mode_frames`, `irc_csv`, `irc_xyz`, `scan_csv` (Task 19); `modeScale`, `displaced`, `diagramPoints`, `formatEnergy` (Task 22); `reaction_coordinate`, `clear_reaction_coordinate`, `EditorState.reaction_coordinate` (Task 23); `closed_shell_reactions`, `BARRIER_SUBSETS` (Task 28); `perturb_noise`, `perturb_mode`, `run_ts_search` (Task 29).
- Literal values: every number in the tests comes from the probe output (named in each test), from a hand-checkable formula with the computation shown, or was computed on 2026-11-28 with Python's `math` and `random` modules for this plan (Tasks 4, 7 and 29). The two tests whose values depend on output the plan has not seen (the IRC direction split in Task 11, which depends on Task 2's finding) state where their literals come from.
