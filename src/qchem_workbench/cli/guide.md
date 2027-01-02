# Using qchem-workbench from an agent or a script

The `qcw` command line covers every operation of the workbench. Every command accepts `--json` and then prints exactly one JSON document whose schema `qcw schemas` lists. The command line has a non-interactive mode for agents and scripts and an interactive mode for a person at a console, with the same commands, options and JSON in both. Setting `QCW_ACTOR`, passing `--actor` or `--no-input` on a command, or setting `QCW_NO_INPUT=1` guarantees that no command asks a question. Every command accepts `--actor` and `--no-input`, before or after the command's name (`qcw --no-input start` and `qcw start --no-input` alike). A command also runs in non-interactive mode with `--json`, and when standard input or standard output is not an interactive console. In that mode a missing input is an error that names the missing option, and a command that would ask a person uses the safe default and says which option changes it. For example, qcw start and qcw open, when the running service's code comes from another folder, print the message, what a stop would do to the pending jobs, and the restart commands `qcw service restart` and `qcw start --restart-if-stale`, and exit 0 with the running service. `qcw start --restart-if-stale` restarts the service without asking. The command line compares code folders only, so it does not notice a service whose folder's code changed after it started (after `git pull` or a branch switch); restart it with `qcw service restart`. Exit codes: 0 success, 1 internal error, 2 input or usage error, 3 a job failed, 4 engine unavailable, 5 workbench service unavailable or still starting, 6 timed out, 7 a disk is full, 8 the settings file or the system keyring needs attention, 9 the jobs wait for the researcher's approval in the workbench window, 130 interrupted. An error document names the cause in its message.

Set `QCW_ACTOR` to your name before you start, for example `QCW_ACTOR=claude-code`, or pass `--actor` on every command. An `--actor` after the command's name wins over one before it, and either wins over `QCW_ACTOR`. Every job and edit records the label, the methods paragraph names it, and with the label set no command asks a question, even when your shell tool gives commands a terminal. Agents should always set it.

The label also decides how a job may reach a cluster. A job with an actor label never runs through a cluster's automation host, the unattended login that some clusters offer for scripted jobs, because cluster rules such as the Digital Research Alliance of Canada's do not allow AI agents on automation nodes. Such a job waits for the researcher's own connection to the cluster instead. The section "Remote targets" below says what that means for your jobs.

The commands start the workbench service in the background when it is not running. To start it yourself, use `qcw service start`, which returns once the service answers. `qcw start` is for people: it keeps the service in the foreground of a terminal and prints activity lines for a person to read, with no `--json`, so do not use it from an agent or a script. Check the service with:

```
qcw service status --json
```

## Run an optimisation then frequencies

Write a TOML input with `task = "opt-freq"`, which optimises and then computes frequencies in one job, and run it:

```
qcw run water.toml --out results/water --json
```

Read `jobs[0].is_minimum` and `jobs[0].warnings` before you use the result. A structure that is not a minimum, or not at a stationary point, carries a warning and no thermochemistry. A job that uses a capability the validation suite has not yet shown correct, such as NMR shifts or a metal, carries a warning such as "NMR shifts are unvalidated. Please check your work.", and each job's `unvalidated` field lists them. To run the two steps as separate jobs, submit the optimisation, then submit the frequency job with `--after <job id>`:

```
qcw submit opt.toml --project Water --json
qcw submit freq.toml --project Water --after JOB_ID --json
```

## Compare isomers

Put every isomer in one input as separate `[[molecule]]` entries. They form one job set:

```
qcw submit isomers.toml --project Tautomers --set-name keto-enol --json
qcw sets show SET_ID --json
qcw jobs result JOB_ID --json
```

Relative energies use `summary.energy_hartree`, or `summary.thermochemistry.gibbs_hartree` when every isomer is a minimum. All results are gas-phase values.

## Schedule a batch overnight

Give a start time in local time, or set a run window on the target:

```
qcw submit batch.toml --project Batch --start-at 2026-11-24T20:00 --json
qcw targets set local --window "mon-fri 20:00-07:00"
qcw jobs wait JOB_ID --timeout 43200 --json
```

The service keeps the computer awake while jobs are queued or running. A job whose start time passed while the computer was off starts when the service resumes, and `late_start.reason` in its record says why it started late.

## Run your own PySCF script

A job input with a [script] table runs your own PySCF script as a job, in the workbench's engine container with no network. The script reads the job's structure and reports its results with the qcw_script helper module, which the engine image includes. A minimal script, single_point.py:

