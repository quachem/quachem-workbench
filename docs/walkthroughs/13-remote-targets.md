# 13. Remote targets: a workstation and Slurm clusters

## What the researcher wants to get done

A researcher wants the workbench to run jobs on a lab workstation and a university Slurm cluster. They add an SSH target and a Slurm target, log in through the prompts in the workbench window (host key, password, Duo code or device-code sign-in), submit a job, watch its progress, and read the warning that appears when the cluster's automation guard is out of date. Spec section 3 ("SSH" and "Slurm over SSH") sets the expectations, and docs/guides/remote-targets.md gives the command-line flow.

## How this was recorded, and what it could not use

No real cluster or credential was used. At the recording the repository had no containerised Slurm cluster; `scripts/slurm-test-cluster.sh`, which spec section 6 asks for, was added afterwards and now runs the Slurm executor's tests in continuous integration. This walkthrough uses the unit tests' in-process fake server (tests/remote_fakes.py), which behaves like a Slurm login node or a Linux workstation. It answers `mkdir`, `tar`, `sbatch`, `squeue`, `sacct`, `scancel` and the automation guard, asks for a password and a Duo passcode, can send a recorded CILogon device-code text, and writes a stand-in result when a job ends. No engine runs on it, so every job uses the stub engine and carries the stand-in label.

Start the three fake hosts in a second Git Bash window from the repository folder with `uv run --extra app python scripts/walkthrough_fake_hosts.py ~/qcw-fakes`. The script prints "ready" and reads commands appended to `~/qcw-fakes/ctl.txt`, for example `echo "start hpc" >> ~/qcw-fakes/ctl.txt`. The hosts listen on port 22 at `127.0.0.2` (a workstation), `127.0.0.3` (a Slurm cluster with Duo) and `127.0.0.4` (a Slurm cluster with a device-code sign-in), because the Add form had no port field (difference 1). Then run `uv run qcw start --demo` in the first window, as in walkthrough 1.

The recording was made on 2026-11-27 on main as of 2026-11-26, in a Playwright Chromium window 1280 pixels wide in the dark theme.

## Steps

1. Create a project with `uv run qcw project create remote-demo --path ~/qcw-remote-demo`, then click "Targets and queues" in the left-hand list.

   The page lists "Target local" and "Target stub", and below them the "Add a remote target" form with "Slurm cluster over SSH" selected.

2. Add the workstation. Choose "Linux workstation over SSH", type `lab-workstation` in Name, `127.0.0.2` in Host, `alex` in "Your user name there" and `/home/clg_test/qcw` in "The workbench's folder there", tick "Stub engine (demonstration: jobs only wait, and the results are stand-in values)", and click "Add target".

   The form adds a "Container runtime" choice (Docker). The header gains a "Target lab-workstation · Disconnected" chip, and the section says "Not connected to 127.0.0.2. Jobs keep running there and show their last known state; connect to update them."

   ![The Add a remote target form filled in for the workstation](images/13-add-target-form.png)

3. Add the cluster. Choose "Slurm cluster over SSH", type `cluster-a`, `127.0.0.3`, `clg_test` and `/home/clg_test/qcw`, type `compute` in Partition, tick the stub box and click "Add target".

   The Slurm fields include a provisional time limit of 24:00:00 and the handling of later start times. The chip reads "Target cluster-a · Checking..." for about a minute, then "Disconnected" (difference 2).

4. In the "Target lab-workstation" section, click "Connect".

   A "Login prompts" panel titled "A remote target waits for your login" shows the host, port, key type and fingerprint of 127.0.0.2, with "Trust it only if it matches the fingerprint your site publishes. The workbench keeps a trusted key and refuses a changed one." and the buttons "Trust this key", "Refuse" and "Cancel login". The chip reads "Login needed", and the terminal asks nothing.

   ![The host key prompt](images/13-host-key-prompt.png)

5. Click "Trust this key", type the fake host's password, `correct horse battery`, in the Password field and click "Send".

   The chip changes to "Connected", the section says "Connected to 127.0.0.2 as alex since ..." and "The workbench checks this target's jobs no more often than every 2 minutes.", and the terminal prints "target lab-workstation: reconnected".

   ![The password prompt](images/13-password-prompt.png)

6. In the "Target cluster-a" section, click "Connect", then "Trust this key", then type the password and click "Send".

   A second prompt, "Duo two-factor login for clg_test", shows the host's own text ("Enter a passcode or select one of the following options: 1. Duo Push to XXX-XXX-1234") and a field labelled "Passcode or option (1-1):". The workbench stores neither answer.

   ![The Duo prompt](images/13-mfa-prompt.png)

