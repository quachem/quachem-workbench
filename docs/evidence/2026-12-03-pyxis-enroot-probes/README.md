# Pyxis and enroot probes on a university Slurm cluster, 2026-12-03

A university Slurm cluster runs containers only through Pyxis and enroot (`srun --container-image=<file>.sqsh`) and offers no Apptainer, as the [2026-11-27 recording](../2026-11-27-university-cluster-slurm-output/README.md) found. Six probe runs and an SSH channel test on 3 December 2026, between 05:22 and 06:54 UTC, checked what the workbench needs to run its engine image there. They set the design of the `enroot` runtime (`docs/decisions.md`, "Pyxis and enroot on Slurm"). The cluster runs Slurm 26.05.6 and enroot 4.2.1.

`probe-output.txt` holds the redacted output of every run. `scripts/` holds the probe scripts and the channel test with the same replacements. Probes 1 to 5 each ran from Git Bash over one SSH connection and submitted one or two small batch jobs (1 or 2 CPUs, 1 or 2 GB, up to 10 minutes). Probe 6 ran in an interactive session on the login node, and its script was not kept, so its output is the record. It built a small `.sqsh` with `mksquashfs` as probe 5 does, with an `etc/environment` holding a `PATH` that starts with `/opt/venv/bin` and `QCW_FROM_IMAGE=yes`, and a `/qcw-image` file holding `sha256:test`, and ran it four times with the options named in its sections.

## What was replaced

- The CILogon user name is `clg_user`, including in job names (`login-clg_user`), the login pod's host name (`login-node-clg-user`) and paths (`/home/clg_user`).
- The compute node is `node2`, the login nodes excluded in the login job are `<login nodes>`, the SSH host alias is `<host>` and the Slurm account is `<account>`.
- The numeric user and group ID is 1000. The submitting node's address is `192.0.2.1` and the file server's address is `192.0.2.10`, both from the documentation range, and the file server's export path is `<export>`.
- In the login job's `SubmitLine`, the site's container image path, its list of mounted folders and its list of passed variables are `<site image>.sqsh`, `<site mounts>` and `<site variables>`. The site image path is `<site image>.sqsh` everywhere else too.
- Probe 5 printed the site's task prolog. Only a one-line description of it is kept: it is a bash script that prints exports setting `SLURM_TMPDIR=/tmp`, `XDG_CACHE_HOME` and `XDG_RUNTIME_DIR` under `/tmp/cache`, and `SLURM_CONF`.
- The CILogon device-code sign-in lines (the sign-in address and its code) are removed, as are the entries of the home folder in probe 3 and a look at unrelated site folders in probe 6's session.
- In `scripts/channels.py` the host, the user name and the `known_hosts` path are `<host>`, `<user>` and `<known_hosts>`.
- The raw files are not committed.

## Findings

- The login node has no `enroot`, `mksquashfs` or `apptainer`, and no `module` command. The compute node has `/usr/bin/enroot` and `/usr/bin/mksquashfs`, and `srun --help` lists the Pyxis options (probe 1).
- `enroot import` fails on the compute node with `enroot-aufs2ovlfs: failed to set capabilities: Operation not permitted`, both through `srun --container-image=docker://...` and run directly (probe 2).
- The site's task prolog (`/etc/slurm/task_prolog.sh`) runs inside the container. Without `/etc/slurm` mounted, the container step fails with `TaskProlog failed status=1` (probe 1). With it mounted, an image without `bash` fails with status 127 (probe 4, Alpine), and an image with `bash` runs (probe 5, Ubuntu base).
- `mksquashfs <root> <file> -noappend -all-root -comp zstd -processors <n>` on the compute node packs a flat root filesystem in 1 s (3.5 MB Alpine archive) and 9 s (30 MB Ubuntu base archive), with every file owned by root (probes 3 to 5).
- enroot mounts the entries of the image's `/etc/fstab`. The Alpine image's `/dev/cdrom` entry stops the container with `enroot-mount: failed to mount: /dev/cdrom ...` (probe 3). With an empty `etc/fstab` the image starts (probes 4 and 5).
- When the container fails to start, Pyxis prints its error and runs the command on the node itself: probes 2 and 3 show the node's Ubuntu 24.04.5 and a missing `/bundle` after the error. A job must therefore check that it runs inside its image.
- A `.sqsh` file in the home folder runs, the mounted folder is readable and writable at `/bundle`, and the user stays uid 1000 with `--no-container-remap-root` (probe 5). With `--container-readonly` and `--no-container-mount-home` the root filesystem is read-only (probe 5, probe 6 section B).
- enroot sets the environment from the image's `etc/environment`, and the job's own variables pass into the container: `QCW_FROM_IMAGE=yes` from the image, and `OMP_NUM_THREADS`, `QCW_FROM_JOB` and `SLURM_JOB_ID` from the job. The image's `PATH` and `HOME` win over the job's (probe 6 section A).
- `--container-workdir=/bundle` sets the working folder, and `/qcw-image` reads back as the image wrote it (probe 6 section A).
- With `--container-readonly`, `/tmp` (a private tmpfs) and the mounted `/bundle` stay writable while `/` is read-only (probe 6 section B). `--container-unshare=net` leaves only the loopback interface (probe 6 section C).
- A job's `/tmp` is the node's local disk (398 GB, `SLURM_TMPDIR=/tmp`), and the home folder has a 5 GB quota, which `df` and the site's `diskusage_report` both show (probe 2).
- The compute node reaches the internet (HTTP 200 from pypi.org, probe 1); the workbench does not rely on it.
- One SSH connection to the login gateway carries three exec channels in turn, two at once, and an SFTP session, as the workbench's connection opens them (`scripts/channels.py`).

## What the probes do not show

- No GPU job ran: the cluster's GPUs are below the compute capability that GPU4PySCF needs, so enroot's NVIDIA hook is untested.
- The workbench's own engine image (about 9 GB) has not been built or run there. The manual check that does so is check 10 in `docs/evidence/plan-3-manual-checks.md`.
