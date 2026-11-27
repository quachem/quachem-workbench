# Slurm output recorded on a university Slurm cluster, 2026-11-27

`scripts/record-slurm-output.sh` ran against a university Slurm cluster's SSH host on 2026-11-27 at 16:13:23 UTC, after a CILogon device-code sign-in. It runs `sinfo`, `scontrol show partition`, the workbench's `squeue` and `sacct` formats, `scontrol -o show job`, a tool search on `PATH` and `sinfo` for GPUs, and `slurm-output.txt` holds the output. This is Plan 3 manual check 7 in `docs/evidence/plan-3-manual-checks.md`.

## What was replaced

- The CILogon user name is `clg_user`, including in job names (`login-clg_user`), the host name (`login-node-clg-user`) and paths (`/home/clg_user`).
- Host and node names are `login-node-clg-user`, `node[1-5]`, `node2`, `service-node` and `login-node[1-2]`, and the account is `<account>`.
- The `scontrol show partition` lines are removed, and the node-state counts in `sinfo` and the GPU model and counts in the GRES lines are placeholders, because together they identify the site.
- The numeric user and group ID is 1000, and the internal address of the submitting node is `192.0.2.1`, from the documentation range.
- The CILogon device-code lines (the sign-in address and its code) are removed.
- In the login job's `SubmitLine`, the container image path, the list of mounted site folders and the list of passed variables are `<site image>.sqsh`, `<site mounts>` and `<site variables>`.
- The raw file is not committed. The real Slurm 26.05 lines are fixtures in `tests/unit/test_slurm_parsing.py`.

## Findings

- Slurm is 26.05.6.
- Accounting is on: `sacct -j 3473` returned a row. The probe line `sacct -j 1` printed `1|FAILED` because a job 1 exists on the cluster, so that line shows nothing about how `sacct` answers for a missing job.
- Each SSH login is a Slurm job in the partition `login`. Job 3473 is `login-clg_user`, started with `salloc` and `srun` using Pyxis and enroot (`--container-image=...sqsh`).
- `apptainer` and `singularity` are not on `PATH`, and there is no `module` command. The cluster runs containers through Pyxis and enroot (`srun --container-image`), which the workbench's Slurm executor does not support. The executor writes an Apptainer command line (`docs/decisions.md`, "The university cluster runs containers with Pyxis and enroot").
- The GPUs have compute capability 6.1, below the 7.0 of the GPU4PySCF wheels, so a job there would run on the CPU.
- There is no `/scratch` folder. `HOME` is `/home/clg_user`.
- The `compute` partition is the default (`compute*`). The `login` partition shares its nodes and adds the login nodes.
- The `squeue` line, the `sacct` line and the `scontrol -o show job` line of Slurm 26.05.6 parse in the workbench without a change (`tests/unit/test_slurm_parsing.py`, tests named `test_real_slurm_26_05_...`). The recorded `scontrol` line is cut off by the recorder at its length limit, inside the `SubmitLine` field.
