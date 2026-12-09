# Slurm test cluster and Linux host checks, 2026-11-27

The user name and address of the Linux host are replaced with `<user>` and `<lan-host>`, and local paths with `<home>` and `<repo>`. No credential appears in these files.

## The Slurm test cluster

- `local-docker-desktop.txt` records `uv run --extra app pytest tests/slurm_cluster -m slurm_cluster -v` against the cluster on Docker Desktop 29.5.2 (WSL2) on the Windows 11 development machine, on branch `slurm-test-cluster`, with the Slurm tests that assert the source of each record, the folder-fallback tests and the SSH workstation tests.
- `slurm-23.11-output.txt` records sbatch, squeue, sacct and scontrol output from the cluster, made by `scripts/slurm-test-cluster-record.py`, which `tests/unit/test_slurm_parsing.py` uses as fixtures.
- `linux-host-over-lan.txt` records the same command, with the suite's first version, on the development machine against the same cluster started on a native Linux Docker host (Ubuntu 24.04.5, kernel 6.8, 24 cores, Docker 28.4.0, Compose 2.3.3), with the login node's sshd published on the local network (`QCW_SLURMTEST_SSH_BIND=0.0.0.0 QCW_SLURMTEST_SSH_PORT=22722`) and `QCW_SLURM_CLUSTER` set to the copied `cluster.json`: 16 passed. The cluster was torn down afterwards with `scripts/slurm-test-cluster.sh down`.
- The suite found no executor bug. Bringing the cluster up found two problems in the cluster itself, which were fixed before these runs: slurmd failed every job step until Docker's init process ran as PID 1, and the Linux host's older Compose refused `cgroup: private` and `up --wait-timeout` (docs/decisions.md, "The containerised Slurm test cluster").

## The SSH workstation executor against the Linux host

The workbench ran on the development machine from this branch, with a temporary data folder (`QCW_HOME` in a scratch folder) and its service started by the command line. The login used the Windows OpenSSH agent through asyncssh, with `~/.ssh/config` read, and the host key already in `~/.ssh/known_hosts`, so no prompt appeared.

1. `qcw targets add-ssh ws380 --host <lan-host> --user <user> --root /home/<user>/qcw-test/ws --runtime docker --image qcw-engine:0.1.0 --stub` added the target.
2. `qcw targets connect ws380 --wait 60` reported "connected: Connected to <lan-host> as <user> ... The workbench checks this target's jobs no more often than every 2 minutes." `qcw targets show ws380 --json` reported the probe's facts: user `<user>`, 24 CPUs, tools `docker`, `setsid` and `tar`, no GPUs, and the target available.
3. `qcw run examples/water-opt-freq.toml --target ws380 --device cpu --out <scratch>/ws380-project --timeout 360` submitted one job and waited. It finished with "completed: E = -76.1305314079 hartree" and the line "STAND-IN VALUES from the stub engine: no calculation was run". `qcw jobs list` showed the job as finished on target ws380.
4. On the host, the job folder `~/qcw-test/ws/jobs/53159034-5152-41c0-9e9b-aa41606e71d0/` held `bundle.json`, `job.sh` and `qcw-ws.sh` (stage-in) and `qcw-state/` with `pid`, `identity`, `start.lock`, `started_at`, `finished_at`, `job.log` and `exit_code` 0, which the workbench copied back (stage-out) before writing the stand-in result.
5. `qcw targets disconnect ws380` and `qcw service stop` ended the session.

This checks the workstation path with the stub engine: target check, stage-in, the detached start with `setsid nohup`, polling through `qcw-ws.sh status`, stage-out and the result. A real CPU job needs the engine image on the host, which `qcw targets image build ws380` loads with `docker load` as `qcw-engine:<version>`. The developer's rules for that host on 2026-11-27 allowed only Docker objects named `qcw-slurmtest-*`, so the image was not loaded and no real job ran there; the engine itself needs no GPU for a CPU job.

`qcw targets show ws380` kept reporting "engine image unknown: The target runs qcw-engine:0.1.0; the workbench checks it when you connect" after the login and after the job, although a stub target runs no image. The job was not affected. Since this check, a stub target reports the image state `stand_in` with the message "This target runs the stand-in engine, so it needs no engine image. Its jobs get labelled stand-in results; no calculation is run." in the API, `qcw targets show` and the targets screen (`tests/unit/test_api_remote.py`).

## Registry fetches with the upload as fallback, 2026-12-09

The cluster's compute node stands for one without internet access: the `apptainer` shim's `pull` fails with Apptainer's network error, and the node has no `curl`. On Docker Desktop on the development machine, `test_an_apptainer_build_job_that_cannot_reach_ghcr_falls_back_to_the_upload` ran a build job that tried `apptainer pull` by manifest digest, exited 75, and was followed by the upload and an `apptainer build` job whose SIF the workbench recorded as ready. `test_the_enroot_image_build_packs_the_upload_with_mksquashfs_on_the_compute_node` likewise ran the enroot build job's layer download first, which exited 75 because the node has no `curl`, and then the upload. The full suite passed (30 tests). A download from a reachable GHCR is not exercised here; the manual checks of the registry paths cover it.

## Pinned .deb files during the snapshot outage, 2026-12-09

The snapshot service answered 500, 502 and 503 to most requests, so the image's build no longer reads a package index: `container/slurm-test/install-debs.sh` installs the 72 `.deb` files of `apt-debs-amd64.txt` (written by `scripts/apt-debs.sh 20261125T000000Z slurm-test`), each checked by SHA-256 and tried from the snapshot's pool, Launchpad and archive.ubuntu.com in turn. On Docker Desktop a build fetching one file at a time took 36 minutes (21 files from the snapshot, 36 from Launchpad, 15 from archive.ubuntu.com), and the suite passed against that image (30 tests). Eight downloads at a time and seven rounds per file cut the build to 22 minutes, most of it one file that no source served for 18 minutes; archive.ubuntu.com answers 404 for versions it has replaced, so it cannot stand in for the other two for every file.
