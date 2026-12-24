# Ordinary crystals at the default settings on a CPU

`run.py` runs a single point whose job input sets nothing but the device, and prints one line, which `results.jsonl` holds. These runs used the CPU, with 8 threads on a cluster.

| Crystal | Commit | Atoms | k-mesh | Mesh | Time (s) | Peak memory (GB) | Result |
|---|---|---|---|---|---|---|---|
| silicon | 1fdb0bb | 2 | 7 × 7 × 7 | 27³ | 348 | 9.0 | completed, PBE gap 0.632 eV |
| quartz, at the earlier cutoff of 426.5 hartree | 1fdb0bb | 9 | 6 × 6 × 5 | 89 × 89 × 97 | 25946 | 23.6 | completed, PBE gap 7.24 eV |
| mgo, and quartz at the default cutoff | | | | | | | not finished |

An SCF uses more memory when the job has it, so the peak does not measure what a job needs. Quartz had a limit of 32 GB. Its row comes from the report of the run, and `results.jsonl` does not have its line yet.
