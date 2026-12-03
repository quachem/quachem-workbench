# Walkthroughs

These walkthroughs follow a researcher's tasks through the running workbench, as docs/spec.md imagines them, so that you can repeat each one yourself and find the problems a researcher would meet. Each file states what the researcher wants to get done, gives numbered steps with the exact clicks, keys and text, says what the app shows after each step, and ends with "Where the app differs from the plan", which lists every mismatch found with the spec section it differs from and a one-line suggestion. Nothing in the code was changed.

The walkthroughs and their screenshots show the app as it was on their recording dates. The app has changed since then, including its look, the New job form's layout and the spectrum charts' controls.

## How they were recorded

Walkthroughs 1 to 12 were first performed on 25 November 2026 on main as of 2026-11-25 (Plan 4c merged), on Windows 11 with Git Bash and Docker Desktop, in a Playwright Chromium window 1280 pixels wide, as the browser tests in web/app/e2e do.

The walkthroughs were refreshed on 27 November 2026 against main as of 2026-11-26, with the same setup. That pass checked every listed difference against the current app and marked the fixed ones with the commit, brought the start-up and progress steps up to date (`qcw start`, `qcw open`, live progress), and added walkthrough 13 for remote targets. Walkthrough 13 and the new progress screenshot were recorded on 27 November 2026 in the same kind of Playwright Chromium window, in the dark theme, against the fake SSH and Slurm hosts of tests/remote_fakes.py, which scripts/walkthrough_fake_hosts.py started on loopback addresses. No real cluster or credential was used, and the containerised Slurm test cluster (scripts/slurm-test-cluster.sh) was added to the repository after this recording. Walkthrough 13 uses the stub engine, so it ran no calculation and no GPU. The other walkthroughs' screenshots were not retaken, and where a step changed (walkthroughs 1, 3 and 4) the text says so.

On 25 November the service ran from the repository with a scratch data folder (`QCW_HOME`), was started once plain and once with `--demo` for walkthrough 1, reused with `--demo` for every other walkthrough, and had desktop notifications turned off during the recording. Sign-in links came from `qcw open --print-url`. On 27 November the service was started with `qcw start --no-browser --demo` and its sign-in link was taken from `qcw open --print-url`.

Most jobs ran on the stub target, whose results are labelled stand-in values. Two real calculations ran on the local target on the CPU with r2SCAN-3c: water (optimisation then frequencies, 3 min 22 s) and planar ammonia (about 4 minutes), which ends at a saddle point and shows the "NOT A MINIMUM" marking. The project lock for the GPU was not taken.

The 3D editor was driven on its development page in web/editor, served against the same service. The temporary data folder, the project folder, the sign-in folder and both servers were removed afterwards.

The UX pass (docs/superpowers/plans/2026-11-27-ux-pass.md) fixed most differences, and each fixed one ends with "Fixed in" and the commit. On 28 November 2026 walkthroughs 2, 3, 4, 5 and 8 were walked again by eye on the ux-pass branch, against `qcw service start --demo` on a temporary data folder and in a Playwright Chromium window 1280 pixels wide, with jobs on the stub target only; the NOT A MINIMUM marking was checked on the mock service's constrained water result, which has one imaginary frequency, because the stub engine writes only minima. The screenshots in images/ were not retaken.

## The walkthroughs

| File | Task | Differences (fixed) |
|---|---|---|
| [01-first-start.md](01-first-start.md) | Start the service, sign in, read the connection display and the stand-in label | 6 (5) |
| [02-molecule-input.md](02-molecule-input.md) | SMILES, a structure file, PubChem lookup and its opt-out, the Ketcher sketcher | 6 (6) |
| [03-submitting-a-job.md](03-submitting-a-job.md) | Tasks, methods and provisional defaults, targets, queue, priority, delayed start, run windows, dependencies | 8 (7) |
| [04-check-a-structure-by-ir.md](04-check-a-structure-by-ir.md) | Job 1: water's predicted IR spectrum against its measured gas-phase peaks | 6 (6) |
| [05-rank-isomers-by-energy.md](05-rank-isomers-by-energy.md) | Job 2: the relative-energy table of three C2H4O isomers | 5 (5) |
| [06-geometry-for-a-paper.md](06-geometry-for-a-paper.md) | Job 3: coordinates, energy, dipole, frontier orbitals and the methods paragraph | 2 (2) |
| [07-scripted-batch-runs.md](07-scripted-batch-runs.md) | Job 4: one TOML input over three molecules from the command line, with approval holds | 4 (3) |
| [08-results-and-export.md](08-results-and-export.md) | The result tabs, NOT A MINIMUM, the methods paragraph and the project archive | 4 (4) |
| [09-projects-and-approvals.md](09-projects-and-approvals.md) | Projects and the approval page | 3 (2) |
| [10-3d-editor.md](10-3d-editor.md) | The 3D editor: commands, prompts, fragments, scenes, symmetry, undo, keyboard-only picking | 10 (9) |
| [11-settings.md](11-settings.md) | Theme, accent, project folder, name lookup, notifications, licences | 5 (4) |
| [12-command-line-and-agents.md](12-command-line-and-agents.md) | `qcw ... --json`, actor labels, the agent guide, `qcw edit` | 5 (5) |
| [13-remote-targets.md](13-remote-targets.md) | A workstation and Slurm clusters as targets: login prompts with a Duo code and a device-code sign-in, connection states, a remote job and its progress, the outdated automation guard | 9 (8) |

The screenshots are in [images/](images/).

The number in brackets counts the differences marked fixed with the commit that fixed them; the others are open. Of the 73 differences in all thirteen walkthroughs, 66 are fixed and 7 are open. The open ones are the checks that this recording did not perform (start at login and at boot in walkthroughs 1 and 11, the methods paragraph's statement about an agent in walkthrough 7, mouse drawing and rebinding in the 3D editor in walkthrough 10, and a real Slurm cluster in walkthrough 13), sleep while every queued job waits more than an hour (walkthrough 3), and the estimated-cost approval limit (walkthrough 9), whose page text is in place while the limit waits for run-time estimates.
