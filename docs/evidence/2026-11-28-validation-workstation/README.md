# First workstation validation run

The validation suite ran the workstation profile from 2026-11-27 to 2026-11-28 on one RTX 3070. This is the first full run of the suite. It compares the workbench with the Psi4 test suite and between the CPU and the GPU (tier A0), with published GMTKN55 results (tier A1), with GMTKN55 reference values (tier B), and with the gas-phase fundamentals of the NIST Shimanouchi tables and the dipoles and geometries of CCCBDB (tier C). The suite and its tiers are described in `docs/spec.md`, section 6.

The run is published as two results files, each computed on a single engine image, because the suite records one image per results file (see "Which jobs ran on which image" below):

- `full-run/`: all 1601 jobs of the profile on `qcw-engine:0.1.0.dev0`. Tier A1, tier B and tier C come from this file. Its tier A0 section has one failed job, ethylene ωB97X-3c on the CPU.
- `a0-patched-image/`: tier A0 run again in full, 111 jobs, on `qcw-engine:cphf-fix`, which carries the PySCF patch. The tier A0 results of this run are taken from this file, and every one of its sections has a result.

Both reports were written by the suite's own `report --rescore-a1` command at commit a27627e, so tier A1 is scored by the current rule (A1 scoring rule 2).

## Files

- `full-run/report.md` and `full-run/results.json`: the report and the results document of the full run, after the suite rerun of the four failed jobs described below.
- `a0-patched-image/report.md` and `a0-patched-image/results.json`: the report and the results document of the tier A0 run on the patched image.
- `job-images-full-run.tsv` and `job-images-a0-patched-image.tsv`: every job that each results file uses, with its tier, label, method, task, device, status, the engine image digest from the job's own provenance, and its start and finish times. `job_images.py` wrote both files from the runs folders.
- `logs.txt`: the console output of the suite rerun, the tier A0 run and the report commands, with local folders replaced by placeholders.

## Machine

- GPU: NVIDIA GeForce RTX 3070 (8 GB, compute capability 8.6), driver 610.88, compute mode Default (WDDM), normal launch mode.
- CPU and memory: AMD Ryzen 5 3600 (6 cores, 12 threads) with 96 GB of RAM. Docker Desktop's WSL2 virtual machine had 12 CPUs and 47 GB of memory.
- Operating system: Windows 11 Pro 10.0.26300, WSL 2.6.3.0 with kernel 6.6.87.2-microsoft-standard-WSL2, Docker Engine 29.5.2 (Docker Desktop).
- The jobs ran through the workbench service and its local executor (compute target `local`), one job at a time.

## Engine images

- Image A: `qcw-engine:0.1.0.dev0`, `sha256:8bf3b0589f433e5ab4203bc27f3bdba1824a29bbdcd1455a11ba714ba7db04c5`, built on 2026-11-27 at 02:17 UTC from commit 078e964. It has unpatched PySCF 2.15.1 and the Libxc host-memory patch.
- Image B: `qcw-engine:cphf-fix`, `sha256:66155f1f530552db707ee42dd73c22fc84fd68d33a39696eda9c890ef1cedd07`, built on 2026-11-28 at 21:13 UTC on the branch that main merged at a27627e. Its `/opt/qcw/engine-patches.json` names the Libxc host-memory patch and the PySCF patch `pyscf-krylov-per-rhs-lindep-2.15.1.patch` with the SHA-256 values of the patch files on main (`65d5a04d…e225` and `740c1766…42ec`).
- Both images have PySCF 2.15.1, GPU4PySCF 1.9.2, gpu4pyscf-libxc-cuda12x 0.9.0, NumPy 2.2.6, SciPy 1.18.1, geomeTRIC 1.1.1, basis-set-exchange 0.12 and pyscf-dispersion 1.7.0. The reports list the full package versions.

## Which jobs ran on which image

| Results file | Tier | Jobs | Engine image | Workbench version | Jobs computed (UTC) |
|---|---|---|---|---|---|
| `full-run` | A0 | 111 (110 completed, 1 failed) | A (`sha256:8bf3b058…04c5`) | 0.1.0.dev0 | 2026-11-27 05:51 to 07:44, and 3 jobs on 2026-11-28 19:57 to 20:12 |
| `full-run` | GMTKN55 (A1 and B) | 1358 | A | 0.1.0.dev0 | 2026-11-27 07:44 to 2026-11-28 13:05, and P27 on 2026-11-28 20:11 to 20:12 |
| `full-run` | C | 132 | A | 0.1.0.dev0 | 2026-11-28 13:05 to 19:42 |
| `a0-patched-image` | A0 | 111 | B (`sha256:66155f1f…d07`) | 0.1.0 (a27627e) | 2026-11-28 23:14 to 2026-11-29 01:08 |

