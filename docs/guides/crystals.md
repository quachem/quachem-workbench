# Crystals and surfaces

A periodic job computes a crystal, or a slab with vacuum along c, with DFT in a Gaussian basis: its energy, band gap and density of states, relaxed atoms or cell, band structure and, if you ask, an HSE06 or PBE0 band gap. Periodic DFT is unvalidated: every job and result carries "Periodic DFT is unvalidated. Please check your work."

## Starting a job

In the interface, choose New job, Crystal or slab. Choose CIF, POSCAR or extended XYZ files, or build the crystal in the 3D editor. The form shows the cell and the k-mesh as the service reads them, and says why a crystal cannot run. A crystal opened under Molecules goes to this form when you choose Use this structure in the editor, and "Edit as a new crystal" on a result does the same.

From the command line:

```toml
[periodic]
task = "relax-cell"            # single-point (the default), relax-atoms or relax-cell
method = "pbe-d3bj"            # default; or pbe, pbesol, pbesol-d3bj
basis = "gth-dzvp-molopt-sr"   # default
kpoint_density = 25            # Å, the default; or kmesh = [6, 6, 6]
bands = true                   # the band structure along the standard path
smearing = false               # true for a metal

[periodic.band_gap]            # optional: a hybrid calculation at the final structure
method = "hse06"               # default; or pbe0

[[crystal]]
file = "quartz.cif"            # or POSCAR, .vasp, .extxyz, .json
# slab = true                  # a slab with its vacuum along c
# fixed_atoms = [0, 1]         # 0-based, for relax-atoms
```

`qcw periodic check job.toml` prints the cell, the k-mesh, the plane-wave mesh and the estimated memory without submitting, and `qcw run job.toml` runs the job. `examples/silicon.toml` writes the lattice and atoms in the job file. `device`, `pw_cutoff_hartree`, `scf_conv_tol`, `scf_max_cycle`, `smearing_width_ev`, `relax_max_steps`, `force_threshold_ev_per_angstrom`, `stress_threshold_gpa` and `keep_symmetry` are optional.

The target needs the cpu-full or gpu-full engine image. A cluster's own environment needs PySCF 2.15 or later, ASE and spglib.

## Reading the result

The job page has tabs for the summary, the structure with its unit cell, the bands, the density of states, the relaxation, the exports and the provenance. `qcw jobs result` prints the summary, `qcw jobs crystal ID --format cif` writes the final structure (or `poscar`, `extxyz`), and `qcw jobs spectrum ID --kind bands` or `--kind dos` writes a curve as CSV.

- The band gap is the Kohn-Sham gap between the levels on the k-mesh. PBE gaps underestimate measured gaps, and the hybrid step gives a closer estimate.
- With smearing, the energy is the free energy E − TS.
- Mulliken charges carry noise of up to about 3e-5 e at the default settings.

## Comparing energies

- **Polymorphs:** several `[[crystal]]` entries make a job set, and its page lists the energies per formula unit relative to the lowest.
- **Adsorption:** `adsorbate_atoms = [8, 9, 10]` on one slab gives three jobs with the same settings: the slab with its adsorbate, the slab alone, and the adsorbate alone in the same cell. The set's page shows the adsorption energy. In the 3D editor, groups named `fixed` and `adsorbate` fill the form's fields.

The workbench compares energies only when the method, basis set, pseudopotential, k-point density, plane-wave cutoff and smearing are the same.

## Equation of state

An equation of state gives a crystal's equilibrium volume, its lattice parameters there, its bulk modulus and the pressure derivative of the bulk modulus. Relax the cell first, then start from the relaxed crystal. In the form, choose Equation of state as the task. In a job file, leave `task` out and add a table:

```toml
[periodic]
method = "pbe"

[equation_of_state]
points = 7                     # the default; 5 to 15 volumes
range_percent = 6              # the default: from 94% to 106% of the crystal's volume
# relax_atoms = true           # by default the atoms relax only when symmetry leaves them free

[[crystal]]
file = "silicon.cif"
```

