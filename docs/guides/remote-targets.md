# Remote targets: SSH workstations and Slurm clusters

The workbench can run jobs on a Linux workstation reached over SSH and on a Slurm cluster reached over SSH. It holds one SSH connection per target, which you open and approve yourself, and it treats a dropped connection as a normal event: jobs keep running on the host.

You answer login prompts in the workbench window: a prompt for a host key, a password, a Duo code or a device-code sign-in appears above whichever screen is open. The targets screen shows each target's connection, and you can add, connect, disconnect and remove targets there or from the command line. When a cluster signs you in with a CILogon device code, the prompt shows the sign-in address as text and as a link; you sign in on that page and then choose I have signed in. If the cluster then waits for room to start your login pod, the target shows "Waiting for login pod capacity" until Slurm starts it, and if the cluster has no room at all, the target shows that no login pod capacity is available and offers Connect again.

## Add a workstation

A workstation target is a Linux machine with Docker or Apptainer. The workbench runs one detached container per job there.

Add one with `qcw targets add-ssh ws --host ws.example.org --user alex --root /home/alex/qcw --runtime docker --image qcw-engine:0.1.0`.

`--root` is the workbench's folder on the workstation, an absolute path of plain names. `--runtime apptainer` with `--image /path/to/engine.sif` uses Apptainer instead.

`--port N` sets the SSH port (default 22), and `--key FILE` names a private key for the login. The workbench uses your SSH agent and reads `~/.ssh/config`, for example for ProxyJump; `--no-agent` and `--no-ssh-config` turn those off, and `add-slurm` takes the same four options.

`--max-concurrent N` sets how many jobs run at once (default 1).

## Add a cluster

A cluster target is a Slurm cluster whose jobs run the engine with Apptainer.

Add one with `qcw targets add-slurm hpc --host hpc.example.org --user clg_x --root /home/clg_x/scratch/qcw --partition compute --module apptainer/1.4.5`.

- `--module M` loads a module before Apptainer runs; repeat it for several modules.
- `--partition P` and `--account A` set the Slurm partition and account.
- `--cpus-per-job N` sets the CPUs each job asks for (default 8), and `--max-concurrent N` sets how many jobs the workbench hands to Slurm at once (default 4).
- `--time-limit T` sets sbatch's `--time` (default 24:00:00, a provisional choice of the project for molecules of up to about 50 atoms).
- `--mem M` sets sbatch's `--mem`, for example 16G.
- `--poll-seconds S` sets the seconds between checks of the jobs, at least 120.
- `--gpus N` sets the GPUs each GPU job asks for, and `--gpu-type T` sets the type in `--gres`.
- `--mail ADDRESS` asks Slurm to send its own email notices, and `--mail-type` chooses which (default END and FAIL). Slurm sends these emails; the workbench does not.
- `--directive --name=value` adds an extra `#SBATCH` option, such as `--directive --qos=normal`. Options that the workbench writes itself are refused.

Jobs submitted from the command line to a cluster target wait for your approval in the workbench window, because the workbench adds each new cluster target to the approval limits.

## Log in

Run `qcw targets connect <target> --wait 300`.

The workbench first shows the host's key fingerprint in the workbench window. Trust it only when it matches the fingerprint your site publishes. The password and Duo prompts follow in the same window, and a desktop notification names the target. No prompt ever appears in the terminal.

The command shows how many prompts wait for you. It exits with code 0 once you are connected, with code 6 if the time runs out (the login goes on), and with code 4 if the login fails, with the reason.

`qcw targets connect` refuses to run with an actor label (`QCW_ACTOR` or `--actor`), because a login may put a password or Duo prompt in front of you; the service refuses such a request too.

`qcw targets disconnect <target>` closes the login. Jobs keep running on the host.

To remove a trusted host key, for example after the host's key really changed, use the workbench window. A changed key is refused until you remove the old one.

## Connection states

`qcw targets show <target>` prints the state and a message that says what happens next.

