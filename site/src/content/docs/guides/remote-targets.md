---
title: Remote workstations and clusters
description: Run jobs on a Linux workstation over SSH or on a Slurm cluster.
---

The workbench can send jobs to a Linux workstation reached over SSH (Docker or Apptainer) and to a Slurm cluster reached over SSH (Apptainer). It holds one SSH connection per target, which you open and approve yourself. If the connection drops, jobs keep running on the host and the workbench collects them when you reconnect.

The full reference is [docs/guides/remote-targets.md](https://github.com/esot321c/quachem-workbench/blob/main/docs/guides/remote-targets.md) in the repository.

## Add a workstation

```sh
uv run qcw targets add-ssh ws --host ws.example.org --user alex \
  --root /home/alex/qcw --runtime docker --image qcw-engine:0.1.0
```

- `--root` is the workbench's folder on the workstation, as an absolute path.
- `--runtime apptainer --image /path/to/engine.sif` uses Apptainer instead of Docker.
- `--key FILE` names a private key. The workbench also reads `~/.ssh/config`, for example for ProxyJump.
- `--max-concurrent N` sets how many jobs run at once (default 1).

## Add a cluster

```sh
uv run qcw targets add-slurm hpc --host hpc.example.org --user clg_x \
  --root /home/clg_x/scratch/qcw --partition compute --module apptainer/1.4.5
```

- `--partition` and `--account` set the Slurm partition and account.
- `--cpus-per-job` (default 8), `--mem`, `--time-limit` (default 24:00:00, provisional), `--gpus` and `--gpu-type` set what each job asks for.
- `--directive --qos=normal` adds an extra `#SBATCH` line.

## Log in

1. Run `uv run qcw targets connect hpc --wait 300`.
2. Switch to the workbench window. The host's key fingerprint appears there first: trust it only if it matches the one your site publishes.
3. Answer the password, Duo or device-code prompts in the same window. No prompt ever appears in the terminal.
4. Open **Targets and queues** to see the connection. `connected` means the workbench submits and checks jobs.

![The Targets and queues page, with each target's state, queue, jobs at once and run windows](../../../assets/screens/app-targets.png)

## Put the engine on the target

```sh
uv run qcw targets image build hpc
```

The workbench uploads the local engine image, checks its SHA-256 on the host and builds the SIF file there. On a cluster the build runs as a Slurm job, because login nodes are shared. `uv run qcw targets show hpc` follows the build.

## Run a job

On the **New job** form, choose the remote target under **Where and when**. Jobs submitted from the command line to a cluster wait for your approval in the workbench window.

The job page shows the job's last known state and when it was confirmed. If your login closes, the job keeps running, and the workbench reads its state from `squeue`, `sacct` and the job folder when you connect again.

## Try it without an engine image

Add `--stub` to `add-ssh` or `add-slurm`. The remote job then only waits a moment, and the workbench writes a labelled stand-in result, so you can rehearse the whole flow first.

## Limits to know

- Workstations must run Linux with Docker or Apptainer.
- The workbench does not delete job folders on the host. The cluster's own scratch purge policy applies.
- On Slurm, run windows set the earliest start, and a busy cluster may start a job later.
