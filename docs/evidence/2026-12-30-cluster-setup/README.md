# Setting up a university Slurm cluster from its address (2026-12-30)

This note records a manual run of the setup described in docs/decisions.md, "Setting up a cluster from its address", from the login to a finished job. The cluster runs Slurm 26.05.6 and asks for a browser sign-in. Its name and accounts are left out. The run used development builds of 0.10.0, which still reported version 0.9.2.

| Step | Outcome |
|---|---|
| Sign in from the Targets page | Connected. |
| Read-only checks and proposal | The proposed account and partition were correct. The workbench proposed CPU jobs because the cluster's GPUs are too old for GPU4PySCF. |
| Test job, first try | Failed. Batch jobs on this cluster start without the `module` command. |
| Test job after the fix (commit b66b827) | Passed. |
| Test job with a partition that does not exist | Refused, and the workbench showed Slurm's message. |
| Save as a target and set up the cluster's own PySCF | Completed. |
| Water, HF/def2-SVP single point, CPU | Completed: E = -75.9601233179 hartree with the cluster's PySCF 2.14.0 and Python 3.13.2. |

The job tests the path from the setup to a result. Its energy was not compared with a reference. GPU jobs were not tested, because this cluster has no suitable GPU, and no other cluster has been tried.
