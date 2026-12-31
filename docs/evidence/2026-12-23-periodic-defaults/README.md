# Ordinary crystals at the default settings on a CPU

`run.py` runs a single point whose job input sets nothing but the device, and prints one line, which `results.jsonl` holds. These runs used the CPU, with 8 threads on a cluster.

| Crystal | Commit | Atoms | k-mesh | Mesh | Time (s) | Peak memory (GB) | Result |
|---|---|---|---|---|---|---|---|
| silicon | 1fdb0bb | 2 | 7 × 7 × 7 | 27³ | 348 | 9.0 | completed, PBE gap 0.632 eV |
| quartz, at the earlier cutoff of 426.5 hartree | 1fdb0bb | 9 | 6 × 6 × 5 | 89 × 89 × 97 | 25946 | 23.6 | completed, PBE gap 7.24 eV |
| mgo | f7d9ac1 | 2 | 9 × 9 × 9 | 99³ | 36665 | 11.9 | completed, -79.45295268777396 hartree, PBE gap 4.611 eV |
| quartz at the default cutoff | | 9 | 6 × 6 × 5 | 99 × 99 × 109 | 36944 | 23.6 | completed (`docs/evidence/2026-12-30-periodic-time`) |

An SCF uses more memory when the job has it, so the peak does not measure what a job needs. Quartz had a limit of 32 GB and magnesium oxide one of 16 GB. `results.jsonl` has the lines of the first three.

Magnesium oxide is the ordinary oxide that has to finish at the defaults, and it did. The largest crystal that has finished on a CPU is quartz, with 9 atoms.

These jobs used FFTDF for the SCF. Since 2026-12-24 the runner uses PySCF's multigrid for the SCF of both oxides. `docs/evidence/2026-12-30-periodic-time` has the whole jobs with it, which are only 19% and 1% shorter, and the workbench's estimates against every whole job.