```python
from pyscf import gto, scf

import qcw_script as qcw

structure = qcw.structure()  # the job's [[molecule]], with its charge and spin
mol = gto.M(atom=structure.atom, basis="def2-svp", charge=structure.charge,
            spin=structure.spin, unit="Angstrom")
mf = scf.RHF(mol).run()
qcw.report_energy(mf.e_tot, label="SCF energy", method="HF/def2-SVP")
qcw.report_value("SCF converged", bool(mf.converged))
with open("energy.txt", "w", encoding="utf-8") as out:  # an output file of the job
    out.write(f"{mf.e_tot:.10f}\n")
```

The job file, job.toml, names the script and the structure. A script that needs no structure leaves out the [[molecule]] table, and other files the script reads go in inputs, which it opens with qcw.input_path(name):

```toml
[script]
file = "single_point.py"
# inputs = ["basis.dat"]
# device = "gpu"
# time_limit_minutes = 60

[[molecule]]
name = "water"
xyz_file = "water.xyz"
```

The workbench also offers starter templates made from its presets. List them, or write one to start from:

```
qcw scripts templates --json
qcw scripts templates --write single-point --out single_point.py --json
qcw run job.toml --out results/water --json
```

Set your actor label with QCW_ACTOR or --actor, as for any job, so the researcher sees which agent submitted the script. Every script an agent submits waits for the researcher's approval while the approval of agent scripts is on, which is the default; only the researcher can turn it off, in the workbench window. The researcher reads the whole script and its input files before approving it. So `qcw run` stops at once with exit code 9 and the `approval` block that the section "Approval" describes. Tell the researcher, then follow the job and read its result:

```
qcw jobs wait JOB_ID --wait-for-approval --timeout 3600 --json
qcw jobs result JOB_ID --json
qcw jobs files JOB_ID --out results/water-files --json
qcw jobs script JOB_ID --json
```

The result document has `kind` `"script"`, with `result.status`, `result.exit_code`, the energies, structures and values the script reported in `result.reported`, the files it wrote in `result.files`, and `result.warnings` for reports the workbench could not read. Every value carries `trust_label`, "Computed by your script": the workbench checks no method or number in a script, so report them as your script's results, with the notes in `unvalidated_notes`. A failed script has `result.failure`, with the last lines of its log in `result.failure.log_tail`. `qcw jobs files` copies the output files and the script's log, script.log, into a folder, and `qcw jobs script` prints the script as the job ran it. For a finished calculation, `qcw jobs script JOB_ID --out run.py` writes the plain PySCF script that runs the same calculation, which you can change and submit as a script job; when the workbench cannot save a job as a script, the error gives the reason. In the `qcw run` document each script job's entry has `kind` `"script"` and the same reports in `jobs[0].script.reported`. The demonstration target, `--target stub` on a service that `qcw service start --demo` started, runs no script and gives a labelled stand-in result. A script may be at most 256 KiB, with at most 20 input files of at most 10 MiB together, and stops after 1440 minutes unless time_limit_minutes sets another limit (at most 10080). While the researcher has switched script jobs off, a script submission is refused with exit code 2.

## Compute a crystal or a slab

A job input with a [periodic] table and one [[crystal]] entry per structure runs periodic DFT. The entry names a CIF, POSCAR, .extxyz or structure record file beside the job file, or gives lattice and atoms:

```
[periodic]
task = "relax-cell"   # single-point, relax-atoms or relax-cell
bands = true
[periodic.band_gap]   # optional HSE06 band gap at the final structure
[[crystal]]
file = "silicon.cif"
```

```
qcw periodic check silicon.toml --json
qcw run silicon.toml --json
qcw jobs result JOB_ID --json
qcw jobs crystal JOB_ID --format cif --out relaxed.cif
qcw jobs spectrum JOB_ID --kind dos --out dos.csv
```

