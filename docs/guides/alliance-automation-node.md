# Setting up an Alliance automation node

This guide follows the Alliance page [Automation in the context of multifactor authentication](https://docs.alliancecan.ca/wiki/Automation_in_the_context_of_multifactor_authentication), as the project read it in a browser on 2026-11-25. Check that page for changes before you send a request.

## What an automation node is for

The Automation page says that "an automated workflow which involves some outside machine connecting to a cluster without human intervention" must use an automation node, and that you get access by asking support. It also says: "The automation nodes are designed for predictable workloads. They are not suitable for usage of AI agents."

The automation nodes are `robot.fir.alliancecan.ca`, `robot.narval.alliancecan.ca`, `robot.nibi.alliancecan.ca`, `robot.rorqual.alliancecan.ca` and `robot.tamia.ecpia.ca`.

The workbench uses the automation node only while your own login is closed, and only for jobs and requests that carry no actor label. Jobs and requests that carry an agent's actor label never use the automation node: such a job waits until you log in again, and such a cancel waits with it, while a change to a waiting job's start time or priority is refused until then.

The workbench cannot tell an agent that does not set its actor label from you, so an agent run without a label could use the automation node. Run agents with their label set (`QCW_ACTOR`); the workbench's agent guide tells them to.

## Before you start

You need a machine with a fixed public IP address, for example a lab workstation, because the key only works from the addresses you list.

Add the cluster as a target first with `qcw targets add-slurm`, and log in once with `qcw targets connect <target>`, as [the remote targets guide](remote-targets.md) describes.

## Create the key

Run `qcw targets automation key <target> --host robot.<cluster>.alliancecan.ca --source <your address or range> --ipv4`.

The workbench creates an Ed25519 key in its data folder, readable only by you, and prints the line for `~/.ssh/authorized_keys` on the cluster. The line carries the three restrictions that an accepted key must have: `restrict`, `from="..."` and `command="<root>/bin/qcw-remote-guard <root> <user>"`.

The Automation page requires the `from=` range to be at least as narrow as `x.y.z.*`.

`restrict` turns off port, agent and X11 forwarding and the terminal. In the page's words, "these automation nodes are not intended to be used to start long-running or interactive processes", and the workbench needs none of these features.

Running the command again keeps the existing key; add `--regenerate` to replace it.

## IPv4 and IPv6

The Automation page describes connections that arrive over IPv6 when the key's `from=` lists only an IPv4 range, and the cluster then refuses the key.

Pass `--ipv4` (or `--ipv6`) so that the workbench connects over that address family only, and list the matching range. You can also list one range of each family with two `--source` options.

## Install the command whitelist

Run `qcw targets automation guard <target>` while you are logged in. The workbench copies the script `qcw-remote-guard` to `<root>/bin` on the cluster over your login.

The script runs exactly the commands that the workbench sends to an automation host and refuses every other one. Read it before you send your request; the workbench checks every command against the same rules before it sends it.

## Why the workbench uses its own command= script

Alliance provides two wrappers for `command=`. `/cvmfs/soft.computecanada.ca/custom/bin/computecanada/allowed_commands/transfer_commands.sh` allows only file transfers such as scp and rsync. A Slurm wrapper allows squeue, scancel, sbatch, scontrol and sq.

Neither wrapper allows tar over an exec channel or `sacct`. The workbench uses tar to copy job folders, and `sacct` to read how a job ended. Its own guard script, named in `command=`, allows exactly those commands, so your request asks Alliance to accept it.

## Ask support

The Automation page asks you to "explain in detail the type of automation you intend to use. Tell us what commands will be executed and what tools or libraries you will be using to manage the automation."

Copy this text, fill in the blanks, and attach the script that `qcw targets automation guard` installed (`<root>/bin/qcw-remote-guard`):

> I would like access to `robot.<cluster>` for unattended job management by Quachem Workbench, an open-source quantum-chemistry workbench (<link to the repository>). It runs on my workstation at `<address or range>`, which has a fixed public address, and uses the Python SSH library asyncssh. The key below carries `restrict`, `from="<range>"` and `command="<root>/bin/qcw-remote-guard <root> <user>"`. I attach `qcw-remote-guard`, a POSIX sh script that runs only the following commands and refuses every other one. To copy a job's input in, it runs `mkdir -p` and `tar -xf - -C` on a job folder `<root>/jobs/<job id>`. To copy a job's results out, it runs `tar -cf - -C <root>/jobs/<job id> output qcw-state`. To submit a job, it runs `sbatch --parsable <root>/jobs/<job id>/job.sh`, or `sbatch --parsable --begin=now+<seconds> <root>/jobs/<job id>/job.sh` for a job with a later start time. To follow my jobs, it runs `squeue -u <user> -h -o %i:%j:%T:%r`, `sacct -j <ids> -n -P -o JobID,JobName,State,ExitCode,Reason` (also with `-X`) and `scontrol -o show job <id>`. To change a waiting job, it runs `scontrol update JobId=<id> StartTime=now`, `scontrol update JobId=<id> StartTime=now+<seconds>` and `scontrol update JobId=<id> Nice=<0 to 10000>`. To cancel a job, it runs `scancel <id>`. To show a running job's progress, it runs `tail -c +<byte offset> <root>/jobs/<job id>/output/progress.jsonl`. Alliance's Slurm wrapper does not allow tar or sacct, which is why I ask you to accept this script. The workbench checks my jobs no more often than every two minutes. Jobs and requests that carry an agent's actor label never use the automation node, and I run agents only with their label set. Public key: `<the key line>`

## If Alliance declines the script

Without an automation node for that cluster, the workbench cannot check or collect jobs there while your login is closed. Jobs on that cluster keep running, but their states are not updated, finished jobs are not collected, and new jobs wait until you connect.

Interactive logins work as before, and a job handed to Slurm early with a later start time still starts at that time.

To remove the automation host from the target, save the target's remote settings without `automation` to a file and run `qcw targets set <target> --remote-file <file>`. `qcw targets show <target> --json` prints the current settings under `config.remote`.

## Check it

Run `qcw targets automation check <target>` without an actor label. The workbench asks you in the workbench window to trust the automation node's host key, then logs in with the key and runs one `squeue`.

While your own login is closed, `qcw targets show <target>` then reports the target as `automation only`.

## What the automation login never does

The workbench never answers a login prompt over the automation login, and never sends a job or a request with an actor label through it. A request with an actor label cannot create the automation key, change a target's remote settings or put an engine image on a target at all. It never opens a terminal or forwards anything, and it checks your jobs no more often than every two minutes, as the Alliance Running jobs page asks.
