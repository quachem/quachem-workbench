# Three missed tolerances of the periodic single point

Run on 2026-12-23 on a cluster at commit 398b704, 8 threads, PySCF 2.15.1, pyscf-dispersion 1.7.0. `probe.py` is the script and `probe.jsonl` its output without PySCF's own log. No GPU was used.

## The strain derivative of D3(BJ)

The largest difference between the central difference of the energy and the analytic strain derivative, for two layers of h-BN, in hartree:

| Two-body sum | Step 1e-3 | Step 2e-4 | Energy (hartree) |
|---|---|---|---|
| Hard cutoff, 60 bohr (simple-dftd3's default) | 1.9e-5 | 1.4e-9 | −0.0206599 |
| Hard cutoff, 90 bohr | 3.0e-6 | 4.9e-6 | −0.0206701 |
| Hard cutoff, 120 bohr | 1.5e-6 | 2.1e-6 | −0.0206725 |
| 60 bohr with a 20 bohr smooth width | 4.5e-7 | 1.4e-9 | −0.0206484 |
| Ewald summation | 4.5e-7 | 1.4e-9 | −0.0206743 |

- **The cause is the hard cutoff.** A strain moves whole shells of atom pairs across it, so the energy jumps, and the analytic derivative is that of a fixed set of pairs. The jump depends on which shells a step crosses: at 60 bohr a step of 2e-4 crosses none for this structure.
- **The analytic derivative is right.** With a smooth cutoff or Ewald summation it agrees with the differences in all six components.
- **The truncation is small.** The default and the Ewald sum differ by 1.44e-5 hartree in energy and by at most 0.14 % in the strain derivative, which is 0.0035 GPa here.
- **One remainder is unexplained.** The 4.5e-7 left at a step of 1e-3 falls 150-fold to 900-fold at 2e-4, and an ordinary step error would fall 25-fold. It is the same for the default sum's smooth and Ewald variants, so the pair cutoff does not cause it.

## Mulliken charges of equivalent silicon atoms

The charge of the second atom, which symmetry makes zero, on a 2 × 2 × 2 k-mesh:

| Basis set | Plane-wave mesh | SCF threshold 1e-8 | SCF threshold 1e-11 |
|---|---|---|---|
| SZV-GTH | 35 (PySCF's choice) | 2.8e-5 | 1.4e-6 |
| SZV-GTH | 36 | 1.3e-11 | 1.3e-11 |
| SZV-GTH | 45 | 1.1e-6 | 1.1e-6 |
| DZVP-MOLOPT-SR-GTH | 41 (PySCF's choice) | 1.5e-6 | 1.2e-7 |
| DZVP-MOLOPT-SR-GTH | 44 | 1.4e-13 | 4.8e-14 |
| DZVP-MOLOPT-SR-GTH | 51 | 3.1e-6 | 3.1e-6 |

PySCF always chooses an odd mesh, so the atom at 0 is on a grid point and the atom at 1/4 is between two. A mesh divisible by 4 treats them alike. On PySCF's own mesh the SCF threshold adds to the difference. A charge at the default settings therefore carries noise of up to about 3e-5 e.

## Time

Silicon on 3 × 3 × 3 k-points (27) with DZVP-GTH: SCF 39.6 s in 4 cycles, gradient 99.7 s, stress 68.8 s. If the time grows linearly with the number of k-points, one geometry on the default 7 × 7 × 7 mesh takes about 44 minutes on 8 threads. That is an estimate.
