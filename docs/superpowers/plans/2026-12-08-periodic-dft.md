# Periodic DFT Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A researcher hands the workbench a crystal or slab (from the editor, a CIF or POSCAR file, or a job file), and the workbench computes its energy, band gap and density of states, relaxes its atoms or its cell, draws its band structure, optionally computes an HSE06 band gap, compares polymorphs and adsorption energies in job sets, and validates all of it against published reference data in tiers A0, A1, B and C.

**Architecture:** A periodic job is a third job kind beside preset and script jobs. `core/crystal.py` holds the `PeriodicStructure` record that the editor hands a job; `core/periodic.py` resolves the `[periodic]` table into settings with sources; `runner/periodic*.py` builds a PySCF or GPU4PySCF `Cell`, runs the SCF over a k-mesh, relaxes through an ASE calculator that adds periodic D3(BJ), and writes a `PeriodicResult` (`kind = "periodic"`). The service, command line and interface show it through the result dispatch that the script-jobs plan adds.

**Tech Stack:** Python 3.12, pydantic, Typer, FastAPI, pytest; PySCF 2.15.1 (`pyscf.pbc`) and GPU4PySCF 1.9.2 (`gpu4pyscf.pbc`), pyscf-dispersion 1.7.0, ASE 3.30.0 and spglib 2.8.0 in the engine image; React 19, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-08-periodic-dft-design.md` (the design), with `docs/spec.md`, `docs/decisions.md` and `docs/principles.md`.

## Status and deviations

A ticked step is done. A step that runs engine tests is ticked only after the tests have passed in the engine image.

CPU engine tests ran on a cluster on 2026-12-23:

- **Silicon single point, at 1ac4276:** 16 passed and 3 failed. A probe explained the failures (`docs/evidence/2026-12-23-periodic-differences`): simple-dftd3's hard pair cutoff, and the plane-wave mesh with the SCF threshold. The three tests now check what the probe supports, and they have not run again.
- **Relaxations and band structures, at 2ff02b7:** 6 passed. The four Gaussian density fitting cases (`-k gaussian_fitting`) were left out and have not run.
- **GPU:** the eleven cases and a cell relaxation passed on 2026-12-23 and 2026-12-24, and every method is enabled. The cases mgo, lif and zns have not run (`docs/evidence/2026-12-23-periodic-gpu`).

The unit and interface tests of the changed files pass on the developer's computer. The whole host and web suites have not run, so the steps that ask for them are open. The steps that expect a new test to fail first are open where nobody recorded that run. Still to do: the GPU cases mgo, lif and zns, the runs of the validation tiers (Tasks 19 to 22, whose code and data are written), the benchmarks and the website pages (Task 23).

Where the code differs from the tasks below:

- **Task 1:** the engine image's Materials layer already installs ASE and spglib, and `docs/decisions.md` already records their licences. The layer is in the `cpu-full` and `gpu-full` images only, so a periodic job needs one of them.
- **PBEsol pseudopotentials (Task 4, design decision 3):** PySCF 2.15.1 has a GTH-PBEsol pseudopotential for boron only, as `pbc/gto/pseudo/gth-pbesol.dat` and `GTH_POTENTIALS` show. PBEsol therefore uses the GTH-PBE pseudopotentials, the setting records why. `docs/chemist-review.md` lists the choice (H2).
- **Band-gap step (Task 4):** it has its own k-point density, 12.5 Å by default, because the cost of exact exchange grows with the square of the number of k-points. Silicon gets a 4 × 4 × 4 mesh there and 7 × 7 × 7 for its geometry.
- **Density fitting (Task 4):** it is not a setting. The functional and the device decide it, because the other combinations fail, and the result records it.
- **Elements (Task 2):** `core/gth_coverage.json` lists the elements each basis set covers for the valence charge that PySCF's default pseudopotential has. `scripts/gth_coverage.py` writes it, and an engine test compares it with the installed PySCF.
- **Odd electron counts (Task 7):** aluminium's primitive cell has 13 electrons and is refused, so the metal tests use the conventional cell of 4 atoms.
- **Slabs (Task 4):** `relax-cell` is refused for a slab, because it would shrink the vacuum.
- **Linear dependence (Task 7):** PySCF 2.15.1 deprecates `remove_linear_dep_` and drops overlap eigenvectors itself. The runner sets that threshold to 1e-7 for the job.
- **Smearing (Task 7):** the energy of a smeared result is the free energy E − TS, because the engine's forces and stress are its derivatives. The result also records the energy at zero width.
- **Record (Task 5):** `JobBundle.periodic` and `JobSpec.periodic` hold one `PeriodicJob` with the structure and the resolved settings.
- **CIF round trip (Task 3):** a CIF stores cell lengths and angles, so a cell read back is turned into the standard orientation and has another content hash. The test compares the cell parameters and the fractional coordinates. `structio/` already has the writers.
- **Relaxations (Task 9):** every step uses the plane-wave mesh of the first, so the energies belong to one surface, and the job computes the final structure again when its own mesh differs. Fixed atoms are refused with `relax-cell` and with `keep_symmetry`.
- **GPU cases (Task 11):** aluminium nitride and silicon carbide replace magnesium oxide, whose mesh was too large for the CPU reference at PySCF's cutoff (`docs/evidence/2026-12-23-periodic-meshes`). It returned at the default cutoff with lithium fluoride and zinc sulfide.
- **GPU comparison (Task 11):** the CPU values come from committed files that `scripts/periodic_reference.py` writes, so the GPU tests run no CPU calculation. Each case is one test.
- **Band path (Task 10):** a cell in which ASE finds no standard lattice gives a warning and no band structure.
- **Dispersion (Task 8):** the pair sum keeps simple-dftd3's hard cutoff, so its strain derivative is compared with differences on the Ewald sum, and a second test bounds what the cutoff changes (`docs/decisions.md`, "Periodic dispersion").
- **Submission (Tasks 5 and 15):** a crystal is always sent as a file or written out in the job input, so the submission has no structure field. `POST /periodic/check` answers what a job input would do, for the New job form and `qcw periodic check`.
- **Adsorption (Task 14):** `adsorbate_atoms` on one `[[crystal]]` entry gives the three jobs. Each records its role, so a set needs no new kind.
- **Exports (Task 15):** `qcw jobs export` already writes the ZIP for a paper, which periodic jobs now have too. The structure alone comes from `qcw jobs crystal` and `GET /jobs/{job_id}/crystal`.
- **`qcw run` (Task 15):** it reports periodic, QM/MM and preparation jobs by their own kind. Before this change it could only describe molecular and script jobs.
- **Form options (Task 16):** the New job form reads its choices from `web/app/src/submit/periodicOptions.json`, and a unit test compares that file with the service's own lists.
- **Validation tiers (Tasks 19 to 22):** they are the package `validation/crystals/` with its own command, and the data files are `validation/data/crystals_*.toml`, so the file names in the tasks do not exist. The tests are in `tests/unit/test_validation_crystals.py` and `tests/validation/test_crystals_*.py`. The cases call the runner's functions and do not go through the service, because whole jobs would compute a stress that most tiers do not use. Tier C has a cheap route beside the planned one for each of its parts (`docs/decisions.md`, "Crystal validation").
- **Commits:** Tasks 12 to 18 share a few commits instead of one each.
- **Files (Tasks 7 to 12):** the runner's modules are a package, `runner/periodic/`, like `runner/qmmm/`.

## When this plan starts

This plan starts after three things:

1. The developer approved the design's eight decisions, ASE and spglib on 2026-12-08.
2. The script-jobs plan (`docs/superpowers/plans/2026-12-03-custom-script-jobs.md`) is merged, because this plan reuses its job kinds, `read_job_result` dispatch and `JobOut.kind`.
3. The editor design on branch `editors-rd-design` is approved. Its plan builds the CIF and POSCAR readers; Task 5's `file = "x.cif"` route and Task 3's round-trip test use them. If the editor plan has not merged when Task 3 or Task 5 starts, build the rest of the task and leave those two tests marked `xfail(reason="needs the editor's CIF and POSCAR readers")`, and tell the developer.

Before Task 1 and before each task that touches `JobSpec`, `JobBundle`, `runner/run.py`, `core/result.py` or the New job form:

```bash
git fetch && git rebase origin/main
python -m uv run --extra app pytest tests/unit tests/invariants -q
```

Read the merged code first and use its actual names where they differ from this plan's.

## Global Constraints

- **Engine versions:** PySCF 2.15.1, GPU4PySCF 1.9.2, pyscf-dispersion 1.7.0, unchanged. ASE 3.30.0 and spglib 2.8.0 are added to the engine image, approved 2026-12-08 (design decisions 4 and 5). Any other new runtime dependency stops the task: "I'd like to add X because it gives us Y", and wait for a yes.
- **Elements and charge:** any element with a GTH pseudopotential and basis set (elements outside the validated set run with the unvalidated label), neutral cells, multiplicity 1, at most 200 atoms per cell (provisional).
- **Defaults (all provisional, each with its source from design section 5.1):** method `pbe-d3bj`; band-gap step `hse06`; pseudopotential `gth-pbe` (`gth-pbesol` for PBEsol methods); basis `gth-dzvp-molopt-sr`; k-point density 25 Å with n_i = max(1, ⌈25 / |a_i|⌉) and 1 along a slab's vacuum direction; SCF 1e-8 hartree, 100 cycles; smearing off, Fermi-Dirac 0.01 hartree when on; forces below 0.023 eV/Å, stress below 0.1 GPa, 200 steps; `keep_symmetry` true for `relax-cell`; DOS broadening 0.1 eV; band path 40 points per Å⁻¹; linear-dependence threshold 1e-7; `looks_metallic` below 0.05 eV; `linear_dependence` above 5% dropped; `slab_dipole` above 0.1 e·Å per Å².
- **Density fitting:** semilocal on the CPU uses FFTDF (CPU gradients with GDF fail: `'GDF' object has no attribute 'get_j_e1'`, probe 2026-12-08); semilocal on the GPU uses the multigrid integrator (`KRKS(...).multigrid_numint()`, which gave the CPU FFTDF energy −7.84016572 hartree and stress −2.024e-4 hartree/bohr³ for silicon); hybrids use GDF on both devices, and no hybrid band path is offered (GPU GDF `get_bands` fails its `kpts_band` assertion).
- **GPU rule:** a periodic path runs on the GPU only when its GPU-against-CPU engine test passes. Semilocal, against CPU FFTDF: 1e-6 hartree per atom in energy, 1e-5 hartree/bohr in forces, 1e-6 hartree/bohr³ in stress, 1e-3 eV in band energies. Hybrids, each device against a CPU FFTDF hybrid reference: 1e-4 hartree per atom and 0.01 eV in the gap. All provisional.
- **Labels:** every periodic result shows "Periodic solid" or "Periodic slab", never "gas phase"; a smeared result shows "Metals are unvalidated. Please check your work."; a result with elements outside the validated set shows "<Elements> are unvalidated. Please check your work."; a semilocal gap shows "PBE band gaps underestimate measured gaps; the HSE06 step gives a closer estimate".
- **Never run Gaussian.** Reference data from any program are cited and used.
- **Engine tests** run in the engine image on the local GPU with `bash scripts/engine-tests.sh <paths> -v`, never on a rented GPU without the developer's approval of that run.
- **API changes:** regenerate `docs/api/openapi.json`, run `npm run gen:api` in `web/app`, update `port.ts`, `http.ts` and `mock/mockApi.ts`, add routes to `ROUTES` in `tests/unit/test_api_contract.py`, regenerate `docs/schemas`; new CLI options need `scripts/cli_reference.py` and `cli/coverage.py`.
- **Voice rules** for interface text, docs and commits: keep the true actor, literal verbs, no staged antitheses, complete sentences, no performative candor.
- **Commits:** `git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit`, files staged by name, no co-author trailer.

## Review Focus

- A CIF whose atoms sit outside the cell or on its boundary: the runner wraps them, and two atoms at fractional 0 and 1 are recognised as one site and refused as too close (Task 2).
- A slab whose vacuum is along a or b instead of c: refused with a sentence that says the vacuum must be along c (Task 2).
- A cell so small that the default k-density gives a huge mesh (for example a 2-atom cell with a = 2.5 Å gives 10 per direction): the mesh is capped at 12 per direction with a warning (provisional), so a job never asks for 2000 k-points by default (Task 2).
- A relaxation that changes the space group although `keep_symmetry` is on (for example from a noisy imported structure): the result records both groups and a warning (Task 9).
- A job set mixing a periodic adsorbate with a gas-phase molecular result: refused (Task 14).

---

### Task 1: Record the decisions, licences and spec changes, and add ASE and spglib to the engine image

**Files:**
- Modify: `docs/spec.md` (sections 2, 4, 5, 6, 7 as design section 13 lists), `docs/decisions.md` (Dependency licences table; a new record "Periodic calculations"), `docs/chemist-review.md`, `container/engine/requirements.in` (or the file the lock is built from), `container/engine/requirements.lock`
- Modify: `tests/engine/test_engine_image.py`
- Create: `docs/evidence/2026-12-08-periodic-probe/` is already present from the design; leave it unchanged.

**Interfaces:**
- Produces: the engine image with `ase==3.30.0` and `spglib==2.8.0` and their requirements, locked with hashes. The arm64 engine plan (Task 6B) already installs them in the Materials add-on layer of the `cpu-full` and `gpu-full` images (`container/engine/materials.txt`); periodic jobs declare the `materials` layer in `required_layers()` (`executors/arch.py`).

- [x] **Step 1:** Read each licence from its repository at the pinned tag (ASE, spglib, Matplotlib, contourpy, cycler, fonttools, kiwisolver, Pillow, pyparsing, python-dateutil) and add one row each to the Dependency licences table, with a link to a commit or tag and the date read.
- [x] **Step 2:** Write the failing test `test_engine_image_has_ase_3_30_0_and_spglib_2_8_0` in `tests/engine/test_engine_image.py`, asserting `importlib.metadata.version("ase") == "3.30.0"`, `version("spglib") == "2.8.0"`, and that `from ase.filters import FrechetCellFilter` and `from ase.constraints import FixSymmetry, FixAtoms` import.
- [x] **Step 3:** Run `bash scripts/engine-tests.sh tests/engine/test_engine_image.py -v`. Expected: FAIL (no module named ase).
- [x] **Step 4:** Add both packages to the engine requirements, rebuild the lock with hashes, rebuild the image with `python -m uv run qcw engine build`.
- [ ] **Step 5:** Run the engine image tests. Expected: PASS, and every existing engine test still passes.
- [x] **Step 6:** Make the spec edits of design section 13, add every periodic default to `docs/chemist-review.md` with the design's four questions, and add the decision record "Periodic calculations" summarising design decisions 1 to 8 as the developer answered them.
- [x] **Step 7:** Commit: "Add ASE and spglib to the engine image, record their licences, and add periodic DFT to the specification".

### Task 2: The periodic structure record

**Files:**
- Create: `src/qchem_workbench/core/crystal.py`
- Test: `tests/unit/test_crystal.py`

**Interfaces:**
- Produces:
  - `class PeriodicStructure(BaseModel)` (frozen, `extra="forbid"`, `schema_version: Literal[1] = 1`) with the fields of design section 4.1: `name: str | None`, `lattice_vectors_angstrom: tuple[Coordinate, Coordinate, Coordinate]`, `periodic: tuple[bool, bool, bool]`, `elements: tuple[str, ...]`, `coordinates_angstrom: tuple[Coordinate, ...]`, `charge: int = 0`, `multiplicity: int = 1`, `fixed_atoms: tuple[int, ...] = ()`, `origin: StructureOrigin | None`, `parent_hash: str | None`; properties `content_hash`, `formula`, `is_slab`, `volume_angstrom3`, `lattice_parameters() -> LatticeParameters`, `wrapped() -> PeriodicStructure`, `fractional_coordinates() -> tuple[Coordinate, ...]`.
  - `class StructureOrigin(BaseModel)`: `source_format: Literal["cif", "poscar", "built"]`, `source_name: str | None`, `source_sha256: str | None`, `source_space_group: str | None`, `supercell_matrix: tuple[tuple[int, int, int], ...] | None`, `slab: SlabOrigin | None` (`miller: tuple[int, int, int]`, `layers: int`, `vacuum_angstrom: float`).
  - `periodic_problems(structure_fields) -> list[str]`, every reason in the order of design section 4.1; the model raises the first.
  - `kmesh_for(structure: PeriodicStructure, density_angstrom: float, cap: int = 12) -> tuple[tuple[int, int, int], bool]` (the mesh and whether the cap applied).
  - `MAX_PERIODIC_ATOMS = 200`, `MIN_ATOM_DISTANCE_ANGSTROM = 0.5`, `MIN_VACUUM_ANGSTROM = 10.0`.

- [x] **Step 1: Write the failing tests** with a visible silicon fixture (a = 5.431 Å, primitive fcc vectors `[[0, 2.7155, 2.7155], [2.7155, 0, 2.7155], [2.7155, 2.7155, 0]]`, Si at (0, 0, 0) and (1.35775, 1.35775, 1.35775)):
  - `test_silicon_content_hash_is_stable` — the hash equals the literal value the first run prints (record it in the test).
  - `test_hash_ignores_origin_and_name_but_not_fixed_atoms`.
  - `test_kmesh_for_silicon_at_25_angstrom_is_7_7_7` — |a_i| = 3.840 Å, ⌈25/3.840⌉ = 7.
  - `test_kmesh_for_a_slab_is_1_along_c`.
  - `test_kmesh_is_capped_at_12_with_a_flag` — a 1.5 Å cubic cell of He gives `((12, 12, 12), True)`.
  - `test_atoms_at_fractional_0_and_1_are_refused_as_too_close` — message contains "closer than 0.5 Å".
  - `test_left_handed_lattice_is_refused`, `test_slab_with_vacuum_along_a_is_refused` ("the vacuum direction must be c"), `test_slab_with_9_angstrom_vacuum_is_refused`, `test_transition_metal_is_accepted_with_the_unvalidated_label`, `test_201_atoms_are_refused`, `test_odd_electron_count_is_refused`, `test_charged_cell_is_refused`.
  - `test_wrapped_moves_an_atom_at_fractional_1_25_to_0_25`.
  - `test_lattice_parameters_of_silicon` — a = b = c = 3.8402 Å, α = β = γ = 60.000°, volume 40.05 Å³.
- [x] **Step 2:** Run `python -m uv run --extra app pytest tests/unit/test_crystal.py -v`. Expected: FAIL (module missing).
- [x] **Step 3:** Implement the module. The minimum-distance check uses the minimum-image distance over the 27 neighbouring cells (enough for cells whose shortest vector exceeds 0.5 Å); the hash follows `content_hash_of`'s rounding to 9 decimals.
- [x] **Step 4:** Run the tests. Expected: PASS.
- [x] **Step 5:** Commit: "Add the periodic structure record that the editor hands a periodic job".

### Task 3: CIF, POSCAR and extended XYZ writers

**Files:**
- Create: `src/qchem_workbench/core/crystal_files.py`
- Test: `tests/unit/test_crystal_files.py`

**Interfaces:**
- Consumes: `PeriodicStructure` (Task 2); the editor plan's readers (their merged names).
- Produces: `write_cif(s: PeriodicStructure) -> str` (P1, fractional coordinates to 9 decimals, `_symmetry_space_group_name_H-M 'P 1'`), `write_poscar(s) -> str` (VASP 5 format with element line, `Cartesian`, and `F F F` selective dynamics for fixed atoms), `write_extxyz(s) -> str` (`Lattice="..." Properties=species:S:1:pos:R:3 pbc="T T T"`).

- [x] **Step 1: Write the failing tests:** `test_silicon_cif_text_matches_the_fixture` (a literal expected string), `test_poscar_marks_fixed_atoms_with_F_F_F`, `test_extxyz_header_lists_the_lattice_and_pbc`, and `test_cif_and_poscar_read_back_to_the_same_content_hash` (through the editor's readers; `xfail` as "When this plan starts" says if they are not merged).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement the three writers.
- [x] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Write crystal structures as P1 CIF, POSCAR and extended XYZ".

### Task 4: The periodic request, methods and resolver

**Files:**
- Create: `src/qchem_workbench/core/periodic.py`
- Modify: `src/qchem_workbench/core/defaults.py` (new keys and `SETTING_LABEL` entries)
- Test: `tests/unit/test_periodic_resolve.py`

**Interfaces:**
- Produces:
  - `class PeriodicTask(StrEnum)`: `SINGLE_POINT = "single-point"`, `RELAX_ATOMS = "relax-atoms"`, `RELAX_CELL = "relax-cell"`.
  - `@dataclass(frozen=True) class PeriodicMethod`: `name`, `display`, `xc` (PySCF name), `dispersion: Literal["d3bj"] | None`, `pseudopotential`, `hybrid: bool`, `geometry_allowed: bool`, `gpu_enabled: bool`, `gpu_evidence: str`, `source: str`.
  - `PERIODIC_METHODS: dict[str, PeriodicMethod]` with `pbe`, `pbe-d3bj`, `pbesol`, `pbesol-d3bj` (geometry) and `hse06`, `pbe0` (band-gap step only). `gpu_enabled` starts False for every method; Task 11 sets it from its tests.
  - `class PeriodicRequest(BaseModel)` with the keys of design section 4.2, `band_gap: BandGapRequest | None`, and `kmesh: tuple[int, int, int] | None` exclusive with `kpoint_density`.
  - `class ResolvedPeriodic(BaseModel)`: `task`, `settings: dict[str, ResolvedSetting]`, `band_gap: dict[str, ResolvedSetting] | None`, `bands: bool`; `value(key)`, `provisional_defaults()`.
  - `resolve_periodic(request: PeriodicRequest, structure: PeriodicStructure) -> ResolvedPeriodic` — resolves `kmesh` from the structure (Task 2) and records whether the cap applied.

- [x] **Step 1: Write the failing tests:** `test_default_method_is_pbe_d3bj_and_provisional_with_its_source`, `test_pbesol_resolves_the_gth_pbesol_pseudopotential`, `test_hse06_is_refused_for_relax_cell` (message "HSE06 is offered for the band-gap step only"), `test_kmesh_and_kpoint_density_together_are_refused`, `test_silicon_resolves_kmesh_7_7_7`, `test_smearing_on_resolves_fermi_dirac_0_01_hartree`, `test_keep_symmetry_defaults_true_for_relax_cell_and_false_for_relax_atoms`, `test_every_periodic_default_records_a_source`.
- [x] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement, adding each default to `DEFAULTS` with the source sentence from design section 5.1.
- [x] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Resolve periodic calculations with provisional defaults and their sources".

### Task 5: Job file, job record and bundle for periodic jobs

**Files:**
- Modify: `src/qchem_workbench/core/inputfile.py`, `src/qchem_workbench/core/bundle.py`, the job spec model the script-jobs plan extended (`jobs/model.py` or its merged name), `storage/records.py`, `storage/index.py`
- Test: `tests/unit/test_inputfile_periodic.py`, `tests/unit/test_bundle_periodic.py`

**Interfaces:**
- Consumes: `PeriodicStructure`, `PeriodicRequest`, `resolve_periodic`.
- Produces: `JobInput.periodic: PeriodicRequest | None` and `JobInput.crystals: list[CrystalSpec]` (`file` or `lattice` with `atoms`, plus `name` and `fixed_atoms`); `JobBundle.structure: PeriodicStructure | None`, `JobBundle.periodic: ResolvedPeriodic | None`; job kind `"periodic"` in the kind literal; one job per `[[crystal]]`, several making a job set.

- [x] **Step 1: Write the failing tests:** `test_periodic_table_with_inline_lattice_makes_one_periodic_job`, `test_periodic_and_calculation_tables_together_are_refused`, `test_crystal_without_periodic_table_is_refused`, `test_two_crystals_make_a_job_set`, `test_crystal_file_cif_is_read_through_the_editor_reader` (`xfail` rule as above), `test_bundle_round_trips_a_periodic_job`, `test_index_rebuilt_from_folders_keeps_periodic_kind`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement.
- [ ] **Step 4:** Run the new tests and the whole host suite. Expected: PASS.
- [x] **Step 5:** Commit: "Accept periodic jobs from job files and carry them in job records and bundles".

### Task 6: The periodic result and its provenance

**Files:**
- Create: `src/qchem_workbench/core/periodic_result.py`
- Modify: the `read_job_result` dispatch from the script-jobs plan
- Test: `tests/unit/test_periodic_result.py`

**Interfaces:**
- Produces: `class PeriodicResult(BaseModel)` with `kind: Literal["periodic"] = "periodic"`, `schema_version: Literal[1] = 1`, `phase: Literal["periodic-solid", "periodic-slab"]` and the fields of design section 6.1; sub-models `LatticeParameters`, `SpaceGroup` (`symbol`, `number`), `BandEdges` (`vbm_ev`, `vbm_kpoint`, `cbm_ev`, `cbm_kpoint`, `gap_ev`, `direct: bool`), `Dos` (`energies_ev`, `total`, `per_element: dict[str, list[float]]`, `broadening_ev`), `BandPath` (`labels`, `label_positions`, `distances`, `energies_ev`), `BandGapStep`, `RelaxationStep` (`step`, `energy_hartree`, `max_force_ev_per_angstrom`, `max_stress_gpa | None`, `lattice: LatticeParameters`), `PeriodicProvenance` (the molecular provenance fields plus `pseudopotential`, `kmesh`, `pw_mesh`, `density_fitting`, `auxiliary_basis | None`, `smearing | None`, `dropped_basis_functions: int`, `ase_version`, `spglib_version`); `labels(result) -> list[str]` returning the label sentences of the Global Constraints.

- [x] **Step 1: Write the failing tests:** `test_slab_result_has_phase_periodic_slab`, `test_smeared_result_labels_include_metallic_system`, `test_semilocal_gap_label_suggests_hse06`, `test_hybrid_result_has_no_stress`, `test_read_job_result_returns_a_periodic_result_for_kind_periodic`, `test_completed_result_requires_final_structure_and_band_edges`.
- [x] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement.
- [x] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Add the periodic result, its provenance and its labels".

### Task 7: Building the cell and running the SCF

**Files:**
- Create: `src/qchem_workbench/runner/periodic_scf.py`
- Test: `tests/engine/test_engine_periodic_scf.py`

**Interfaces:**
- Consumes: `PeriodicStructure`, `ResolvedPeriodic`.
- Produces: `build_cell(structure, settings) -> pyscf.pbc.gto.Cell`; `build_kscf(cell, settings, device: Literal["cpu", "gpu"], *, hybrid_step: bool = False)`; `run_kscf(mf) -> float` raising `CalculationFailed("scf_not_converged" | "looks_metallic" | "linear_dependence")`; `dropped_functions(mf) -> int`.

- [x] **Step 1: Write the failing engine tests** (CPU, PBE without dispersion, `gth-dzvp`, `gth-pbe`, silicon at a = 5.431 Å):
  - `test_runner_scf_equals_direct_pyscf_for_silicon_k333` — `run_kscf` equals a direct `pyscf.pbc.dft.KRKS(cell, cell.make_kpts([3,3,3]), xc="pbe")` energy to 1e-8 hartree; that energy is −7.84016572 hartree (probe 2026-12-08, FFTDF).
  - `test_silicon_k333_gap_on_mesh_is_0_737_ev` (± 0.001).
  - `test_a_metal_without_smearing_fails_with_looks_metallic` (fcc Al, a = 4.05 Å — Al is in the validated set).
  - `test_aluminium_with_smearing_converges_and_reports_a_fermi_level`.
  - `test_overlap_eigenvectors_below_1e_7_are_dropped_and_counted`.
  - `test_more_than_5_percent_dropped_fails_with_linear_dependence` (silicon with `gth-aug-tzvp` at a compressed a = 4.8 Å, or the smallest cell the implementer finds that crosses 5%; record its count in the test).
- [ ] **Step 2:** Run `bash scripts/engine-tests.sh tests/engine/test_engine_periodic_scf.py -v`. Expected: FAIL.
- [x] **Step 3:** Implement. Wrap coordinates, set `cell.precision = 1e-8`, record `cell.mesh`; FFTDF for semilocal on the CPU, GDF for hybrids; `scf.addons.smearing_` when smearing is on; `remove_linear_dep_` with the 1e-7 threshold.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [x] **Step 5:** Commit: "Build periodic cells and run k-point SCF on the CPU".

### Task 8: Periodic D3(BJ) energy, forces and stress

**Files:**
- Create: `src/qchem_workbench/runner/periodic_forces.py`
- Test: `tests/engine/test_engine_periodic_forces.py`

**Interfaces:**
- Consumes: `build_cell`, `build_kscf`, `run_kscf`.
- Produces: `EnergyForcesStress` (dataclass: `energy_hartree`, `dispersion_hartree`, `forces_hartree_per_bohr: np.ndarray (n, 3)`, `stress_hartree_per_bohr3: np.ndarray (3, 3) | None`); `energy_forces_stress(mf, method: PeriodicMethod, *, with_stress: bool) -> EnergyForcesStress` — engine forces from `mf.Gradients()`, stress from `pyscf.pbc.grad.krks_stress` on the CPU (FFTDF) or `Gradients().get_stress()` on the GPU, plus pyscf-dispersion's `DFTD3Dispersion(cell, xc, version="d3bj").get_dispersion(grad=True)` energy, gradient and `virial / volume` with the sign convention checked by the finite-difference tests.

- [x] **Step 1: Write the failing engine tests** (CPU, `gth-szv` to keep them fast, k-mesh 2×2×2):
  - `test_silicon_forces_match_central_differences_to_1e_5` (displace atom 1 by ±1e-3 bohr along x from a distorted structure).
  - `test_silicon_stress_matches_strain_differences_to_1e_6` (±1e-3 strain on each of the six components).
  - `test_d3bj_forces_and_stress_match_differences_for_a_two_layer_hbn_cell`.
  - `test_hybrid_has_no_stress_and_says_why`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Add periodic D3(BJ) to energies, forces and stress, checked against finite differences".

### Task 9: Relaxations through ASE, with symmetry and fixed atoms

**Files:**
- Create: `src/qchem_workbench/runner/periodic_relax.py`
- Test: `tests/engine/test_engine_periodic_relax.py`

**Interfaces:**
- Consumes: `energy_forces_stress`, the progress writer (`core/progress.py`).
- Produces: `class WorkbenchCalculator(ase.calculators.calculator.Calculator)` (`implemented_properties = ["energy", "forces", "stress"]`, units eV, eV/Å, eV/Å³; rebuilds the SCF at each geometry, reusing the previous density matrix as the guess); `relax(structure, resolved, device, progress, steps: list[RelaxationStep]) -> PeriodicStructure` raising `CalculationFailed("relaxation_not_converged")` with the last structure; `space_group(structure, symprec=1e-3) -> SpaceGroup`.

- [x] **Step 1: Write the failing engine tests** (PBE, `gth-szv`, k 3×3×3, CPU):
  - `test_relax_cell_of_silicon_from_5_60_angstrom_converges_with_a_cubic_lattice` — a ends between 5.40 and 5.55 Å, space group 227 before and after, largest stress below 0.1 GPa.
  - `test_relax_atoms_keeps_fixed_atoms_where_they_were` (a 2-layer Si slab with layer 1 fixed, k 3×3×1).
  - `test_relax_records_each_step_with_energy_force_stress_and_lattice`.
  - `test_relax_that_hits_the_step_limit_fails_and_keeps_the_last_structure` (`relax_max_steps = 2`).
  - `test_space_group_change_adds_a_warning` (a structure with noise of 0.02 Å and `keep_symmetry = false`).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement with `BFGS`, `FrechetCellFilter` for `relax-cell` (scalar pressure 0), `FixAtoms`, `FixSymmetry`; convergence when the largest force is below 0.023 eV/Å and the largest stress component below 0.1 GPa (checked by the workbench on the unfiltered atoms after each step, so the criterion does not depend on the filter's scaling).
- [x] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Relax periodic structures through ASE with symmetry and fixed atoms".

### Task 10: Band edges, density of states, band path and the band-gap step

**Files:**
- Create: `src/qchem_workbench/runner/periodic_bands.py`
- Test: `tests/engine/test_engine_periodic_bands.py`, `tests/unit/test_periodic_dos.py`

**Interfaces:**
- Produces: `band_edges(mf) -> BandEdges`; `density_of_states(energies_ev, weights, projections: dict[str, np.ndarray], broadening_ev=0.1, step_ev=0.01) -> Dos` (pure NumPy, host-testable); `element_projections(mf) -> dict[str, np.ndarray]` (Mulliken: Re(C* S C) summed over each element's AOs); `band_path(mf, cell, points_per_inverse_angstrom=40) -> BandPath` (ASE `cell.bandpath()`); `run_band_gap_step(structure, resolved, device) -> BandGapStep`.

- [x] **Step 1: Write the failing tests:**
  - Unit: `test_dos_of_one_level_is_a_unit_gaussian_of_width_0_1_ev` (the integral is 1.000 to 1e-3, the peak height 3.989).
  - Unit: `test_element_projected_dos_sums_to_the_total`.
  - Engine: `test_silicon_band_edges_on_k333_mesh_are_indirect` (gap 0.737 eV ± 0.001, `direct` False).
  - Engine: `test_silicon_band_path_starts_at_gamma_and_lists_the_fcc_special_points` (labels from ASE for fcc: G, X, W, K, L, U).
  - Engine: `test_band_energies_at_gamma_match_the_scf_mesh_to_1e_6_hartree`.
  - Engine: `test_hse06_step_on_silicon_k222_gap_is_1_633_ev` (± 0.01; the GPU probe value with `gth-dzvp` and GDF, 2026-12-08; the CPU value is recorded when the test first runs).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Compute band edges, the density of states, band paths and the hybrid band-gap step".

### Task 11: GPU paths and their agreement tests

**Files:**
- Modify: `src/qchem_workbench/runner/periodic_scf.py`, `periodic_forces.py`, `src/qchem_workbench/runner/device.py`, `src/qchem_workbench/core/periodic.py` (`gpu_enabled`, `gpu_evidence`)
- Create: `tests/engine/test_engine_periodic_gpu.py`, `docs/evidence/2026-12-xx-periodic-gpu-agreement/` (the date of the run)

**Interfaces:**
- Produces: `choose_periodic_device(resolved, gpu_probe) -> tuple[Literal["cpu","gpu"], str]` (the device and the reason); GPU `build_kscf` with `gpu4pyscf.pbc.dft.KRKS`.

- [x] **Step 1: Write the failing GPU tests** on silicon (k 3×3×3), MgO (rock salt, a = 4.21 Å, k 3×3×3), h-BN (two layers) and urea (k 2×2×2), PBE and PBE-D3(BJ): `test_gpu_energy_matches_cpu_to_1e_6_hartree_per_atom`, `test_gpu_forces_match_cpu_to_1e_5`, `test_gpu_stress_matches_cpu_to_1e_6`, `test_gpu_band_energies_match_cpu_to_1e_3_ev`; HSE06 and PBE0 (k 2×2×2): `test_gpu_hybrid_gap_matches_the_cpu_fftdf_hybrid_to_0_01_ev` and `test_cpu_gdf_hybrid_gap_matches_the_cpu_fftdf_hybrid_to_0_01_ev`. Semilocal paths are compared with CPU FFTDF. The probe found the GPU's GDF PBE energy for silicon 1.2e-5 hartree from CPU FFTDF and 2.2e-4 hartree from CPU GDF, and PBE0 gaps of 2.453 eV (CPU GDF) and 2.461 eV (GPU GDF), so CPU GDF is not the reference for the GPU.
- [ ] **Step 2:** Run with `bash scripts/engine-tests.sh tests/engine/test_engine_periodic_gpu.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Where a test fails at the stated tolerance for a method or scheme, leave `gpu_enabled = False` for it with the measured difference in `gpu_evidence`, and report it; never loosen the tolerance without the developer's yes.
- [ ] **Step 4:** Run the tests. Expected: PASS for every path that is enabled.
- [ ] **Step 5:** Write the evidence folder (README with the image ID, GPU, launch mode, each difference and each time) and commit: "Run periodic SCF, forces, stress and bands on the GPU where they agree with the CPU".

