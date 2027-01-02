# Run your own PySCF script as a job

A script job runs a PySCF script that you, or an agent working for you, wrote. The workbench runs it in its engine image on any target, through the same queues, approvals, schedules, job sets and notifications as a preset calculation, and records the script, its input files, its log and the engine versions with the result. The workbench checks no method or number in a script, so every script result carries the label "Computed by your script" and the note "Your own scripts are unvalidated. Please check your work."

## Write a script

In the New job form, choose "Your script" under Calculation. You can start from a template, type in the editor, or upload a `.py` file with "Upload a .py file", and "Save to a file" saves the editor's text as a file. Add input files the script reads, choose the CPU or the GPU, and set when the job stops. Molecules are optional: each molecule you add becomes one job, so several molecules make a job set, and a script with no molecule runs once.

From the command line, a job file names the script in a `[script]` table, with paths read from the job file's folder:

```toml
[script]
file = "single_point.py"
inputs = ["dihedrals.csv"]   # optional
device = "cpu"               # "cpu" (default) or "gpu"
time_limit_minutes = 720     # optional; 1440 by default, at most 10080

[[molecule]]                 # optional; one job per molecule
name = "water"
smiles = "O"
```

Run it with `qcw run job.toml --out results --json`. `examples/script-single-point/` holds a complete example.

## The qcw_script helper

The engine image includes `qcw_script`, a helper module that uses only the Python standard library:

```python
import qcw_script as qcw
from pyscf import dft, gto

s = qcw.structure()                       # the job's molecule, with its charge and multiplicity
mol = gto.M(atom=s.atom, charge=s.charge, spin=s.spin, basis="def2-svp")
mf = dft.RKS(mol, xc="b3lyp").run()
qcw.report_energy(mf.e_tot, label="SCF energy", method="B3LYP/def2-SVP")
qcw.report_structure(mol, label="Input structure")
qcw.report_value("SCF converged", bool(mf.converged))
qcw.progress("SCF done")                  # shown on the job page, at most one every 5 s
csv = qcw.input_path("dihedrals.csv")     # an input file of the job
```

The job page shows the reported energies, structures and values, and lists every file the script writes in its working folder for download. Outside the workbench, `structure()` reads `structure.xyz` from the working folder (with `charge=<n> multiplicity=<n>` on its comment line for an ion), and each report function prints one line, so you can test a script on your own Python first.

## Templates

Four templates are made from the presets: single point, optimisation, optimisation with frequencies, and UV-Vis. The form lists them, and `qcw scripts templates --json` lists them on the command line; `qcw scripts templates --write single-point --out single_point.py` writes one. Their methods are examples for you to change, not workbench defaults. Each template's header says which checks of the preset job it leaves out.

## Start from a finished job

The workbench can save a finished calculation as the plain PySCF script that runs it again. On the job's page, open the Export tab. Under "PySCF script" you can read the script, download it, or choose "Open as a script job", which opens New job with the script in the editor. From the command line, `qcw jobs script JOB_ID --out run.py` writes it. The download for a paper includes it too.

- Every setting the job used is on its own line, with a comment that says what it is and whether you set it, the workbench did, or the method defines it.
- The header names the job, gives a line that installs the package versions the job used and one that runs the script in the job's engine image, and lists anything the script does differently from the job.
- The script holds the job's structure, so it needs no molecule, and it uses no part of the workbench. You can run it anywhere those packages are installed.
- It prints each number beside the job's own, with the difference, under "=== Results ===". A difference above the limit of the workbench's tests is marked, so you see whether a rerun agrees or what your change did. As a script job, they are in the Log tab. Report them with `qcw_script` to see them under Reported values.

The workbench does not save a job that failed, a QM/MM job, a scan with a point that did not converge, a job that needed the second-order SCF solver, or a job whose core potentials plain PySCF cannot load by name. The Export tab and the command give the reason.

The script is under the Apache License 2.0. Its header has the notice.

## Limits

- No network inside the container, whatever the target's settings say. A script gets its data as input files.
- The script and its input files are read-only, and the script can write only its working folder. Writing a file the workbench reserves, such as `result.json`, fails the job.
- At most 256 KiB of script, 20 input files and 10 MiB of inputs together. File names have letters, digits, `.`, `_` and `-`, with no folders.
- The workbench stops the script and every process it started at the time limit, 1440 minutes by default (a provisional safety stop), and records why.
- The job's memory and CPUs come from the target, as for a preset job, and PySCF plans for 75% of the memory.

## Approvals

Every script an agent submits (a request with an actor label) waits for your approval, and the approval shows the whole script with its SHA-256 and input files before the Approve button. You can turn this off in Settings ("Ask me to approve scripts my agents submit") or with "Don't ask again for scripts from my agents" next to Approve. Only the workbench window can turn it off; any command can turn it back on with `qcw settings agent-script-approval on`. A command with an actor label cannot sign a browser in (`qcw open` is refused), so an agent that sets its label cannot reach the window. An agent that runs without its label is treated as you, so run agents with `QCW_ACTOR` set. A job that ran without approval because of this setting says so on its page and in the Jobs list.

The Approvals screen also has "Every script from the command line needs approval", which holds scripts from agents that set no label. Settings can switch script jobs off; a command can switch them off with `qcw settings script-jobs off`, and only the workbench window switches them on. On a shared computer, an administrator can switch script jobs off or require the approval with a policy file (`docs/decisions.md`, "Script jobs").

## For agents

An agent runs a script the same way, with its actor label set:

```
export QCW_ACTOR=claude-code
qcw run job.toml --out results --json
```

While the approval of agent scripts is on, `qcw run` exits with code 9 and an `approval` block that lists the waiting jobs, the message to pass to the researcher and the commands that check them. After telling the researcher, the agent follows the job and reads its result:

```
qcw jobs wait JOB_ID --wait-for-approval --timeout 3600 --json
qcw jobs result JOB_ID --json
qcw jobs files JOB_ID --out results/files --json
```

The result document has `kind` `"script"`, the reported values in `result.reported`, the output files in `result.files`, and the trust label and notes. `qcw jobs files` copies the output files and the log, `script.log`, into a folder. `qcw guide` describes the workflow in full.

## Documented limits

- The job page's Log tab shows the log once the job has ended; while it runs, the page shows the script's latest progress message.
- On Slurm with Pyxis and enroot, the container is read-only, and whether `/tmp` stays writable there has not yet been checked on a real Pyxis cluster.
- An agent that sets no actor label looks like you to the workbench; the "Every script from the command line needs approval" setting covers that case.
