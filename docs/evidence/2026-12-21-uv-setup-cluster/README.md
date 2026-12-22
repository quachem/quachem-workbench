# The uv setup on a university Slurm cluster (2026-12-21)

This folder records a manual check of the uv setup (`remote.setup = "uv"`, docs/decisions.md, "Cluster software on Slurm") on a university Slurm cluster whose own PySCF is 2.14. The cluster's name and the generated user name are redacted.

## The login node

The environment check's facts, read by hand over one interactive login: `uname -m` x86_64, glibc 2.37, curl and wget present, github.com and pypi.org both answered with HTTP 200, and 38 GB free in the home folder.

## The setup

The commands are the ones `propose_uv_setup` writes for that home folder, at commit 748f163 of branch `uv-setup-mode`, and the lock files are that commit's `container/engine/build.lock` and `requirements.lock`. They ran in a login shell with `set -e` on the login node. `setup.log` is their output. They finished in 54 seconds with exit status 0, installed CPython 3.12.16 and the locked packages (PySCF 2.15.1, pyscf-dispersion 1.7.0, geomeTRIC 1.1.1 among them) with every hash checked, compiled nothing, and left 306 MB in `~/quachem/env`, 73 MB in `~/quachem/python` and 24 MB in `~/quachem/bin` after the cache was cleared.

## The job

An r2SCAN-3c single point of water (the geometry of `tests/slurm_cluster/test_cluster_software.py`) ran as Slurm job 7709 on the `compute` partition with 8 CPUs. `job.sh` is the script `slurm_script` wrote for it. The runner was that commit's `src` folder with a `SHA256SUMS` made on the cluster. The same bundle then ran in the published engine image `ghcr.io/quachem/engine:0.7.0-cpu` on the developer's computer, with the same runner files mounted.

| Where | Energy (Eh) | PySCF |
|---|---|---|
| The cluster, uv environment (`result-cluster.json`) | -76.4188858224656 | 2.15.1 |
| The engine image (`result-image.json`) | -76.41888582246557 | 2.15.1 |

The two energies differ by 3e-14 Eh. The cluster's result records `setup: "uv"`, Python 3.12.16 and every package version in its environment record.
