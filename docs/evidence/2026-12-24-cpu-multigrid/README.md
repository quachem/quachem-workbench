# PySCF's multigrid as the CPU path for crystals

On the CPU the runner uses plane-wave density fitting (FFTDF) for semilocal functionals. PySCF 2.15.1 also has a multigrid integrator, which is much faster on whole default jobs but gave a different energy for magnesium oxide. The runner does not use it. It may switch only when the energies agree with FFTDF within 1e-6 hartree per atom.

## The measurements so far

The values come from the reports of runs on 2026-12-24, on 8 threads of a cluster with PySCF 2.15.1. The energies are without D3.

| Crystal | k-mesh | Mesh | Multigrid | FFTDF | Difference (hartree/atom) | Multigrid SCF (s) | FFTDF (s) |
|---|---|---|---|---|---|---|---|
| silicon, atom off its site | 3 × 3 × 3 | 41³ | | | -1.6e-10 | 88 | 63 for the SCF |
| MgO, atom off its site | 2 × 2 × 1 | 99³ | -79.3452334063 | -79.3453097755 | 3.8e-5 | 616 | 1345 for the SCF |
| MgO, default job | 9 × 9 × 9 | 99³ | -79.4313255125 | -79.4314082239 | 4.1e-5 | 1431, 7 cycles | 36665 for the whole job |
| quartz, default job | 6 × 6 × 5 | 99 × 99 × 109 | -108.4673097349 | | 1.0e-8 from GPU4PySCF's multigrid | 2728, 9 cycles | 25946 for the whole job on a smaller mesh |

GPU4PySCF's multigrid agrees with FFTDF for magnesium oxide to 6.1e-8 hartree per atom (`docs/evidence/2026-12-23-periodic-gpu`).

## What the source shows

These points come from reading `pyscf/pbc/dft/multigrid/multigrid.py` and `multigrid_pair.py`.

**A box that is too small in a skewed cell.** `_eval_rho_bra` and `_eval_rho_ket` put the density of an atom's tight functions on a box of mesh points around the atom. They compute the edges of the box as `b.dot(atom_position - rcut)` and `b.dot(atom_position + rcut)`, which subtracts the radius from x, y and z and converts the result to fractional coordinates. That is the box around the sphere only when the lattice vectors are at right angles. In general the half-width along a lattice vector is the radius times the length of the reciprocal vector. In the primitive cell of rock salt, zinc blende and diamond, PySCF's box has 0.577 (1/√3) of the width it needs, so it cuts off part of the density.

PySCF uses the box only when the radius is at most 0.6 of the largest lattice component (`R_RATIO_SUBLOOP`), and only for an atom whose whole box is inside the cell. Three facts follow from that:

- In magnesium oxide the box is used for **oxygen**, which is at the middle of the cell. Magnesium is at the corner, so its functions always get the whole mesh, also when it is 0.05 Å off its site.
- In silicon the functions are too diffuse for the box.
- In a hexagonal cell such as quartz's, with a along x, the box is as wide as it needs to be or wider.

The potential matrix (`eval_mat`) and the pseudopotential use no such box, and GPU4PySCF's integrator has none. `box.py` repeats PySCF's formulas for the radii and the groups of functions in plain NumPy. It finds four groups of oxygen functions with the small box in magnesium oxide, which leave between 1e-4 and 6e-4 electrons each outside it, some of them negative, with a rough free-atom occupation. It finds no small box in silicon, zinc sulfide or a hexagonal cell with quartz's lattice.

**Inference.** The box explains every measurement: an error in magnesium oxide that does not depend on the k-mesh, and none in silicon, in quartz or on the GPU. No run has shown yet that the whole difference comes from it. If it does, the other candidates below are not needed.

**The other candidates.**

