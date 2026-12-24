# Save a finished job as a PySCF script

The workbench saves a finished job as the plain PySCF script that runs the same calculation. A researcher can read what a preset did, change the script, run it anywhere PySCF is installed, or run it as a script job. The design of script jobs ([2026-12-03](../specs/2026-12-03-custom-script-jobs-design.md), "Decisions" 7) planned for this.

## Assumptions

- **Source of the settings.** The script is written from the result's provenance (the settings that ran), and from the job record's molecule, whose hash must match the provenance.
- **Only completed jobs.** A failed, cancelled or stand-in (demonstration target) job has no numbers to repeat, so the workbench refuses with that reason. A job whose UV-Vis or NMR step failed is refused too.
- **The device is the one that ran.** Each part of the job (ground state, UV-Vis step, NMR step) uses the device its result records.
- **Plain output.** The script prints a "Results" block and writes the final structure as XYZ when the job moved the atoms. It does not import `qcw_script`, so as a script job its numbers are in the log and not under Reported values.
- **Private data.** The header holds the job's name and ID, the workbench version and the package versions. The target, the actor, folders and the GPU's name are left out. An image is named only when it is the workbench's own (`qcw-engine` or `ghcr.io/quachem/...`), because a cluster's image is a file whose path names the researcher's account. A cluster's local version suffix is cut from the package versions. An invariant checks this. The job's name is written on one comment line with control characters removed, so a name can never become code.
- **No change to the engine.** The code is in `src/qchem_workbench/saved_script/`, which the runner does not import.

## Each kind of job

| Job | Script | What the script says it does differently |
| --- | --- | --- |
| Single point | Yes | |
| Optimisation | Yes, through PySCF's geomeTRIC interface with the same thresholds, then a new SCF at the final structure | |
| Frequencies | Yes, with IR intensities from the Hessian's own orbital response, as the runner computes them | The symmetry number is the one the workbench found, as a literal value, because PySCF looks for symmetry within 1e-5 bohr. A job without thermochemistry gives a script without it, with the reason |
| UV-Vis | Yes, with the extra states and the search for `min_wavelength_nm` | The stability check of the ground state, the overlap diagnostic and the broadening are left out |
| NMR shieldings | Yes; the CPU needs pyscf-properties | The conversion to shifts is left out |
| Transition state | Yes, with Hessian restarts and the IRC with both ends optimised | The topology step that geomeTRIC 1.1.1 needs is in the script. An IRC with a recorded problem is refused |
| Relaxed scan | Yes, when every point converged | A scan with a failed point is refused |
| QM/MM, protein preparation | Refused: the energy combines PySCF with OpenMM through the workbench's own code | |
| Script job | Already a script: the workbench gives the script as submitted | |
| Periodic | Refused until its branch is merged. `saved_script/__init__.py` marks the place | |

Engine patches named in the job's provenance are listed in the header when they matter to the calculation. A basis set whose effective core potential plain PySCF cannot load by name is refused.

## What came from the earlier design

A design from 2026-12-03 is on the branch `script-export-design` (PR #31, closed because running your own scripts came first). The second pass took these points from it:

- **Licence.** The header puts the script under Apache-2.0 and names each function adapted from PySCF, GPU4PySCF or pyscf-properties, with its file.
- **The job's own numbers.** The script holds them in a table and prints each beside its own value, with the difference. It says when a difference is above the limit and counts the values that agree. The limits are in `saved_script/agreement.py`, and the engine tests check that every value agrees within them.
- **Settings coverage.** `saved_script/coverage.py` lists each setting a script does not use, with the reason. A unit test fails for a setting that the writer neither reads nor finds there.
- **Install and run lines.** The header has a `pip install` line with the job's versions, and a `docker run` line when the job ran in a public engine image.
- **Provisional defaults** are marked in the comment beside the value.

These points were left out:

- **The source of each default.** The texts are long and would hide the chemistry. The Provenance tab and the result file in the download for a paper have them.
- **Functions copied from the runner's source.** The script's versions are shorter and easier to read, and the engine tests compare their numbers with the runner's.
- **A results file in JSON.** The script prints the same numbers, and the log keeps them.
- **Scripts for failed jobs.** They have no numbers to repeat.
- **The IR scale factor.** It is a display choice on the IR tab. The script gives the unscaled values that the result records.
- **How to switch between CPU and GPU.** The classes and corrections differ by method, so one sentence would be wrong for some. Run the job on the other device and save that script.

## Where it is offered

- `GET /jobs/{id}/script` and `qcw jobs script JOB [--out FILE]` already give a script job's script. They now give the generated script for a calculation, with `origin` `"generated"`. A refusal is a 409 with the reason.
- The Export tab of the job page has "PySCF script": a download, "Open as a script job", and the reason when the workbench refuses.
- The download for a paper holds the script beside the job's other files when the workbench can write one.

## Tests

- `tests/unit/test_saved_script.py`: literal scripts for small jobs, parsing and the script-job checks for every kind, refusals, and names that try to become code.
- `tests/engine/test_engine_saved_script.py`: each kind of job runs, is saved, runs again as a script job, and gives the same numbers.

## Order

1. Single points and optimisations, with their engine tests.
2. Frequencies and UV-Vis.
3. NMR shieldings, transition states and scans.
4. The API, the command line, the paper download and the interface.
