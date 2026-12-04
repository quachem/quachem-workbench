# Save a job as a PySCF script

A researcher who has run a job in the workbench can save it as one standalone Python script that uses PySCF, and GPU4PySCF where the job ran on the GPU, and that repeats the job's calculation outside the workbench: the same structure, method, basis set, effective core potentials, solvent, convergence settings and steps (single point, optimisation, frequencies with IR intensities and thermochemistry, the UV-Vis step). The script cites the source of every default it uses, names the engine versions and the engine image, lists what the workbench adds that the script leaves out, and states how close a rerun should come. It is offered on the job page, by `qcw jobs script` and by `GET /api/v1/jobs/{job_id}/script`, and it is added to the download for a paper. Version 1.0 needs it, together with UV-Vis spectra, NMR chemical shifts and transition-state searches.

## Decisions for the developer

These three points have a real cost either way. Each has a recommendation, and the plan follows it unless the developer decides otherwise.

1. **Licence of a saved script.** A script contains a few functions copied from the workbench's own code (Apache-2.0), two of which the workbench ported from Apache-2.0 PySCF code. The script must therefore carry an Apache-2.0 notice for those functions whatever else is chosen. **Recommendation:** put the whole script under Apache-2.0, with a three-line notice in its header. The alternative is to dedicate the rest of the script to the public domain (CC0), which would let a researcher paste it into code under any licence, but it means two licences in one file for little gain, because Apache-2.0 already allows that use with the notice kept.
2. **What the script checks.** The workbench refuses some results that a calculation can still produce: an unstable TDDFT ground state, a thermochemistry for a structure that is not a minimum, a symmetry number at a loose tolerance. **Recommendation:** the script reproduces every number and leaves out the checks, and its header lists each check the workbench made and what it found for this job. Copying the checks would add about 150 lines of code that a reader must get through before the chemistry, and the checks' value is in the workbench, which already ran them.
3. **Jobs that have not run.** **Recommendation:** a script is offered for every job with a result, completed or failed, and a job that is queued or running gets "available when the job has a result". The result records the engine versions, the device and the values a rerun is compared with. Offering scripts for queued jobs would need the engine pins and the device choice on the host as well, for a case where the researcher can simply wait for the job or run it.

## What the script holds

One file, `<job name>-pyscf.py`, read from top to bottom:

1. **Header docstring.** The job's name and ID, the task and the level of theory, the workbench version and the date it was saved; the engine versions from the result's provenance (PySCF, GPU4PySCF, pyscf-dispersion, basis-set-exchange, geomeTRIC, NumPy, SciPy) with a `pip install` line pinned to them; the engine image reference and digest with the `docker run` line that runs the script in it; "How close a rerun should come" (below); "What the workbench adds" (below); and the licence notice.
2. **Imports**, only those the job's steps use, and a three-line `CalculationFailed` class that the copied functions raise.
3. **Settings.** One constant per setting, each preceded by a comment with its plain label, its unit, whether the job input set it or it is a default, `provisional` when the default is provisional, and its source as `ResolvedSetting.source` records it. Example:

   ```python
   # SCF convergence threshold, in hartree. Workbench default, provisional until a chemist reviews it.
   # Source: PySCF 2.15.1 default (scf.hf.SCF.conv_tol)
   SCF_CONV_TOL = 1e-09
   ```

4. **Molecule.** The job's input structure as a list of `(symbol, (x, y, z))` in ångström, the charge and `SPIN = 2S`. An optimisation starts from it, as the job did.
5. **Helper functions** copied from the workbench's runner (below), each with a comment naming the file it was copied from and, for a port, the upstream file and licence.
6. **Steps**, one function each, in the job's order: `build_scf`, `optimise`, `final_scf`, `frequencies`, `thermochemistry`, `uv_vis`.
7. **`main()`**, which runs the steps, prints a report, writes the results as JSON beside the script (`water-pyscf.py` writes `water-pyscf-results.json`), and compares each value with the value the workbench recorded (the `WORKBENCH` constant), printing the largest difference and the tolerance.

The script never names the job's target, the actor label or any path on the researcher's computer.

## One source of truth

The script and the engine must not drift apart. The design uses three guards, each tested:

- **The same inputs.** The generator reads the resolved calculation from the result's provenance (`Provenance.task`, `settings`, `settings_uv_vis`), which is what the runner ran, and the same tables the runner reads: `METHODS`, `UV_VIS_METHODS`, `METHOD_ECP`, `TDA_THRESHOLD` and the engine's basis and ECP coverage (`core/basis_coverage.json`).
- **The same code for the hard parts.** The functions whose arithmetic the workbench wrote itself (the IR intensities from the Hessian's own orbital response, the r2SCAN-3c fitting basis, the ECP lookup and its check, the symmetry-number correction of the Gibbs energy and entropy, and the comparison of the script's values with the recorded ones) are copied into the script from the workbench's source files at the moment the script is saved, by name, through Python's `ast` module, so a fix in the runner reaches the next saved script. The service reads the source files from the installed package and never imports the runner's PySCF code. A host test checks that each copied function uses only NumPy, SciPy's constants, imports inside its own body and the other copied functions, so the runner cannot give one of them a dependency on the workbench by accident.
- **The same numbers.** An engine test in the engine image runs a matrix of jobs through the runner, saves each as a script, runs the script, and compares every value with the tolerances the script states (below). A host test fails when the resolver produces a setting that the generator neither writes into the script nor lists, with a reason, as left out; this is what makes the NMR and transition-state plans extend the script when they add their steps.

**Rejected:** making the runner execute generated code, so that both use one text. The engine would run strings it generated, a failure would point into generated text, and the runner's progress file, device choice and checks would have to be either in every script or stripped out at run time. **Rejected:** templates with no engine test, because nothing would notice drift until a researcher did.

## How each step is written

- **Device.** The script uses the device the job's ground-state task ran on (`Provenance.device`), and for the UV-Vis step the device that step ran on (`ExcitedStates.device`). For a job refused before any device ran it, the script uses the CPU when the CPU can run the task (`cpu_cannot_run`) and the GPU otherwise. The header says in one sentence how to switch to the other device (the GPU4PySCF class names).
- **Launch mode.** A job that ran with synchronous kernel launches sets `os.environ["CUDA_LAUNCH_BLOCKING"] = "1"` before any GPU import, with a comment. A GPU job that ran in normal mode has the same line commented out, with the reason: a GPU without concurrent managed access (for example under WSL2) needs it unless Libxc has the engine image's host-memory patch.
- **SCF.** `gto.M` with the basis spelt as the engine spells it (`engine_basis_name`, from the coverage file's basis-set-exchange display names), the ECPs the coverage file says the basis needs for the molecule's elements, through the copied `ecp_value`, then `dft.RKS`, `scf.RHF`, `dft.RKS(mol).dft3c(xc)` or their GPU4PySCF classes; density fitting and the r2SCAN-3c fitting basis; `conv_tol`, `max_cycle` and the grid level. `max_memory` is left at PySCF's default, with a commented line giving the value the job used.
- **Optimisation.** `pyscf.geomopt.geometric_solver.kernel` with `assert_convergence=True`, `maxsteps` and the five thresholds. The script raises when the optimisation does not converge, as the job failed.
- **Frequencies.** `mf.Hessian()` through the copied `_hessian_and_orbital_response`, `thermo.harmonic_analysis`, and the IR intensities through the copied dipole-derivative functions of the job's device. When the workbench offers a scale factor, the report prints a second, scaled column, and the comment above the factor names its kind and source; the results file holds the unscaled values.
- **Thermochemistry.** `thermo.thermo` at the job's temperature and pressure, then the copied symmetry-number correction with the symmetry number the workbench found (a literal from the result, with the point group in the comment). A job without a workbench thermochemistry (not a minimum, or symmetry undetermined) gets the uncorrected PySCF values and a comment that says why the workbench reported none.
- **UV-Vis step.** Its own SCF in the step's method and basis, with `mf.PCM()`, `method = "IEF-PCM"` and the solvent when the job named one; then `TDA()`, `TDDFT()` or `TDHF()` per spin, with `nstates` set to the number of states the job computed (`ExcitedStates.states_computed`), `conv_tol`, `max_cycle`, and for TDA `positive_eig_threshold = -inf`; the states sorted by energy and the first `states_requested` (or the number the job reported) printed with energy, wavelength and length-gauge oscillator strength.

## What the workbench adds

The header lists, as plain sentences, each thing the workbench did for this job that the script does not do. The generator includes a sentence only when it applies to the job. The list:

- The engine image's patches recorded in the result, each with what it changes: `pyscf-krylov-per-rhs-lindep` (a CPU frequency job with stock PySCF 2.15.1 can fail in the CPHF solve with "LinAlgError: Singular matrix"; the script runs as the job did inside the engine image) and `libxc-host-memory` (the launch-mode line above). The script never patches a library.
- The checks: SCF and optimisation convergence are the engines' own and the script raises as the job failed; the residual-gradient and imaginary-frequency check that decides whether a structure is a minimum, with the job's finding; the symmetry search at the job's tolerance, with the point group found; the TDDFT ground-state stability check and the TDA lowest-root check; the convergence check of every reported excited state.
- The UV-Vis extras: the 3 extra states computed and not reported, raising the state count for `min_wavelength_nm` (the script uses the count the job reached), the Λ diagnostic, the orbital pairs, and the broadening width and shift saved with the job, with the formula the spectrum export uses.
- The scale factor, its kind and its source, when the job has frequencies.
- PySCF's `max_memory` and the thread count, which the workbench sets from the job's memory and processor allocation.
- The ground-state result is a gas-phase value; only the UV-Vis step uses a solvent model.

## How close a rerun should come

A table in `core/script/agreement.py` gives one tolerance per value. The script states it in the header and uses it in the comparison. The engine test (`tests/engine/test_engine_script_export.py`) checks every case of its matrix against it, so the claim is "in the engine image the result came from, on the same device", and it names the test. Starting targets, which the test confirms or replaces with measured values recorded in `docs/evidence/`:

| Value | Tolerance |
|---|---|
| Total energy, ZPE, the UV-Vis step's ground-state energy | 1e-8 hartree |
| Enthalpy, Gibbs energy | 1e-7 hartree |
| Entropy | 1e-10 hartree/K |
| HOMO and LUMO energies | 1e-7 hartree |
| Dipole components | 1e-5 debye |
| Optimised coordinates | 1e-5 Å |
| Frequencies | 0.01 cm⁻¹ |
| IR intensities | 0.01 km/mol |
| Excitation energies | 1e-5 eV |
| Oscillator strengths | 1e-5 |

For a run with other engine versions or on the other device, the header says that the workbench has not tested it, and that differences up to the convergence thresholds (the SCF and optimisation energy thresholds stated in the settings) are expected when the versions are close. That is stated as an expectation and not as a tested claim.

## Where it is offered

- **API:** `GET /api/v1/jobs/{job_id}/script` returns the script as `text/x-python; charset=utf-8` with `Content-Disposition: attachment; filename="<name>-pyscf.py"`. 409 for a job without a result, 404 for an unknown job. A stand-in result from the stub engine gives a script with no recorded values to compare with and a header line that says no calculation was run.
- **Command line:** `qcw jobs script JOB [--out FILE] [--force] [--json]`. Without `--out` it prints the script, so it can be piped; `--json` gives a `qcw.script.v1` document with the path and size, or the text when there is no `--out`.
- **Interface:** a "Save as a PySCF script" button with a one-line hint on the job page's Provenance tab, which every result has (a failed calculation's too), and on the Export tab of a completed job. The interface fetches the text and saves it with `downloadText` (`web/app/src/ui/download.ts`).
- **Download for a paper:** each completed job's files gain `<stem>-pyscf.py`, and README.txt describes it. A job set's ZIP has one per molecule folder. The paper ZIP's entry gains the job's input molecule for this.