`examples/silicon-equation-of-state.toml` is a complete file. Each volume is one job, and the jobs make a set. They share every setting and one k-mesh, which the workbench takes from the smallest volume, where the k-point density asks for the most points. The set's page shows the third-order Birch-Murnaghan fit, the energies with the fitted curve, and the downloads. `qcw sets show ID` prints the fit, and `qcw sets equation-of-state ID` writes the energies and volumes as CSV.

- The cell is scaled evenly, so its shape is held fixed. In a crystal that is not cubic the shape can change under pressure, and the result says that this is left out.
- There is no fit with fewer than 5 finished volumes, with jobs that differ in a setting, the k-mesh or the device, or when the lowest energy is at the edge of the volumes. The page gives the reason.
- A warning says when the curve follows the points poorly, when the equilibrium volume is near the edge, or when the space group changes between volumes.
- The values are for atoms at rest, without zero-point motion or temperature, so they differ from values measured at room temperature.
- With PBE-D3(BJ) or PBEsol-D3(BJ), the pair cutoff of the dispersion can put small steps in the energies (`docs/decisions.md`, "Periodic dispersion"). Look at the residuals.
- No calculation has tested the whole path yet. Tests with made-up energies check the fit and the set.

## Elastic constants

Elastic constants say how a crystal resists stretching and shearing. The workbench strains the cell in a few directions, reads the stress of each strained cell and fits the constants C_ij. From them it gives the bulk and shear moduli, Young's modulus and Poisson's ratio of a polycrystal, and says whether the crystal is mechanically stable. Relax the cell first with the same settings, then start from the relaxed crystal. In the form, choose Elastic constants as the task. In a job file, leave `task` out and add a table:

```toml
[periodic]
method = "pbe"

[elastic_constants]
max_strain_percent = 1         # the default: strains of -1%, -0.5%, 0.5% and 1%

[[crystal]]
file = "relaxed.cif"
```

`examples/silicon-elastic-constants.toml` is a complete file. The crystal's symmetry decides how many strained cells are needed: 8 jobs for a cubic crystal, 12 for a hexagonal or trigonal one, 16 for a tetragonal one and 24 for the others. The atoms relax in every strained cell, so each job takes several single points. `qcw periodic check` and the form show the symmetry, the number of jobs and a rough time before you submit. The set's page shows the matrix, the averages and the stresses. `qcw sets show ID` prints them, and `qcw sets elastic-constants ID` writes them as CSV.

- The constants are in the axes of the conventional cell: x along a, and z perpendicular to a and b. The result gives that cell, because its axes can differ from those of your file.
- Stresses are positive when the cell wants to shrink. A shear strain of 1% has ε_yz = ε_zy = 0.01, which is 2% in Voigt's notation.
- There are no constants when a strained component has fewer than 3 finished jobs, when jobs differ in a setting, the k-mesh or the device, or when the starting crystal has a stress above 0.1 GPa. The page gives the reason.
- A warning says when the stresses do not follow the strains closely, when the smaller and the larger strains give different constants, or when the crystal is not stable.
- The atoms relax to a force of 0.002 eV/Å in these jobs, tighter than the 0.023 eV/Å of an ordinary relaxation, because the force left on the atoms goes into the shear constants. `force_threshold_ev_per_angstrom` in the `[periodic]` table changes it.
- Soft crystals can need a higher `pw_cutoff_hartree`, because a small error in the stress is large beside a small constant.
- An equation of state of the same crystal with the same settings is a check. Its bulk modulus appears beside Voigt's average, which also scales the cell evenly.
- Slabs, fixed atoms and hybrid functionals are refused.
- No calculation has tested the whole path yet. Tests with made-up stresses check the fit and the set.

## Where this kind of calculation is strong and weak