- *The mesh of each group of functions* (`KE_RATIO`, 1.3). A group gets a mesh whose cutoff is at least PySCF's estimate for its tightest function, or the whole mesh of the job. The step only decides how many meshes there are, so it should not matter.
- *Precision* (`EXTRA_PREC` and `cell.precision`). The functions are cut where they fall below about 1e-15, far below the difference.
- *The pseudopotential.* `get_pp` uses the same plane-wave form as FFTDF for the long-range part and the non-local part. It computes the short-range local part analytically, and FFTDF and GPU4PySCF compute it on the mesh. Oxygen's pseudopotential has the same terms as magnesium's, and quartz agrees with the GPU.

**MultiGridNumInt2 is not an alternative.** It works at the Γ point only: `nr_rks`, `eval_rho` and `eval_mat` raise `NotImplementedError` for any other k-point. The probe includes it at Γ, where it is a second opinion.

## The probe

`probe.py` has not run. It needs 8 threads and 16 GB, and no GPU. The times are estimates from the runs above.

| Command | Time | What it answers |
|---|---|---|
| `probe.py boxes mgo`, then `zns`, `lif`, `diamond`, `silicon` and `zno` | seconds each | Which atoms get the small box, and how wide it is |
| `probe.py terms mgo` | 30 to 45 min | Which change removes the difference |
| `probe.py half diamond` | 5 min | Whether the multigrid works on half of the k-points |

`terms` first converges the multigrid SCF without the small boxes and compares its energy with FFTDF's. It then computes the electrons and the energy terms of that one density matrix by FFTDF and by each variant, so the variants need no SCF. The reading:

- **The box is the cause** when `energy_per_atom_from_fftdf` is below 1e-6, "as PySCF ships it" and "as shipped, precision 1e-11" differ in the electrons and in the Coulomb energy, and "no small boxes" and "small boxes that hold the sphere" do not.
- **The precision or the meshes** when "no small boxes" still differs and one of the variants after it does not.
- **The pseudopotential** when `pseudopotential_per_atom` is about 4e-5.
- **`half`** passes when both lines are within 1e-8 hartree per atom of FFTDF.

## What a switch needs

- **The box.** Setting `R_RATIO_SUBLOOP` to 0 gives every atom the whole mesh. It is a configuration setting of PySCF (`pbc_dft_multigrid_r_ratio_subloop`), so the runner can set it without changing PySCF. The error is PySCF's, and a report to its developers is worth sending.
- **Half of the k-points.** `time_reversal.py` accepts FFTDF only. The multigrid keeps the real part of the density, which is what the method needs. The gain is small, because its time hardly depends on the k-points: 616 s for 4 and 1431 s for 729.
- **Forces and stress can stay with FFTDF, but they are not cheap.** At 2 × 2 × 1 k-points they took 624 s for magnesium oxide, as long as the whole multigrid SCF (616 s). In the cutoff probe they cost as much as 2 to 7 FFTDF cycles, and unlike the multigrid SCF they grow with the k-points. For the default magnesium oxide job, whose forces are zero by symmetry, the stress is therefore about 8500 s by the workbench's estimate, against 1431 s for the SCF. The job would take about 3 hours in the place of 10. The logs do not split that job's time, so this is an estimate. PySCF has no multigrid gradient for k-points on the CPU.
- **The forces' density.** In the first probe the forces from the two sets of orbitals differed by 8.5e-7 hartree/bohr with the error in place, below the limit of 1e-5.
- **Smearing** changes the occupations only, and PySCF's multigrid takes any occupations. It needs an engine test on aluminium.
- **Bands** call `get_veff` at other k-points, which the integrator supports. They need the band test with it.
- **The estimate** needs a term for the multigrid SCF, which grows with the mesh and hardly with the k-points, beside the present one for the forces and the stress. The memory estimate stays, because the forces and the stress set it.
- **The record.** `density_fitting` in the provenance would say multigrid for CPU jobs. The methods paragraph takes the cutoff from that word today, so it would have to use the device.
- **Tests.** The CPU references are FFTDF values and stay. The GPU cases become CPU cases as well: silicon, aln, mgo, lif, zns, hbn, urea, aluminium and bn-layer within the same limits. Of these only mgo is known to use the small box, so it guards the fix. The probe's cutoff shares were measured with FFTDF, so the multigrid needs the shift test on the default meshes.
