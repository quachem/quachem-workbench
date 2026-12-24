# UV-Vis tier A0 CPU jobs on a university Slurm cluster, 2026-12-08 and 09

The 60 CPU jobs of UV-Vis tier A0 (six molecules, five methods and HF, gas phase and ethanol) ran on a university Slurm cluster through the workbench, with `python -m qchem_workbench.validation run --profile workstation --tiers uv-vis --uv-vis-a-only --target <cluster> --devices cpu --parallel 16`. The cluster's GPUs are GTX 1080s, which GPU4PySCF cannot use, so the 60 GPU jobs of tier A0 and the 30 GPU jobs of tier A1 were left for a run on a computer with a supported GPU. That run reuses these CPU jobs from the same runs folder. This section records how the CPU half ran and how long it took. The GPU half and the comparison are in `../2026-12-09-validation-workstation-a-only` (before the Davidson fix) and `../2026-12-09-uv-vis-davidson-space` (after it, 60 of 60 pass).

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

## Tiers B and C on the CPU, image 1b1ab36f (9 to 11 December 2026)

Tiers A1, B and C then ran on the cluster's CPUs with `--uv-vis-device cpu --devices cpu`, on the same image, `qcw-engine:0.4.0` (`sha256:1b1ab36f…`). This image predates the UV-Vis Davidson fix (#52, #55), so the results below are the results for that image only. The rerun on the fixed image, `qcw-engine:0.4.1`, is below. The tier A1 jobs of this run are not reported, because the A1 reference data changed after they ran; the rerun replaces them.

- 750 jobs ran from 9 December at 01:58 UTC, first 16, then 32, then at most 16 jobs at once with 8 CPUs each: 128 of the partition's 160 CPUs. The jobs' own times add up to 924 hours, and the span from the first job's start to the last job's end was 65 hours.
- Tier B's 600 jobs took a mean of 521 s each with 4 CPUs, and the longest took 7992 s. Tier C's structure optimisations took 15 to 105 minutes each. Its 60 UV-Vis jobs on the dyes took 5.0 to 23.7 hours each. Twelve anthraquinone jobs reached the 24-hour Slurm time limit with 4 CPUs and completed when they were run again with 8 CPUs and a 72-hour limit (`--retry-failed scheduler_time_limit`).
- Tier B: 10 jobs stopped with `excited_states_not_converged`, where 1 or 2 states did not converge in 100 iterations. Four were DFT jobs: diazirine CAM-B3LYP singlets, tetrazine PBE0 triplets, and cyclopentadienethione B3LYP and HF singlets. Six were HF jobs: acetone, formaldehyde, isobutene and oxalyl fluoride triplets, and pyrazine and tetrazine singlets. Tier B reports them as errors. The fixed image retries unconverged states.
- Tier B: 45 triplet jobs stopped because the restricted reference is unstable toward triplets. 34 of them are HF jobs; the others are ccl2, criegee_intermediate, nitroxyl, nitrosomethane and diazirine with one or more functionals. The tier counts their states as not computed (docs/decisions.md).
- Tier B deviations from the QUESTDB TBE/AVTZ, mean signed (MSD) and mean absolute (MAD), in eV:

| Method | Valence singlets MSD / MAD (n) | Valence triplets MSD / MAD (n) | Rydberg MSD / MAD (n) |
|---|---|---|---|
| CAM-B3LYP/def2-TZVP | +0.147 / 0.298 (145) | −0.462 / 0.468 (127) | +0.856 / 0.888 (151) |
| PBE0/def2-TZVP | +0.047 / 0.296 (147) | −0.535 / 0.535 (118) | +0.719 / 0.753 (152) |
| B3LYP/def2-TZVP | −0.042 / 0.294 (143) | −0.486 / 0.486 (128) | +0.500 / 0.573 (151) |
| ωB97X-3c/vDZP | +0.235 / 0.314 (147) | −0.312 / 0.342 (129) | +0.760 / 0.787 (152) |
| HF/def2-TZVP | +0.789 / 0.883 (126) | −0.826 / 1.155 (31) | +1.680 / 1.691 (124) |

  The Rydberg states lie too high because def2-TZVP has no diffuse functions, which Rydberg states need. This is expected for the step's default basis.
- Tier C: all 30 dyes completed in the gas phase and in the solvent of the measurement. Against the measured band maxima, the gas phase gives MSD +0.645 eV and MAD 0.648 eV, and IEF-PCM gives MSD +0.330 eV and MAD 0.374 eV (n = 30 each).

## Tiers A1 and B on the fixed image (11 December 2026)

Tiers A1 and B ran again on the cluster's CPUs on `qcw-engine:0.4.1`, the image with the Davidson fix (`--uv-vis-tiers a1,b --uv-vis-device cpu`): 630 jobs in 17.3 hours, 65 hours of job time. All 30 tier A1 rows pass against Sarkar et al. 2021. Every tier B job that did not converge on the pre-fix image converges on this one. Six tier B jobs gave no result there and ran again locally (next section).

Tier B deviations from the QUESTDB TBE/AVTZ on this image, mean signed (MSD) and mean absolute (MAD), in eV:

| Method | Valence singlets MSD / MAD (n) | Valence triplets MSD / MAD (n) | Rydberg MSD / MAD (n) |
|---|---|---|---|
| CAM-B3LYP/def2-TZVP | +0.143 / 0.295 (147) | −0.456 / 0.462 (122) | +0.853 / 0.884 (150) |
| PBE0/def2-TZVP | +0.047 / 0.296 (147) | −0.530 / 0.530 (115) | +0.725 / 0.757 (151) |
| B3LYP/def2-TZVP | −0.048 / 0.296 (145) | −0.489 / 0.489 (131) | +0.499 / 0.571 (150) |
| ωB97X-3c/vDZP | +0.235 / 0.314 (147) | −0.312 / 0.342 (129) | +0.760 / 0.787 (152) |
| HF/def2-TZVP | +0.849 / 0.941 (137) | −0.861 / 1.146 (35) | +1.767 / 1.777 (128) |

These statistics leave out the six jobs of the next section, which completed later and pair without a problem.

## Six tier B jobs on engine 0.4.3, run locally (12 December 2026)

Six tier B jobs of the rerun on the fixed image (`qcw-engine:0.4.1`) did not give a result on the cluster:
- Three HF triplet jobs (cyclopropene, hydrogen_peroxide, isobutene) wrote a valid result, but the workbench service of that run was older than the result format and could not read it (`result_unreadable`).
- Three singlet jobs (diazirine B3LYP, diazirine HF, tetrazine HF) stopped as `ground_state_unstable`. Those references are internally stable (`mf.stability`), and plain PySCF gives their roots. The step's check had read zero modes of a linearly dependent Davidson space as an instability.

Engine 0.4.2 (#66) counts a dropped root as an instability only when the projected A + B has a negative direction. Engine 0.4.3 (#67) returns every root a symmetry sector asks for when a zero mode is lost, and fails the step if a placeholder would reach the reported states. All six jobs then ran again on the local CPU with `qcw-engine:0.4.3` (`sha256:98fe1b63…`), through `qcw run` with the same inputs, one at a time on 6 cores, with no GPU. No new engine image went to the cluster.

| Job (def2-TZVP, CPU) | Outcome | Time | Retries | Ground state (Eh) |
|---|---|---|---|---|
| cyclopropene HF triplets | completed | 45 s | 0 | −115.867216017 |
| diazirine B3LYP singlets | completed | 392 s | 0 | −148.777869918 |
| diazirine HF singlets | completed | 261 s | 1 | −147.889637924 |
| hydrogen_peroxide HF triplets | completed | 31 s | 0 | −150.840583191 |
| isobutene HF triplets | completed | 2139 s | 2 | −156.170158208 |
| tetrazine HF singlets | completed | 448 s | 0 | −294.698930017 |

The ground-state energies equal those of the cluster jobs. The suite's own tier B code paired each job's states with QUESTDB, with the molecule's other spin taken from the 0.4.1 run. Every row now pairs without a problem:
- diazirine B3LYP: 8 safe states, MSD −0.228 eV and MAD 0.441 eV.
- The HF rows pair 3 to 9 safe states each. Their triplets are not computed where the RHF reference is unstable for triplets: diazirine (4 states) and tetrazine (7 states).

With these six results, tier B has no remaining errors: 594 jobs ran on `qcw-engine:0.4.1` on the cluster, and these six on `qcw-engine:0.4.3` locally. The 0.4.3 engine differs from 0.4.1 only in how the step reads a dropped root, and the six ground-state energies agree to 1e-9 Eh.

## Tier C carry-over check on the fixed image (11 December 2026)

Ten tier C jobs ran again on the cluster with `qcw-engine:0.4.1` (`sha256:68463596…`): five dyes, gas phase and solvent, each with its structure optimised again on that image. The dyes span the set from small to large: co_h, co_7_oh, ab_h, ab_4_no2 and aq_2_oh. The suite compared each job's ten singlet states, in energy order, with the same job on the pre-fix image (`sha256:1b1ab36f…`):

| Job | States | Largest energy difference (eV) | Largest oscillator strength difference |
|---|---|---|---|
| co_h gas | 10 | 4.68e-10 | 1.15e-07 |
| co_h solvent | 10 | 3.73e-10 | 5.19e-08 |
| co_7_oh gas | 10 | 4.97e-10 | 4.70e-08 |
| co_7_oh solvent | 10 | 2.15e-09 | 8.66e-08 |
| ab_h gas | 10 | 3.34e-10 | 9.01e-08 |
| ab_h solvent | 10 | 3.24e-10 | 5.51e-08 |
| ab_4_no2 gas | 10 | 3.51e-10 | 4.87e-08 |
| ab_4_no2 solvent | 10 | 3.57e-10 | 6.44e-08 |
| aq_2_oh gas | 10 | 2.31e-08 | 2.11e-07 |
| aq_2_oh solvent | 10 | 1.80e-10 | 1.88e-07 |

Every state agrees within 2.3e-8 eV and 2.2e-7 in oscillator strength, far inside the agreed 1e-4 eV and 1e-4. So the tier C results above, on the pre-fix image, carry over to the fixed engine.

The workbench had copied back seven of the ten results. The cluster login closed before it could copy the other three, and those three jobs had completed in Slurm (exit code 0). Their states were read from the job folders on the cluster over a separate read-only login.
