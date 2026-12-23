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

`runner/periodic/gradient.py` computes the same gradient in blocks. It has not run yet.

## The probe

`probe.py` measures how the energy, forces, stress and gap change with a lower cutoff, compares PySCF's multigrid SCF with plane-wave fitting on the CPU, compares the gradient in blocks with PySCF's, and compares the grids of the hybrid step. It has not run yet.
