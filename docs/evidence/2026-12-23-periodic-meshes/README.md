# The plane-wave mesh of periodic jobs

The CPU reference for magnesium oxide was killed for memory at 48 GB after 2 h 36 min on 8 threads. Its SCF had converged. PySCF had chosen a cutoff of 2911.9 hartree and a mesh of 139 × 139 × 139 points, against 145.3 hartree and 41 × 41 × 41 for silicon.

## Why the mesh is so large

PySCF 2.15.1 takes the cutoff from the tightest primitive function of the basis set, so that nuclear attraction integrals keep a precision of 1e-8 (`estimate_ke_cutoff` in `pyscf/pbc/gto/cell.py`). The cutoff is close to 4a·ln(C/1e-8) for a primitive with exponent a. Magnesium has a = 30.65 in DZVP-MOLOPT-SR-GTH, because its pseudopotential keeps the 2s and 2p electrons, and silicon has about 1.3. One such element sets the mesh of the whole cell.

`core/periodic_cost.py` holds the formula, and it gives the meshes of the silicon, hexagonal boron nitride and magnesium oxide runs exactly. The cutoffs in the default basis set, in hartree:

| Range | Elements |
|---|---|
| Above 1000 | Mg 2912, Na 2220, Ne 1952, F 1353, Be 1237, Ni 1166, O 1066, Co 1005 |
| 700 to 1000 | Mn 994, Fe 992, Cr 985, V 941, Ga 888, He 875, Ti 871, Sc 824, Zn 800, H 788, N 767, Zr 744, Cu 720 |
| Lower | C 570, Ca 568, B 321, Cl 264, S 250, P 188, Si 145, Al 139 |

## Why the job ran out of memory

This is from reading PySCF's source; nobody has measured it. Two parts of the gradient need more memory than PySCF plans for:

- `pyscf/pbc/grad/krhf.py`, `get_hcore`, holds the basis functions and their first derivatives on the whole mesh, which takes at least 112 bytes times the points times the basis functions: 7 GB for magnesium oxide and 53 GB for the urea crystal.
- `pyscf/pbc/grad/krks.py`, `get_vxc`, holds three copies of each block of basis functions, and the size of the block allows for two. With `max_memory` at 75% of the job's limit, the three copies take about the whole limit, however large it is.

`runner/periodic/gradient.py` computes the same gradient in blocks.

## Results of the probe

`probe.py` ran on a cluster on 2026-12-23 with 8 threads and 32 GB. `probe.jsonl` holds the output so far. Other work was loading the cluster, so the times are rough.

**The gradient in blocks** (silicon, 3 × 3 × 3 k-points, at fb34d6a) equals PySCF's to 1.2e-15 hartree/bohr. It took 25.5 s and PySCF's took 136.1 s. The process had used at most 7.8 GB when the new gradient ended and 22.6 GB when PySCF's ended.

**The grids of the hybrid step** (silicon, PBE0, 2 × 2 × 2 k-points), against plane-wave fitting on the CPU:

| Grid | Energy (hartree/atom) | Gap (meV) |
|---|---|---|
| Uniform mesh | -1.3e-5 | -0.09 |
| Atom-centred, level 3 (PySCF's default) | -8.9e-5 | -7.4 |
| Atom-centred, level 5 | -3.1e-5 | -1.5 |

The atom-centred grid caused the systematic error of the two silicon references. The runner now keeps the uniform mesh.

**The cutoff** for silicon (first atom off its site, 2 × 2 × 1 k-points), as the largest change from PySCF's own cutoff. The shift is the change in energy when every atom moves by the same vector, and the net force is the sum of the forces. Both should be zero.

| Share | Cutoff (hartree) | Mesh | Energy (hartree/atom) | Shift (hartree/atom) | Forces (hartree/bohr) | Net force (hartree/bohr) | Stress (hartree/bohr³) | Gap (eV) |
|---|---|---|---|---|---|---|---|---|
| 1.0 | 145.3 | 41³ | | -6.5e-10 | | 2.2e-8 | | |
| 0.8 | 116.2 | 37³ | 1.9e-9 | -3.1e-9 | 3.1e-8 | 4.1e-8 | 7.5e-11 | 1.4e-7 |
| 0.6 | 87.2 | 33³ | 4.5e-10 | -1.5e-9 | 1.9e-8 | 3.1e-8 | 9.4e-11 | 1.1e-7 |
| 0.5 | 72.6 | 29³ | 3.2e-8 | -2.2e-8 | 4.5e-7 | 4.9e-7 | 4.8e-10 | -2.3e-7 |
| 0.4 | 58.1 | 27³ | 3.3e-9 | -5.5e-9 | 2.5e-7 | 2.2e-7 | 1.1e-9 | -2.6e-7 |
| 0.3 | 43.6 | 23³ | -9.2e-9 | 1.7e-7 | 3.5e-6 | 3.9e-6 | 7.2e-9 | 1.0e-6 |
| 0.2 | 29.1 | 19³ | -5.2e-7 | -4.4e-7 | 2.0e-5 | 2.1e-5 | 4.1e-8 | -1.1e-5 |

The net force follows the largest error of the forces at every share, so a job can report it as a check of its own mesh. It is zero by symmetry in some crystals, where it says nothing.

**Not run yet:** the cutoff for harder elements and the multigrid part.

**Symmetry** (silicon, 4 × 4 × 4 k-points). PySCF's space-group symmetry left 8 of 64 k-points and took 83.9 s against 105.3 s. PySCF's own time reversal left 36 of 64 k-points and saved 17% of the time, because its density build evaluates the basis functions at all 64 (`nr_rks` in `pyscf/pbc/dft/numint.py`). `runner/periodic/time_reversal.py` uses the reduced set for the density as well. It has not run yet.
