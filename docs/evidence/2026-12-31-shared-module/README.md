# The shared quachem-engine module on a university Slurm cluster (2026-12-31)

This folder records a manual check of the module that a cluster's operators can install for every user (`cluster-module/`, docs/decisions.md, "Cluster software on Slurm"). The cluster uses Lmod 9.4.5, and its own PySCF is 2.14. The cluster's name and the generated user name are redacted.

## The installation

`install.sh` from the archive that `scripts/cluster_module.py` writes ran on a login node without root, with `--prefix` in a scratch folder and `--python` naming a CPython 3.12.16. `install.log` is its output. Every file passed its SHA-256 check, the hydrogen molecule gave −1.116759 Eh, and the folder takes 381 MB. The lock files were those of engine 0.10.1, which engine 0.11.0 keeps unchanged.

The cluster's default `python3` is 3.11, and the script refused it with the reason. A second installation with the cluster's own python/3.12.4 module gave the same hydrogen energy, and its Python and PySCF also ran in an empty environment, with no module loaded. The job below used the first installation.

## The check

The module file was linked into a folder on the user's module path. `check.txt` is what the workbench's environment check (`check_lines`) printed for a target that uses the module.

## The job

An r2SCAN-3c single point of water, the same molecule as in `docs/evidence/2026-12-21-uv-setup-cluster`, ran as Slurm job 13820 on the `compute` partition with 8 CPUs. `job.sh` is the script `slurm_script` wrote for it.

| Where | Energy (Eh) | PySCF |
|---|---|---|
| The cluster, shared module (`result.json`) | -76.41888582246553 | 2.15.1 |
| The engine image (2026-12-21) | -76.41888582246557 | 2.15.1 |

The two energies differ by 4e-14 Eh. The result records the module, Python 3.12.16 and every package version.

## What this does not cover

The script and the job were run by hand over one login, so the workbench's own connection was not part of this check. Nobody has tried the GPU packages (`--gpu`), Environment Modules, or an installation made with a centre's own tools.