7. Type `1` in the passcode field and click "Send".

   The chip changes to "Connected". The section lists the host (`clg_test@127.0.0.3, port 22`), the key's fingerprint and "Engine image: No engine image yet. Build one with: qcw targets image build cluster-a" (difference 3).

   ![The cluster's section after the login](images/13-targets-connected.png)

8. Check the target with the header chips and `uv run qcw targets show cluster-a` in a third terminal.

   Right after the login, `qcw targets show` can still print "cannot be reached: Not connected to 127.0.0.3 ... checking now"; within about a minute it prints "cluster-a (slurm): reachable (checked ...)", "connected: Connected to 127.0.0.3 as clg_test since ..." and the queue counts (difference 2).

9. Add a device-code cluster. Type `campus-cluster` and `127.0.0.4` with the same user and folder, tick the stub box and add it. Append `pod cilogon wait` to `ctl.txt`, then click "Connect" and "Trust this key".

   The prompt "Sign in for campus-cluster" says "Open the sign-in page, sign in there, then come back and choose I have signed in. There is no password to type here." It shows the placeholder address `https://cilogon.org/device/?user_code=AAA-BBB-CCC`, in the form the university cluster sends, as text and as an "Open the sign-in page" link, with the host's own lines below.

   ![The device-code prompt](images/13-device-code-prompt.png)

10. Click "I have signed in".

    The state reads "Waiting for login pod capacity": "Signed in. 127.0.0.4 is waiting for login pod capacity in Slurm partition 'login' (Slurm reason: Resources). The login goes on by itself once Slurm starts the pod, which can take minutes", with a "Stop waiting" button. After `pod cilogon true` is appended, the chip changes to "Connected" within seconds. For the other outcome, click "Disconnect", append `pod cilogon false`, and click "Connect" and "I have signed in" again: the state is "Disconnected" with "No login pod capacity right now. Your sign-in to 127.0.0.4 worked, but there is no login pod capacity now ... This is not a problem with your password or code. Connect again in a few minutes." and a "Connect again" button.

    ![Waiting for login pod capacity](images/13-waiting-for-pod.png)

    ![No login pod capacity](images/13-no-capacity.png)

11. Submit a job. Click "New job", choose `remote-demo` in Project (reload first if it is missing, difference 6), type `ethanol` and `CCO`, choose `cluster-a` and `CPU`, and click Submit.

    The Target list shows `cluster-a`, `lab-workstation`, `local` and `stub (stand-in values, no calculation)`, with no stand-in note on the stub-engine cluster (difference 3). Within about 20 seconds the job goes from "Queued" to "Submitted" with "Checking target cluster-a; the state shown updates when the check ends.", and the terminal prints "ethanol: submitted (opt-freq, r2scan-3c/def2-mtzvpp) to target cluster-a". Jobs submitted from the interface need no approval, while command-line jobs for a new cluster target wait for one (guide, "Add a cluster").

    ![The New job form with the cluster as the target](images/13-new-job-target.png)

12. Append `start hpc` and then `progress hpc optimisation 2` to `ctl.txt`, and leave the job page open.

    The workbench reads `squeue` and `sacct` no more often than every two minutes, so within two minutes the page shows "Running" and a Progress box with "Stage: Geometry optimisation", "Step: 2" and the time, read from the job's folder on the host. A real engine also reports each step's energy and gradients (walkthrough 3, step 3).

    ![A remote job's Progress box](images/13-remote-progress.png)

13. Append `finish hpc` and wait for the next check.

    The job becomes "Finished", the output folder is copied back, and the page shows the Summary, Structure, IR spectrum, Export and Provenance tabs, the yellow note "Stand-in data: no calculation was run. The workbench's stub engine wrote these values to show how the app works; they must not be reported as results." and the energy -154.0200826304 hartree. The page names the local job folder only (difference 5).

    ![The finished remote job](images/13-remote-result.png)

14. Set up the automation host. In the cluster's section, open "Automation host (unattended checks for jobs without an actor label)", type `127.0.0.3` as the Automation host and `127.0.0.1` as the fixed public address, and click "Create the key" and "Install the guard script". Append `addkey hpc <the printed path of the key>` (the key is `remote/targets/cluster-a/automation_ed25519` in the data folder), then click "Check the automation host".

    "Create the key" shows the `~/.ssh/authorized_keys` line, with `restrict`, `from="127.0.0.1"` and the guard as the only command. The other two buttons show no result (difference 4), and their outcome appears only in the target's state. On a real Alliance cluster, this step is done with the cluster's support (docs/guides/alliance-automation-node.md).

    ![The automation host panel](images/13-automation-host.png)

15. Submit `methanol` (`CO`) to `cluster-a`, append `start hpc` and `progress hpc optimisation 1`, and wait for the Progress box. Then click "Disconnect", append `oldguard hpc` and `progress hpc optimisation 2`, and wait up to four minutes.

    After "Disconnect" the state reads "Automation host only": "Your login to 127.0.0.3 is closed. The workbench submits and checks jobs without an actor label through the automation host 127.0.0.3. Jobs with an actor label, such as jobs from an agent, wait until you connect." `oldguard` makes the guard refuse the progress read, as version 1 does, and at the next check the section adds:

    "The automation guard on 127.0.0.3 is out of date: version 1 is installed and this workbench needs version 2. It refused the progress read, so job progress shows only while you are logged in; jobs are not affected. While logged in, reinstall it with qcw targets automation guard cluster-a (see docs/guides/alliance-automation-node.md). If the cluster's support reviewed the script, send them the new copy."

    `qcw targets show cluster-a` prints "automation guard version 1 is outdated (version 2 needed)". The job keeps running and its state is still read. According to tests/unit/test_remote_progress.py the warning clears once a progress read is allowed again; this recording did not repeat that.

    ![The outdated guard warning](images/13-outdated-guard.png)

16. Stop with Ctrl+C in the `qcw start` terminal (or `uv run qcw service stop`), and append `quit x` to `ctl.txt`.

    The service stops even with a remote job running, because the job runs on the host.

## Where the app differs from the plan

1. **The Add form has no port field.** Port 22 is fixed from the form, so another port needs an entry in `~/.ssh/config`. (Spec section 3, "SSH" and "Slurm over SSH".) Suggestion: add a port to the form, `add-ssh` and `add-slurm`. Fixed in 363d6b8: the form and both commands take a port.
2. **A new target's state lags behind the window.** The new cluster showed "Checking..." for about a minute, and `qcw targets show` printed "cannot be reached ... checking now" half a minute after a login the chip already showed as "Connected". (Spec section 3: the interface always shows each connection state.) Suggestion: show "Disconnected" for a never-connected target and check at once after a login. Fixed in 90fd077: a new target shows "Disconnected" at once, and a login checks it at once.
3. **A stub-engine remote target is not labelled stand-in, and offers a refused image build.** In the Target list `cluster-a` reads like a real cluster, its section suggests `qcw targets image build`, which is refused for stub targets, and `qcw targets show` prints "GPUs: every GPU" for a cluster with none. (Plan 4a, stand-in labelling; guide, "Demonstrations without an engine image".) Suggestion: label it, hide the image line and write "no GPUs". Fixed in 53bc01b: every stub-engine target is labelled "stand-in values, no calculation", offers no image build, and says "no GPUs" when it has none.
4. **"Install the guard script" and "Check the automation host" show no result.** (Plan 3, automation hosts; spec section 3, "Automation".) Suggestion: print the outcome under the buttons. Fixed in 90fd077: the panel reports both outcomes.
5. **The job page names only the local job folder.** A researcher looking at a remote job's output needs `<root>/jobs/<job id>` on the host. (Guide, "Where the job folders are".) Suggestion: show the host folder too. Fixed in 1677007: the job page names the folder on the host.
6. **A project created elsewhere does not appear in an open New job form** until a full reload. (Spec section 4, "Use by local agents": the command line and the interface show the same data.) Suggestion: refresh the list on a project change. Fixed in 53bc01b: an open form refreshes its project list when a project is created or registered.
7. **The outdated-guard warning names a command, not the button.** It says "reinstall it with qcw targets automation guard cluster-a", while the panel has an "Install the guard script" button that needs a login. (Plan 3, automation hosts.) Suggestion: name the button and the command. Fixed in 90fd077: the warning names the button after a login, and the command beside it.
8. **The warning shows only in the target's section and `qcw targets show`.** The header chip reads "Automation host only" with no sign of it. (Spec section 3: the tooltip says what happens next.) Suggestion: add the guard warning to the tooltip. Fixed in 90fd077: the chip's tooltip carries it.
9. **Not recorded: a real Slurm cluster, a real engine and an image build.** With only the fake hosts, no real `sbatch`, `squeue` or `sacct` ran, no image was built on a host and no real calculation ran remotely, and the device-code address is the placeholder recorded in docs/evidence. Since then the executor tests run against the containerised Slurm 23.11 cluster, and real Slurm 26.05.6 output from a university cluster parses in the unit tests (docs/evidence/2026-11-27-slurm-test-cluster and 2026-11-27-university-cluster-slurm-output), but this walkthrough has not been repeated. Suggestion: record it again against a real cluster once the Plan 3 manual checks (docs/evidence/plan-3-manual-checks.md) have run.
