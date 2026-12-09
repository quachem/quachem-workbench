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

## Hardening flags (2026-12-08)

Script containers on Docker gained `--pids-limit 4096 --cap-drop ALL --security-opt no-new-privileges`. On this host (RTX 3070, `qcw-engine:0.4.0`), the following command compiled and ran a CuPy kernel and printed `45` with exit code 0, so a GPU script still works with these flags:

```
docker run --rm --gpus all --network none --read-only --tmpfs /tmp:rw,exec,size=8g --pids-limit 4096 --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp -e CUPY_CACHE_DIR=/tmp/qcw-cupy --entrypoint python qcw-engine:0.4.0 -c "import cupy; print(cupy.arange(10).sum())"
```

## Apptainer and enroot

The Slurm test cluster image (`qcw-slurmtest-node:23.11.4`, built from `container/slurm-test/Dockerfile`) has no Apptainer; `/usr/local/bin/apptainer` is a shim that records its arguments. The Apptainer and enroot checks are covered by command-string tests in Task 11 and Task 17. Task 11 taught the `apptainer` and `srun` shims the read-only bundle bind and the second `output` bind of a script job.

The Pyxis README documents `--container-mounts=SRC:DST[:FLAGS][,SRC:DST...]`, with mounts separated by commas and mount flags separated by `+` (example `ro+rprivate`). The mount string `B:/bundle:ro,B/output:/bundle/output` follows that syntax: the first mount carries the `ro` flag and the second has no flags. Source: https://github.com/NVIDIA/pyxis (README, fetched 2026-12-08).

## Script jobs end to end (Task 17, 2026-12-08)

- Engine tests (`tests/engine/test_engine_script.py`) ran on CPU in the engine-test image `qcw-engine-test:scriptjobs-cpu` (`sha256:d05992e6b76d52e49f2d806e7f3acd20da9d79a303dc2b912e7ffbd22cf24bcb`): 6 passed, 1 skipped (the GPU test, which needs the GPU). A script cannot open a network connection, reads its structure and reports through `qcw_script`, and each of the four templates gives the preset job's energy for water within 1e-8 hartree (UV-Vis: the first excitation within 1e-6 eV). The run took 1048 s.
- Docker integration test (`tests/docker/test_script_job_docker.py`) with the production image `qcw-engine:scriptjobs` (`sha256:7e9eccc15fe95f384c62f2f9312606bca93b161af4c19a9e27e85b404da52928`, built by `qcw engine build --tag qcw-engine:scriptjobs`): passed. Through a real service and the local executor, the script could not write `bundle.json`, its input, its script or `/opt/venv`, had no network, ran with no capabilities and `NoNewPrivs` set, and its `out.txt` came back; the bundle on the host was unchanged and the container was removed.
- Slurm test cluster (`tests/slurm_cluster`): 32 passed, including the copy-back of a script job's `output/files/out.txt` with the Apptainer shim. The shim records arguments only, so the read-only bundle there is shown by the `:ro` bind and unchanged checksums of the staged files.
- GPU engine test on the RTX 3070 in `qcw-engine-test:scriptjobs` (`sha256:717a9b96b3ffed8ae6059465c2da92d3da7a33bd4cac42f79de37c64cadf031e`), run with `scripts/engine-tests.sh`: 2 passed. A GPU script runs with the launch mode that the GPU probe and the patch record choose, and a script still cannot open a network connection.
