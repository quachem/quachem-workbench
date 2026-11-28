# 1. First start

## What the researcher wants to get done

A researcher has installed the workbench and wants to open it for the first time: start the background service, sign the browser in, and check that the app can reach its compute targets before they run anything. The spec (section 3) asks that the interface always shows each target's connection state with a colour, an icon, a text label and a tooltip that says what happens next.

## Before you start

These steps follow the README's verified setup on Windows 11 with Git Bash and Docker Desktop. You need the repository checked out, `uv sync --extra app` already run, the web bundle built (`npm install` and then `npm run build` in `web/`), and the engine image built with `uv run qcw engine build`. Docker Desktop must be running.

The service keeps its data in a data folder. If you want to try the app without touching your normal data, point the `QCW_HOME` variable at a scratch folder first, for example `export QCW_HOME=~/qcw-tryout` in Git Bash. The walkthroughs were recorded that way.

## Steps

1. In Git Bash, in the repository folder, type `uv run qcw start` and press Enter.

   The command says it is starting the workbench service in this terminal for your data folder and that Ctrl+C stops it. A few seconds later it prints a time and "the workbench service is running at" with the service's address (for example `http://127.0.0.1:54722`), writes a one-time sign-in page and opens it in your default browser, which signs you in and opens the Jobs page. The port number is chosen on first start and kept in the settings. (The screenshots in this walkthrough were recorded before `qcw start` existed, with `uv run qcw service start` and then `uv run qcw open --print-url`, whose printed sign-in link was opened in a Playwright Chromium window. The pages are the same. The terminal lines quoted here come from a run of `qcw start` on 2026-11-26.)

2. Leave the terminal open and watch it.

   It prints a line for each change as it happens, starting with the local time, for example "22:27:34  target local: connected" once the service has checked Docker. Each job you submit later gets lines of its own: submitted, started, and finished with its energy, or failed with the first line of the reason. The full detail of any error is written to `logs/activity.log` in the data folder.

3. If you close the browser tab, type `uv run qcw open` in a second terminal to open the workbench window again.

   `qcw open` signs the browser in again. When the service is not running, it starts it in the background first and prints one line saying so.

4. Look at the header of the Jobs page.

   The header shows the brand mark with "qchem-workbench" and "working name" beside it. On the right there are two chips: "Workbench service · Live" and "Target local · Ready", each with a green tick. A green line runs under the header. (In the first seconds after a start, the local chip reads "Ready, checking..." until the service's first Docker check ends; that check is the "checking" state added on 2026-11-25.) The Jobs page itself says "0 jobs" and "No jobs match."

5. Point at the "Target local · Ready" chip and wait a moment.

   A tooltip appears: "Target local can start jobs. 0 running and 0 queued; at most 1 at once." The service chip's tooltip reads "This window receives job changes as they happen."

6. Go back to the terminal that runs `qcw start` and press Ctrl+C. With no job queued, scheduled or running, the service stops at once and the terminal prints "the workbench service has stopped". Then type `uv run qcw start --demo`.

   The `--demo` flag adds the stub target, which writes labelled stand-in results in a few seconds without running any chemistry. It is useful for trying the interface. After the new sign-in, the header shows a third chip, "Target stub · Ready". Its tooltip reads "Target stub can start jobs. 0 running and 0 queued; at most 4 at once."

   ![The header with the service, local and stub chips, and the stub chip's tooltip](images/01-connection-tooltip.png)

7. Click "New job" in the left-hand list and look at the Target field under "Where and when".

   The stub target is preselected and labelled "stub (stand-in values, no calculation)". This label, and the yellow banner "Stand-in data: no calculation was run" on every stub result, are the stand-in labels. The header chip itself says only "Target stub · Ready".

   ![The Jobs page after the first sign-in, with the three connection chips](images/01-jobs-page.png)

8. Press `?` anywhere outside a text field.

   A "Keyboard shortcuts" panel lists `g p`, `g j`, `g a`, `g t` and `g s` to go to Projects, Jobs, Approvals, Targets and Settings, `n` for a new job, `/` to search the job list, arrow keys, Home, End and Enter in tables, Alt+Up and Alt+Down to move a queued job, and Escape. Press Escape to close it, then type `g` and `p`: the Projects page opens.

While a job runs, the terminal that runs `qcw start` also prints its progress: each stage as it starts, and each optimisation step with its energy, energy change and largest gradient, at most one step line per job every 30 seconds. A real r2SCAN-3c optimisation of ethanol on the CPU printed these lines on 2026-11-26 (shown in the current wording, which gives energies in hartree like the finished line):

```
16:11:58  ethanol: optimisation: SCF and gradient on the starting structure
16:13:56  ethanol: optimisation step 1: energy -155.0012 hartree; max gradient 1.2e-2
16:15:17  ethanol: optimisation step 2: energy -155.0022 hartree, down 1.0e-3; max gradient 3.5e-3
16:16:18  ethanol: optimisation step 3: energy -155.0023 hartree, down 5.8e-5; max gradient 1.0e-3
...
16:20:00  ethanol: SCF on the optimised structure
16:20:55  ethanol: finished, E = -155.0023059616 hartree
```

When you finish, press Ctrl+C in the terminal that runs `qcw start`. If jobs are queued, scheduled or running, it first says what a stop does to them (running jobs continue in their containers and are checked at the next start, and queued and scheduled jobs wait until the next start); press Ctrl+C again within 5 seconds to stop the service.

## Where the app differs from the plan

1. **The README's commands assume `uv` is on the path.** In Git Bash on the development machine, `uv` was not found, and every command had to be typed as `python -m uv run --extra app qcw ...`, which is the form the browser tests use. (README, "Development setup"; spec section 9.) Suggestion: say in the README how to put `uv` on the path, or give the `python -m uv` form beside each command. Fixed in c47351a: the README gives the `python -m uv` form for an install whose `uv` is not on the path.
2. **A console window opens for each job step on Windows.** The service starts Docker and other child processes in new console windows, which flash up during every job. (Spec section 3, "The workbench is a local web app".) Suggestion: start child processes without a window. Fixed on 2026-11-25: every child process starts with no console window on Windows.
3. **Nothing in the header says the service is in demonstration mode.** With `--demo`, the stub target's chip reads "Target stub · Ready" like a real target, and the stand-in wording appears only in the Target list and on results. (Plan 4a, stand-in labelling; Plan 4c, header layout, where the demonstration banner is limited to the mock.) Suggestion: label the chip "Target stub · stand-in" or show the demonstration banner whenever the service runs with `--demo`. Fixed in d37ec93: with `--demo` the stub target's chip reads "Target stub · stand-in values", and its tooltip says the service runs with the demonstration target.
4. **The empty Jobs page says "No jobs match."** No state filter was ticked and no search was typed, so the message suggests a filter problem on a fresh installation. (Spec section 2: the interface is designed for occasional users.) Suggestion: say "No jobs yet" and point at New job when the installation has no jobs. Fixed in 87bb0a2: a fresh installation's Jobs page says that there are no jobs yet and points to New job.
5. **The search box's placeholder is cut off.** At 1280 pixels wide it reads "molecule, formula such as CH4O, or jo". Suggestion: shorten the placeholder or widen the box. Fixed in 87bb0a2: the placeholder reads "Molecule, formula or job ID" in full.
6. **Not performed: start at login.** `uv run qcw service install` and the "When I log in" option in Settings write a Windows login entry, so this recording did not change them. The checks of autostart by hand are listed in docs/evidence/plan-2b-manual-checks.md. Suggestion: run those checks before the usability sessions.
