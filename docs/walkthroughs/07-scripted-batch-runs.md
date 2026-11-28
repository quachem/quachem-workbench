# 7. Job 4: scripted batch runs

## What the researcher wants to get done

The spec's fourth job (section 2): "A computational chemist runs one declarative input over a set of molecules from the command line and gets machine-readable results, each with full provenance."

A declarative input is a small text file in TOML format that says what to calculate and on which molecules, rather than how. The workbench fills in every setting the file leaves out from its defaults and records them. Jobs submitted from the command line can wait for the researcher's approval in the browser when they exceed the limits set on the Approvals page (spec section 4, "Use by local agents").

This walkthrough runs on the stub target. It submits as an agent would, with an actor label, and with an approval limit set low so that the jobs wait.

## Steps

Start the service with `--demo` and sign in, as in walkthrough 1. The project "Walkthrough demo" must exist.

1. In the browser, click Approvals, set "Most atoms in one molecule" to `5`, and click "Save the limits".

   "Saved." appears. The default limits were 20 jobs per submission and 50 atoms per molecule.

2. Save this text as `batch.toml`:

   ```toml
   # Single points on three small molecules, for a scripted batch.
   [calculation]
   task = "single-point"

   [[molecule]]
   name = "methanol"
   smiles = "CO"

   [[molecule]]
   name = "formaldehyde"
   smiles = "C=O"

   [[molecule]]
   name = "acetone"
   smiles = "CC(C)=O"
   ```

   Each `[[molecule]]` block is one job, and the jobs of one file form a job set. The file names no method, so the default (r2SCAN-3c) applies.

3. In Git Bash, type:

   ```
   uv run qcw submit batch.toml --project "Walkthrough demo" --target stub --actor claude-code --set-name "batch single points" --json
   ```

   The command returns at once with exit code 0 and one JSON document, `"schema": "qcw.submit.v1"`. It lists three jobs, each with `"route": "cli"`, `"actor": "claude-code"`, `"approval": "pending"`, the reason "a molecule with 10 atoms is above the limit of 5 atoms", and the list of provisional defaults. At the end it gives the set ID and `"approval_required": true`.

4. Look at the browser.

   The Approvals item in the left-hand list now shows a badge with 3. The Approvals page lists methanol, formaldehyde and acetone with their calculation, target, "Submitted by: claude-code", time, "Why it waits", and Approve and Reject buttons.

   ![The Approvals page with three command-line jobs waiting](images/07-approvals.png)

5. Click Approve for methanol and for formaldehyde. Click Reject for acetone, then "Reject and cancel".

   Each approved row leaves the list. Reject first offers "Reject and cancel" and "Keep"; after confirming, the page says "No job is waiting for approval." On the Jobs page, acetone shows Cancelled. In the recording, the stub target still had the night-time run window from walkthrough 3, so methanol and formaldehyde showed "Outside the run window" until the window was cleared, and then finished within a few seconds. Each row's Submitted column ends "(command line)".

6. Type `uv run qcw jobs wait <methanol's job id> <formaldehyde's job id>`.

   The command prints both jobs as finished and exits with 0. It follows the service's event stream, so it returns as soon as the jobs end.

7. Type `uv run qcw jobs result <methanol's job id> --json`.

   The document has `schema`, `job_id`, `summary` and `result`. The summary gives `"status": "completed"`, the energy, `"is_minimum": null` (a single point does not test for a minimum), an empty `warnings` list, the methods paragraph and the citations. For a stub job the methods paragraph is the sentence "These are stand-in values from the workbench's stub engine. No calculation was run, so they must not be reported as results." and the citations are empty. The `result` part holds the full result with its provenance.

8. Type `uv run qcw sets show <set id>`.

   The command prints the set's name and ID and one line per job: methanol finished, formaldehyde finished, acetone cancelled.

## Where the app differs from the plan

1. **Every job carries the submission's largest reason.** Formaldehyde (4 atoms) and methanol (6 atoms) both waited with "a molecule with 10 atoms is above the limit of 5 atoms", which is true only of acetone. (Spec section 4, "Approval for compute".) Suggestion: give each job its own reason, and the submission's reason once at the top. Fixed in 4def6ad: each job waits for its own reasons and the submission's, and the Approvals page names the submission's reason once above its jobs.
2. **Approvals are one click per job.** A batch of twenty molecules needs twenty Approve clicks. Suggestion: add "Approve all from this submission" (or this set) beside the rows. Fixed in 4def6ad: "Approve all from this submission" approves a whole submission at once.
3. **The job list does not show who submitted a job.** The Jobs page says "(command line)" but not the actor label "claude-code", which appears only on the Approvals page and in the records. (Spec section 4, "Recorded actor".) Suggestion: show the actor beside "(command line)". Fixed in 87bb0a2: the Jobs list shows the actor beside the route, for example "(command line, claude-code)".
4. **Not verified: the methods paragraph's statement about an agent.** The spec says the methods paragraph and the export state when an agent submitted the work. Stub results carry only the stand-in sentence, so this recording could not show it, and no real job was submitted from the command line to save engine time. (Spec section 4, "Recorded actor".) Suggestion: check it with one real command-line job before the usability sessions.
