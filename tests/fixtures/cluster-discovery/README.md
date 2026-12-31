# Fixtures for setting up a cluster from its address

Each file holds what the checks of `src/qchem_workbench/remote/discovery.py` print on one cluster. A line `@@ <check>/<attempt> exit <status>` starts each answer. An attempt that a file does not list is a command the cluster does not have.

- `slurm-26.05.txt` is recorded from a university cluster with Slurm 26.05 on 2026-12-24. The user, cluster and node names are replaced, and so are the node counts and memory sizes, because together they identify the site. The `folders` and `containers` answers are written in the checks' own format from the recorded `df`, `ls` and `srun --help` output, because the recording predates those scripts.
- `slurm-23.11.txt` is constructed from the settings of the test cluster in `container/slurm-test`, whose recorded Slurm 23.11.4 output is in `docs/evidence/2026-11-27-slurm-test-cluster`. These commands were not recorded there.
- `several-accounts.txt`, `no-accounting.txt` and `no-default-partition.txt` are invented.
