# Using qchem-workbench from an agent or a script

The `qcw` command line covers every operation of the workbench. Every command accepts `--json` and then prints exactly one JSON document whose schema `qcw schemas` lists. The command line has a non-interactive mode for agents and scripts and an interactive mode for a person at a console, with the same commands, options and JSON in both. Setting `QCW_ACTOR`, passing `--actor` or `--no-input` on a command, or setting `QCW_NO_INPUT=1` guarantees that no command asks a question. Every command accepts `--actor` and `--no-input`, before or after the command's name (`qcw --no-input start` and `qcw start --no-input` alike). A command also runs in non-interactive mode with `--json`, and when standard input or standard output is not an interactive console. In that mode a missing input is an error that names the missing option, and a command that would ask a person uses the safe default and says which option changes it. For example, qcw start and qcw open, when the running service's code comes from another folder, print the message, what a stop would do to the pending jobs, and the restart commands `qcw service restart` and `qcw start --restart-if-stale`, and exit 0 with the running service. `qcw start --restart-if-stale` restarts the service without asking. The command line compares code folders only, so it does not notice a service whose folder's code changed after it started (after `git pull` or a branch switch); restart it with `qcw service restart`. Exit codes: 0 success, 1 internal error, 2 input or usage error, 3 a job failed, 4 engine unavailable, 5 workbench service unavailable or still starting, 6 timed out, 7 a disk is full, 8 the settings file or the system keyring needs attention, 130 interrupted. An error document names the cause in its message.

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

Read `jobs[0].is_minimum` and `jobs[0].warnings` before you use the result. A structure that is not a minimum, or not at a stationary point, carries a warning and no thermochemistry. A job that uses a capability the validation suite has not yet shown correct, such as UV-Vis spectra or a metal, carries a warning such as "UV-Vis spectra are unvalidated. Please check your work.", and each job's `unvalidated` field lists them. To run the two steps as separate jobs, submit the optimisation, then submit the frequency job with `--after <job id>`:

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

## Approval

A command-line submission above the researcher's limits waits for approval: `approval_required` is true, `waiting_job_ids` lists the jobs that wait, `approval_reasons` names the limits they passed, and each waiting job's `approval` is `"pending"`. A job waits for its own reasons (its molecule's size, its target) or for the submission's (how many jobs it holds), and the submission's reason holds every job of the submission. A job with no reason of either kind has `approval` `"not_required"` and starts at once, even when another job of the same submission waits. Read `approval` rather than `holds`: the job's `holds` list `awaiting_approval` only after the service's next scheduler pass, so the submit document shows `"holds": []`. When the researcher approves a job, its `approval` becomes `"approved"` and it starts like any other queued job. When they reject it, its `approval` becomes `"rejected"` and the service cancels it, so its `state` becomes `"cancelled"`. Tell the researcher, and let them approve in the workbench window, which `qcw open` opens. An unattended `qcw run` can give `--no-approval-wait`: the jobs that wait for approval are then cancelled, the other jobs of the submission run, and the command exits 2, naming the reason, instead of waiting. A job the researcher approved, or one that runs, is never cancelled by this. To follow the decision, list the jobs that still wait, or show one job:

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
