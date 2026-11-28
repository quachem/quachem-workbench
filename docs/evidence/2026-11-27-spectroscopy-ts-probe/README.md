# Engine probe for UV-Vis, NMR and transition-state searches

Run on 2026-11-27 (local time; the container clock shows 2026-11-28 UTC) by Claude for the project lead, for the design in `docs/superpowers/specs/2026-11-28-spectroscopy-and-transition-states-design.md`. The probe checks what each engine supports at the pinned versions. It is not a validation run, and its timings include one-time CuPy kernel compilation on the GPU.

## Machine and image

- Windows 11, Docker Desktop with WSL2, NVIDIA GeForce RTX 3070 (8 GB), driver 610.88 (`probe-gpu.txt`, first lines).
- Image `qcw-engine:0.1.0.dev0`, ID `sha256:8bf3b0589f433e5ab4203bc27f3bdba1824a29bbdcd1455a11ba714ba7db04c5`: PySCF 2.15.1, GPU4PySCF 1.9.2 with the `libxc-host-memory` patch record, pyscf-properties at commit 4eee5a4, geomeTRIC 1.1.1.
- `OMP_NUM_THREADS=4`. The GPU run used normal launches, as the runner chooses when the patch record is present.

## Files

- `probe.py`: TDDFT and TDA on formaldehyde (def2-SVP, or the method's own basis for the 3c methods, 5 states, residual tolerance 1e-8), GIAO shielding of methane, and a first TS search. `python -I probe.py` runs the CPU cases; `--gpu` runs each case on the CPU and the GPU and prints the differences. The CPU output (`probe-cpu.txt`) came from the same script before the CuPy conversion helper `to_np` was added, which changes nothing on the CPU.
- `probe_ts.py`: a second TS search from a closer guess in three coordinate systems, and the IRC with and without building the molecule's topology first (`probe-ts-cpu.txt`).

## Results

- **TDDFT and TDA.** On the CPU, CAM-B3LYP, PBE0, B3LYP, ωB97X-3c and r2SCAN-3c ran with both. Hartree-Fock has TDA (CIS) but no `TDDFT` attribute (TDHF is the name). On the GPU, CAM-B3LYP, PBE0, B3LYP, ωB97X-3c TDDFT and HF TDA agreed with the CPU to at most 7.2e-6 eV in energy and 8.8e-7 in oscillator strength. r2SCAN-3c raised "Only wb97x-3c is supported for now" on the GPU.
- **A missed root.** For ωB97X-3c TDA, the GPU found a state at 9.2625 eV (f = 0.0010) that the CPU solver did not return, so the CPU list shifted and the largest difference was 0.84 eV. The other four states agreed. A Davidson solver can miss a root, so the design computes more states than it reports.
- **Convergence flags.** With the residual tolerance of 1e-8, the GPU reported every TDDFT and TDA run as not converged, and four CPU TDA runs and the CPU r2SCAN-3c TDDFT run did the same. GPU TDA runs took 60 to 100 s against about 7 s for GPU TDDFT, consistent with running to the iteration limit. The design keeps PySCF's default tolerance of 1e-5.
- **GIAO shielding.** On the CPU, methane's isotropic carbon shielding in def2-SVP was 201.291 ppm (HF), 195.561 (B3LYP), 199.165 (PBE0), 198.546 (CAM-B3LYP), 201.979 (ωB97X-V, without its VV10 response) and 4.599 ppm (ωB97X-3c, whose vDZP basis gives carbon an effective core potential). r2SCAN-3c failed with "meta-GGA". On the GPU, B3LYP and PBE0 agreed with the CPU to 1.8e-4 and 2.2e-4 ppm. CAM-B3LYP, ωB97X-3c and ωB97X-V failed the assertion "The module of NMR shielding does not support range-separated functional yet", and Hartree-Fock failed with "'RHF' object has no attribute '_numint'".
- **TS search.** HF/def2-SVP, HCN to HNC. From a guess with hydrogen midway between C and N, the search did not converge in 100 steps and ended with the RMS gradient near 0.016 hartree/bohr. From a guess with hydrogen nearer carbon, it converged in 6 gradient evaluations in each of the TRIC, DLC and Cartesian coordinate systems, to −92.72140066 hartree (−92.72140062 in Cartesians), with one imaginary frequency of 1199.7i cm⁻¹ (1199.5i in Cartesians).
- **IRC.** `irc=True` through PySCF's geomeTRIC interface failed at `geometric/optimize.py` line 1291 with "AttributeError: 'super' object has no attribute 'molecules'". With `M.build_topology()` called on the molecule from `get_molecule_engine` before the IRC, it ran both directions in 63 gradient evaluations (27.2 s), from −92.721401 to −92.801389 hartree, and ended at HCN.
