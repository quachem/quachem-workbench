# 3. Submitting a job

## What the researcher wants to get done

A researcher has a molecule on the New job form and wants to choose what to calculate, with which method, on which computer, and when. The spec (section 4, "Chemistry defaults" and "Scheduling") asks for provisional defaults that state their source, four task types, a queue for each target with priorities, a delayed start, run windows, dependencies between jobs and between job sets, and approval holds for command-line jobs above the researcher's limits.

A quick guide to the four tasks, as the form describes them:

- **Single point** computes the energy, dipole moment and orbital energies of the structure exactly as given.
- **Optimisation** moves the atoms downhill in energy until the structure reaches the nearest minimum, the shape the molecule actually adopts.
- **Frequencies** computes the vibrations, and from them the IR spectrum, at the structure given. It only makes sense for a structure already optimised with the same method.
- **Optimisation then frequencies** does both in one job and, when the result is a true minimum, adds thermochemistry (zero-point energy, enthalpy and Gibbs energy). It is the default.

The method is the level of theory: how the program approximates the electrons. The basis set is the set of mathematical functions it uses to describe each atom's orbitals. Some modern methods, such as r2SCAN-3c, come with their own basis set.

## Steps

Start the service with `--demo`, sign in, and open a project, as in walkthroughs 1 and 2.

1. Click "New job in this project", type `water` in Name and `O` in SMILES.

   The form shows the molecule on the left and, on the right, "Calculation" with the four task cards. "Optimisation then frequencies" is selected and outlined in the accent colour.

2. Look at the Method list under the task cards.

   It reads "Default: r2SCAN-3c (provisional)". Under it the app explains that this is a fast all-round method that runs on the CPU only for now, prints an orange line "Provisional defaults (pending expert review): method, basis. Source of the method: Grimme et al., J. Chem. Phys. 2021, 154, 064103; spec section 4, chemistry defaults table", and states "Basis set: def2-mTZVPP, which the method defines."

   ![The New job form with the four task cards and the default method](images/03-new-job-form.png)

3. Open the Method list and choose each option in turn.

   The list offers r2SCAN-3c, B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-3c, ωB97X-V and Hartree-Fock, each with a plain-language note. For example, B3LYP-D3(BJ) is "the most widely used hybrid", with a note that the workbench uses the VWN-RPA variant; ωB97X-V needs an NVIDIA GPU for optimisations and frequencies; Hartree-Fock "includes no electron correlation" and is mainly for teaching and checks. For B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-V and Hartree-Fock a "Basis set" text box appears with the grey text "default: def2-tzvp", and the orange provisional line disappears. For ωB97X-3c the app states "Basis set: vDZP, which the method defines." Choose the default again.

4. Under "Where and when", choose `local` in Target and `CPU` in Device, and click Submit.

   The app opens the job's page: "water", a grey "Queued" badge, "Cancel the job" and "Run again" buttons, the calculation "Optimisation then frequencies, r2scan-3c/def2-mtzvpp", the target, "Submitted from the interface", the history, the job folder, and an orange list of provisional defaults. A "Schedule" panel lets you set a start time, a priority or the job's place in the queue.

5. Wait.

   While the job runs, the job page shows a Progress box under the job's state, with the stage (for example "Geometry optimisation"), the step, the energy, the energy change, and the largest and RMS gradients, each against the optimiser's threshold ("5.5e-4 hartree/bohr, above the threshold of 4.5e-4"), and the time the engine reported them. The job's row in the Jobs list shows the same progress in a few words under its state, for example "step 3: -155.0023 hartree, down 5.8e-5". Both update as the service reads the engine's progress, about every 5 seconds; when the window loses its link to the service, the box is titled "Progress, last known" and keeps the last values. When the job ends, the box goes and the result appears; for an optimisation, the Summary tab then lists every step with its energy, change and gradients under "Optimisation: N steps", also for an optimisation that failed. (The screenshots in this walkthrough were recorded before progress was shown; the progress wording here comes from the live-progress tests and a real run of `qcw start` on 2026-11-26.)

   In the recording, the service had started a minute earlier, and for about two minutes the page added "This is the last known state, confirmed 21:31. Target local cannot be reached right now; see Targets and queues. The job keeps running and is never marked failed because of this." The header chips meanwhile read "Ready, checking…". Then the job moved to Submitted and Running, and the header chip for local turned to "Running". The water job finished after 3 minutes 22 seconds (walkthrough 8 shows its result).

6. Open New job again, type `ethanol` in Name and `CCO` in SMILES, leave the target as stub, set Start to 26 November 2026, 8:00 pm, type `5` in Priority, and select "water (running)" under "Start after these jobs finish". Click Submit.

   The job page shows "Starts after" with the water job's ID (a long string of letters and numbers) and "Start time 2026-11-26 20:00".

   ![Where and when, with a delayed start, a priority and a dependency](images/03-where-and-when.png)