### Task 12: The runner's periodic job

**Files:**
- Create: `src/qchem_workbench/runner/periodic.py`
- Modify: `src/qchem_workbench/runner/run.py` (dispatch by job kind), `src/qchem_workbench/core/progress.py` (stages `periodic_scf`, `relaxation`, `bands`, `band_gap_step`)
- Test: `tests/engine/test_engine_periodic_run.py`, `tests/unit/test_progress.py`

**Interfaces:**
- Produces: `run_periodic(bundle: JobBundle, output_dir: Path) -> PeriodicResult`, writing `output/result.json` and progress records, with Mulliken charges from `mf.mulliken_pop()` at the final structure; failures keep the last structure, energy and steps; `slab_dipole` check before the SCF for a slab (dipole from the Mulliken charges of a first SCF, provisional).

- [x] **Step 1: Write the failing tests:** `test_periodic_bundle_for_silicon_writes_a_completed_result_with_band_edges_and_provenance`, `test_failed_relaxation_result_keeps_its_steps`, `test_progress_reports_relaxation_steps`, `test_every_periodic_result_records_pseudopotential_kmesh_pw_mesh_and_density_fitting`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement.
- [ ] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Run periodic jobs end to end in the engine and write their results".

### Task 13: Methods paragraph and citations

**Files:**
- Modify: `src/qchem_workbench/core/methods_text.py`, `src/qchem_workbench/core/citations.py`
- Test: `tests/unit/test_methods_text_periodic.py`