- `connected`: your login is open. The workbench submits and checks jobs, no more often than every two minutes.
- `connecting`: the login has started.
- `waiting for you`: a login prompt waits for your answer in the workbench window. Jobs keep running on the host meanwhile.
- `automation only`: your login is closed, and the cluster's automation host checks and submits jobs, and carries requests, that carry no actor label ([the automation-node guide](alliance-automation-node.md)). Jobs and requests that carry an agent's actor label wait until you connect.
- `disconnected`: no connection is open. Jobs keep running there and show their last known state; connect to update them.

## When the connection drops

A dropped connection never marks a job as failed. Jobs keep running on the host, and each job shows its last known state with the time it was last confirmed and the reason it is not current.

When you connect again, the workbench reads each job's state from `squeue`, `sacct` and the job folder, and collects the jobs that finished meanwhile.

`auto_reconnect` makes the workbench reconnect by itself after a drop. Use it only for a host that accepts a login with the key alone: an automatic attempt never answers a password or Duo prompt, and it stops at the first prompt and waits for you. Set it with `--auto-reconnect` when you add the target.

## The engine image

A cluster or an Apptainer workstation needs the engine image as a SIF file. `qcw targets image build <target>` puts the local engine image there over your login, in the background.

The workbench first checks that this computer has room for the image's archive, then uploads it, checks its SHA-256 on the host, and runs `apptainer build`. On a cluster the build runs as a Slurm job (4 CPUs, 8 GB, 2 hours, provisional), because login nodes are shared; on a workstation it runs detached.

`qcw targets show <target>` follows the build. `qcw targets image cancel <target>` cancels it, and running `qcw targets image build` again after a failed or cancelled build tries again.

On a Docker workstation, the same command loads the image with `docker load` and checks that its image ID there matches the local one.

`--image` on `add-slurm` names a SIF file that is already on the cluster instead.

## Demonstrations without an engine image

`--stub` on `add-slurm` or `add-ssh` runs a real remote job whose script only waits a moment. The workbench writes a labelled stand-in result when it copies the output back, so you can try the whole remote flow without an engine image.

## Later start times and run windows

A job with a later start time reaches Slurm with `--begin`. `--delayed-handover` chooses how, and each choice has a caveat:

- `early` (the default): Slurm gets the job at once with its start time, so the job starts even if this computer is off or asleep then. It counts against this target's limit of jobs at once from now until it ends, so jobs submitted later may wait behind it.
- `at-start`: the workbench keeps the job and hands it to Slurm at its start time, so it takes no place in the limit of jobs at once before then. This computer must be on, awake and running the workbench at that time, or the job starts late.

Run windows set the earliest start. Slurm may still start a job after its window closes when the cluster is busy.

## Where the job folders are

Each job's folder on the host is `<root>/jobs/<job id>`, with the job's input, its script, `output/` and `qcw-state/`. The workbench does not delete these folders; the cluster's own scratch purge policy applies.

`qcw targets remove <target>` removes a target that has no queued or running jobs, together with its automation key and image records on this computer. It deletes nothing on the host.

## Documented limits

- An agent that does not set an actor label cannot be detected, so its jobs and requests can use the automation host.
- On Slurm, run windows set the earliest start, and Slurm may start a job after its window closes when the cluster is busy.
- With `early` handover, a job with a later start time holds a place in the limit of jobs at once from handover until it ends; with `at-start`, the workbench must be running at the start time.
- The workbench does not delete remote job folders.
- Workstation targets are Linux machines with Docker or Apptainer; Podman is not supported in version 1.
- A cluster target starts the engine with Apptainer, so a cluster that runs containers only through Pyxis and enroot (`srun --container-image`) cannot run real-engine jobs; stub-engine jobs still run there.
- A host that closes long-held connections needs your approval again after each drop, unless `auto_reconnect` is on and the host accepts the key alone.
- A detached image build on a workstation cannot be stopped by the workbench; cancelling it stops the workbench waiting for it.
