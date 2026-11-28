# 12. The command line and local agents

## What the researcher wants to get done

A researcher wants an agent on their own computer, such as Claude Code, to run the workbench for them through the `qcw` command line, with the same safeguards a person gets. The spec (section 4, "Use by local agents") asks for full coverage of the interface's operations, `--json` output that follows a published schema, documented exit codes, no interactive prompts, a built-in agent guide, actor labels recorded on every job and edit, approval holds above the researcher's limits, and a data-handling notice.

## Steps

Start the service with `--demo`, as in walkthrough 1. Every command below was typed in Git Bash in the repository folder.

1. Type `uv run qcw --help`.

   The help lists the commands: submit, open, guide, schemas, run, methods, engine, service, project, molecule, jobs, sets, targets, settings, approvals, index and edit. The first paragraph lists the exit codes: 0 success, 1 internal error, 2 input or usage error, 3 a job failed, 4 engine unavailable, 5 service unavailable, 6 timed out, 7 disk full, 8 settings file or keyring, 130 interrupted. Most commands' one-line descriptions repeat the same list.

2. Type `uv run qcw guide`.

   The guide prints as Markdown. It tells an agent to set `QCW_ACTOR` (for example `QCW_ACTOR=claude-code`) or `--actor`, and explains that a labelled job never uses a cluster's automation host. It then covers running an optimisation then frequencies, comparing isomers, scheduling a batch overnight, approval ("Do not approve jobs yourself. The command line cannot approve jobs or change the limits; only the researcher's browser session can."), results and provenance, schemas, and a "Data handling" section: "A cloud-hosted agent sends the molecules and results it reads to its model provider. Researchers with unpublished or restricted work can use an agent that runs a local model instead." It ends with "Edit a structure", which shows `qcw edit run`.

3. Submit a batch with an actor label, as walkthrough 7 describes:

   ```
   uv run qcw submit batch.toml --project "Walkthrough demo" --target stub --actor claude-code --set-name "batch single points" --json
   ```

   The JSON document names its schema, `qcw.submit.v1`, and gives each job `"route": "cli"` and `"actor": "claude-code"`. With the atom limit at 5, it reports `"approval_required": true`, and the jobs wait on the Approvals page with "Submitted by: claude-code" until the researcher approves them in the browser.

   ![The Approvals page, where the researcher approves the agent's jobs](images/07-approvals.png)

4. Type `uv run qcw jobs list --project "Walkthrough demo"`, then the same command with `--json`.

   The text form prints one line per job (ID, state, name, task, method and target), a "waiting:" line under any held job (for example "scheduled to start at 2026-11-26 20:00 local time"), and "9 of 9 jobs". The JSON form names the schema `qcw.jobs.v1`.

5. Type `uv run qcw jobs result <water's job id>`.

   The command prints "completed: E = -76.4189210434 hartree", the thermochemistry with the point group and symmetry number, "gas-phase value", and the methods paragraph. With `--json` it prints the summary (status, energy, minimum marking, warnings, methods paragraph and citations) and the full result with its provenance.

6. Type `uv run qcw molecule prepare --smiles "CC=O" --name acetaldehyde --out acetaldehyde.xyz`.

   The command prints "C2H4O, 7 atoms", the note that RDKit generated the 3D structure from the SMILES string and that the calculation refines the geometry, and the path it wrote.

7. Type:

   ```
   uv run qcw edit run methanol.xyz -c "distance 2, 6, 0.97" -c "pointgroup" --out methanol-edited.xyz --log-out methanol.log --actor claude-code
   ```

   The command prints each line and its answer ("distance 2-6 set to 0.9700 Å" and "point group Cs (symmetry number 1, ...)"), the final structure's atom count, charge and hash, and the two files it wrote. The log file holds the edit with its route and actor: `distance 2, 6, 0.97  # script cli actor claude-code`, between a "# start" and an "# end" hash.

8. Type `uv run qcw submit nothere.toml --json`.

   The command prints `{"schema": "qcw.error.v1", "error": "...nothere.toml: input file not found", "code": 2}` and exits with code 2, without asking anything.

## Where the app differs from the plan

1. **The agent guide says editing is still to come.** Its "Results and provenance" section ends "Molecule editing commands arrive with the 3D editor.", although `qcw edit` exists and the guide's last section documents it. (Spec section 4, "Self-description".) Suggestion: delete the sentence. Fixed on 2026-11-25.
2. **The guide's description of a held job does not match the output.** The guide says each waiting job's `holds` include `awaiting_approval`; the submit document showed `"holds": []` and `"approval": "pending"`. (Spec section 4, "Machine-readable output".) Suggestion: correct the guide to name the `approval` field, or add the hold. Fixed on 2026-11-25.
3. **The plain-text result leaves out the dipole moment and the orbital energies.** `qcw jobs result` without `--json` printed the energy, thermochemistry and methods paragraph only, while the interface shows the dipole moment, HOMO and LUMO. (Spec section 4, "Same chemistry checks" and section 2, job 3.) Suggestion: print the same quantities as the Summary tab. Fixed in c47351a: `qcw jobs result` prints the dipole moment with its components, the HOMO, the LUMO and the gap.
4. **The exit-code list repeats in every command's description.** In `qcw --help`, most one-line descriptions carry the full list of ten exit codes, which buries what each command does. Suggestion: print the list once at the top and keep each description to one sentence and an example. Fixed in c47351a: `qcw --help` lists the exit codes once, and each command's help leaves them out.
5. **Two operations exist only on one side.** Job-set dependencies (`--after <set id>`) exist only on the command line (walkthrough 3, difference 3), and the relative-energy table exists only in the interface (walkthrough 5, difference 2). (Spec section 4: "Every operation in the interface has a command"; section 7 invariant.) Suggestion: close both gaps. Fixed in 5c501d5 and 14f3e74: the New job form offers job sets as dependencies, and `qcw sets show` prints the relative-energy comparison.