**Interfaces:**
- Produces: `periodic_methods_paragraph(result: PeriodicResult) -> str`; citations for PySCF periodic (Sun et al. 2020; Sun et al. 2017), GPU4PySCF, ASE (Hjorth Larsen et al. 2017), spglib (Togo, Shinohara and Tanaka 2024), PBE, PBEsol, D3(BJ), HSE06 (with the erratum and Krukau et al. 2006), PBE0, GTH (1996, 1998, Krack 2005), MOLOPT (VandeVondele and Hutter 2007), GTH-cc (Ye and Berkelbach 2022), Monkhorst-Pack, Setyawan-Curtarolo.

- [x] **Step 1: Write the failing tests:** `test_paragraph_for_a_silicon_cell_relaxation_matches_the_fixture` (a literal paragraph naming PBE-D3(BJ), GTH-PBE pseudopotentials, DZVP-MOLOPT-SR, the 7 × 7 × 7 Γ-centred mesh, FFTDF, the thresholds, ASE BFGS with the Fréchet cell filter and the engine versions), `test_paragraph_says_periodic_solid_never_gas_phase`, `test_hybrid_step_sentence_says_pbe_pseudopotentials`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement.
- [x] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Write the methods paragraph and citations for periodic results".

### Task 14: Polymorph and adsorption job sets

