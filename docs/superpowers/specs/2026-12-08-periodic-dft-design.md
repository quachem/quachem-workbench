# Design: periodic DFT for crystals and surfaces

Status: **approved by the developer, 2026-12-08, with all eight decisions below as recommended.** The developer approved periodic DFT as a planned feature. This document designs its first version and contains no implementation code. Every chemistry default in it is provisional until the chemist collaborator reviews it, and each records its source. The engine findings come from the engine image `qcw-engine:0.4.0` (PySCF 2.15.1, GPU4PySCF 1.9.2) and the probe in `docs/evidence/2026-12-08-periodic-probe/`.

## Decisions for the developer

All eight points are decided as recommended (approved 2026-12-08). Validation does not gate a feature: anything outside the validated range is allowed where it works and shows "<Feature> is unvalidated. Please check your work." The chemistry defaults stay provisional until the chemist's review.

1. **What the first version computes.** Recommended: a single point (energy, band gap and density of states), a relaxation of the atoms in a fixed cell, a relaxation of the atoms and the cell together, and a band structure along the standard path of the crystal's lattice. An optional band-gap step repeats the single point with the HSE06 hybrid functional at the relaxed structure, as the UV-Vis step does for molecules. Phonons, elastic constants, surface energies as a job set, adsorption energies as a job set, charged cells and spin-polarised systems come later.
2. **Which materials.** Decided: insulators, semiconductors, molecular crystals and slabs with adsorbates, closed-shell and neutral. The validation subset uses the elements already validated for molecules. Other elements, including transition metals and their oxides (TiO₂, ZnO, perovskites), run where a GTH pseudopotential and basis exist and the SCF works, and their results carry "<Element group> are unvalidated. Please check your work." Metals run when the researcher turns on smearing, with "Metals are unvalidated. Please check your work." Validating them is planned work, decided together with the open question in spec section "Open questions" on Zn, Cd and Hg.
3. **Default method.** Recommended: PBE-D3(BJ) with the GTH pseudopotentials made for PBE and the DZVP-MOLOPT-SR basis set, for every geometry, and HSE06 in the same basis for the band-gap step. PBE alone is offered for comparison with the published PBE data that most materials databases hold, and PBEsol (with its own GTH pseudopotentials) for lattice constants of dense solids. PBE0 is offered for the band-gap step.
4. **Add ASE to the engine image (new dependency).** ASE 3.30.0 is LGPL-2.1-or-later (read from its `pyproject.toml` and `LICENSE` at tag 3.30.0, commit `473e514`). Both engines already use ASE for cell relaxation (`pyscf/geomopt/ase_solver.py` and `gpu4pyscf/geomopt/ase_solver.py`, which import `ase.filters` and `ase.optimize`) and for band paths (`pyscf/pbc/tools/pyscf_ase.py`), but neither engine installs it. The runner would use its cell filter, its BFGS optimiser, its atom constraints and its band paths. ASE requires NumPy and SciPy (already in the image) and Matplotlib 3.11 (the Matplotlib licence, a PSF-style permissive licence, read from `LICENSE/LICENSE` in its repository), which brings contourpy, cycler, fonttools, kiwisolver, Pillow, pyparsing and python-dateutil (permissive licences, Task 1 confirms each from its repository). ASE runs only inside the engine image, unmodified, so the image meets the LGPL as it already does for dftd4 and simple-dftd3. The alternative is a cell optimiser written for the workbench, which is more code that nobody else tests. Decided: yes (approved 2026-12-08).
5. **Add spglib to the engine image (new dependency).** spglib 2.8.0 is BSD-3-Clause (read from its GitHub repository's licence). The runner uses it to name the space group before and after a relaxation, and ASE's `FixSymmetry` constraint uses it to keep a relaxation in the crystal's space group. Its only runtime requirement is NumPy. Decided: yes (approved 2026-12-08; the editors design records the same dependency). Whether the app itself needs spglib (for example to find a primitive cell in the editor) is decided in the editor's design.
6. **Slabs as three-dimensional cells with vacuum.** PySCF can treat a slab as truly two-dimensional (`cell.dimension = 2`), which removes the interaction between a slab and its periodic images. The usual practice, and the form that CIF and POSCAR files hold, is a three-dimensional cell with a vacuum gap. Recommended: three-dimensional cells with at least 15 Å of vacuum, a k-mesh of 1 along the vacuum direction, and a check that rejects a slab with a large dipole across the vacuum until a dipole correction is added. Truly two-dimensional cells can follow once they pass the same CPU-against-GPU tests.
7. **Where crystals appear in the app.** Recommended: the same New job form, Jobs list, job page and job sets as molecules. A crystal from the editor opens the "Crystal" presets in the calculation section, and the job page gains Structure, Bands and Density of states tabs. A separate area for materials would duplicate the queues, approvals and targets.
8. **Validation tolerances.** Recommended: the provisional tolerances in section 8, reviewed after the first full run and by the chemist collaborator, as for the molecular tiers.

## Summary

- **Engines.** PySCF's `pbc` module provides Gaussian-basis periodic Hartree-Fock and Kohn-Sham DFT with k-point sampling, GTH pseudopotentials with matching basis sets, several density-fitting schemes, smearing, nuclear gradients, stress tensors for semilocal functionals, and band energies at any k-point. GPU4PySCF 1.9.2 provides the same main pieces on the GPU, including stress tensors with Gaussian density fitting and a multigrid integrator, and warns that its periodic density fitting is "currently experimental and subject to significant changes".
- **Strengths and weaknesses.** A Gaussian basis suits molecular crystals, insulators and slabs with adsorbates, where the vacuum costs nothing and hybrid functionals stay affordable. It suits metals and large dense cells less well than a plane-wave code, because metals need dense k-meshes, Gaussian density fitting grows with the square of the number of k-points, and diffuse Gaussian functions become linearly dependent in close-packed solids.
- **Validation.** Tier A0 compares the CPU and the GPU. Tier A1 reproduces all-electron PBE equations of state from the ACWF verification set (Bosoni et al. 2024). Tier B compares band gaps with the experimental gaps collected by Borlido et al. (2019). Tier C compares lattice constants with experimental values corrected for zero-point expansion (Hao et al. 2012), and molecular-crystal cell volumes and lattice energies with the revised X23 set (Dolgonos, Hoja and Boese 2019).

## 1. What the engines provide

### 1.1 PySCF 2.15.1 (CPU)

- **Cells and k-points.** `pyscf.pbc.gto.Cell` holds lattice vectors, atoms, a basis and a pseudopotential. `cell.make_kpts(mesh)` builds a Monkhorst-Pack mesh (Monkhorst and Pack, Phys. Rev. B 1976, 13, 5188), including Γ by default. `KRKS` runs restricted Kohn-Sham DFT over the mesh. PySCF's own documentation says that "only a subset of all methods in PySCF support k-point sampling and they are prefixed with 'K'" ([pyscf.org/user/pbc.html](https://pyscf.org/user/pbc.html)).
- **Pseudopotentials and basis sets.** The image holds the GTH pseudopotentials for PBE, PBEsol, BLYP, BP, PADE (LDA) and HF (`pyscf/pbc/gto/pseudo/gth-*.dat`), the CP2K libraries `GTH_POTENTIALS` and `POTENTIAL_UZH`, and the matching basis sets: GTH-SZV to QZV3P, the MOLOPT and MOLOPT-SR sets (VandeVondele and Hutter, J. Chem. Phys. 2007, 127, 114105), and the correlation-consistent GTH-cc-pVXZ sets (Ye and Berkelbach, J. Chem. Theory Comput. 2022, 18, 1595). The pseudopotentials are those of Goedecker, Teter and Hutter (Phys. Rev. B 1996, 54, 1703), Hartwigsen, Goedecker and Hutter (Phys. Rev. B 1998, 58, 3641) and Krack (Theor. Chem. Acc. 2005, 114, 145). All-electron calculations with molecular basis sets also run, with Gaussian density fitting.
- **Density fitting.** PySCF's documentation ([pyscf.org/user/pbc/df.html](https://pyscf.org/user/pbc/df.html)) describes three schemes. FFTDF (plane-wave fitting, the default) "can be considered exact for pseudopotential-based calculations" with a large enough plane-wave mesh and is not practical all-electron. GDF (Gaussian fitting) works with pseudopotentials and all-electron, is required for low-dimensional cells, and has "typical SCF energy error about 1e-5 to 1e-4 E_h per atom"; its disk use grows with the square of the number of k-points for hybrids. MDF mixes the two and is more accurate than GDF.
- **Gradients and stress.** `pyscf/pbc/grad/krks.py` gives nuclear gradients with k-points. In the probe, the CPU gradient with GDF failed (`AttributeError: 'GDF' object has no attribute 'get_j_e1'`), so CPU gradients need FFTDF. `pyscf/pbc/grad/krks_stress.py` gives the stress tensor for LDA, GGA and meta-GGA functionals with FFTDF only (it asserts `isinstance(with_df, FFTDF)`) and raises `NotImplementedError('Stress tensor for hybrid DFT')` for hybrids.
- **Relaxations.** `pyscf/pbc/geomopt/geometric_solver.py` relaxes the atoms in a fixed cell through geomeTRIC. `pyscf/geomopt/ase_solver.py` relaxes the atoms and the cell through ASE's `UnitCellFilter` and `BFGS`, which needs ASE (decision 4).
- **Bands and smearing.** `mf.get_bands(kpts)` returns band energies at any k-points from a converged SCF. `pyscf/pbc/scf/addons.py` provides Fermi-Dirac and Gaussian smearing.
- **Dispersion.** The periodic SCF classes do not add a dispersion correction. pyscf-dispersion 1.7.0, already in the image, passes the lattice to simple-dftd3 and dftd4 (`pyscf/dispersion/dftd3.py`, lines 70 to 84) and returns the energy, the gradient and the virial, so the runner adds D3(BJ) to the energy, the forces and the stress itself.
- **Not available.** VV10 nonlocal correlation in periodic cells (`gpu4pyscf/pbc/dft/krks.py`: "VV10 not implemented for periodic system"), so ωB97X-V has no periodic form; and the composite 3c methods, which have no periodic driver.

### 1.2 GPU4PySCF 1.9.2 (GPU)

GPU4PySCF's `FEATURES` file lists for periodic systems: RHF, UHF, RKS and UKS at Γ and with k-points; all-electron and GTH pseudopotential calculations; Gaussian density fitting for exact exchange; multigrid integration for LDA, GGA and meta-GGA functionals with nuclear gradients and stress tensors; analytical nuclear gradients and stress tensors for HF and DFT with Gaussian density fitting; DFT+U; second-order SCF; Fermi and Gaussian smearing; band structures and charge population analysis; geometry and lattice optimisation through ASE; and numerical Γ-point Hessians and phonon modes. Its CHANGELOG dates the stress tensor with Gaussian density fitting to version 1.9.0 (pull request #896) and fixes "Stress units and center-of-mass constraints in ASE geometry optimization" in the same release. The multigrid method is described in Li et al., arXiv:2603.24881 (2026), which reports up to 25 times the speed of the CPU code on an H100 for systems up to 1536 atoms.

The image's GPU4PySCF warns "PBC.df is currently experimental and subject to significant changes" whenever it builds a Gaussian density fit (`gpu4pyscf/pbc/df/df.py`, line 121), and marks its Γ-point Hessian as an "EXPERIMENTAL FEATURE". The workbench therefore enables each periodic path on the GPU only after its GPU-against-CPU engine test passes, as spec section 4 requires for molecules.

### 1.3 Probe of 2026-12-08

The probe ran in `qcw-engine:0.4.0` (image ID `sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010`) on the development machine (RTX 3070, driver 610.88, synchronous launches, `OMP_NUM_THREADS=8`). The system is silicon in its primitive cell (a = 5.431 Å, 2 atoms) with PBE, `gth-pbe` and `gth-dzvp` (26 basis functions), unless stated. The CPU and GPU runs overlapped in time, so the times show orders of magnitude only. The scripts and outputs are in `docs/evidence/2026-12-08-periodic-probe/`.

| Case | CPU (PySCF) | GPU (GPU4PySCF) |
|---|---|---|
| PBE, 3×3×3, FFTDF | −7.84016572 hartree, gap on the mesh 0.737 eV, 156 s | −7.84016572 hartree (identical to 1e-8), 0.737 eV, 40 s |
| PBE, 3×3×3, multigrid | not offered on the CPU path | −7.84016572 hartree; SCF, gradient and stress together in 10.6 s |
| PBE, 3×3×3, GDF | −7.84039569 hartree (2.3e-4 from FFTDF), 0.729 eV | −7.84017749 hartree (1.2e-5 from FFTDF), 0.737 eV |
| Nuclear gradient at the symmetric structure | FFTDF: largest component 2.8e-12, 172 s; GDF: fails, `'GDF' object has no attribute 'get_j_e1'` | FFTDF, multigrid and GDF: below 1.1e-10 |
| Stress tensor | FFTDF: −2.02e-4 hartree/bohr³ on the diagonal, 150 s | FFTDF and multigrid: −2.024e-4; GDF: −2.02e-4 |
| PBE0, 2×2×2, GDF | −7.78352559 hartree, gap 2.453 eV, 36 s | −7.78339195 hartree (1.3e-4 from the CPU), gap 2.461 eV, 35 s |
| HSE06, 2×2×2, GDF | not run | −7.77566328 hartree, gap 1.633 eV, 30 s |
| r2SCAN, 2×2×2, GDF | not run | −7.76434748 hartree, gap 0.784 eV, 36 s |
| PBE, 3×3×3, GDF, `gth-dzvp-molopt-sr` | not run | −7.85021803 hartree, gap 0.749 eV |
| Bands at Γ and X (from a 3×3×3 SCF) | GDF: works (Γ: −5.607, 6.423 (×3), 8.991 eV; up to 11 meV from the GPU FFTDF values, the difference between the fitting schemes) | FFTDF: works (Γ: −5.604, 6.426 (×3), 8.991 eV); GDF: fails, `assert kpts_band is None or kpts_band is kpts` in `gpu4pyscf/pbc/df/df_jk.py` |
| A two-dimensional cell (`dimension = 2`), GDF | not run | fails: "The coulG kernel for range-separated Coulomb potential for dimension=2 is inaccurate" |
| k-mesh convergence, FFTDF | 2×2×2: −7.76743; 3×3×3: −7.84017; 4×4×4: −7.85636 hartree | not run |

What the probe shows:

- For semilocal functionals, the GPU's FFTDF and multigrid paths give the CPU's FFTDF energy and stress to the printed digits, and the multigrid path was the fastest case of the probe.
- The CPU and GPU Gaussian density fits are different algorithms: their PBE energies differ by 2.2e-4 hartree per cell, and the GPU's is closer to FFTDF. CPU GDF is therefore never the reference for a GPU result.
- CPU gradients need FFTDF, and GPU band paths need FFTDF or multigrid, so a hybrid band path is left out of the first version; the hybrid step reports the gap and the density of states on its k-mesh.
- Silicon's energy changes by 16 mhartree per cell from 3×3×3 to 4×4×4, which is why the default is a k-point density (7×7×7 for silicon) and tier A0 checks k-convergence.
- Two-dimensional cells failed on the GPU, which supports decision 6.

## 2. Where a Gaussian-basis periodic code is strong and weak

Researchers who know plane-wave codes will ask how this compares. The workbench states the comparison in its documentation and on the job page:

- **Strong: molecular crystals, insulators and semiconductors.** Localised Gaussian functions describe molecules and ionic or covalent insulators compactly, and an insulator's energy converges quickly with the k-mesh.
- **Strong: slabs, surfaces and adsorbates.** Gaussian functions place nothing in the vacuum, so a thick vacuum gap costs almost nothing with Gaussian density fitting, while a plane-wave code pays for every cubic ångström of vacuum.
- **Strong: hybrid functionals.** Exact exchange with Gaussian density fitting is affordable for small and medium cells, so HSE06 band gaps are practical on a workstation GPU.
- **Weak: metals.** A metal needs a dense k-mesh and smearing for its Fermi surface. Gaussian density fitting stores three-index integrals that grow with the square of the number of k-points for hybrids, and the SCF converges more slowly. The first version runs metals with smearing and labels them "Metals are unvalidated. Please check your work." (decision 2).
- **Weak: large dense cells and basis-set convergence.** Diffuse Gaussian functions become nearly linearly dependent in close-packed solids (Ye and Berkelbach 2022 describe this for the molecular cc-pVXZ sets), so the basis cannot be enlarged as simply as a plane-wave cutoff. The MOLOPT-SR and GTH-cc sets were built to avoid this, and the runner checks the overlap matrix (section 5.4).
- **Different numbers from plane-wave results.** A Gaussian basis has a basis-set incompleteness that a plane-wave cutoff does not, so lattice constants and band gaps differ slightly from plane-wave results with the same functional. Tier A1 measures the difference against all-electron reference data.

## 3. Scope and jobs

### 3.1 New jobs

Spec section 2 lists the jobs the workbench serves. This design adds three:

8. **Relax a crystal and get its band gap.** A materials scientist imports a CIF or POSCAR file, relaxes the cell and the atoms, and gets the lattice parameters, the density, the band gap (direct or indirect, with the k-points of the band edges), the density of states and, optionally, the band structure and an HSE06 band gap.
9. **Relax a surface with an adsorbate.** A researcher builds a slab in the editor, fixes the bottom layers, places a molecule on it, and relaxes the free atoms. A job set of the slab, the molecule and the combined system gives the adsorption energy (section 6.3).
10. **Compare polymorphs.** A job set of relaxed crystals of one compound gives their energies per formula unit relative to the most stable one, in kJ/mol, as job 2 does for isomers.

### 3.2 Tasks

| Task | What it computes | Device rules (section 5.3) |
|---|---|---|
| `single-point` | SCF energy, band edges and gap on the k-mesh, density of states, Mulliken charges, the forces and the stress (semilocal functionals) | CPU or GPU |
| `relax-atoms` | Atom positions in a fixed cell; fixed atoms stay where they are | CPU (FFTDF) or GPU |
| `relax-cell` | Atom positions and the cell together, at zero external pressure | CPU (FFTDF) or GPU; semilocal functionals only |
| `bands` sub-step | Band energies along the standard path of the lattice, after any task, for semilocal functionals | Same device as the task (FFTDF or multigrid) |
| `band_gap` step | An SCF with a hybrid functional at the final structure: gap and density of states | GPU, or CPU with GDF |

A hybrid functional (HSE06, PBE0) never relaxes a cell, because neither engine has a hybrid stress tensor on the CPU, and the GPU stress for hybrids is not yet covered by a GPU-against-CPU test. A hybrid relaxation of atoms in a fixed cell is left for later.

## 4. Inputs

### 4.1 What the editor hands a periodic job

The editor design (branch `editors-rd-design`) builds crystals from CIF and POSCAR files, makes supercells and cuts slabs. It hands a job one record, `PeriodicStructure` (`core/crystal.py`, schema version 1), which the job validates whatever produced it. The editor may write any record that passes these checks, and the job never reads the editor's own files.

| Field | Meaning |
|---|---|
| `name` | Optional label. |
| `lattice_vectors_angstrom` | Three rows, a, b and c, in Cartesian ångström. Right-handed (positive determinant). |
| `periodic` | `[true, true, true]` for a bulk crystal; `[true, true, false]` for a slab, whose c vector must be perpendicular to a and b and spans the slab and its vacuum. |
| `elements` | Element symbols, one per atom. |
| `coordinates_angstrom` | Cartesian positions in ångström, in the same frame as the lattice vectors. Atoms outside the cell are allowed; the runner wraps them into it. |
| `charge`, `multiplicity` | 0 and 1 in the first version: a charged periodic cell needs a compensating background, and spin-polarised cells come later. |
| `fixed_atoms` | 0-based indices of atoms that stay fixed during relaxation, for example the bottom layers of a slab. |
| `origin` | Where the structure came from: `source_format` (`cif`, `poscar`, `built`), the source file's SHA-256 and name, the source space group as written in the file, the supercell matrix (3 × 3 integers) and, for a slab, the Miller indices, the number of layers and the vacuum thickness. Informational; not part of the content hash. |
| `parent_hash` | The structure this one was edited from, as for molecules. |

The content hash is the SHA-256 of the key-sorted compact JSON of the lattice vectors, the periodicity, the elements, the coordinates (each rounded to 9 decimals, as `content_hash_of` does for molecules), the charge, the multiplicity and the fixed atoms.

The job refuses a record, with every reason listed, when: an element is unknown or has no GTH pseudopotential or basis set in the chosen families (`core/elements.py`); the cell volume is below 1 Å³ per atom; two atoms, counting periodic images, are closer than 0.5 Å; a slab's c vector is not perpendicular to a and b within 0.1°, or its vacuum gap (the c length minus the slab's thickness) is below 10 Å; the cell holds more than 200 atoms (provisional, a workbench choice to bound memory on an 8 GB GPU, raised after the benchmarks of section 9); or the electron count is odd.