The two TSV files list the image of every job from its provenance. Every job in `full-run` names image A, and every job in `a0-patched-image` names image B.

The suite cannot record one results file whose jobs ran on two images. It writes one `image_digest` per results file (`suite.py`, `run_profile`). It keys each job's saved folder on that digest (`jobs.py`, `JobSpec.key`), and it refuses a saved result whose provenance names another image (`jobs.py`, `QcwRunner._check_image`). A `run --retry-failed --image qcw-engine:cphf-fix` on a copy of the run folder would therefore have computed new keys for every job and run each selected tier again in full. Retrying only the failed ethylene job on image B was not possible. Tier A0 was run again in full on image B, in a runs folder and service home of its own, so that its table comes from one image. `full-run/report.md` keeps the tier A0 section that image A produced, with the ethylene failure.

Tier C was not run again on image B. Its 22 r²SCAN-3c frequency jobs run on the CPU (GPU4PySCF 1.9.2 has no r²SCAN-3c Hessian), and on image A every one of them entered PySCF's per-root Krylov fallback and completed. The 40 tier A0 CPU frequency jobs took the same path on image A. The 39 tier A0 CPU frequency jobs that completed on both images give frequencies that agree to 6.6e-7 cm⁻¹ and energies that agree to 7.4e-13 hartree between image A and image B, so the patch changes a completed job's result by no more than that, and tier C is published as image A computed it.

## The four failed sections and how each was resolved

The run finished on 2026-11-28 with exit code 3 and four sections that failed with an error.

