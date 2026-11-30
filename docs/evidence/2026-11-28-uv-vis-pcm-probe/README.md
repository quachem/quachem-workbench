# Engine probe for PCM excitations, TDHF and the solvent table

Run on 2026-11-30 by Claude for the project lead, as the second probe for the UV-Vis plan. The probe of 2026-11-27 (`../2026-11-27-spectroscopy-ts-probe/`) covered gas-phase TDDFT and TDA only. This probe checks IEF-PCM excitations and TDHF on the CPU and the GPU. It is not a validation run, and its first GPU timings include one-time CuPy kernel compilation.

## Machine and image

- Windows 11, Docker Desktop with WSL2, NVIDIA GeForce RTX 3070 (8 GB), driver 610.88 (`probe-gpu.txt`, lines 1-2).
- Image `qcw-engine-test:uvvis-probe`, built by `scripts/uvvis-probe.sh` from `container/engine/Dockerfile` (target `engine-test`), ID `sha256:e5b3f43a2c17260f97d8263024891000e21639dd4dbedce4dbea75da9e24ec82` (`probe-gpu.txt`, line 144). The engine is PySCF 2.15.1 and GPU4PySCF 1.9.2 with the project's patches.
- The runner takes the machine-wide GPU lock, runs with `--network none`, and sets `OMP_NUM_THREADS` to the host's `nproc` value.

## Files

- `probe_pcm.py`: formaldehyde (the 2026-11-27 geometry), def2-SVP or the method's own basis for ωB97X-3c (through `dft3c`), 5 singlets, grid level 3, SCF `conv_tol` 1e-9, default TD tolerance, IEF-PCM in ethanol. For each of CAM-B3LYP, PBE0, B3LYP, ωB97X-3c and Hartree-Fock it runs TDDFT (TDHF for Hartree-Fock) and TDA, in the gas phase and in ethanol, on the CPU and the GPU.
- `probe-gpu.txt`: the full output. `scripts/uvvis-probe.sh` regenerates it.

## Results

- **Every case ran.** All 40 runs (5 methods, 2 approximations, gas and ethanol, 2 devices) printed energies and none printed a `FAILED` line. IEF-PCM TDDFT and TDA work on both devices for CAM-B3LYP, PBE0, B3LYP and ωB97X-3c, and so do PCM TDHF and TDA for Hartree-Fock (`probe-gpu.txt`, lines 4-143).
- **Convergence.** Every run reported `converged=True` with PySCF's default TD tolerance.
- **CPU-GPU agreement with PCM.** For the 16 DFT cases in ethanol the largest energy difference was 3.20e-05 eV (B3LYP, `probe-gpu.txt`, lines 73 and 87) and the largest oscillator-strength difference was 2.52e-06 (ωB97X-3c TDDFT, line 101). Gas-phase differences were at most 1.81e-05 eV (ωB97X-3c TDDFT, line 94).
- **A missed root in Hartree-Fock TDHF with PCM.** For Hartree-Fock TDHF in ethanol, the CPU returned states at 4.64141, 9.83479, 9.95010, 10.91065 and 11.48516 eV (lines 124-125). The GPU returned 4.64141, 9.83478, 10.91065, 11.48516 and 12.67976 eV (lines 127-128), so it did not return the 9.95010 eV state (f = 0.00011) and listed a sixth-lowest state instead. The reported maximum difference of 1.19 eV (line 129) comes from this shift, and the four states both devices returned agree to 1e-5 eV. This is the same kind of missed root that the 2026-11-27 probe found for ωB97X-3c TDA. The plan computes more states than it reports, and a weak root can still be dropped by either device.
- **Solvent table.** PySCF's row for ethanol is n = 1.3611, n25 = 1.3593, α = 0.37, β = 0.48, γ = 31.62, ε = 24.852 (line 3). Both devices used ε = 24.852 for the PCM (for example lines 11 and 14). The probe did not set an optical dielectric constant, and `probe_pcm.py` does not test whether either engine applies non-equilibrium solvation in the excitation step, so this probe makes no claim about that.
- **PCM shifts.** Compared with the gas phase, ethanol moved the lowest singlet (the n to π* state, f = 0) up by 0.10 eV for CAM-B3LYP TDDFT (3.97146 to 4.07440 eV, lines 5 and 12) and by 0.23 eV for Hartree-Fock TDHF (4.40655 to 4.64141 eV, lines 117 and 124).
- **Timings.** The first GPU case includes CuPy compilation (CAM-B3LYP gas TDDFT: 17.4 s SCF and 46.6 s TD on the GPU against 2.2 s and 12.1 s on the CPU, line 4 and 7). In later cases GPU TDDFT took 2.4 to 7.8 s against 6.0 to 12.7 s on the CPU, and GPU TDA took 2.3 to 12.6 s against 2.7 to 6.3 s on the CPU. For a molecule this small the GPU gives no TDA speedup, and its SCF step is slower (3.3 to 9.4 s against 0.1 to 4.0 s).

## Consequences for the plan

- No combination failed on the GPU, so Task 10 has no GPU exclusion to record from this probe.
- Because the GPU and the CPU can each drop a weak root, the plan keeps computing more states than it reports.