**Files:**
- Create: `src/qchem_workbench/core/periodic_sets.py`
- Modify: the job-set comparison code (`api/sets.py`, `core/isomers.py` callers)
- Test: `tests/unit/test_periodic_sets.py`

**Interfaces:**
- Produces: `polymorph_table(results: list[PeriodicResult]) -> PolymorphTable` (relative kJ/mol per formula unit, lowest 0.0); `adsorption_energy(combined, slab, adsorbate) -> AdsorptionEnergy` (kJ/mol and eV); `comparable(results) -> str | None` (the reason they are not).

- [x] **Step 1: Write the failing tests** with literal result fixtures: `test_polymorph_energies_per_formula_unit_in_kj_mol` (two cells of SiO₂ with 3 and 6 formula units, energies chosen so the answer is 12.5 kJ/mol), `test_results_with_different_kpoint_density_are_not_compared`, `test_adsorption_energy_is_combined_minus_slab_minus_adsorbate`, `test_gas_phase_molecular_result_in_an_adsorption_set_is_refused`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement, and have the adsorption set build the adsorbate-in-a-box job from the slab's cell.
- [x] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Compare polymorphs and compute adsorption energies in periodic job sets".

### Task 15: HTTP API and command line

**Files:**
- Modify: `src/qchem_workbench/api/models.py`, `api/results.py`, `api/downloads.py`, `cli/job_cmds.py`, `cli/coverage.py`; regenerate `docs/api/openapi.json`, `docs/schemas`, `docs/cli-reference.json`
- Test: `tests/unit/test_api_periodic.py`, `tests/unit/test_cli_periodic.py`