A Gaussian basis suits molecular crystals, insulators, semiconductors and slabs, because localised functions describe them compactly and cost little in the vacuum. It suits metals and large dense cells less well than a plane-wave code: metals need dense k-meshes, and diffuse functions become nearly linearly dependent in close-packed solids. Lattice constants and gaps differ slightly from plane-wave results with the same functional.

## Limits

- Cells of at most 200 atoms, neutral, with an even number of electrons and no unpaired spins. A primitive cell with an odd number, such as aluminium's, needs a larger cell.
- Elements with a GTH pseudopotential and a basis set. PBEsol uses the PBE pseudopotentials, because the engine has a PBEsol one for boron only.
- A metal needs smearing; without it the job fails and says so. Metals are unvalidated.
- Hybrid functionals compute a band gap and never relax a structure.
- `relax-cell` takes no slab and no fixed atoms. A slab with a large dipole across its vacuum is refused, because there is no dipole correction yet.
- The element with the tightest basis function sets the plane-wave mesh of the whole cell. Magnesium, sodium, fluorine, beryllium, nickel and oxygen need far denser meshes than silicon, so an oxide with two atoms can cost more than a larger crystal of carbon or silicon. The New job form and `qcw periodic check` show the mesh, the element that sets it and the estimated memory, and they warn about a job that is too large. On a GPU, crystals with magnesium or fluorine use a denser mesh, which both show too. A job that starts with too little memory fails at once and says how much it needs.
- With the device on automatic, a job uses the GPU when the target has one and the method and elements are enabled there. Crystals with helium, neon or any metal except lithium, magnesium, aluminium and zinc run on the CPU for now. So do crystals with lithium, fluorine, magnesium or zinc in a basis set other than the two MOLOPT-SR ones, the basis sets GTH-cc-pVTZ and TZV2P-MOLOPT-GTH, and an HSE06 or PBE0 step with smearing. The provenance says which device ran and why.
- **On a CPU, plan for about ten atoms.** A single point at the default settings took 8.2 hours on 8 threads for magnesium oxide, with two atoms, and 10.2 hours for quartz, with nine (`docs/evidence/2026-12-30-periodic-time`). More than 90% of that was the stress and the forces. A relaxation takes about that long for each step, so relax oxides on a GPU. Silicon took 6 minutes.
- On the CPU, the workbench uses PySCF's multigrid integrator for the SCF of a crystal with a large plane-wave mesh, and plane-wave fitting for a small one. The provenance says which. Multigrid shortens a whole job only a little, by 19% for magnesium oxide and 1% for quartz. The two gave the same energies, forces, stresses and bands in ten test cases (`docs/evidence/2026-12-24-cpu-multigrid`).
- The estimates of memory and time are for the CPU, and they are rough: the jobs measured so far took from half to 1.6 times their estimated time. The workbench has none for the GPU. A job that runs out of GPU memory fails and says how much it could use.
- No phonons, elastic constants, spin polarisation, charged cells, spin-orbit coupling or DFT+U.

## What has been tested

The GPU gives the energies, forces, stresses and band energies of the CPU for silicon, aluminium nitride, boron nitride, urea, aluminium, magnesium oxide, lithium fluoride and zinc sulfide, and the HSE06 and PBE0 gaps of silicon and silicon carbide (`docs/evidence/2026-12-23-periodic-gpu`). The engine tests on the CPU used small cells and basis sets: silicon's energy and gap against a direct PySCF call and an earlier probe, forces and stress against finite differences, a metal with and without smearing, silicon relaxed in its cell and with one atom fixed, a band path with an HSE06 gap, and a boron nitride layer (`tests/engine/test_engine_periodic_*.py`). None of this compares results with experiment.

Time: at the default settings a single point of silicon took 348 s on 8 CPU threads and 43 s on a GPU with 4 GB for the job, and quartz took 67 s on that GPU (`docs/evidence/2026-12-23-periodic-defaults`, `docs/evidence/2026-12-23-periodic-gpu`). `qcw periodic check` gives a rough time for a single point on the CPU. Lower `kpoint_density` for a first look.
