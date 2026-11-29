# 13. Remote targets: a workstation and Slurm clusters

## What the researcher wants to get done

A researcher has an account on a lab workstation and on a university Slurm cluster, and wants the workbench to run jobs there. They add an SSH target and a Slurm target, log in through the prompts in the workbench window (a host key, a password, a Duo code or a device-code sign-in), check that the target is connected, submit a job to it, watch its progress, and read the warning that appears when the cluster's automation guard is out of date. The spec (section 3, "SSH" and "Slurm over SSH") asks that the workbench holds one SSH connection per target, passes the login prompt into the browser, treats a dropped connection as a normal event, and that the interface always shows each target's connection state. The guide docs/guides/remote-targets.md describes the same flow for the command line.

## How this was recorded, and what it could not use

No real cluster or credential was used. At the recording the repository had no containerised Slurm cluster; the one the spec (section 6) asks for, `scripts/slurm-test-cluster.sh`, was added afterwards and now runs the Slurm executor's tests in continuous integration. The unit tests use an in-process fake server that behaves like a Slurm login node or a Linux workstation, in tests/remote_fakes.py, and this walkthrough uses the same fake. It answers `mkdir`, `tar`, `sbatch`, `squeue`, `sacct`, `scancel` and the automation guard like a login node, asks for a password and then a Duo passcode, can send a university cluster's CILogon device-code text (recorded in docs/evidence), and writes a stand-in result when a job ends. It starts no job by itself and no engine runs on it, so every job in this walkthrough uses the stub engine, and its result carries the stand-in label.

Start the three fake hosts in a second Git Bash window, from the repository folder: `uv run --extra app python scripts/walkthrough_fake_hosts.py ~/qcw-fakes`. The script prints "ready" and then reads commands that you append to `~/qcw-fakes/ctl.txt`, for example `echo "start hpc" >> ~/qcw-fakes/ctl.txt`. They listen on `127.0.0.2` (a workstation), `127.0.0.3` (a Slurm cluster with a Duo second factor) and `127.0.0.4` (a Slurm cluster with a device-code sign-in), all on port 22, because the Add form has no port field (difference 1). Then run `uv run qcw start --demo` in the first window, as in walkthrough 1. The scratch data folder (`QCW_HOME`) and the project folder were removed afterwards.

The recording was made on 2026-11-27 on main as of 2026-11-26, in a Playwright Chromium window 1280 pixels wide in the dark theme.

## Steps

1. Create a project for the jobs: `uv run qcw project create remote-demo --path ~/qcw-remote-demo`. Then click "Targets and queues" in the left-hand list.

   The page lists "Target local" and "Target stub" with their queues and settings. In the first seconds the local chip reads "Ready, checking..." until the first Docker check ends. Below the targets, an "Add a remote target" form opens with the kind "Slurm cluster over SSH" selected.

2. Add the workstation. Choose "Linux workstation over SSH", type `lab-workstation` in Name, `127.0.0.2` in Host, `alex` in "Your user name there" and `/home/clg_test/qcw` in "The workbench's folder there", tick "Stub engine (demonstration: jobs only wait, and the results are stand-in values)", and click "Add target".

   The form for a workstation adds a "Container runtime" choice (Docker is selected). With the stub box ticked, no engine image is needed. The new target appears with a "Target lab-workstation · Disconnected" chip in the header, and its section says "Not connected to 127.0.0.2. Jobs keep running there and show their last known state; connect to update them." A job is never marked failed because of a dropped or missing connection.

   ![The Add a remote target form filled in for the workstation](images/13-add-target-form.png)

