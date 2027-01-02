# Design: elastic constants of a crystal

Steps 2 and 3 of "Building it" are built; `docs/decisions.md`, "Elastic constants", records what was settled. A researcher gives the workbench one relaxed crystal. The workbench strains its cell in a few directions, reads the stress of each strained cell, and fits the elastic constants C_ij. From them it reports the bulk and shear moduli, Young's modulus and Poisson's ratio of a polycrystal, and whether the crystal is mechanically stable. It follows the equation of state (`2027-01-01-equation-of-state-design.md`) in its job set, pages and exports.

## Method: stress against strain

Each strained cell gives six stress components, and each component is linear in the strain with an elastic constant as its slope. Fitting energies instead would need only energies, but it takes a second derivative and more strained cells, and every periodic job computes the stress already.

The plan follows the procedure of de Jong et al. ([10.1038/sdata.2015.9](https://doi.org/10.1038/sdata.2015.9)): one strain component at a time, four magnitudes between −1% and 1%, and the atoms relaxed in each strained cell. That is 24 cells. The general least-squares fit with symmetry is that of Le Page and Saxe ([10.1103/PhysRevB.65.104104](https://doi.org/10.1103/PhysRevB.65.104104)).

- **Strains.** −1%, −0.5%, 0.5% and 1% for each component that is needed. Provisional.
- **Strained cells.** The cell vectors and atoms are multiplied by 1 + ε, with ε symmetric, so the cell does not rotate. PySCF's stress is the derivative of the energy with respect to the same strain, divided by the volume (`pyscf/pbc/grad/rks_stress.py`, which cites Doll, [10.1080/00268970903193028](https://doi.org/10.1080/00268970903193028)). The shear components carry a factor of 2 in Voigt notation, which one test must fix with a known matrix.
- **The fit.** Least squares for the independent constants, with the stress at zero strain as a free value, so a small leftover stress of the starting crystal does not enter the slopes.

## Symmetry

spglib gives the rotations of the crystal. They set which constants are independent and which strain components are enough to find them all. The counts below come from applying the rotations to a general 6 × 6 matrix numerically, with the conventional axes along x, y and z.

| Crystal system | Independent constants | Components strained (Voigt) | Jobs |
|---|---|---|---|
| Cubic | 3 | 1, 4 | 8 |
| Hexagonal | 5 | 1, 3, 4 | 12 |
| Trigonal | 6 or 7 | 1, 3, 4 | 12 |
| Tetragonal | 6 or 7 | 1, 3, 4, 6 | 16 |
| Orthorhombic | 9 | all six | 24 |
| Monoclinic | 13 | all six | 24 |
| Triclinic | 21 | all six | 24 |

The workbench would compute the set for each crystal the same way, so no table of point groups is kept by hand. The matrix is reported in the axes of the conventional cell, and the result states those axes. A single strain that mixes components needs fewer jobs (Yu, Zhu and Ye, [10.1016/j.cpc.2009.11.017](https://doi.org/10.1016/j.cpc.2009.11.017)), but it lowers the symmetry further and is harder for a researcher to check, so it is left for later.

## What the engine's stress supports

Checked in the source of the versions in the engine image, PySCF 2.15.1 and GPU4PySCF 1.9.2. No calculation was run for this note.

| Functional | PySCF on the CPU | GPU4PySCF | The workbench today |
|---|---|---|---|
| PBE, PBEsol (GGA) | Yes | Yes | Yes, used by `relax-cell` |
| LDA, meta-GGA | Yes | Yes | No such periodic method is offered |
| HSE06, PBE0 (hybrids) | No: "Stress tensor for hybrid DFT" raises `NotImplementedError` | The derivative code includes exact exchange; untested here | No: the runner gives no stress for a hybrid |
| D3(BJ) dispersion | Not part of PySCF's stress | Not part of it | Added by the runner from simple-dftd3 |

Sources: [`krks_stress.py`](https://github.com/pyscf/pyscf/blob/v2.15.1/pyscf/pbc/grad/krks_stress.py) and [`rks_stress.py`](https://github.com/pyscf/pyscf/blob/v2.15.1/pyscf/pbc/grad/rks_stress.py) of PySCF; [`krks.py`](https://github.com/pyscf/gpu4pyscf/blob/v1.9.2/gpu4pyscf/pbc/grad/krks.py) and [`krks_stress.py`](https://github.com/pyscf/gpu4pyscf/blob/v1.9.2/gpu4pyscf/pbc/grad/krks_stress.py) of GPU4PySCF; `runner/periodic/forces.py` here.

- PySCF's CPU stress needs plane-wave fitting (FFTDF). The runner already switches to it after a multigrid SCF.
- The four semilocal methods the workbench offers are therefore enough, and the runner and the engine image need no change. `single-point` and `relax-atoms` both record the stress of the final structure.
- The engine tests compare silicon's stress with finite differences of the energy to 1e-6 (`tests/engine/test_engine_periodic_forces.py`). No test covers the shear stress of a cell without cubic symmetry, so one is needed first.

## Accuracy

- **The plane-wave mesh.** The workbench accepted each element's lower cutoff when it changed the stress by at most 0.01 GPa. At a strain of 0.5% that is up to 2 GPa in a constant, which is small for silicon and large for a soft molecular crystal. Soft crystals may need a higher `pw_cutoff_hartree`.
- **The k-mesh.** One set of subdivisions for every strained cell, as in the equation of state. De Jong et al. used far denser meshes for metals than for oxides.
- **The atoms.** A strain can free the atoms even in a cubic crystal: a shear along the cube axes moves the two silicon atoms against each other, while the atoms of rock salt stay at their inversion centres. The default force threshold of 0.023 eV/Å was chosen for structures. A convergence test showed that the constants need a tighter one, 0.002 eV/Å (`docs/evidence/2027-01-01-elastic-force-threshold`).
- **Dispersion.** The D3(BJ) cutoff puts an error of about 0.0035 GPa in the stress (`docs/decisions.md`, "Periodic dispersion"), below the error of the mesh.

## Cost

Each job costs at least one single point, and a relaxation costs several. At the default settings on 8 CPU threads a single point took 6 minutes for silicon and 8.2 hours for magnesium oxide (`docs/evidence/2026-12-30-periodic-time`).

| Crystal | Jobs | One single point for each job |
|---|---|---|
| Silicon | 8 | 0.8 hours |
| Magnesium oxide | 8 | 66 hours |
| Quartz (trigonal) | 12 | 122 hours |

Relaxing the atoms multiplies this by the number of steps, though an intermediate step computes no stress. Oxides need a GPU, where a quartz single point took 67 s. The form should show the number of jobs and the estimate before submission.

## What the result shows

- The matrix C_ij in GPa, with zero and dependent entries marked, and the fit residual of each independent constant.
- The Voigt, Reuss and Hill averages of the bulk and shear moduli (Hill, [10.1088/0370-1298/65/5/307](https://doi.org/10.1088/0370-1298/65/5/307)), and from Hill's values Young's modulus and Poisson's ratio.
- Whether every eigenvalue of the matrix is positive, which is the general condition for mechanical stability (Mouhat and Coudert, [10.1103/PhysRevB.90.224104](https://doi.org/10.1103/PhysRevB.90.224104)).
- The bulk modulus beside that of an equation of state, when the researcher has both, as a check of one against the other.

The workbench refuses a slab, a hybrid functional, a crystal whose starting stress is above the relaxation threshold of 0.1 GPa, and a set with too few finished strains to fix every constant. It warns when a residual is large or when the 0.5% and 1% strains give different slopes.

## Questions for the developer and a chemist

1. Are −1% to 1% in four steps right for both hard solids and molecular crystals?
2. Is a force threshold of 0.002 eV/Å tight enough for soft crystals? It was measured on silicon, diamond and silicon carbide.
3. Should a smaller set of mixed strains be offered for expensive crystals?
4. Which published values should the validation use? Silicon, diamond and magnesium oxide are cubic and have measured constants.

## Building it

1. An engine test of the shear stress of a strained cell against finite differences, on the CPU and the GPU.
2. `core/elastic.py`: the symmetry, the choice of strains, the fit and the averages, tested with known matrices for a cubic, a trigonal and a triclinic crystal.
3. An `[elastic_constants]` table and a job set of its own kind, then the page, the command, the CSV and the download for a paper.
