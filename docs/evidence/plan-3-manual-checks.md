# Plan 3 checks by hand

Access to a university Slurm cluster for checks 1 to 6: not arranged yet. The developer arranges access, including permission for automated test jobs, before those checks run (spec section 3, open question about a real-cluster test target). Record the arrangement and its date on this line when it is made.

These checks cover what the in-process fake cluster (`tests/remote_fakes.py`) stands in for: a real login with keyboard-interactive authentication, a real Slurm, real Apptainer or Pyxis and enroot, and a real network that drops. Check 7 ran on 2026-11-27, as its row records. The others have not run, and nothing they would show is claimed here.

The checks marked "needs the targets screen" use the workbench window, where the login prompts are answered; Plan 3 Task 16 built that screen on 2026-11-26.

## For the developer, on a university Slurm cluster

Record the date, the host, what was seen, and pass or fail for each.

| Check | How | Expected | Date | Host | Outcome |
|---|---|---|---|---|---|
| 1. Log in to the cluster (needs the targets screen) | `qcw targets add-slurm hpc --host <login host> --user <generated user name> --root <scratch path>/qcw --partition <partition> --module <apptainer module> --stub`, then `qcw targets connect hpc --wait 1800`, and answer the host-key prompt and the CILogon device-code sign-in in the workbench window | The host-key fingerprint matches the one the cluster publishes; the sign-in prompt links only to the cilogon.org address in the cluster's message; while Slurm has no room for the login pod, the target shows "Waiting for login pod capacity", and if the cluster gives up, it shows no login pod capacity with Connect again, never a failed sign-in; the terminal shows only how many prompts wait; `qcw targets show hpc` reports `connected` | | | |
| 2. The probe's findings | `qcw targets show hpc --json` after check 1 | `connection.facts.tools` lists `sbatch`, `squeue`, `sacct` and `apptainer` (Apptainer after `module load <apptainer module>`), and `facts.user` is the generated user name | | | |
| 3. A stub-engine job end to end | `qcw submit examples/water-opt-freq.toml --target hpc`, approve it in the workbench window, then `qcw jobs wait <job id>` | The job is handed to Slurm, polled no more often than every two minutes, finishes, and its stand-in result is collected; the job folder `<root>/jobs/<job id>` stays on the cluster | | | |
| 4. A dropped connection | Start check 3 again, then unplug the network cable for five minutes while the job runs | The job shows its last known state with the time it was last confirmed and is never marked failed; after reconnecting and approving the login again, it finishes and is collected | | | |
| 5. The engine image | `qcw targets set hpc --engine real`, then `qcw targets image build hpc`, following it with `qcw targets show hpc` | The upload's SHA-256 matches on the cluster, the Apptainer build runs as a Slurm job, and the image state becomes `ready` with the local image ID as its digest | | | |
| 6. One real CPU job | `qcw submit examples/water-opt-freq.toml --target hpc --device cpu` | The job completes with a real result; its provenance names the same image ID as a local result. If the cluster's GPUs are below compute capability 7.0 (GPU4PySCF's minimum), the check uses the CPU; the recorded cluster's GPUs are compute capability 6.1 | | | |
| 7. Real Slurm output as test fixtures | Copy one line each of real `squeue -u <user> -h -o %i:%j:%T:%r`, `sacct -j <id> -X -n -P -o JobID,JobName,State,ExitCode,Reason` and `scontrol -o show job <id>` output | The lines go into `tests/unit/test_slurm_parsing.py` as recorded fixtures with the date and Slurm version (`sinfo --version`), and the parsing tests pass on them | 2026-11-27 | A university Slurm cluster (Slurm 26.05.6) | Done: the recording is in `docs/evidence/2026-11-27-university-cluster-slurm-output/`, and the three lines parse without a change in `tests/unit/test_slurm_parsing.py` |
| 10. The engine through Pyxis and enroot | On a cluster that runs containers with Pyxis: `qcw targets add-slurm pyxis ... --runtime enroot`, `qcw targets image build pyxis`, then a water single point and `examples/water-opt-freq.toml`, each with `--device cpu --target pyxis` | The build job packs the image with `mksquashfs` and the image state becomes `ready`; both jobs complete, and their energies match the same jobs run locally; on a cluster whose GPUs have compute capability 7.0 or more, a GPU job sees the GPU Slurm allocated (`docs/decisions.md`, "Pyxis and enroot on Slurm") | | | |

## Checks that need no cluster

| Check | How | Expected | Date | Outcome |
|---|---|---|---|---|
| 8. Host tests on three systems | Push the branch (with the developer's go-ahead) and read the GitHub Actions host-test job | Passes on Ubuntu 24.04, Windows Server 2025 and macOS 15, with the guard-script and job-script tests run under `sh` on Windows | | |
| 9. The automation node request (only if an automation node is wanted) | Follow `docs/guides/alliance-automation-node.md` and send its request text | Alliance accepts or declines `qcw-remote-guard`; record the answer and its date | | |