3. Add the cluster. Choose "Slurm cluster over SSH" again, type `cluster-a`, `127.0.0.3`, `clg_test` and `/home/clg_test/qcw`, type `compute` in Partition, tick the stub box and click "Add target".

   The form adds the Slurm fields: modules, partition, account, time limit per job (24:00:00, marked as the workbench's provisional default), memory, CPUs and GPUs per job, Slurm's own emails, and the choice for jobs with a later start time with the caveat of each choice. For a minute or so the new cluster's chip reads "Target cluster-a · Checking..." and then "Disconnected" (difference 2).

4. In the "Target lab-workstation" section, click "Connect".

   A "Login prompts" panel appears above the page with the title "A remote target waits for your login" and the host key of 127.0.0.2: the host, port, key type and fingerprint, with the text "Trust it only if it matches the fingerprint your site publishes. The workbench keeps a trusted key and refuses a changed one." The buttons are "Trust this key", "Refuse" and "Cancel login". The chip reads "Login needed". In the terminal that runs `qcw start`, nothing is asked: prompts appear only in the window.

   ![The host key prompt](images/13-host-key-prompt.png)

5. Click "Trust this key", type the fake host's password, `correct horse battery`, in the Password field and click "Send".

   The field hides what you type. The chip changes to "Connected" and the section says "Connected to 127.0.0.2 as alex since ..." and "The workbench checks this target's jobs no more often than every 2 minutes." The terminal prints "target lab-workstation: reconnected".

   ![The password prompt](images/13-password-prompt.png)

6. In the "Target cluster-a" section, click "Connect", then "Trust this key", then type the password and click "Send".

   A second prompt follows in the same panel: "Duo two-factor login for clg_test", with the host's own text ("Enter a passcode or select one of the following options: 1. Duo Push to XXX-XXX-1234") and a field labelled "Passcode or option (1-1):". This is the multi-factor prompt the host sends; the workbench relays it as it arrives and stores neither answer.

   ![The Duo prompt](images/13-mfa-prompt.png)

7. Type `1` in the passcode field and click "Send".

   The chip changes to "Connected". The section lists the host (`clg_test@127.0.0.3, port 22`), the trusted host key's fingerprint, how later start times are handled, and "Engine image: No engine image yet. Build one with: qcw targets image build cluster-a" (difference 3). A "Disconnect" button replaces "Connect", with "Remove the trusted host key" and "Remove target".

   ![The cluster's section after the login](images/13-targets-connected.png)

8. Check the target. Look at the header chips, then run `uv run qcw targets show cluster-a` in a third terminal.

   The chips read "Connected" for both. Right after the login, `qcw targets show` can still print "cannot be reached: Not connected to 127.0.0.3 ... checking now", and within about a minute it prints "cluster-a (slurm): reachable (checked ...)", "connected: Connected to 127.0.0.3 as clg_test since ..." and the queue counts (difference 2). `qcw targets list` shows the same for every target.

9. Add a third target, a cluster with a device-code sign-in. Type `campus-cluster` and `127.0.0.4` with the same user and folder, tick the stub box, add it, click "Connect" and then "Trust this key". Before the click on Connect, append `pod cilogon wait` to the fake's `ctl.txt`.

   The prompt now reads "Sign in for campus-cluster": "Open the sign-in page, sign in there, then come back and choose I have signed in. There is no password to type here." It shows the sign-in address (`https://cilogon.org/device/?user_code=AAA-BBB-CCC`, the form the university cluster sends) as text and as an "Open the sign-in page" link, and the host's own lines below. The address is a placeholder; the fake host does not check it.

   ![The device-code prompt](images/13-device-code-prompt.png)

10. Click "I have signed in".

    The target's state changes to "Waiting for login pod capacity": "Signed in. 127.0.0.4 is waiting for login pod capacity in Slurm partition 'login' (Slurm reason: Resources). The login goes on by itself once Slurm starts the pod, which can take minutes". The button reads "Stop waiting". Append `pod cilogon true` to `ctl.txt`: within a few seconds the chip changes to "Connected" without another prompt. To see the other outcome, click "Disconnect", append `pod cilogon false`, click "Connect" and "I have signed in" again: the state is "Disconnected" with "No login pod capacity right now. Your sign-in to 127.0.0.4 worked, but there is no login pod capacity now ... This is not a problem with your password or code. Connect again in a few minutes.", and the button reads "Connect again".

    ![Waiting for login pod capacity](images/13-waiting-for-pod.png)

    ![No login pod capacity](images/13-no-capacity.png)

11. Submit a job to the cluster. Click "New job", choose `remote-demo` in Project (reload the page first if the project is missing, difference 6), type `ethanol` in Name and `CCO` in SMILES, choose `cluster-a` in Target and `CPU` in Device, and click Submit.

    The Target list shows `cluster-a`, `lab-workstation`, `local` and `stub (stand-in values, no calculation)`; the stub-engine cluster carries no stand-in note here (difference 3). The job page opens as "Queued". Within about 20 seconds it reads "Submitted" with "Checking target cluster-a; the state shown updates when the check ends." and the terminal prints "ethanol: submitted (opt-freq, r2scan-3c/def2-mtzvpp) to target cluster-a". Jobs for a cluster target submitted from the interface need no approval; jobs submitted from the command line wait for one, because the workbench adds each new cluster target to the approval limits (guide, "Add a cluster").

    ![The New job form with the cluster as the target](images/13-new-job-target.png)

12. Watch the job. Append `start hpc` and then `progress hpc optimisation 2` to the fake's `ctl.txt`, and leave the job page open.

    The workbench reads a job's state from `squeue` and `sacct` no more often than every two minutes, so the change reaches the page within two minutes. The page then shows "Running" and a Progress box with "Stage: Geometry optimisation", "Step: 2" and the time reported, which the workbench read over the open connection from the job's folder on the host. The terminal prints "ethanol: optimisation step 2". On a real cluster each optimisation step also shows its energy and gradients, as in walkthrough 3, step 3; the stand-in engine reports no energies.

    ![A remote job's Progress box](images/13-remote-progress.png)

13. Append `finish hpc` to `ctl.txt` and wait for the next check.

    The job becomes "Finished". The workbench copied the output folder back, and the page shows the Summary, Structure, IR spectrum, Export and Provenance tabs, the yellow note "Stand-in data: no calculation was run. The workbench's stub engine wrote these values to show how the app works; they must not be reported as results." and the energy -154.0200826304 hartree. The job page names the local job folder, not the folder on the host (difference 5).

    ![The finished remote job](images/13-remote-result.png)

14. Set up the automation host. In the "Target cluster-a" section, open "Automation host (unattended checks for jobs without an actor label)", type `127.0.0.3` as the Automation host and `127.0.0.1` as the fixed public address, click "Create the key" and then "Install the guard script". Append `addkey hpc <the printed path of the key>` to `ctl.txt`; the key is in the target's folder of the data folder (`remote/targets/cluster-a/automation_ed25519`). Click "Check the automation host".

    "Create the key" shows the line to add to `~/.ssh/authorized_keys` on the cluster, with `restrict`, `from="127.0.0.1"` and the guard as the only command. "Install the guard script" and "Check the automation host" show no result in the panel (difference 4); the state of both appears in the target's state in the next step. On a real Alliance cluster this step is done with the cluster's support (docs/guides/alliance-automation-node.md).

    ![The automation host panel](images/13-automation-host.png)

15. Submit a second job (`methanol`, `CO`, target `cluster-a`), append `start hpc` and `progress hpc optimisation 1`, and wait until the job page shows its Progress box. Then click "Disconnect" in the cluster's section, append `oldguard hpc` and `progress hpc optimisation 2`, and wait up to four minutes.

    After "Disconnect" the state reads "Automation host only": "Your login to 127.0.0.3 is closed. The workbench submits and checks jobs without an actor label through the automation host 127.0.0.3. Jobs with an actor label, such as jobs from an agent, wait until you connect." The `oldguard` command makes the fake's guard refuse the progress read, as the guard of version 1 does, because the workbench now needs version 2. At the next check the section adds a paragraph:

    "The automation guard on 127.0.0.3 is out of date: version 1 is installed and this workbench needs version 2. It refused the progress read, so job progress shows only while you are logged in; jobs are not affected. While logged in, reinstall it with qcw targets automation guard cluster-a (see docs/guides/alliance-automation-node.md). If the cluster's support reviewed the script, send them the new copy."

    `qcw targets show cluster-a` prints the same as "automation guard version 1 is outdated (version 2 needed)". The job keeps running, and its state is still read. The Connect button remains. According to the tests (tests/unit/test_remote_progress.py), the warning clears once a progress read is allowed again, for example after you connect and reinstall the guard; this recording did not repeat that.

    ![The outdated guard warning](images/13-outdated-guard.png)

16. Stop the recording. Press Ctrl+C in the terminal that runs `qcw start` (or run `uv run qcw service stop`) and append `quit x` to the fake's `ctl.txt`.

    The service stops even with a job running on a remote target, because the job runs on the host. `uv run qcw open` starts the service again in the background and prints the address.

## Where the app differs from the plan

1. **The Add form has no port field.** The workbench's targets always use port 22 from the form, so a host that listens elsewhere needs an entry in `~/.ssh/config` (the form reads it by default) or cannot be added from the window. This recording bound the fake hosts to three loopback addresses on port 22 for that reason. (Spec section 3, "SSH" and "Slurm over SSH".) Suggestion: add an optional port to the form and to `qcw targets add-ssh` and `add-slurm`. Fixed in 363d6b8: the Add form, `qcw targets add-ssh` and `qcw targets add-slurm` take a port.
2. **A new target's state lags behind what the window has just done.** The new cluster showed "Checking..." for about a minute while the workstation, added just before, showed "Disconnected" at once, and `qcw targets show` printed "cannot be reached: Not connected ... checking now" about half a minute after the login, although the chip already read "Connected". (Spec section 3: the interface always shows each target's connection state.) Suggestion: show "Disconnected" for a target that has never connected, and let a successful login finish its first check at once. Fixed in 90fd077: a new target shows "Disconnected" at once, and a successful login checks it at once.
3. **A stub-engine remote target is not labelled as stand-in before its result, and offers an image build that is refused.** In the New job Target list `cluster-a` reads like a real cluster, although the stub list entry says "stand-in values, no calculation". The target's section says "No engine image yet. Build one with: qcw targets image build cluster-a", and the image build of a stub-engine target is refused. The section also prints "GPUs: every GPU" in `qcw targets show` for a cluster that has none. (Plan 4a, stand-in labelling; guide, "Demonstrations without an engine image".) Suggestion: label such a target "(stand-in values)" in the list, hide the image line for it, and write "no GPUs" where there are none. Fixed in 53bc01b: every stub-engine target is labelled "stand-in values, no calculation" in the Target list, offers no image build, and a target without GPUs says "no GPUs".
4. **"Install the guard script" and "Check the automation host" show no result.** After a click the panel looks the same, so a researcher cannot tell whether the guard was installed or the check passed; the result appears only through the target's state later. (Plan 3, automation hosts; spec section 3, "Automation".) Suggestion: print the outcome under the buttons: "Guard version 2 installed", "Automation host reachable" or the reason it failed. Fixed in 90fd077: the panel reports the outcome of the guard install and of the automation check under the buttons.
5. **The job page names only the local job folder.** For a job on a remote target it does not show the folder on the host (`<root>/jobs/<job id>`), which a researcher needs when they look at the output on the cluster. (Guide, "Where the job folders are".) Suggestion: show the host folder beside the local one for a remote target. Fixed in 1677007: the job page names the job's folder on the host beside the local one.
6. **A project created elsewhere does not appear in an open New job form.** A project made with `qcw project create` while the form was open appeared in the Project list only after a full reload. (Spec section 4, "Use by local agents": the command line and the interface are two views of the same data.) Suggestion: refresh the project list when the form opens or when the window receives a project change. Fixed in 53bc01b: an open New job form refreshes its project list when a project is created or registered.
7. **The outdated-guard warning names a command, not the button that does the same.** It says "reinstall it with qcw targets automation guard cluster-a" while the automation panel has an "Install the guard script" button that needs a login first. (Plan 3, automation hosts.) Suggestion: say "Connect, then choose Install the guard script in the Automation host panel, or run ...". Fixed in 90fd077: the warning names the Install the guard script button after a login, and the command beside it.
8. **The warning shows only in the target's section and `qcw targets show`.** The header chip reads "Automation host only" with no sign of the warning, so a researcher who does not open the Targets page does not see why progress stopped. (Spec section 3: the tooltip says what happens next.) Suggestion: add one sentence about the guard to the chip's tooltip. Fixed in 90fd077: the header chip's tooltip carries the guard warning.
9. **Not recorded: a real Slurm cluster, a real engine and an image build.** This recording used only the fake hosts, so no `sbatch`, `squeue` or `sacct` of a real scheduler ran, no engine image was built on a host, and no real calculation ran remotely. Since then the containerised Slurm cluster runs the executor tests against Slurm 23.11 (docs/evidence/2026-11-27-slurm-test-cluster), and real `squeue`, `sacct` and `scontrol` lines from a university cluster's Slurm 26.05.6 parse in the unit tests (docs/evidence/2026-11-27-university-cluster-slurm-output), but this walkthrough has not been repeated against either. The device-code address is the placeholder recorded in docs/evidence. Suggestion: record this walkthrough again against a real cluster once the Plan 3 manual checks (docs/evidence/plan-3-manual-checks.md) have run.
