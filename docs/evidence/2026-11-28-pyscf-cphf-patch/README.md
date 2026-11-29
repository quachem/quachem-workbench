# The engine image patches PySCF's per-root Krylov fallback

Measured 2026-11-28 on the RTX 3070 under WSL2 (Docker Desktop 29.5.2, driver 610.88), on branch `engine-cphf-fix`. The decision record is in `docs/decisions.md`, "The engine image patches PySCF's per-root Krylov fallback".

- Images:
  - Before: `qcw-engine:0.1.0.dev0` (`sha256:8bf3b0589f433e5ab4203bc27f3bdba1824a29bbdcd1455a11ba714ba7db04c5`), the image of the 2026-11-27 workstation validation run, with unpatched PySCF 2.15.1.
  - After: `qcw-engine:cphf-fix` (`sha256:66155f1f530552db707ee42dd73c22fc84fd68d33a39696eda9c890ef1cedd07`), built by `uv run qcw engine build --tag qcw-engine:cphf-fix`. The engine-test image `qcw-engine-test:cphf-fix` (`sha256:18eb82a21b2fe05d0fae590487692af4328428af0c0663e9e8def181d9901595`) was built from the same sources by `scripts/engine-tests.sh`.
  - Both images have PySCF 2.15.1, GPU4PySCF 1.9.2, gpu4pyscf-libxc-cuda12x 0.9.0 with the Libxc host-memory patch, NumPy 2.2.6 and SciPy 1.18.1.
- Patch: `container/engine/patches/pyscf-krylov-per-rhs-lindep-2.15.1.patch` (SHA-256 `740c1766…42ec`). It applies to `pyscf/lib/linalg_helper.py` with SHA-256 `ea94c37c…dc69`, which is the file of the pyscf 2.15.1 wheel, of tag v2.15.1 (commit 643c127e) and of master at df3ecc07 (2026-11-27). The patched file has SHA-256 `04aa4de3…4b1b`.
- Build time: the PySCF step takes under 2 s, and the Libxc stage came from the build cache.
- `negative-build.txt`: a build with a wrong `PYSCF_LINALG_HELPER_SHA256` stops at the PySCF step with exit code 1, as a build against a different PySCF file would.

## What fails

The diagnosis of the validation run found three CPU ωB97X-3c frequency jobs that failed with `LinAlgError: Singular matrix` in the CPHF solve, at `ck = numpy.linalg.solve(h_k, g_k)` in `_per_rhs_refine` (`linalg_helper.py` line 1570). A root that stalls in the per-root fallback can add a direction that repeats one already in its subspace, so the projected matrix `h_k` has two (near-)equal rows. The main solve of `krylov` already solves in the eigenvectors of the trial-vector overlap above `lindep` (pyscf/pyscf#3549); the fallback does not.

- `failed-hk.npz` is the projected system of a failed ethylene run, recorded by an instrumented copy of `_per_rhs_refine` (diagnostic run eth-diag-2, RHS 12, cycle 37, 105 shared and 38 extension vectors). `krylov-diag-eth-diag-2.json` is that run's record of the subspace.
- `recorded_matrix.py` solves it both ways. `h_k` has singular values from 11.1 down to 1.05e-16. The unpatched solve raises `Singular matrix`, and the patched solve keeps 139 of 143 directions and returns a residual of 2.61e-7, above the tolerance of 6e-8, so the loop continues with that root.
- The recorded matrix cannot drive `_per_rhs_refine` itself, because the failure depends on rounding inside the loop: with the recorded shared subspace as input and an operator fitted to it, the unpatched fallback completed at 1, 4 and 12 threads.
- `repro.py` drives `_per_rhs_refine` with a fixture of exact small numbers whose shared subspace holds e1 twice. The unpatched fallback raises `Singular matrix`, and the patched one returns the exact solution (-0.2, 0.4, 0.5, 0). The engine test `test_the_per_root_fallback_solves_a_subspace_with_a_repeated_trial_vector` uses the same fixture.

Commands (from this folder):

```
docker run --rm --network none -v "<this folder>:/e:ro" --entrypoint python <image> -I /e/repro.py
docker run --rm --network none -v "<this folder>:/e:ro" --entrypoint python <image> -I /e/recorded_matrix.py /e/failed-hk.npz
```

`repro-output.txt` holds the output for both images.

## Before and after on ethylene ωB97X-3c (CPU frequency job)

The bundle is the CPU ethylene ωB97X-3c frequency job of the validation run (tier A0, SMILES C=C, a geometry that is not a stationary point for this method).

- Before (`before-runs.txt`, from the diagnosis, image `qcw-engine:0.1.0.dev0`): the job failed in 6 of 8 attempts. It failed in the original run and in the suite rerun, in 1 of 2 plain local runs and in 3 of 4 instrumented local runs. With `diag/fix.py` applied at run time, it completed in 4 of 4.
- After (`ethylene-after.txt`, image `qcw-engine:cphf-fix`): `bash ethylene-runs.sh <bundle.json> qcw-engine:cphf-fix <work folder> 4` completed in 4 of 4 runs. Each run's engine log shows that the CPHF solve entered the per-root fallback. The frequencies agree with the four runs of the run-time fix to 1.0e-6 cm-1.
- The mode near 3176 cm-1 is 3176.848 cm-1 on the CPU and 3175.774 cm-1 on the GPU (the run's GPU job), a difference of 1.07 cm-1, above the tier A0 tolerance of 0.5 cm-1. The diagnosis found the same difference with and without the fix. The other 11 modes agree within 0.15 cm-1. This finding is kept for review.

## Engine suite

`engine-suite.txt`: `QCW_ENGINE_TEST_TAG=qcw-engine-test:cphf-fix bash scripts/engine-tests.sh -rxXfE`. 220 passed and 1 expected failure in 30 min 13 s, on the RTX 3070 in normal launch mode.

- `tests/engine/test_engine_pyscf_patch.py` checks the record entry, the installed file against it, the file's notice of the change, the copy of the patch in `/opt/qcw/sources`, the fixture above, and an end-to-end CPU ωB97X-3c frequency job on the run's ethylene. The job completes through the fallback and matches the CPU frequencies of the run-time fix to 0.01 cm-1.
- The expected failure is `test_ethylene_wb97x3c_cpu_frequencies_match_the_gpu_within_the_a0_tolerance`, marked strict, which records the 1.07 cm-1 finding above.
- The branch also fixes `test_home_and_the_cupy_cache_directory_are_writable`, which failed on main because it read HOME inside a test after `tests/conftest.py` had pointed HOME at a temporary folder. The test now reads the environment the image gave the process when the module is imported.

## Upstream

The bug is reported to PySCF as [issue 3688](https://github.com/pyscf/pyscf/issues/3688), with the fix and a regression test in [pull request 3689](https://github.com/pyscf/pyscf/pull/3689). `upstream-issue-draft.md` holds the text as posted.
