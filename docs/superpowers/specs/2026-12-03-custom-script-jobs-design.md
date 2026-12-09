# Run your own PySCF scripts as jobs

A researcher can run a PySCF script they wrote, or one an agent wrote for them, as a workbench job instead of choosing one of the workbench's preset calculations (single point, optimisation, frequencies, UV-Vis and the ones that follow). The script runs in the engine image on any compute target, through the same queues, approvals, schedules, job sets, notifications, cancel and copy-back as a preset job. The workbench records the script, its input files, its log and the engine versions in the job's provenance. The developer approved the feature for version 1.0 on 2026-12-03.

## Decisions

The developer decided each point below on 2026-12-08, as recommended, with the editor in point 6 changed to CodeMirror 6 and the approval of agent scripts in point 9 made a setting.

1. **How safe it is to run code that someone else wrote.** A script can do anything Python can do inside its container. On the researcher's own computer, the workbench starts the container with no network, shows it only its own job folder, keeps the script and its input files read-only, and gives it a private kernel cache, so a bad script cannot read the researcher's other files, send data anywhere or change what later jobs compile. On an SSH workstation or a cluster, the script runs under the researcher's own account with the same container settings, so it can do no more than any job the researcher submits there by hand; the cluster's own rules protect other users. The workbench does not inspect a script's contents, because no check can tell safe Python from harmful Python. **Decided:** allow script jobs on every target with these container settings, hold every script that an agent submits until the researcher approves it while the setting in point 9 is on, and show the whole script on the approval.
2. **Network access inside the container.** Some scripts download a basis set or a structure from the internet. Network access would also let an agent-written or borrowed script send unpublished structures and results away. **Decided:** no network for script jobs in this version, whatever the target's `isolate_network` setting says; a script gets its data as input files. An administrator-controlled network option can follow if researchers ask for it.
3. **Resource limits.** A script can run forever or fill a disk. **Decided:** each script job has a time limit, 24 hours by default (provisional, a safety stop rather than a measured figure), which the researcher can change per job up to 7 days; the runner stops the script at the limit and records why. CPUs and the GPU come from the target's allocation as for a preset job. Memory follows the target: Slurm's `--mem`, and on a local or SSH target the memory Docker allows. PySCF in the script plans for 75% of that memory, as preset jobs do. Output copied back from a remote target stays bounded by the target's `max_output_mb`. A separate memory cap for local script jobs is left out, because Docker Desktop's own limit already bounds them.
4. **How a script reports its results.** **Decided:** both routes. Every file the script writes in its working folder is kept with the job, and the job page lists it for download. A small optional helper module, `qcw_script`, lets the script report energies, structures and named values, which the job page shows in a table, with each structure in the 3D view and a button that starts a new job from it. The helper uses only the Python standard library, and a script that uses it still runs outside the workbench, where the helper prints what it would report. Spectra, orbitals and frequencies through the helper come later.
5. **Starting from a structure drawn in the workbench.** **Decided:** yes, optionally. A script job can take the molecules from the New job form or the job file; each molecule becomes one job, so several molecules make a job set, as with a preset. The script reads the structure with `qcw_script.structure()`. A script with no molecule runs once. Structures the workbench does not accept yet (for example open-shell molecules) reach a script as input files.
6. **Editing in the browser or uploading a file.** **Decided:** both. The New job form has a code editor with Python syntax highlighting (CodeMirror 6 with its Python language package, approved by the developer on 2026-12-08), with buttons to upload a `.py` file into it and to save it back to a file, and the command line takes a file path.
7. **Starter templates.** **Decided:** four hand-written templates made from the presets (single point, optimisation, optimisation with frequencies, UV-Vis), each using `qcw_script` and each tested in the engine image to give the preset job's energy for water. Once "Save a job as a PySCF script" (also in 1.0) is built, a finished job's page can open its exported script as a new script job, which turns every preset into a template.
8. **Who can switch script jobs off.** **Decided:** on by default. The researcher can turn them off in Settings; a command can turn them off, and only the workbench window can turn them back on, as with the approval limits. An administrator of a shared computer, such as a teaching lab, can turn them off for every account with a policy file in a system folder, which the researcher cannot change. A program running as the researcher could still start its own copy of the workbench, so the policy file is an administrative default rather than a security boundary. A second setting, off by default, holds every script that arrives from the command line, labelled or not, for researchers who let agents work without labels.
9. **Approval of agent scripts.** **Decided:** the approval is a setting, on by default (`Settings.agent_script_approval`). The researcher can turn it off in Settings ("Ask me to approve scripts my agents submit") or with the checkbox "Don't ask again for scripts from my agents" next to Approve on an agent script's approval, which applies when they click Approve. Turning it off needs a browser session, and the service refuses it for any request that carries an actor label, so no agent can turn it off; any credential can turn it back on (`qcw settings agent-script-approval on`). The policy file can force it on with `"agent_script_approval": true`, and the interface then hides the checkbox. A job whose approval was skipped under the setting records `approval_skipped = "agent_script_approval_off"`, which the job page, the Jobs list and the approvals show.

