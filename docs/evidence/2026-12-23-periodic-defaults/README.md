# Ordinary crystals at the default settings on a CPU

`run.py` runs a single point whose job input sets nothing but the device, and prints one line, which `results.jsonl` holds. The runs use 8 threads on a cluster.

| Crystal | Commit | Atoms | k-mesh | Mesh | Time (s) | Peak memory (GB) | Result |
|---|---|---|---|---|---|---|---|
| silicon | 1fdb0bb | 2 | 7 × 7 × 7 | 27³ | 348 | 9.0 | completed, PBE gap 0.632 eV |
| mgo, quartz | | | | | | | not finished |

An SCF uses more memory when the job has it, so the peak is above the least memory that the workbench estimates.
