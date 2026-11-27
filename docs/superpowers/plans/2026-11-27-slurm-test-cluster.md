# The containerised Slurm test cluster

**Goal:** The Slurm executor is tested against a real Slurm cluster in Docker, reached over SSH, on the development machine and in continuous integration (spec section 6, "Testing on clusters", and the integration row of spec section 7). The tests drive the project's own `ConnectionHub` and `SlurmExecutor` through asyncssh, so every change is checked against real `sbatch`, `squeue`, `sacct`, `scontrol` and `scancel` output.

**Architecture:** One image, built from Ubuntu 24.04 pinned by digest and Ubuntu's own packages (`slurm-wlm`, `slurmdbd`, `munge`, `mariadb-server`, `openssh-server`), runs as three containers on one Docker network: `qcw-slurmtest-db` (MariaDB for accounting), `qcw-slurmtest-ctl` (`slurmctld`, `slurmdbd` and `sshd`, the login node) and `qcw-slurmtest-c1` (`slurmd`, the compute node). A named volume holds `/home`, so the login node and the compute node see the same job folders, as a cluster's shared file system does. `container/slurm-test/compose.yaml` defines the cluster, and `scripts/slurm-test-cluster.sh up|down|status` starts it, waits until `sinfo` reports the node idle and `sacctmgr` knows the test user, and writes the test user's SSH key and the port to `container/slurm-test/.state/` for the tests.

**Engine stand-in:** The engine needs a GPU image, so the cluster does not run it. Most tests use the target's `engine = "stub"`, whose job script sleeps and whose result the workbench writes, so the Slurm path is exactly the one a stub target takes. One test uses `engine = "real"` with an `apptainer` shim on the nodes: the shim checks the arguments the job script gives it, records them in the job's `output/` folder and exits with the status the test asks for. This covers the job script's Apptainer line and the runner's exit-code handling under real bash and Slurm, and leaves the container runtime itself untested (recorded in `docs/decisions.md`).

**Tests:** `tests/slurm_cluster/`, marked `slurm_cluster` and skipped unless `container/slurm-test/.state/cluster.json` exists or `QCW_SLURM_CLUSTER` names it. The hub and executor share a clock that runs in real time plus an offset the test advances, so the two-minute poll gate is honoured without waiting two minutes. A dropped connection is a TCP relay in the test process that the test cuts, so the drop looks to asyncssh as it would on a real network.

**Tasks:**

- [x] 1. The image, the compose file and the script; the cluster comes up and `sacct` answers.
- [x] 2. Tests: connecting and the probe (target check), submit and poll to completion with stage-out, cancel from the workbench, a job killed at its time limit, a job cancelled from outside, a failing job script, reconciliation after a dropped connection, `find_submission` after a restart, `reschedule` and `set_priority` on a held job, and the Apptainer shim path.
- [x] 3. Fix any executor bug real Slurm shows, each with a unit test (none found).
- [x] 4. CI job in `.github/workflows/slurm-cluster.yml` on ubuntu-24.04.
- [x] 5. README, `docs/decisions.md` (the stand-in, the image packages and their licences, the cluster's limits) and the roadmap.