1. **Tier A0, methane ωB97X-3c frequencies on the CPU:** `engine_error: LinAlgError: Singular matrix` in the CPHF solve of the analytic Hessian. The cause is in PySCF 2.15.1's per-root Krylov fallback (`_per_rhs_refine` in `pyscf/lib/linalg_helper.py`), whose projected matrix can gain two (near-)equal rows when a stalled root repeats a direction. The outcome depends on rounding, so the job can fail on one attempt and succeed on the next. The suite rerun on image A completed it. The tier A0 run on image B completed it through the patched fallback.
2. **Tier A0, formic acid ωB97X-3c frequencies on the CPU:** the same error with the same cause. The suite rerun on image A completed it, and the tier A0 run on image B completed it.
3. **Tier A0, ethylene ωB97X-3c frequencies on the CPU:** the same error with the same cause. It failed again in the suite rerun on image A, and the tier A0 run on image B completed it. The diagnosis and the patch are in [`../2026-11-28-pyscf-cphf-patch/README.md`](../2026-11-28-pyscf-cphf-patch/README.md), and the decision is in [`docs/decisions.md`, "The engine image patches PySCF's per-root Krylov fallback"](../../decisions.md#the-engine-image-patches-pyscfs-per-root-krylov-fallback).
4. **Tier A1/B, ISO34 system P27 with B3LYP-D3(BJ)/def2-TZVP:** `CUDARuntimeError: cudaErrorDevicesUnavailable` at the job's first CUDA call, before any integral was computed. The job ran alone on the GPU, and the Windows System log holds a low-virtual-memory warning 57 s before the job was created, the only memory warning of the run. The suite rerun on image A completed the job (ISO34 reaction 27 gives 60.30 kcal/mol against the reference 66.06). The workbench now reports a CUDA error at GPU start-up as `gpu_unavailable` ([`docs/decisions.md`, "A CUDA error while the GPU starts is reported as gpu_unavailable"](../../decisions.md#a-cuda-error-while-the-gpu-starts-is-reported-as-gpu_unavailable)).

Tier A1 was also scored again. The run's own results scored it by rule 1, under which r²SCAN-3c ACONF and r²SCAN-3c Amino20x4 failed. The GMTKN55 page-reading fix changed the rule: the published value of each reaction is the subset's `.res` reference plus the results page's deviation, because the ACONF r²SCAN-3c page's "Ref." column holds r²SCAN-3c's own values, and the Amino20x4 r²SCAN-3c page's reaction 1 cell is recorded as a page erratum. The evidence for both is in [`docs/decisions.md`, "Validation reference data"](../../decisions.md#validation-reference-data), and `src/qchem_workbench/validation/data/gmtkn55_page_errata.toml` records the erratum. With `report --rescore-a1`, all seven A1 comparisons pass.

## Commands

The original run, in a separate checkout at commit 078e964, after building image A from that checkout:

```
python -m uv run python -m qchem_workbench.validation fetch --profile workstation
python -m uv run python -m qchem_workbench.validation run --profile workstation
```

The suite rerun of the four failed jobs, on a copy of the original run folder with a new service home, at the same commit and on image A:

```
python -m uv run python -m qchem_workbench.validation run --profile workstation --retry-failed --runs <copy of the run folder> --service-home <new folder>
```

The tier A0 run on image B, at commit a27627e, with a copy of the original reference cache:

```
python -m uv run python -m qchem_workbench.validation fetch --profile workstation --tiers a0 --cache <cache>
python -m uv run python -m qchem_workbench.validation run --profile workstation --tiers a0 --image qcw-engine:cphf-fix --cache <cache> --runs <new runs folder>
```

The two reports, at commit a27627e:

```
python -m uv run python -m qchem_workbench.validation report --results <rerun copy>/results-workstation.json --evidence <folder> --rescore-a1 --cache <cache>
python -m uv run python -m qchem_workbench.validation report --results <A0 runs folder>/results-workstation.json --evidence <folder> --rescore-a1 --cache <cache>
```

The first report exits 3 because of the ethylene section of tier A0, and the second exits 0. The suite names each report folder after the date of its results' first session (`2026-11-27-validation-workstation` and `2026-11-28-validation-workstation`), and the two folders were copied here as `full-run/` and `a0-patched-image/`.

The fitted scale factors were not written to `src/qchem_workbench/core/data/frequency_scale_factors.json`. `report --scale-factors` refuses results that have a failed section, and the full-run results keep the ethylene failure of image A.

## Open findings for the chemist

- **ωB97X-3c/vDZP scale factor.** The fitted factor is 0.9374 (relative factor 0.9465) over 158 fundamentals, with an RMS of 34.7 cm⁻¹ after scaling. It is the lowest of the DFT methods, and the unscaled MAD of 112.2 cm⁻¹ is almost twice that of the other DFT methods (59.1 to 78.6 cm⁻¹). No published factor for ωB97X-3c was found to compare it with. The three fitted factors that have a published counterpart from Tikhonov et al. agree with those values to 0.0018 or better (r²SCAN-3c 0.9670 against 0.9688, B3LYP-D3(BJ)/def2-TZVP 0.9665 against 0.9671, PBE0-D3(BJ)/def2-TZVP 0.9595 against 0.9591).
- **CPU and GPU frequencies that differ by more than 0.5 cm⁻¹.** On image B, 7 of the 40 frequency comparisons in tier A0 are outside the tolerance. With B3LYP-D3(BJ), the differences are 1.150 cm⁻¹ for acetylene, 0.566 cm⁻¹ for formaldehyde and 0.554 cm⁻¹ for formic acid. With PBE0-D3(BJ), they are 0.504 cm⁻¹ for hydrogen cyanide and 0.992 cm⁻¹ for formic acid. With ωB97X-3c, they are 0.556 cm⁻¹ for acetylene and 1.074 cm⁻¹ for ethylene, which is in the mode near 3176 cm⁻¹. Each value is the largest difference over the molecule's modes. The first six are the same on image A, and Hartree-Fock frequencies agree to 0.009 cm⁻¹. In the same jobs, energies agree to 3.1e-11 hartree or better and gradients to 4.7e-6 hartree/bohr or better, inside their tolerances of 1e-6 and 1e-5, and the tolerance of 0.5 cm⁻¹ is provisional.
- **The Amino20x4 r²SCAN-3c erratum.** The suite treats the page's deviation of −0.92 kcal/mol for reaction 1 (ALA_xag to ALA_xac) as a transcription error, because the page's own summary rows match a deviation near zero, and it leaves the reaction out of the per-reaction A1 comparison. The workbench's deviation for that reaction is −0.013 kcal/mol. The r²SCAN-3c paper's supporting information or the GMTKN55 maintainers would confirm or correct the cell.
- **Two reference values flagged in tier C.** Carbon dioxide mode 1 is a deperturbed Fermi-resonance value (Shimanouchi comment FR). Allene mode 4 is printed by Shimanouchi as 865 cm⁻¹ in the gas IR column for a b1 mode, which is IR-inactive in D2d. Both are kept as printed and enter the fit for every method.
