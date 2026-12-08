# Script-job container probe

This probe checks the container behaviours that the script-job design relies on (plan `docs/superpowers/plans/2026-12-03-custom-script-jobs.md`, Task 1) before any code depends on them. It was run on 2026-12-08 on the development machine (Windows 11, Docker Desktop with WSL2, RTX 3070).

- Image: `qcw-engine:0.4.0`, ID `sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010`.
- Files: `probe.py` runs inside the container and prints one line per check; `probe.sh` builds a bundle folder with `bundle.json` and `output/` and runs the image; `probe-local.txt` is the saved output of `bash probe.sh`.
- Container flags: `--network none --read-only --tmpfs /tmp:rw,exec,size=8g -v B:/bundle:ro -v B/output:/bundle/output -e HOME=/tmp -e CUPY_CACHE_DIR=/tmp/qcw-cupy -e PYSCF_MAX_MEMORY=1234`, with no `/cache` volume. The probe folder is mounted read-only at `/probe`.

## Results

| Check | Expected | Docker CPU | Docker `--gpus all` |
|---|---|---|---|
| `bundle.json` writable | read-only error | `OSError: [Errno 30] Read-only file system` | same |
| `output/` writable | yes | yes | yes |
| Network | `OSError` | `OSError: [Errno 101] Network is unreachable` | same |
| `/tmp` writable | yes | yes | yes |
| Image writable (`/opt/venv`) | `OSError` | `OSError: [Errno 30] Read-only file system` | same |
| `PYSCF_MAX_MEMORY` in PySCF | 1234 | 1234 | 1234 |
| `PYSCF_MAX_MEMORY` in a child process | 1234 | 1234 | 1234 |
| CuPy kernel compile into `/tmp/qcw-cupy` | no error | not run | `cupy sum: 45`, one cache file written |

Every check matched the expected outcome. The file that the container wrote to `output/` appeared in the host folder. The image contains an empty directory `/cache/cupy`; with no volume mounted, the read-only root makes it unwritable, and the script job sets `CUPY_CACHE_DIR` to `/tmp/qcw-cupy` so CuPy writes its kernels to the private tmpfs.

## Apptainer and enroot

The Slurm test cluster image (`qcw-slurmtest-node:23.11.4`, built from `container/slurm-test/Dockerfile`) has no Apptainer; `/usr/local/bin/apptainer` is a shim that records its arguments. The Apptainer and enroot checks are covered by command-string tests in Task 11 and Task 17. The shim accepts only `--bind X:/bundle`, so Task 11 or Task 17 needs to teach it the `:ro` bundle bind and the second `output` bind.

The Pyxis README documents `--container-mounts=SRC:DST[:FLAGS][,SRC:DST...]`, with mounts separated by commas and mount flags separated by `+` (example `ro+rprivate`). The mount string `B:/bundle:ro,B/output:/bundle/output` follows that syntax: the first mount carries the `ro` flag and the second has no flags. Source: https://github.com/NVIDIA/pyxis (README, fetched 2026-12-08).