`qcw periodic check` gives each job with its cell, k-mesh and settings, and exits 3 with the reason when the file would be refused. The result document has `kind` `"periodic"`, with `labels` that go with the values wherever you report them: a periodic result is never a gas-phase value. The atom limit for approval counts a crystal's atoms. Several [[crystal]] entries of one compound make a job set that compares polymorphs, and `adsorbate_atoms = [8, 9, 10]` in one slab's entry (the numbers of the adsorbate's atoms) makes the three jobs of an adsorption energy; `qcw sets show SET_ID --json` has the comparison in `comparison.periodic`. Periodic jobs can take hours on a CPU, so submit them and follow them later.

For a crystal's equilibrium volume, lattice constant and bulk modulus, leave `task` out and add an [equation_of_state] table. It makes one job for each volume, 7 from 94% to 106% of the crystal's volume by default, so start from a crystal whose cell is relaxed:

```
[periodic]
method = "pbe"
[equation_of_state]
points = 7
range_percent = 6
[[crystal]]
file = "relaxed.cif"
```

```
qcw periodic check eos.toml --json
qcw submit eos.toml --json
qcw sets show SET_ID --json
qcw sets equation-of-state SET_ID --out eos.csv
```

`comparison.periodic.equation_of_state` in the `qcw sets show` document has the points, the fit in `fit` (`v0_angstrom3`, `b0_gpa`, `b0_pressure_derivative`, `cubic_lattice_constant_angstrom`) and its `warnings`. When `fit` is null, `comparison.periodic.reason` says why: report the reason and no bulk modulus. Report the warnings and the `shape_note` with the values.

For a crystal's elastic constants, leave `task` out and add an [elastic_constants] table. It makes 8 to 24 jobs, fewer for a crystal of higher symmetry, and relaxes the atoms in each strained cell. Start from a crystal whose cell is relaxed with the same settings:

```
[periodic]
method = "pbe"
[elastic_constants]
max_strain_percent = 1
[[crystal]]
file = "relaxed.cif"
```

```
qcw periodic check elastic.toml --json
qcw submit elastic.toml --json
qcw sets show SET_ID --json
qcw sets elastic-constants SET_ID --out elastic.csv
```

`comparison.periodic.elastic_constants` in the `qcw sets show` document has the stresses in `points`, its `warnings`, and the constants, the matrix, `moduli` and `stable` in `fit`. When `fit` is null, `comparison.periodic.reason` says why: report the reason and no constants. Report the warnings and the `axes_note` with the values.

For a magnetic crystal, add a [magnetism] table with starting moments in Bohr magnetons, by element or as `atom_moments` with one value for each atom. A magnetic metal needs `smearing = true`. Without smearing the total moment stays at the sum of the starting moments. `compare_orders = true` makes a set of the non-magnetic order, the ferromagnetic order and each pattern:

```
[periodic]
[magnetism]
moments = { Ni = 2 }
compare_orders = true
[[magnetism.pattern]]
name = "antiferromagnetic"
atom_moments = [2, -2, 0, 0]
[[crystal]]
file = "nio.cif"
```

```
qcw periodic check orders.toml --json
qcw submit orders.toml --json
qcw sets show SET_ID --json
qcw sets magnetic-orders SET_ID --out orders.csv
```

`comparison.periodic.magnetic_orders` has one row for each finished order, lowest energy first. When `changed` is true the job ended in the order `ended_as`, and its energy belongs to that order. Report the lowest order as the lowest of the orders in the set, with the `warnings` and the `notes`. In a single job's result, `magnetism` has the total moment, whether it was fixed, and the starting and final moment of each atom. Report a warning about a changed pattern.

## Approval

A command-line submission above the researcher's limits waits for approval: `approval_required` is true, `waiting_job_ids` lists the jobs that wait, `approval_reasons` names the limits they passed, and each waiting job's `approval` is `"pending"`. A job waits for its own reasons (its molecule's size, its target) or for the submission's (how many jobs it holds), and the submission's reason holds every job of the submission. A job with no reason of either kind has `approval` `"not_required"` and starts at once, even when another job of the same submission waits. Read `approval` rather than `holds`: the job's `holds` list `awaiting_approval` only after the service's next scheduler pass, so the submit document shows `"holds": []`. When the researcher approves a job, its `approval` becomes `"approved"` and it starts like any other queued job. When they reject it, its `approval` becomes `"rejected"` and the service cancels it, so its `state` becomes `"cancelled"`. Tell the researcher, and let them approve in the workbench window, which they open with `qcw open`. The service refuses `qcw open` with your actor label, because the window is the researcher's own. In non-interactive mode, which your actor label sets, `qcw run` and `qcw jobs wait` stop with exit code 9 once every job they still follow waits for approval, and the jobs stay queued. In that case the document's `approval` block lists the jobs in `approval.job_ids` and the reasons in `approval.reasons`, gives the message to pass to the researcher in `approval.message` and the commands that check the jobs in `approval.check`, and says in `approval.agent_script_approval` whether scripts that agents submit wait for approval (`"on"`, `"off"` or `"forced_by_policy"`). Each of those jobs has `status` `"awaiting_approval"` in the `qcw run` document. After telling the researcher, follow the jobs with `qcw jobs wait JOB_ID --wait-for-approval --json`, which keeps waiting through the approval until the jobs end, or with `--timeout`. An unattended `qcw run` can give `--no-approval-wait` instead: the jobs that wait for approval are then cancelled, the other jobs of the submission run, and the command exits 2, naming the reason. A job the researcher approved, or one that runs, is never cancelled by this. To follow the decision, list the jobs that still wait, or show one job:

```
qcw approvals list --json
qcw jobs show JOB_ID --json
```

Do not approve jobs yourself. The command line cannot approve jobs or change the limits; only the researcher's browser session can.

## Remote targets

Jobs can run on a remote Linux workstation or a Slurm cluster. List the targets and their connection state:

```
qcw targets list --json
```

A remote target needs the researcher's own login. Each target's `connection.summary` says whether it is open: `connected`, `connecting`, `waiting_for_you` (a login prompt waits for the researcher), `automation_only` or `disconnected`. The password, Duo and host-key prompts appear only in the researcher's workbench window and as a desktop notification, never in your terminal, and you cannot read or answer them; `connection.waiting_prompts` counts them.

You cannot start a login. `qcw targets connect` and `qcw targets automation check` refuse to run with an actor label, because a login may put a password or Duo prompt in front of the researcher, and the service refuses such a request too. When a target is not connected, tell the researcher and let them connect.

You can read a cluster that the researcher is setting up from its address with `qcw targets discover list --json` and `qcw targets discover show hpc --json`, and explain the proposed settings. Starting, checking, testing, accepting and cancelling a setup are refused with an actor label, because they use the researcher's login.

Because you set an actor label, your jobs and your requests (cancels, priority changes and new start times) never use a cluster's automation host, which the Alliance does not allow for AI agents ("They are not suitable for usage of AI agents"). They start and are checked only while the researcher's login is open. Until then a cancel you ask for waits and takes effect when the researcher connects, and a priority or start time change is refused with exit code 2; try it again once the target is `connected`. You also cannot create an automation key, change a target's remote settings or put an engine image on a target. Until then a queued job waits with the hold `interactive_login`, and a running job shows its last known state, with `confirmed_current` false and `unconfirmed_reason` saying why. A dropped connection never marks a job as failed.

Jobs on cluster targets also wait for the researcher's approval in the workbench window.

The workbench checks a remote target's jobs no more often than every two minutes, so a finished job can take a few minutes to show as finished. `last_confirmed_at` says when each state was last confirmed, and `qcw jobs wait` follows the jobs without polling the cluster itself.

## Results and provenance

`qcw jobs result JOB_ID --json` prints the summary (status, energy, minimum marking, warnings, methods paragraph and citations) and the full result with its provenance. Results are never changed after they are written; to repeat a calculation, use:

```
qcw jobs rerun JOB_ID --json
```

For a job with a UV-Vis step, the summary's methods paragraph states the broadening width and any energy shift saved with the job, and `qcw jobs spectrum` writes the spectrum with them. `qcw jobs uv-vis-bands` lists or saves the measured bands, the width (eV) and the shift (eV), as the job page's UV-Vis view does:

```
qcw jobs spectrum JOB_ID --kind uv-vis --format csv --out spectrum.csv --json
qcw jobs uv-vis-bands JOB_ID --set "254 12000 benzenoid" --fwhm 0.3 --json
```

To build the 3D structure a job runs from a SMILES string or a MOL, SDF, PDB or XYZ file, to take a project out as one ZIP archive with its methods paragraphs, and to rename a project (its folder keeps its name):

```
qcw molecule prepare --smiles "CC=O" --name acetaldehyde --out acetaldehyde.xyz --json
qcw project export Tautomers --out tautomers.zip --json
qcw project rename Tautomers "Tautomers, round 2" --json
```

To look a name up in PubChem, which sends only that name to PubChem (NCBI) over HTTPS and answers exit code 2 while `qcw settings set --name-lookup off` is in force:

```
qcw molecule lookup acetaldehyde --json
```

A structure may have at most 300 atoms with its hydrogens, and a SMILES string at most 2000 characters. The archive holds the project's records, results and raw engine output, and never the service's token or sign-in files. To change a structure before you submit it, use `qcw edit run`, described under "Edit a structure" below.

## Schemas and following jobs

Every `--json` document has a published JSON Schema. List them, or print one:

```
qcw schemas --json
qcw schemas qcw.run.v1 --json
```

Listings come a page at a time with `total`, so read `total` before you assume you have every job, or give `--all`:

```
qcw jobs list --project Tautomers --all --json
```

`qcw jobs wait` and `qcw run` follow the service's event stream, so waiting on many jobs does not load the service.

## Data handling

A cloud-hosted agent sends the molecules and results it reads to its model provider. Researchers with unpublished or restricted work can use an agent that runs a local model instead.

## Edit a structure

The 3D editor's command language also runs from the command line, with the same commands, selections and log as the editor window. `qcw edit commands --json` lists every command with its usage and an example.

```
qcw edit run water.xyz -c "distance 1, 2, 0.96" -c "angle 2, 1, 3, 104.5" --out water-edited.xyz --log-out water-edits.log --json
```

The run stops at the first line that fails, names the line, exits 2 and writes no files. The document's `molecule` is null when the structure is not ready for a calculation, and each structure's `v1_issues` says why. `--replay` runs a saved log first, and the log must start from the same structure. Window commands such as `tool`, `bind` and `keys` are refused, because the command line has no window. Set `--actor` (or `QCW_ACTOR`) so the log records who made each edit.
