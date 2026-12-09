# UV-Vis tier A0 CPU jobs on a university Slurm cluster, 2026-12-08 and 09

The 60 CPU jobs of UV-Vis tier A0 (six molecules, five methods and HF, gas phase and ethanol) ran on a university Slurm cluster through the workbench, with `python -m qchem_workbench.validation run --profile workstation --tiers uv-vis --uv-vis-a-only --target <cluster> --devices cpu --parallel 16`. The cluster's GPUs are GTX 1080s, which GPU4PySCF cannot use, so the 60 GPU jobs of tier A0 and the 30 GPU jobs of tier A1 were left for a run on a computer with a supported GPU. That run reuses these CPU jobs from the same runs folder. No A0 comparison has been made yet, so this folder records how the CPU half ran and how long it took, not an A0 result.

## What was replaced

- The CILogon user name is `clg_user`, the cluster's SSH host is `<cluster-host>`, the target's name is `<cluster>`, and the compute nodes are `node1` to `node5`.
- The CILogon device-code sign-in lines are removed. The raw files are not committed.

## The cluster

- The cluster runs Slurm 26.05.6 with Pyxis and enroot. Its compute partition has 5 nodes, each with 2 sockets of 8 cores and 2 threads per core (32 CPUs) and 126 GB of memory, and 4 GTX 1080 GPUs per node. The partition has no time limit, and neither the user's association nor the normal QOS sets a per-user limit on jobs or CPUs (`sinfo`, `scontrol show partition`, `sacctmgr show assoc` and `show qos` on 8 December 2026).
- The workbench target asked for 4 CPUs and 8G per job and ran at most 16 jobs at once (64 of the partition's 160 CPUs). Each job reported 4 threads in its engine log.

## The engine image build

- The engine image `qcw-engine:0.4.0` (`sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010`) was uploaded as a 6.4 GB root filesystem. Its first enroot build (Slurm job 5705) ended as `OUT_OF_MEMORY` after 8 minutes, with a peak RSS of 8.0 GB against the build job's 8G limit. Its log showed mksquashfs 4.6.1 killed at 53 per cent. mksquashfs sizes its caches from the node's physical memory (a quarter of 126 GB by default), not from the job's limit.
- The workbench now runs mksquashfs with `-mem 4G` and asks for 16G for a build (`remote/images.py`, `MKSQUASHFS_MEMORY` and `BUILD_MEMORY`, provisional). The second build (Slurm job 5711) finished in about 14 minutes after a 12-minute upload.
- The first build's log could be read only over a separate login. The workbench now copies the last 64 KB of a failed build's output into the target's folder and names the copy in the failure message.

## The run

- The suite submitted the 60 jobs 16 at a time from 00:53:40 UTC on 9 December 2026, and the last result came back at 01:16:55 UTC (23 minutes). The jobs' own times add up to 7454 s, and the span from the first job's start to the last job's end was 1158 s. The rest of the 23 minutes was spent waiting for the workbench to poll the cluster, which it does at most every 2 minutes.
- All 60 jobs completed. They ran on node1 (3 jobs), node2 (27) and node4 (30).
- `job-times.txt` lists each job's time. The longest was benzene with ωB97X-3c in ethanol at 628 s. Pyridine with CAM-B3LYP took 305 s in the gas phase and 389 s in ethanol. Formaldehyde, ethylene and water jobs took 4 to 49 s.
- On 3 December the same pyridine CAM-B3LYP CPU job had not finished after 13 minutes on the local workstation's 12 threads, which put tier A0 at about 10 hours there. On the cluster, the CPU half took 23 minutes.

## Still to run

- Tier A0's 60 GPU jobs and tier A1's 30 GPU jobs, on a computer with a GPU that GPU4PySCF supports, with `--devices gpu` (or no `--devices`) and the same `--runs` folder. That run reuses these CPU jobs and writes the A0 comparison.