**Interfaces:**
- Produces: submission accepts `periodic` and `structure: PeriodicStructure`; `PeriodicResultOut` in the result union; `GET /jobs/{id}/export?format=cif|poscar|xyz`; `qcw jobs export --format cif|poscar|xyz`; `qcw jobs spectrum --kind bands|dos --format csv`; `qcw.periodic-result.v1` JSON schema.

- [x] **Step 1: Write the failing tests:** `test_submit_periodic_job_returns_kind_periodic`, `test_result_route_returns_periodic_result_out_with_labels`, `test_export_cif_of_a_finished_job_matches_write_cif`, `test_cli_jobs_spectrum_bands_writes_csv_with_header_distance_and_band_columns`, `test_periodic_result_json_validates_against_its_schema`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement and regenerate the contract files.
- [ ] **Step 4:** Run the host suite. Expected: PASS.
- [x] **Step 5:** Commit: "Serve periodic jobs through the HTTP API and the command line".

### Task 16: New job form for crystals

**Files:**
- Modify: the New job form components (`web/app/src/jobs/...`, merged names), `web/app/src/api/mock/mockApi.ts`
- Test: Vitest for the payload the form builds

**Interfaces:**
- Consumes: the editor's crystal hand-off (a `PeriodicStructure` in the form state).
- Produces: the calculation section for crystals (task, method, basis, k-point density with the mesh it gives, smearing, bands, band-gap step, fixed atoms listed).

