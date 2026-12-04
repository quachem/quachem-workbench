# Remote targets: SSH workstations and Slurm clusters

The workbench runs jobs on Linux workstations and Slurm clusters reached over SSH. It holds one SSH connection per target, which you open and approve yourself. A dropped connection is a normal event, and jobs keep running on the host.

Login prompts (host key, password, Duo code or device-code sign-in) appear in the workbench window above whichever screen is open, never in the terminal. For a CILogon device code, the prompt shows the sign-in address; sign in there, then choose I have signed in. While the cluster waits for room for your login pod, the target shows "Waiting for login pod capacity", and if there is no room at all it offers Connect again.

## Add a workstation

A workstation is a Linux machine with Docker or Apptainer, which runs one detached container per job:

`qcw targets add-ssh ws --host ws.example.org --user alex --root /home/alex/qcw --runtime docker`

- `--root` is the workbench's folder on the host, an absolute path of plain names.
- Without `--image`, jobs use the engine image that `qcw targets image build` puts on the host. `--image` names a Docker image that is already on the workstation.
- `--runtime apptainer` with `--image /path/to/engine.sif` uses Apptainer.
- `--max-concurrent N` sets how many jobs run at once (default 1).
- `--port N` sets the SSH port (default 22), and `--key FILE` names a private key. The workbench uses your SSH agent and reads `~/.ssh/config` (for ProxyJump, for example) unless you pass `--no-agent` or `--no-ssh-config`. `add-slurm` takes the same four options.

## Add a cluster

A cluster target is a Slurm cluster whose jobs run the engine with Apptainer, or with Pyxis and enroot:

`qcw targets add-slurm hpc --host hpc.example.org --user clg_x --root /home/clg_x/scratch/qcw --partition compute --module apptainer/1.4.5`

- `--runtime enroot` is for a cluster that runs containers with `srun --container-image` instead of Apptainer, such as one whose `srun --help` lists `--container-image` and whose `apptainer` command is missing. The default is `--runtime apptainer`.
- `--module M` loads a module before the job runs; repeat it for several.
- `--partition P` and `--account A` set the partition and account.
- `--cpus-per-job N` (default 8) and `--max-concurrent N` (default 4) set each job's CPUs and how many jobs go to Slurm at once.
- `--time-limit T` sets sbatch's `--time` (default 24:00:00, provisional, for molecules up to about 50 atoms).
- `--mem M` sets sbatch's `--mem`, the memory each job asks for (default 16G, provisional, for molecules up to about 50 atoms). `--no-mem` asks for none, so each job gets the cluster's default, which can be as little as 500 MB. `qcw targets set <target> --mem M` changes it later, and `qcw targets show` warns about a cluster target that asks for none. The engine plans its memory use for 75% of what the job receives.
- `--gpus N` and `--gpu-type T` set each GPU job's GPUs and their type in `--gres`.
- `--poll-seconds S` sets the seconds between job checks, at least 120.
- `--mail ADDRESS` and `--mail-type` (default END and FAIL) ask Slurm, not the workbench, to send its email notices.
- `--directive --name=value` adds an `#SBATCH` option, such as `--directive --qos=normal`; options the workbench writes itself are refused.

Command-line jobs for a new cluster target wait for your approval in the workbench window.

## Log in

Run `qcw targets connect <target> --wait 300`. Trust the host key only when its fingerprint matches the one your site publishes; the password and Duo prompts follow, and a desktop notification names the target. The command exits 0 once connected, 6 if the time runs out (the login continues) and 4 if the login fails.

`qcw targets connect` refuses an actor label (`QCW_ACTOR` or `--actor`), because a login may need a person, and the service refuses such a request too. `qcw targets disconnect <target>` closes the login while jobs keep running. Remove a trusted host key in the workbench window, for example after the host's key really changed; a changed key is refused until then.

## Connection states

`qcw targets show <target>` prints the state and what happens next.