7. Click "Targets and queues".

   The page shows the service (version, address, sleep state and notifications), then one panel per target. The stub panel's queue lists ethanol with priority 5 and the reason "Waiting for another job waiting for 1 job(s) it depends on to finish: <water's job ID>; scheduled to start at 2026-11-26 20:00 local time", with Up and Down buttons. Each panel ends with "Jobs at once (1 to 64)", "Run windows, one per line" with examples such as `mon-fri 20:00-07:00`, and a Save button.

   ![Targets and queues, with the queue and the run-window setting](images/03-targets.png)

8. In the stub panel, type `daily 22:00-06:00` in "Run windows" and click "Save target stub".

   "Saved." appears. A run window means the target starts jobs only inside those hours; here it limits the stub target to the night.

9. Submit a stub job named `methane` with SMILES `C` and no start time.

   The job page shows a grey "Queued" badge and no reason. On the Jobs page, the same job's state reads "Outside the run window".

10. Back on Targets and queues, clear the stub target's run window and save it.

    Within a few seconds methane finishes. Once water finished, ethanol's badge changed to "Scheduled" with the line "Scheduled: scheduled to start at 2026-11-26 20:00 local time".

11. Open the ethanol job and click "Cancel the job".

    The job is cancelled at once, without a question, and the history ends "Cancelled".

Approval holds apply only to jobs submitted from the command line; walkthrough 9 shows them.

## Where the app differs from the plan

1. **The basis set is a free-text box.** For methods without their own basis, the form offers a text box with "default: def2-tzvp" in grey, no list of the basis sets the workbench supports, and no check before submission. The orange provisional marking also disappears, although def2-TZVP is itself a provisional default. (Spec section 4, chemistry defaults table and "Chemistry defaults are provisional".) Suggestion: offer a list of supported basis sets with the default selected and marked provisional. Fixed in 40db690: the basis set is a list of the supported sets with the default marked provisional, a search over every name the engine accepts, and a coverage check before submission.
2. **The provisional-defaults line uses program names.** The job page lists "grid_level, method, opt_convergence, opt_max_steps, optimizer, pressure_pa, scf_conv_tol, ..." which an experimentalist cannot read. (Spec section 2: the interface and defaults are designed for experimentalists.) Suggestion: show plain names ("integration grid", "optimisation thresholds", "temperature") with a link to the Provenance tab. Fixed in 40db690: the form, the job page and the command line list the provisional defaults by plain names, and the job page links to the Provenance tab.
3. **Dependencies can name only unfinished jobs in the same project, and never a job set.** The "Start after these jobs finish" list showed only "water (running)". The command line accepts a set ID with `--after`, so set dependencies exist only there. (Spec section 4, "Scheduling": dependencies between jobs and between job sets.) Suggestion: list job sets and allow finished jobs, so a researcher can chain a frequency job onto a whole set of optimisations. Fixed in 5c501d5: the New job form lists unfinished and finished jobs and job sets of the project to wait for.
4. **Dependencies are shown as raw job IDs, and the queue reason repeats itself.** The job page's "Starts after" and the Targets queue show the water job's ID, and the queue reads "Waiting for another job waiting for 1 job(s) it depends on to finish". Suggestion: name the job ("after water") and drop the repeated phrase. Fixed in 5c501d5, 1677007 and a97ac93: the job page, the queue and the Jobs list name the jobs a job waits for ("Waiting for water to finish."), with no ID and no repeated phrase.
5. **The job page does not say why a job waits.** Methane's page showed only "Queued", while the Jobs list said "Outside the run window". (Spec section 7's invariants ask that a waiting job shows which dependency failed; the Jobs list and the queue already explain every wait.) Suggestion: show the same reason on the job page that the list and the queue show. Fixed in 1677007: the job page lists every reason the job waits, as the Jobs list and the queue do.
6. **A new job showed "Target local cannot be reached right now" while Docker was running.** For about two minutes after the service started, the first check of the local target had not finished, and the job page described that as unreachable. (Spec section 3: the tooltip explains what happens next.) Suggestion: say "Checking target local; the job starts when the check ends" until the first check completes. Fixed on 2026-11-25.
7. **"Cancel the job" acts at once, while "Reject" asks first.** A misclick cancels a scheduled overnight job without a question. Suggestion: ask for confirmation, as the approval page does. Fixed in 1677007: "Cancel the job" asks first, with "Keep the job" as the other choice.
8. **A job scheduled for tomorrow keeps the computer awake until then.** With ethanol queued for the next evening, Settings reported "the computer is kept awake". The spec asks the service to prevent sleep while jobs are queued, and also lets a late job start when the computer resumes. (Spec section 4, "Scheduling".) Suggestion: allow sleep while every queued job waits for a start time or a run window more than an hour away.