The job file accepts the same structure in three ways, so a researcher without the editor can still run a job: a `[[crystal]]` table with `file = "quartz.cif"` or `file = "POSCAR"`, read by the app's CIF and POSCAR reader from the editor design; the same table with `lattice` and `atoms` written out; or a `.json` file holding a `PeriodicStructure`.

### 4.2 The job file

```toml
[periodic]
task = "relax-cell"            # single-point | relax-atoms | relax-cell
method = "pbe-d3bj"            # default; pbe, pbesol, pbesol-d3bj
basis = "gth-dzvp-molopt-sr"   # default
kpoint_density = 25            # Å; or kmesh = [6, 6, 6]
bands = true                   # band structure along the standard path

[periodic.band_gap]            # optional hybrid step at the final structure
method = "hse06"               # default; pbe0

[[crystal]]
file = "silicon.cif"
```

`device`, `scf_conv_tol`, `scf_max_cycle`, `smearing`, `smearing_width_ev`, `relax_max_steps`, `force_threshold_ev_per_angstrom`, `stress_threshold_gpa`, `keep_symmetry` and `density_fitting` are optional and resolve to the defaults of section 5.1.

## 5. Calculations and defaults

### 5.1 Defaults

Every default is provisional until the chemist collaborator reviews it. The resolver records each with its source, as `core/calculation.py` does for molecules.