## How a script job runs

- **The job.** A job is now either a preset calculation or a script run. A script job holds the script (name, text and SHA-256), its input files (name, size and SHA-256), the device (`cpu` or `gpu`), the time limit, and at most one molecule. The job record (`job.json`) carries the script text; the input files are written once into the job folder and never change.
- **The bundle.** The bundle folder holds `bundle.json`, `script/<name>.py`, `inputs/<files>` and, when the job has a molecule, `structure/structure.xyz` and `structure/structure.json`. A remote target receives all of them in the stage-in archive.
- **The container.** The executor mounts the bundle read-only and only `output/` writable, adds no kernel-cache volume, and starts the container with no network. With Docker it also passes `--read-only` and a private `/tmp`. Inside, `HOME` and `CUPY_CACHE_DIR` point into `/tmp`. Apptainer and Pyxis with enroot get the same mounts with their own options. A GPU script job gets the GPU exactly as a GPU preset job does.
- **The runner.** The engine's entry point reads the bundle and, for a script job, runs the script as a child process with the working folder `output/files`, writes the script's standard output and error to `output/script.log`, and passes `PYSCF_MAX_MEMORY`, `OMP_NUM_THREADS`, the paths for `qcw_script`, and `CUDA_LAUNCH_BLOCKING=1` when the GPU needs synchronous launches (spec section 9). It probes the GPU for a GPU job and refuses the job before the script starts when no usable GPU is found. At the time limit, or on a cancel, it stops the script's whole process group. It then writes `output/result.json`.
- **The result.** A script job's `result.json` is a `ScriptResult` with `kind = "script"`: completed when the script exits with code 0, failed otherwise with the exit code and the last 20 lines of its log. It lists every file in `output/files` with its size and SHA-256, the values the script reported, and warnings for reports the runner could not read. A report the runner cannot read never fails a job. A script that creates, replaces or links a name the runner reserves (`result.json`, `progress.jsonl`, `engine.log`, `script.log`, `script-report.jsonl` or the `files` folder itself) fails with that reason, and the runner removes what it changed.
- **Provenance.** The workbench version, the engine package versions, every Python package installed in the image with its version, the Python version, the engine image reference and digest, the engine patches, the device, GPU and launch mode, PySCF's memory, the script's and each input's SHA-256, the molecule's hash, the target, route, actor label, time limit and start and end times. The idea of recording the full package list and of exporting a `docker run` line for the exact image comes from the closed script-export design (PR #31).
- **Progress.** The job shows the stage "Running your script" with the elapsed time. A script can add a line with `qcw_script.progress("message")`, which the job page, `qcw start` and `qcw jobs show` show like other progress.

## How the workbench presents it

- **Trust labels.** Every script result is labelled "Computed by your script", and the workbench makes no claim about its method, phase or convergence. Every script job also carries the validation-status note "Your own scripts are unvalidated. Please check your work." (`job-type:custom-script` in `core/validation_status.py`), recorded at submission. Reported energies are never marked as minima, never ranked in a job set's comparison and never written into a generated methods paragraph as a workbench method. The paragraph states that the calculation ran with the researcher's script (with its SHA-256) in the workbench's engine image and names the engine versions and citations for PySCF.
- **New job form.** Section 2, "Calculation", offers "Preset" or "Your script". "Your script" shows the template picker, the CodeMirror script editor (loaded only when the researcher chooses "Your script") with upload and save, the input files, the device and the time limit; the Spectra section is hidden. The molecules section is optional for a script and says so.
- **Job page.** A script job has the tabs Reported values, Files, Log, Script and Provenance. The Log tab loads the full log once the job has ended; while it runs, the page shows the script's latest progress message. The Script tab shows the script and the input files as they ran.
- **Jobs list, approvals and sets.** A script job shows "Script: <name>" where a preset shows its method and basis. An approval of a script job shows the whole script, with its SHA-256, device, time limit and inputs, before the Approve button, and Approve is offered only where the whole script is shown and has loaded; elsewhere a link opens the job page. A job set of script jobs shows a table of each job's reported energies and values by label, with no ranking.
- **Command line.** `qcw run job.toml` accepts a `[script]` table in place of `[calculation]`. `qcw jobs result` prints reported values and files, `qcw jobs files` copies a job's output files, and `qcw scripts templates` lists or writes the templates. Every command has `--json` output with a published schema.
- **HTTP API.** `POST /submissions` takes the `[script]` table and the script and input files; `GET /jobs/{id}/result` returns either result kind; `GET /jobs/{id}/files` and `GET /jobs/{id}/files/{name}` list and download output files; `GET /jobs/{id}/script` returns the script; `GET /script-templates` lists the templates.
- **Exports.** The project archive and the download for a paper include the script, its input files, the output files, the result and a `README.txt` with the `docker run` line that runs the script in the same image.

## The job file

```toml
[script]
file = "conformer_scan.py"          # read from the job file's folder
inputs = ["dihedrals.csv"]          # optional, read from the same folder
device = "cpu"                      # "cpu" (default) or "gpu"
time_limit_minutes = 720            # optional; default 1440, at most 10080

[[molecule]]                        # optional; one job per molecule
name = "butane"
smiles = "CCCC"
```

Limits (provisional, chosen to fit the API's 16 MB request limit with base64 encoding): the script up to 256 KB of UTF-8 text, at most 20 input files of at most 10 MB together, and file names of letters, digits, `.`, `_` and `-` without folders.

## The helper module

```python
import qcw_script as qcw
from pyscf import gto, dft

s = qcw.structure()                                  # the job's molecule
mol = gto.M(atom=s.atom, charge=s.charge, spin=s.spin, basis="def2-svp")
mf = dft.RKS(mol, xc="b3lyp").run()
qcw.report_energy(mf.e_tot, label="SCF energy", method="B3LYP/def2-SVP")
qcw.report_structure(mol, label="Input structure")
qcw.report_value("HOMO-LUMO gap", 0.21, unit="hartree")
qcw.progress("SCF done")
csv = qcw.input_path("dihedrals.csv")
```

The helper appends one JSON line per report to `output/script-report.jsonl`, and the runner checks each line against the report models. Outside the workbench, `structure()` reads `structure.xyz` from the working folder and the report functions print one line each.

## Testing

Host tests cover the job file, the models, the approval rule, the switch and the policy file, the exact container commands for every runtime, the stage-in archive, the runner's child process (exit codes, time limit, reserved files, report parsing and the package list) with a small Python script that needs no PySCF, the routes, the commands and their schemas. Engine tests in the engine image show that a script job has no network, cannot write its bundle or inputs, runs on the GPU with the right launch mode, and that each template gives the preset job's energy for water. New invariants in `tests/invariants/test_invariants.py`: "A script submitted with an actor label never starts before the researcher approves it", "An agent-labelled request can never switch off the approval of scripts", "An agent-labelled request can never sign in a browser session", "While script jobs are switched off, no script job is accepted or started" and "A script job's download serves only the files its result lists and never follows a link"; in the interface's invariants: "A script result is always shown with the label Computed by your script" and "A script job's energies never appear in a job set's energy ranking". The container settings are checked by the exact commands for each runtime (`tests/unit/test_local_executor.py`, `tests/unit/test_jobscript.py`) and by the engine tests, and the provenance by `test_the_provenance_records_the_script_hash_and_every_installed_package`. The invariant on gas-phase labels applies to preset results, and script results carry the "Computed by your script" label instead.

## Later

- Spectra, orbitals, frequencies and trajectories reported through the helper, and the matching result views.
- A script that starts after another job and reads that job's result and files.
- Several molecules in one script job, input files in folders, and inputs larger than 10 MB that are named by a path on the target.
- An administrator-controlled network option.
- Opening a finished preset job as a script job, once the script export is built.

## Documented limits

- A script runs with the same rights as the runner inside its container, so the result's provenance is as trustworthy as the script.
- An agent that sets no actor label is not detected; the "every script from the command line needs approval" setting holds its scripts. A program running as the researcher without an actor label can use the token as the researcher does: it can sign a browser in through `qcw open`, approve scripts and turn the approval of agent scripts off. A request with an actor label cannot get a browser sign-in code (403), and a session made through a labelled request cannot turn the approval off.
- A script job's result counts only when the target saw the runner exit 0 or 2. When the target cannot say how the runner ended (a container removed before the service checked it), the service reads the result file, and a script that killed its runner could have written it.
- The policy file is an administrative default, and a program running as the researcher can run another copy of the workbench without it.
- A script's log has no size limit of its own; the disk check and the remote output limit bound it.
- The job page's Log tab shows the log only after the job has ended, because the service serves `script.log` only for a finished job.
- On Pyxis with enroot, the job runs with `--container-readonly`, and whether `/tmp` stays writable inside such a container (for `HOME` and the CuPy cache) is not verified: the containerised Slurm test cluster's `srun` shim checks only the options, so it needs a run on a real Pyxis cluster.