- [x] **Step 1: Write the failing test** `submitting a silicon crystal sends task relax-cell, method pbe-d3bj and kpoint_density 25` and `the k-mesh line shows 7 × 7 × 7 for silicon`.
- [ ] **Step 2:** Run `npm test` in `web/app`. Expected: FAIL.
- [x] **Step 3:** Implement; layout and wording are checked by eye.
- [x] **Step 4:** Run the tests. Expected: PASS.
- [x] **Step 5:** Commit: "Offer crystal calculations in the New job form".

### Task 17: Job page for periodic results

**Files:**
- Create: `web/app/src/results/BandsView.tsx`, `DosView.tsx`, `PeriodicSummary.tsx`
- Modify: `web/app/src/results/ResultPanels.tsx`
- Test: Vitest for the data the views derive

**Interfaces:**
- Produces: tabs Summary, Structure (the editor's cell view), Bands, Density of states, Relaxation, Provenance.

- [x] **Step 1: Write the failing tests:** `the bands view places a tick for each special point at its distance`, `the summary shows the label Periodic solid and never gas phase`, `the dos view shifts energies so the valence-band maximum is 0 eV`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [x] **Step 3:** Implement on the chart components the IR and UV-Vis tabs use.
- [x] **Step 4:** Run them. Expected: PASS.
- [x] **Step 5:** Commit: "Show periodic results: summary, bands, density of states and relaxation".

### Task 18: Invariants

**Files:**
- Modify: `tests/invariants/test_invariants.py`, `web/app/src/invariants/invariants.test.tsx`

- [x] **Step 1:** Add the four invariants of design section 12 by their plain-English names, and rename the gas-phase invariant to "Every molecular result exported or shown is labelled as a gas-phase value", each built on fixtures from Tasks 6, 12 and 14.
- [ ] **Step 2:** Run `python -m uv run --extra app pytest tests/invariants -v` and `npm test`. Expected: PASS.
- [x] **Step 3:** Commit: "Add the invariants for periodic results".

### Task 19: Validation tier A0 for crystals

**Files:**
- Create: `src/qchem_workbench/validation/tier_pbc_a0.py`, `validation/data/pbc_a0.toml` (the seven structures with their sources: experimental structures from the cited papers of tier C)
- Modify: `validation/profiles.py`, `validation/suite.py`, `validation/report.py`
- Test: `tests/unit/test_validation_pbc_a0.py`

- [ ] **Step 1: Write the failing unit tests** for the scoring: `test_kmesh_convergence_passes_below_1_mev_per_atom`, `test_cpu_gpu_row_fails_above_1e_6_hartree_per_atom`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement the tier: CPU against GPU, runner against direct PySCF, finite differences, and k-convergence (25 Å against 40 Å) for silicon, diamond, MgO, NaCl, h-BN, ice Ih and urea, through the workbench service as the molecular tiers run.
- [ ] **Step 4:** Run the unit tests, then the tier on the local machine; record the run in `docs/evidence/`.
- [ ] **Step 5:** Commit: "Add validation tier A0 for crystals".

### Task 20: Validation tier A1 against the ACWF all-electron PBE set

**Files:**
- Create: `src/qchem_workbench/validation/acwf.py`, `validation/data/acwf.lock.toml`
- Modify: `validation/data/sources.toml`, `docs/decisions.md` ("Validation reference data")
- Test: `tests/unit/test_validation_acwf.py`

- [ ] **Step 1:** Download the Materials Cloud record 2023.81 (doi:10.24435/materialscloud:s4-3h, CC BY 4.0) summary files for the WIEN2k and FLEUR unaries and oxides; record each checksum and the citation (Bosoni et al., Nat. Rev. Phys. 2024, 6, 45).
- [ ] **Step 2: Write the failing tests:** `test_birch_murnaghan_fit_recovers_v0_b0_b1_from_a_synthetic_curve` (V0 = 20.0 Å³, B0 = 100 GPa, B1 = 4.5), `test_epsilon_metric_of_identical_curves_is_zero`, `test_subset_keeps_insulating_version_1_crystals_only`.
- [ ] **Step 3:** Run them. Expected: FAIL.
- [ ] **Step 4:** Implement the fit, the ε and ν metrics as the paper defines them, the subset rule (validated-set elements; a PBE gap of at least 0.1 eV in the workbench's own single point at V0), and the seven-volume jobs.
- [ ] **Step 5:** Run the tests. Expected: PASS. Commit: "Add validation tier A1 for crystals against the all-electron PBE equations of state".

### Task 21: Validation tier B against experimental band gaps

**Files:**
- Create: `src/qchem_workbench/validation/borlido.py`, `validation/data/borlido_subset.toml`
- Test: `tests/unit/test_validation_borlido.py`

- [ ] **Step 1:** Fetch the data set of Borlido et al., J. Chem. Theory Comput. 2019, 15, 5069 (from the source its data availability statement names), record the checksum and citation, and select materials with version 1 elements and at most 20 atoms per primitive cell.
- [ ] **Step 2: Write the failing tests:** `test_subset_excludes_transition_metals_and_cells_over_20_atoms`, `test_report_rows_include_the_paper_pbe_and_hse06_gaps_beside_ours`.
- [ ] **Step 3:** Run them. Expected: FAIL.
- [ ] **Step 4:** Implement PBE single points and HSE06 band-gap steps at the experimental structures, and the statistics (mean signed, mean absolute).
- [ ] **Step 5:** Run them. Expected: PASS. Commit: "Add validation tier B for band gaps against experiment".

### Task 22: Validation tier C: lattice constants and molecular crystals

**Files:**
- Create: `src/qchem_workbench/validation/lattice.py`, `validation/x23.py`, `validation/data/hao2012_lattice.toml`, `validation/data/x23b.toml`
- Test: `tests/unit/test_validation_lattice.py`, `tests/unit/test_validation_x23.py`

- [ ] **Step 1:** Transcribe the zero-point-corrected experimental lattice constants of the insulators and semiconductors with validated-set elements from Hao et al., Phys. Rev. B 2012, 85, 014111, and the X23 back-corrected volumes and lattice energies from Dolgonos, Hoja and Boese, Phys. Chem. Chem. Phys. 2019, 21, 24333 (CC BY-NC: commit transcribed values with the citation only), with the structures' sources.
- [ ] **Step 2: Write the failing tests:** `test_lattice_energy_is_crystal_per_molecule_minus_molecule_in_a_box` (literal fixture: crystal −100.0 hartree for 4 molecules, molecule −24.98 hartree gives −52.51 kJ/mol), `test_relative_lattice_constant_error_sign`.
- [ ] **Step 3:** Run them. Expected: FAIL.
- [ ] **Step 4:** Implement `relax-cell` jobs with PBE, PBEsol and PBE-D3(BJ) for the solids, PBE-D3(BJ) for X23 with molecules in a box of at least 20 Å with the same settings.
- [ ] **Step 5:** Run them. Expected: PASS. Commit: "Add validation tier C for lattice constants and molecular crystals".

### Task 23: Benchmarks and documentation

**Files:**
- Create: `docs/evidence/2026-12-xx-periodic-benchmarks/`, `docs/guides/crystals.md`
- Modify: `README.md`, `CHANGELOG.md`, `cli/guide.md` (the agent guide), `docs/superpowers/plans/2026-11-23-roadmap.md`

- [ ] **Step 1:** Run silicon (2 atoms), MgO 2 × 2 × 2 conventional (64 atoms), urea (16 atoms) and a 4-layer slab with water (about 40 atoms), single point and `relax-cell` or `relax-atoms`, on the CPU and the RTX 3070; record times and peak memory, and revisit the 200-atom limit and the k-mesh cap with the numbers.
- [x] **Step 2:** Write the guide (how to import, relax, read the gap, the strengths and limits of design sections 2 and 10, with every capability tied to its test or benchmark), add a workflow to the agent guide, and add the feature to the README and CHANGELOG.
- [ ] **Step 3:** Run the host, engine and web suites. Expected: PASS.
- [ ] **Step 4:** Commit: "Benchmark periodic jobs and document crystals and surfaces". The website's validation and documentation pages are updated in the website repository by a separate pull request.