- `connected`: your login is open, and jobs are checked no more often than every two minutes.
- `connecting`: the login has started.
- `waiting for you`: a prompt waits in the workbench window, and jobs keep running.
- `automation only`: your login is closed, and the cluster's automation host submits and checks jobs and requests without an actor label ([the automation-node guide](alliance-automation-node.md)). Those with an agent's actor label wait until you connect.
- `disconnected`: jobs keep running and show their last known state until you connect.

## When the connection drops

A drop never marks a job failed. Each job shows its last known state, when it was last confirmed and why it is not current. On reconnecting, the workbench reads `squeue`, `sacct` and the job folders and collects finished jobs.

`--auto-reconnect` on `add-ssh` or `add-slurm` reconnects by itself after a drop. Use it only for a host that accepts the key alone, because an automatic attempt stops at the first password or Duo prompt and waits for you.

## The engine image

A cluster or Apptainer workstation needs the engine image as a SIF file. `qcw targets image build <target>` checks that this computer has room for the archive, uploads it over your login, checks its SHA-256 on the host and runs `apptainer build`, as a Slurm job on a cluster (4 CPUs, 8 GB, 2 hours, provisional) and detached on a workstation. On a Docker workstation it runs `docker load` and checks the image ID. `qcw targets show <target>` follows the build, `qcw targets image cancel <target>` cancels it, and building again retries. `--image` on `add-slurm` names a SIF file already on the cluster.

An enroot cluster needs the engine image as a `.sqsh` file. The build exports the image's files with `docker export`, uploads them with the image's environment and checks both by SHA-256, and a Slurm job with the same resources packs them with `mksquashfs` (built with zstd, as Ubuntu's package is) on a compute node's local disk. The login node does not need `enroot` or `mksquashfs`, but the compute nodes need both; when `mksquashfs` is missing there, the image state says so. Each job checks that it runs inside the image, because Pyxis runs a job's command on the node itself when the container fails to start, and the workbench reports such a job as failed with that reason. The disk that holds `<root>` needs room for about twice the archive and 1 GB more; check it with `df -h <root>`, which the workbench uses too, rather than a site script such as `diskusage_report`.

## Demonstrations without an engine image

`--stub` on `add-slurm` or `add-ssh` runs real remote jobs whose script only waits a moment, and the workbench writes a labelled stand-in result when it copies the output back.

## Later start times and run windows

A job with a later start time reaches Slurm with `--begin`, and `--delayed-handover` chooses how:

- `early` (default): Slurm gets the job at once, so it starts even if this computer is off then, but it holds a place in the target's limit of jobs at once until it ends.
- `at-start`: the workbench hands the job over at its start time, so this computer must be on, awake and running the workbench then.

## Where the job folders are

Each job's folder on the host is `<root>/jobs/<job id>`, with its input, script, `output/` and `qcw-state/`. The workbench never deletes these folders, so the cluster's scratch purge policy applies. `qcw targets remove <target>` removes a target with no queued or running jobs, with its automation key and image records on this computer, and deletes nothing on the host.

## Documented limits

- An agent that sets no actor label cannot be detected, so its jobs and requests can use the automation host.
- Run windows set the earliest start, and a busy Slurm cluster may start a job after its window closes.
- The workbench does not delete remote job folders.
- Workstations need Docker or Apptainer; Podman is not supported in version 1.
- A host that closes long-held connections needs your approval after each drop, unless `auto_reconnect` is on and the host accepts the key alone.
- The workbench cannot stop a detached image build on a workstation; cancelling only stops the wait.
- The real engine ran through Pyxis and enroot on a cluster on 2026-12-03, and its CPU energies matched local runs to 6e-14 Eh ([manual check 10](../evidence/plan-3-manual-checks.md)). Probes on that cluster checked each step ([evidence](../evidence/2026-12-03-pyxis-enroot-probes/README.md)).
- GPU jobs through enroot keep their `--gres` request and rely on enroot's NVIDIA hook, which is untested until a cluster with supported GPUs is available.
- A `.sqsh` file named with `--image` must contain a `/qcw-image` file (any content), because each job checks that the file exists to tell that it runs inside the image; without it every job fails as one that ran outside the engine image. Its files must be world-readable, because jobs run as you.
- Old engine images are not deleted on the host; each engine version adds a file of about 4–5 GB.