| Setting | Default | Source and reason |
|---|---|---|
| Method for geometries | PBE-D3(BJ) | PBE: Perdew, Burke and Ernzerhof, Phys. Rev. Lett. 1996, 77, 3865. D3(BJ): Grimme, Ehrlich and Goerigk, J. Comput. Chem. 2011, 32, 1456, with the PBE parameters of simple-dftd3. Dispersion is needed for molecular crystals and adsorbates, and a single default serves all three jobs. Plain PBE is offered because most published materials data use it. |
| Other methods | PBE, PBEsol (Perdew et al., Phys. Rev. Lett. 2008, 100, 136406), PBEsol-D3(BJ) | PBEsol was built for lattice constants of solids. |
| Method for the band-gap step | HSE06 (Heyd, Scuseria and Ernzerhof, J. Chem. Phys. 2003, 118, 8207, and erratum 2006, 124, 219906; Krukau et al., J. Chem. Phys. 2006, 125, 224106 for ω = 0.11 bohr⁻¹) | Semilocal functionals underestimate band gaps; Borlido et al. (2019) found hybrids among the more accurate functionals for gaps. PBE0 (Adamo and Barone, J. Chem. Phys. 1999, 110, 6158) is offered. |
| Pseudopotential | GTH for the functional: `gth-pbe` for PBE, PBE-D3(BJ), HSE06 and PBE0; `gth-pbesol` for PBEsol | Goedecker, Teter and Hutter 1996; Hartwigsen, Goedecker and Hutter 1998; Krack 2005. Hybrids use the PBE pseudopotentials, as is usual; the methods paragraph states it. |
| Basis set | `gth-dzvp-molopt-sr` | VandeVondele and Hutter 2007: optimised on molecules for condensed-phase use, with short-range functions that limit linear dependence. `gth-tzv2p-molopt` and the GTH-cc sets are offered. |
| k-mesh | Γ-centred Monkhorst-Pack mesh with n_i = max(1, ⌈25 Å / \|a_i\|⌉) along each periodic direction, and 1 along a slab's vacuum direction, capped at 12 per direction with a warning | A k-point density, so one setting fits cells of every size. 25 Å is a workbench choice for insulators, checked by the k-convergence test of tier A0 (section 8). The cap stops a very small cell from asking for thousands of k-points by default; a mesh set in the job input is not capped. |
| Density fitting | Semilocal on the CPU: FFTDF (needed for CPU gradients and stress); since 2026-12-24 the SCF of a cell with a large mesh uses multigrid (`docs/decisions.md`, "Periodic job size"). Semilocal on the GPU: the multigrid integrator, which is an FFTDF method and gave the CPU FFTDF energy and stress in the probe. Hybrids: GDF on both. | PySCF documentation and the probe (section 1.3). |
| SCF convergence | 1e-8 hartree per cell, at most 100 cycles | PySCF 2.15.1 default `conv_tol` for periodic SCF is 1e-7; a tighter value keeps forces and stresses smooth for the optimiser. |
| Smearing | Off. When on: Fermi-Dirac, 0.01 hartree (0.27 eV) | PySCF `scf.addons.smearing_`. A metal is labelled "Metals are unvalidated. Please check your work." |
| Relaxation thresholds | Largest atomic force below 0.023 eV/Å (4.5e-4 hartree/bohr) and largest stress component below 0.1 GPa, at most 200 steps | The force threshold equals the molecular optimiser's maximum-gradient threshold (spec section 4). 0.1 GPa changes the lattice constant of silicon (bulk modulus about 98 GPa) by about 0.03%. |
| Optimiser | ASE `BFGS` with `FrechetCellFilter` for `relax-cell`, `BFGS` alone for `relax-atoms`, `FixAtoms` for fixed atoms, and `FixSymmetry` when `keep_symmetry` is true (default true for `relax-cell`, false for `relax-atoms`, where an adsorbate usually breaks the slab's symmetry) | ASE documentation; one optimiser for both tasks keeps the behaviour the same on both devices. Keeping symmetry stops a relaxation drifting into a lower symmetry from numerical noise; the result records the space group before and after. |
| Band path | ASE `cell.bandpath()`, the special points of Setyawan and Curtarolo (Comput. Mater. Sci. 2010, 49, 299), 40 points per 1 Å⁻¹ | The common convention in materials databases. |
| Density of states | From the SCF mesh, Gaussian broadening of 0.1 eV, total and per element (Mulliken projection) | A workbench choice for display; the export holds the band energies, so a researcher can broaden them differently. |
| Linear dependence | The runner drops overlap eigenvectors below 1e-7 at each k-point and records how many it dropped | PySCF `scf.addons.remove_linear_dep_` threshold; provisional. |

### 5.2 Steps the runner takes

1. Build the `Cell` from the `PeriodicStructure`: wrapped coordinates, lattice, basis, pseudopotential, `dimension = 3`, and the plane-wave mesh PySCF chooses for the basis (`cell.mesh`, recorded).
2. Build the k-mesh from the k-point density and record it.
3. Run the SCF. A non-converged SCF fails the job with `scf_not_converged`, as for molecules. If the gap on the mesh is below 0.05 eV without smearing, the job fails with `looks_metallic` and suggests turning on smearing (provisional threshold).
4. For a relaxation, run ASE with a calculator class in `runner/periodic.py` that returns the energy, the forces and the stress from the engine, adding D3(BJ) from pyscf-dispersion. Each step goes to the progress file, as molecular optimisation steps do.
5. At the final structure, compute the forces and stress once more, the band edges, the gap, the density of states and the Mulliken charges, and, when asked, the band path and the hybrid band-gap step.

### 5.3 GPU and CPU

| Path | CPU | GPU in the first version |
|---|---|---|
| Semilocal SCF, forces, stress, relaxations | FFTDF, with a multigrid SCF for large meshes | Multigrid, once its test against CPU FFTDF passes |
| Band path (semilocal) | As the SCF | FFTDF or multigrid |
| Hybrid band-gap step | GDF | GDF, once its gap agrees with a CPU FFTDF hybrid reference within the hybrid tolerance below |
| Hybrid band path | not offered | not offered (GPU GDF has no band path) |

Hybrid results on the two devices use different fitting algorithms, so their test compares each with a converged CPU FFTDF hybrid calculation. The probe found the PBE0 gap of silicon 2.453 eV on the CPU and 2.461 eV on the GPU. The provisional hybrid tolerance is 1e-4 hartree per atom in energy and 0.01 eV in the gap, set from these numbers and reviewed after Task 11 of the plan.

The runner enables each path on the GPU only when its GPU-against-CPU engine test passes at the pinned versions, records the device and the reason, and runs the CPU path otherwise. For semilocal functionals the tolerance is 1e-6 hartree per atom in energy, 1e-5 hartree/bohr in forces, 1e-6 hartree/bohr³ in stress and 1e-3 eV in band energies (provisional).

### 5.4 Errors

- `scf_not_converged`, `relaxation_not_converged`, `gpu_out_of_memory`: as for molecules, with the last energy and structure kept.
- `looks_metallic`: section 5.2.
- `linear_dependence`: when more than 5% of the basis functions are dropped at any k-point, with a suggestion to use a smaller basis (provisional).
- `slab_dipole`: when a slab's dipole across the vacuum exceeds 0.1 e·Å per Å² of area, because the first version has no dipole correction (provisional).

## 6. Outputs

### 6.1 The periodic result

A periodic job writes a `PeriodicResult` (`core/periodic_result.py`) with `kind = "periodic"` and `schema_version = 1`, read by the same `read_job_result` dispatch that the script-jobs plan adds. Its fields:

- `energy_hartree` (per cell), `energy_per_atom_ev`, `energy_per_formula_unit_kj_mol`, `dispersion_hartree`;
- `final_structure: PeriodicStructure`, `lattice` (a, b, c in Å, α, β, γ in degrees, volume in Å³, density in g/cm³), `space_group_initial` and `space_group_final` (symbol and number, from spglib at 1e-3 Å);
- `forces_ev_per_angstrom`, `stress_gpa` (3 × 3; None for hybrids);
- `kmesh`, `kpoints` and their weights, `band_edges` (valence-band maximum and conduction-band minimum with their k-points, the gap, and whether it is direct), `fermi_level_ev` when smeared;
- `dos` (energies, total, per element) and `bands` (path labels, k-point distances, band energies) when computed;
- `band_gap_step` with its own method, basis, gap, band edges, device and settings;
- `mulliken_charges`, `relaxation_trajectory` (each step's energy, largest force, largest stress and lattice), `scf_converged`, `relaxation_converged`, `warnings`;
- `phase = "periodic"` and the labels of section 6.4.

Provenance holds what a molecular result's provenance holds, plus the pseudopotential, the k-mesh, the plane-wave mesh, the density-fitting scheme and its auxiliary basis, the smearing, the number of dropped basis functions and the ASE and spglib versions.

### 6.2 Exports

`qcw jobs export` and the job page write the final structure as a P1 CIF, a POSCAR and an extended XYZ file, the band structure and density of states as CSV, and the methods paragraph. The CIF and POSCAR writers are workbench code in `core/crystal_files.py`, shared with the editor design's readers so that a written file reads back to the same content hash.

### 6.3 Job sets

- **Polymorphs** (job 10): relative energies per formula unit in kJ/mol, after checking that every job used the same method, basis, pseudopotential and k-point density.
- **Adsorption** (job 9): E(slab + adsorbate) − E(slab) − E(adsorbate), with the adsorbate computed in a box of the slab's cell by the same periodic settings, which the set builds for the researcher (provisional; a gas-phase molecular result has a different basis and pseudopotential and is never mixed in).

### 6.4 Labels and the methods paragraph

Every periodic result carries the phase label "Periodic solid" (or "Periodic slab"), never "gas phase". A semilocal band gap carries "PBE band gaps underestimate measured gaps; the HSE06 step gives a closer estimate". A smeared result carries "Metals are unvalidated. Please check your work." A result with elements outside the validated set carries "<Elements> are unvalidated. Please check your work." The methods paragraph names the engine, the functional, the dispersion correction, the pseudopotential, the basis set, the k-mesh, the density-fitting scheme, the smearing, the relaxation thresholds and the optimiser, and cites PySCF's periodic papers (Sun et al., J. Chem. Phys. 2020, 153, 024109; Sun et al., J. Chem. Phys. 2017, 147, 164119 for mixed density fitting), GPU4PySCF when it ran on the GPU, ASE (Hjorth Larsen et al., J. Phys.: Condens. Matter 2017, 29, 273002), spglib (Togo, Shinohara and Tanaka, Sci. Technol. Adv. Mater.: Methods 2024, 4, 2384822) and each functional, pseudopotential and basis set paper.

## 7. Interface, command line and API

- **New job form.** When the structure is a crystal or slab, the calculation section shows the crystal tasks, the method and basis, the k-mesh (as the density and the mesh it gives for this cell), smearing, the band structure check box and the band-gap step. Fixed atoms come from the editor and are listed.
- **Job page.** Tabs: Summary (energy, lattice parameters before and after, space group, gap, labels), Structure (the cell in the 3D view with its unit-cell outline, from the editor design), Bands, Density of states, Relaxation (energy, force and stress by step) and Provenance.
- **Command line.** `qcw run` reads the `[periodic]` table. `qcw jobs result` prints the periodic summary; `qcw jobs export --format cif|poscar|xyz` writes the structure; `qcw jobs spectrum` gains `--kind bands|dos`. Every command has `--json` output with a published schema.
- **HTTP API.** `GET /jobs/{id}/result` returns `PeriodicResultOut` among the result kinds; the submission accepts a `PeriodicStructure` and the `[periodic]` table.

## 8. Validation

The tiers follow spec section 6. Every tolerance is provisional. The suite downloads each reference file from its source, records its checksum and citation, and commits only the transcribed extracts it needs.

- **Tier A0, the pipeline.** (a) CPU against GPU on silicon, diamond, MgO, NaCl, h-BN, ice Ih and the urea crystal, with the tolerances of section 5.3, for energy, forces, stress and band energies. (b) The runner against a direct PySCF call to 1e-8 hartree. (c) Forces and stress against central finite differences of the energy (step 1e-3 bohr and 1e-3 strain), including the D3(BJ) terms, to 1e-5 hartree/bohr and 1e-6 hartree/bohr³. (d) k-mesh convergence: at the default density, the energy per atom changes by less than 1 meV when the density rises to 40 Å, for each A0 solid.
- **Tier A1, reproduction of all-electron PBE.** The ACWF verification set (Bosoni et al., Nat. Rev. Phys. 2024, 6, 45; data on the Materials Cloud Archive, record 2023.81, doi:10.24435/materialscloud:s4-3h, CC BY 4.0) gives all-electron PBE equations of state from WIEN2k and FLEUR for unaries and oxides of every element up to curium. The workbench fits a Birch-Murnaghan equation of state to seven volumes (±6%) with plain PBE for the insulating crystals among the main-group elements it accepts, and reports the equilibrium volume, bulk modulus and the paper's ε and ν metrics. Provisional tolerance: equilibrium volume within 1.5% with the default basis; the report also shows `gth-tzv2p-molopt` to separate basis error from method error. The same-method comparison is the closest the project can make to tier A1 for molecules, because the reference is the same functional with no pseudopotential or basis error.
- **Tier B, band gaps against experiment.** Borlido et al., J. Chem. Theory Comput. 2019, 15, 5069, collected experimental structures and band gaps for 472 non-magnetic materials and computed them with 12 functionals. The suite takes the subset with validated-set elements and at most 20 atoms per primitive cell, computes PBE and HSE06 gaps at the experimental structures, and reports mean signed and mean absolute errors beside the paper's own values for PBE and HSE06. No pass or fail threshold, as for tier B of the molecules.
- **Tier C, structures against experiment.**
  - Lattice constants of the insulators and semiconductors in Hao et al., Phys. Rev. B 2012, 85, 014111 (58 solids with zero-point anharmonic expansion removed), compared with PBE, PBEsol and PBE-D3(BJ) relaxations. Reported as mean signed and mean absolute relative error.
  - Molecular crystals: the revised X23 set (Dolgonos, Hoja and Boese, Phys. Chem. Chem. Phys. 2019, 21, 24333; original set Reilly and Tkatchenko, J. Chem. Phys. 2013, 139, 024705, and Otero-de-la-Roza and Johnson, J. Chem. Phys. 2012, 137, 054103). Cell volumes after relaxation with PBE-D3(BJ), against the back-corrected experimental volumes, and lattice energies (crystal energy per molecule minus the energy of one molecule in a large box, with the same periodic settings), against the revised reference lattice energies. The X23 paper is CC BY-NC, so the suite commits only transcribed values with their citation.

The report names the engine image digest and the device of every run, and the website's validation pages gain a "Crystals" section.

## 9. Time and memory

The probe's silicon cell ran a PBE SCF with gradient and stress in 10.6 s on the RTX 3070 with the multigrid path, against about 8 minutes on 8 CPU threads with FFTDF while another job shared the machine. Hybrids with GDF took about 35 s on either device for 8 k-points. Two-atom silicon says little about 50-atom cells: memory for GDF grows with the square of the number of k-points for hybrids, and the GPU's 8 GB bounds the cell size.

Each estimate is measured, not claimed: the plan ends with a benchmark of silicon (2 atoms), MgO in a 2 × 2 × 2 conventional supercell (64 atoms), urea (16 atoms) and a 4-layer slab with an adsorbed water molecule (about 40 atoms), on the CPU and the RTX 3070, recording times and peak memory in the evidence folder and the README.

## 10. Documented limits

- Closed-shell and neutral cells only, because the first version has no spin-polarised or charged cells.
- Elements without a GTH pseudopotential and basis set in the supported families are refused. Other elements run and are labelled unvalidated.
- Metals need smearing to converge, and a metal without it fails with `looks_metallic`. A metal's result is labelled "Metals are unvalidated. Please check your work."
- No hybrid cell relaxations, no phonons, no elastic constants, no dipole correction for slabs, no truly two-dimensional cells, no spin-orbit coupling, no DFT+U.
- Band gaps are Kohn-Sham gaps (or generalised Kohn-Sham gaps for hybrids), not quasiparticle gaps, and leave out excitonic, spin-orbit and temperature effects.
- A Gaussian basis has a basis-set error that tier A1 measures; results differ slightly from plane-wave results with the same functional.
- GPU4PySCF calls its periodic density fitting experimental, so each GPU path depends on its engine test passing at the pinned version.

## 11. Dependencies

| Dependency | Where | Licence and source | Approval |
|---|---|---|---|
| ASE 3.30.0 | Engine image | LGPL-2.1-or-later, `LICENSE` and `pyproject.toml` at tag 3.30.0 (commit `473e514041b602a7eb8e79710121bdf8e558a7a5`, gitlab.com/ase/ase), read 2026-12-08 Approved 2026-12-08 (decision 4) |
| Matplotlib 3.11.2 and its requirements (contourpy, cycler, fonttools, kiwisolver, Pillow, pyparsing, python-dateutil) | Engine image, required by ASE | Matplotlib licence (PSF-style), `LICENSE/LICENSE` in github.com/matplotlib/matplotlib, read 2026-12-08; the others are checked in Task 1 Approved with ASE, 2026-12-08 |
| spglib 2.8.0 | Engine image | BSD-3-Clause, github.com/spglib/spglib licence and PyPI metadata, read 2026-12-08 Approved 2026-12-08 (decision 5); the editors design records the same entry |

PySCF, GPU4PySCF, pyscf-dispersion and geomeTRIC are already in the image. The CIF and POSCAR reading on the app side belongs to the editor design, which proposes its own dependencies.

## 12. Testing and invariants

Host tests cover the `PeriodicStructure` checks and hash, the resolver and its sources, the k-mesh rule, the CIF and POSCAR writers (read back by the editor's readers to the same hash), the result model, the job-set arithmetic, the routes and the commands. Engine tests cover tier A0 (a) to (d) on small cells. New invariants:

- Every periodic result records its pseudopotential, k-mesh, plane-wave mesh and density-fitting scheme.
- A periodic result is never labelled as a gas-phase value.
- A smeared result always carries the metallic-system label.
- A periodic job set never compares results computed with different methods, basis sets, pseudopotentials or k-point densities.

The existing invariant "Every result exported or shown is labelled as a gas-phase value" becomes "Every molecular result exported or shown is labelled as a gas-phase value".

## 13. Changes to the specification

Spec section 2 gains jobs 8 to 10; section 4's data model gains the periodic structure and result; section 5 gains periodic DFT in the planned features with the limits of section 10; section 6 gains the crystal tiers; section 7 gains the invariants above. These edits are made in the plan's first task, after the developer approves this design.

## 14. Open questions for the chemist collaborator

1. Is PBE-D3(BJ) the right single default, or should dense inorganic solids default to PBEsol?
2. Is 25 Å the right k-point density, and 0.023 eV/Å and 0.1 GPa the right relaxation thresholds?
3. Should the band-gap step default to HSE06 with PBE pseudopotentials, or to PBE0?
4. Is DZVP-MOLOPT-SR adequate for lattice constants, or should relaxations default to TZV2P?