## Testing

- Host unit tests: the settings coverage, the copied functions' allowed names, the script for each method kind, task, device and UV-Vis variant (it compiles, and it holds the literal lines the case needs), the notes for each condition, the privacy rule, the API route, the command, the paper ZIP's new file.
- Invariants: "a saved PySCF script never names the job's target, its actor label or a path on the researcher's computer" and "every setting the resolver produces is written into the PySCF script or listed as left out with a reason".
- Engine tests (engine image, local GPU): the reproduction matrix. CPU: r2SCAN-3c opt-freq on water (density fitting, gCP, D4, Hessian grid 5); B3LYP-D3(BJ) freq in def2-SVP; Hartree-Fock single point; PBE0-D3(BJ) single point on iodomethane in def2-SVP (an ECP); ωB97X-3c single point (its own ECPs); B3LYP-D3(BJ) single point with a CAM-B3LYP UV-Vis step in ethanol, TDDFT, singlets; and with TDA, both spins, gas phase. GPU: B3LYP-D3(BJ) freq and the UV-Vis step on the GPU.
- The interface button is checked by eye.

## Documented limits

- A script reproduces a job; a job set becomes one script per job.
- Reruns with other engine versions, other devices or without the engine image's patches are not tested.
- The script uses the job's input structure, so it repeats the optimisation rather than starting from the optimised structure; the results file and the report give the optimised structure.
- Scripts are generated for the steps the workbench has now. NMR and transition-state searches add their steps to the generator in their own plans, which the settings-coverage test enforces.
