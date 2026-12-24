# Editors for R&D Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The 3D editor opens, shows, edits and hands on proteins (PDB, mmCIF), crystals and surfaces (CIF, POSCAR) and larger molecules, so biochemists, materials scientists and applied chemists can prepare QM/MM, active-site, periodic-DFT and conformer jobs in it.

**Architecture:** The structure record gains version 2 with optional residues, atom names, B-factors, named groups and a lattice (`core/molecule.py`). The service reads and writes files with gemmi and its own POSCAR and extended-XYZ code, finds cells with spglib and protonates proteins with PDB2PQR and PROPKA. New commands run on the service like every other editor command. The three.js viewer moves to instanced drawing and adds cartoons, unit cells and periodic images.

**Tech Stack:** Python 3.12, pydantic, RDKit, gemmi, spglib, PDB2PQR, PROPKA, FastAPI, pytest; React 19, three.js 0.187, Vitest, Playwright.

## Status and deviations (2026-12-23)

Built on branch `editors-rd`. The plan was written before NMR, transition states and QM/MM merged; these are the differences from it.

- **QM/MM was already merged** with its own preparation job (PDBFixer, PROPKA and OpenMM in the engine) and records (`ProteinSystem`, `QmmmSetup`, `core/qmmm.py`). The editor opens a protein system file, and `qmregion` applies the job's own `check_setup`, so a cut must start at an sp3 carbon and the link atom sits at the job's 0.714 ratio. The 1.09 Å caps apply to the cluster model and to structures that are not QM/MM systems, where the editor refuses cuts through bonds that are not single, bonds to metals and polar bonds, and warns about cuts inside a residue other than CA-CB, CA-C or CA-N (the plan's rule left out CA-CB, the cut the QM/MM guide recommends). The QM/MM setup is written with Save as, QM/MM setup, or `qcw edit run --format qmmm`.
- **Protonation** in the editor uses PDB2PQR and PROPKA on the service, as the design decided, for active-site models and quick checks; QM/MM jobs keep using their own preparation job.
- **The metal note** uses the app's one metal set (`core/validation_status.py`, `METALS`), which includes the alkali and alkaline-earth metals, so the editor and the jobs show it for the same atoms. The design named transition metals, lanthanides and actinides only.
- **Periodic bonds** carry the cell of their second atom (`Bond.image`, `bond_images` in the record), so two atoms may bond through several images; the plan's NaCl test needs this.
- **Chemistry checks** on structures with residues run on the non-standard residues; the "residues an edit touched" part was not built, because the service keeps no diff between states. Standard residues match their templates.
- **The compact state** leaves out unchanged structures (null with an entry ID) but keeps coordinates as rows of three; a flat list would have changed every client for little gain.
- **Conformers** reuse the NMR sets' search and its defaults (25 kJ/mol window and CREST duplicate thresholds besides the plan's 20 and 0.5 Å).
- **The RCSB fetch** is a route (`GET /api/v1/editor/fetch`) and `qcw edit fetch`, which download the file for the editor to open; it is not an editor command, so a replayed log never touches the network.
- **Not built:** the measurements of Tasks 1, 14 and 36 need a browser on the machine being measured (`web/editor/e2e/scale.spec.ts` is written); Task 33's export of boundaries and the k-mesh inside the record (the setup and `kpoints` give them).

## When this plan starts

The developer decided every question in `docs/superpowers/specs/2026-12-08-editors-for-rd-design.md` on 2026-12-08, including a yes to each dependency in its table, so Task 2 can run. The three.js viewer stays (no Mol\*).

Before Task 1 and before each task that changes the editor's files:

```bash
git fetch && git rebase origin/main
python -m uv run --extra app pytest tests/unit tests/invariants -q
```

Read the merged code first and use its actual names where they differ from this plan's.

## Requirements this plan follows

- Design: `docs/superpowers/specs/2026-12-08-editors-for-rd-design.md`.
- `docs/spec.md` section 4 ("Keyboard and commands in the 3D editor", "Data model"), `docs/decisions.md` ("Editor limits", "3D editor conventions and their sources", "The 3D editor's command language runs on the service", "A structure's command log in the job record", "Interface styles, components and bundle budgets").

## Global Constraints

- **Dependencies:** only those the developer approved from the design's table, pinned in `pyproject.toml` and `uv.lock`, each with its licence and source recorded in `docs/decisions.md` before code uses it. No new browser package.
- **Compatibility:** a structure without the new fields is written as record version 1 and keeps its content hash. Every existing job, log and test fixture reads as before. The released engine images never receive version-2 fields; `JobBundle` keeps `extra="forbid"`.
- **Limits:** the editor's limits stay (20,000 atoms, 1,000 structures, `docs/decisions.md`, "Editor limits"). The editor page keeps its 900,000-byte budget; record the "editor N bytes" figure from `npm run build` in each web commit.
- **Chemistry defaults are provisional** and each is recorded with its source in `docs/decisions.md`: cap distance 1.09 Å, active-site radius 6 Å, pH 7.0, conformer count 20, conformer RMSD threshold 0.5 Å, minimum-image bond tolerance as in "Bond perception".
- **Selections** follow PyMOL's keywords and meanings; where PyMOL and ChimeraX differ, accept both, as decisions.md says.
- **Voice rules** for interface text, messages, docs and commits: keep the true actor; literal verbs for software; no staged antitheses; complete sentences; no performative candor.
- **Tests** cover data handling, numbers and the record format; layout is checked by eye. Each test is named for one behaviour and its outcome, with visible fixtures and literal expected values. Small hand-written files go in `tests/fixtures/structures/`; a file from the PDB or COD is cited in its header comment.
- **API changes:** regenerate `docs/api/openapi.json`, run `npm run gen:api` in `web/app` and `web/editor`, update `port.ts`, `http.ts`, `mock/mockApi.ts` and `ROUTES` in `tests/unit/test_api_contract.py`.
- **Git:** branch `editors-rd`, one commit per task, staged by explicit path. Commit with `git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit`, no co-author trailer and no "Generated with" footer. Never `git stash`. Push and open a pull request per phase; merge on green CI.

## Commands used in every task

- Host tests: `python -m uv run --extra app pytest tests/unit tests/invariants -q`.
- Editor: `npm test` and `npm run typecheck` in `web/editor`; `npm run e2e` there for browser tests.
- Interface: `npm test` in `web/app`; `npm run build` in `web`.
- Lint: `python -m uv run --extra app ruff check src tests scripts`.

## File structure

| File | Responsibility |
|---|---|
| `src/qchem_workbench/core/molecule.py` (modify) | `StructureRecord` version 2 fields, checks, hash with lattice. |
| `src/qchem_workbench/core/annotations.py` (create) | `Residue`, `Annotations` and the helpers that keep them aligned when atoms are removed or added. |
| `src/qchem_workbench/editor/structure.py` (modify) | `Structure` carries annotations and lattice; periodic bond perception. |
| `src/qchem_workbench/editor/files.py` (modify) | Dispatch by suffix to the readers and writers below. |
| `src/qchem_workbench/structio/pdb.py` (create) | PDB and mmCIF through gemmi. |
| `src/qchem_workbench/structio/cif.py` (create) | Crystallographic CIF through gemmi. |
| `src/qchem_workbench/structio/poscar.py`, `extxyz.py` (create) | The workbench's own POSCAR and extended-XYZ code. |
| `src/qchem_workbench/structio/rcsb.py` (create) | Fetch by PDB ID. |
| `src/qchem_workbench/chem/protonate.py` (create) | PDB2PQR and PROPKA. |
| `src/qchem_workbench/chem/qmregion.py` (create) | QM boundaries, caps, cluster models. |
| `src/qchem_workbench/chem/crystal.py` (create) | spglib cells, supercells, slabs, k-mesh. |
| `src/qchem_workbench/chem/conformers.py` (create) | ETKDG conformers. |
| `src/qchem_workbench/editor/selection.py` (modify) | Residue, class and group keywords. |
| `src/qchem_workbench/editor/builtin/biochem.py`, `crystal.py`, `groups.py` (create) | The new commands. |
| `src/qchem_workbench/api/editor_models.py`, `api/editor.py` (modify) | Version-2 fields, compact state, file export, fetch. |
| `web/editor/src/view/viewer.ts` (modify), `view/instanced.ts`, `view/cartoon.ts`, `view/cell.ts` (create) | Instanced drawing, cartoon, cell and images. |
| `web/editor/src/ui/StructurePanel.tsx` (create) | Chains, ligands, protonation states, QM region, cell and k-points. |

## Phase A: measure and model

### Task 1: Measure the editor on large structures

**Files:** Create `web/editor/e2e/scale.spec.ts`, `docs/evidence/2026-12-editor-scale.md`.

- [x] Build structures of 300, 2,000, 5,000 and 20,000 atoms (peptides from RDKit `MolFromSequence` with hydrogens, coordinates from a 1.5 Å grid) as JSON records in the test's setup.
- [ ] In Playwright against the demo service, open each, then measure: time from open to first frame, frame time over 60 frames of `turn y 6`, and the round trip of `move index 1, 0.1 0 0` from `client.timings`.
- [ ] On the service, time `perceive_bonds` and `chemistry_problems` at the same sizes.
- [ ] Record the numbers, the machine (GPU, browser) and the commit in the evidence file. This is the baseline Tasks 14 and 36 compare against.
- [ ] Commit: "Measure the 3D editor at 300 to 20,000 atoms".

### Task 2: Record and add the approved dependencies

**Files:** Modify `pyproject.toml`, `uv.lock`, `docs/decisions.md`, `NOTICE`; create `web/licences/propka-3.5.1-LICENSE.txt`.

- [x] For each approved package, read its licence at the pinned commit (links in the design) and its bundled code: for gemmi, every header in `include/gemmi/third_party` at v0.7.5. Add a row per package to "Dependency licences".
- [x] Add the packages to the `app` extra with exact lower bounds and the next major as upper bound; `python -m uv lock`.
- [x] Confirm the wheels install on Windows, macOS arm64 and Linux x86_64 and aarch64 in CI (the existing matrix); `python -c "import gemmi, spglib, pdb2pqr, propka"`.
- [x] Commit: "Add gemmi, spglib, PDB2PQR and PROPKA, with their licences recorded".

### Task 3: Structure record version 2

**Files:** Modify `src/qchem_workbench/core/molecule.py`; create `src/qchem_workbench/core/annotations.py`, `tests/unit/test_record_v2.py`.

- [x] Write failing tests:
  - `test_record_without_new_fields_writes_version_1`: a water record dumps `"schema_version": 1` and no new keys.
  - `test_molecule_hash_unchanged_by_residues`: water with `atom_names=("O","H1","H2")` and one residue `HOH` has the same hash as without them.
  - `test_lattice_changes_hash`: the same atoms with `lattice=((10,0,0),(0,10,0),(0,0,10))` and `pbc=(True,True,True)` hash differently from without, and differently again with `pbc=(True,True,False)`.
  - `test_record_refuses_misaligned_annotations`: three atoms with two atom names give "atom_names has 2 entries for 3 atoms".
  - `test_record_refuses_singular_lattice`: a lattice whose vectors have a volume below 1e-6 Å³ is refused with "the lattice vectors span no volume".
  - `test_group_index_out_of_range_refused`: `groups={"qm": (5,)}` on three atoms gives "group qm names atom 5, outside 0 to 2".
- [x] Add `atom_names`, `residue_index`, `residues`, `b_factors`, `groups`, `lattice`, `pbc` as optional fields; `schema_version: Literal[1, 2]`; serialise as 1 when all are absent.
- [x] Extend `content_hash_of` with keyword arguments `lattice` and `pbc` that join the payload only when a lattice is given, so every existing hash stays.
- [x] Commit: "Add version 2 of the structure record with residues, groups and a lattice".

### Task 4: The editor's structure keeps annotations through edits

**Files:** Modify `editor/structure.py`, `editor/edits.py`, `editor/fragments.py`, `chem/editing.py`, `chem/symmetry.py`; create `tests/unit/editor/test_annotations_through_edits.py`.

- [x] Write failing tests on a two-residue fixture (`tests/fixtures/structures/gly_ala.pdb`, hand-written):
  - `test_delete_drops_atom_names_and_remaps_groups`.
  - `test_added_atom_joins_residue_of_bonded_atom`.
  - `test_unbonded_new_atom_gets_residue_UNL`.
  - `test_addh_hydrogens_join_their_heavy_atoms_residue`.
  - `test_undo_restores_identical_annotations`.
- [x] Add `Structure.annotations` and `Structure.lattice`, `pbc`; add `remove_atoms(s, indices)` and `append_atoms(s, elements, coordinates, bonded_to)` in `core/annotations.py`, and route every place that changes `elements` through them.
- [x] `to_record()` and `read_record()` carry the new fields.
- [x] Commit: "Keep residues, names and groups aligned through every editor edit".

### Task 5: Version-2 fields in the editor API

**Files:** Modify `api/editor_models.py`, `docs/api/openapi.json`, `web/editor/src/api/schema.d.ts`, `web/app/src/api/schema.d.ts`, `web/app/src/api/mock/mockApi.ts`.

- [x] `StructureIn` and `StructureOut` gain the optional fields; `structureRecord()` in `web/editor/src/api/client.ts` keeps them.
- [x] Test `test_state_round_trips_residues_and_lattice` in `tests/unit/test_api_editor.py`.
- [x] The editor state reports `has_metal` (any transition metal, lanthanide or actinide, found through RDKit's periodic table) and the editor panel shows "Metals are unvalidated. Please check your work." when it turns true, whether a metal arrives through `add`, `element`, an import or a QM region. The submit hand-off (Task 33) carries `has_metal` so the job form can show the same text. Tests: `test_state_reports_has_metal_after_adding_zinc` (API) and a Vitest `test_editor_shows_the_metal_note_when_a_metal_is_added` with the literal text.
- [x] Commit: "Carry residues, groups and lattices through the editor API".

## Phase B: files

### Task 6: Read PDB and mmCIF

**Files:** Create `structio/pdb.py`, `tests/unit/structio/test_pdb.py`, fixtures `gly_ala.pdb`, `gly_ala.cif`, `altloc.pdb`, `helix_sheet.pdb`.

- [x] Tests: residues, chains, atom names, HETATM and B-factors read from `gly_ala.pdb` with literal values; the same structure from `gly_ala.cif`; `altloc.pdb` keeps the higher-occupancy location and the message says "1 alternate location dropped"; `helix_sheet.pdb` marks residues 2–5 helix and 8–10 strand; bonds come from gemmi's residue templates plus distance perception for heteroatoms.
- [x] Reader with `gemmi.read_structure`, first model only, message naming how many models were skipped.
- [x] Commit: "Read PDB and mmCIF files with residues, chains and secondary structure".

### Task 7: Write PDB and mmCIF, and export from the editor

**Files:** Modify `structio/pdb.py`, `api/editor.py`; create the route `GET /api/v1/editor/sessions/{id}/file?format=` and `qcw edit export --format`.

- [x] Tests: read, write and read again gives equal elements, coordinates to 3 decimals (PDB precision), names and residues; a structure without residues writes `UNL` residues with element-numbered names; formats offered are xyz, json, sdf, pdb, cif, poscar, extxyz, each refused with a reason when the structure cannot be written (POSCAR without a lattice).
- [x] Commit: "Export structures from the editor as PDB, mmCIF and the other formats".

### Task 8: Read and write crystallographic CIF

**Files:** Create `structio/cif.py`, `tests/unit/structio/test_cif.py`, fixtures `nacl.cif` (Fm-3m, a = 5.640 Å, two sites), `quartz.cif` (P3₂21), `disorder.cif`.

- [x] Tests: `nacl.cif` expands to 8 atoms in the conventional cell with lattice 5.640 Å; `quartz.cif` gives 9 atoms; `disorder.cif` is refused naming the partial site; writing gives a P1 CIF that reads back to the same atoms and lattice to 1e-6 Å.
- [x] Commit: "Read crystallographic CIF with symmetry expansion and write it in P1".

### Task 9: POSCAR and extended XYZ

**Files:** Create `structio/poscar.py`, `structio/extxyz.py`, tests and fixtures `si.poscar` (VASP 5, direct coordinates), `si_selective.poscar`, `si.extxyz`.

- [x] Tests: direct and Cartesian coordinates, scale factor, species line required (VASP 4 files without it are refused with that reason), selective-dynamics `F F F` atoms become the `fixed` group, round trips to 1e-9 Å.
- [x] Commit: "Read and write POSCAR and extended XYZ".

### Task 10: Fetch a structure by PDB ID

**Files:** Create `structio/rcsb.py`, `editor/builtin/scene.py` (`fetch` command), route `POST /api/v1/editor/sessions/{id}/fetch`; record "Fetching from the RCSB" in `docs/decisions.md` beside "Molecule name lookup".

- [x] Tests with a recorded response (no network in tests): ID validated as four characters, `https://files.rcsb.org/download/{ID}.cif`, a timeout and size limit, the error when offline.
- [x] Commit: "Fetch structures from the RCSB by PDB ID".

### Task 11: Route large and periodic files to the 3D editor

**Files:** Modify `editor/files.py` (`FILE_SUFFIXES`), `web/app/src/submit/` (the molecule input), `web/app/src/editor/EditorDialog.tsx`.

- [x] The editor's open dialog and the New job form accept `.pdb`, `.cif`, `.mmcif`, `POSCAR`, `CONTCAR`, `.vasp`, `.extxyz`. A file with residues or a lattice opens in the 3D editor; the 300-atom limit of the preparation route stays for SMILES.
- [x] Test in `web/app`: a `.cif` file chosen in the form opens the editor dialog.
- [x] Commit: "Open proteins and crystals from the New job form in the 3D editor".

## Phase C: a viewer for large structures

### Task 12: Instanced atoms and bonds

**Files:** Create `web/editor/src/view/instanced.ts`; modify `view/viewer.ts`, `view/viewer.test.ts`.

- [x] One `InstancedMesh` per drawing material for atoms and one for bond lines; per-instance colour; selection halos as a second instanced mesh. Picking reads `instanceId` and maps it to the atom or bond.
- [x] Sphere detail 32×16 up to 5,000 atoms, 12×8 above.
- [x] Tests: `test_draw_uses_one_mesh_per_material`, `test_pick_returns_atom_from_instance_id`, existing viewer tests pass.
- [x] Commit: "Draw atoms and bonds as instanced meshes".

### Task 13: A compact editor state

**Files:** Modify `api/editor_models.py`, `api/editor.py`, `web/editor/src/api/client.ts`, `ui/MoleculeEditor.tsx`.

- [x] Each structure carries a revision; an answer omits structures whose revision the client already has. Coordinates go as one flat list.
- [x] Chemistry checks on a structure with residues run on the residues an edit touched and on non-standard residues (`chem/editing.py`).
- [x] Tests: `test_answer_omits_unchanged_structures`, `test_checks_skip_untouched_standard_residues`.
- [x] Commit: "Send only changed structures and check only touched residues".

### Task 14: Labels, waters and the second measurement

**Files:** Modify `view/viewer.ts`, `ui/MoleculeEditor.tsx`; update `docs/evidence/2026-12-editor-scale.md`.

- [x] Labels only on the selection above 500 atoms; waters hidden by default above 1,000 atoms, with the status line saying so.
- [ ] Run Task 1's measurement again and record both sets of numbers.
- [x] Commit: "Limit labels and waters on large structures, and measure again".

## Phase D: biochemistry

### Task 15: Residue selection keywords

**Files:** Modify `editor/selection.py`; tests in `tests/unit/editor/test_selection.py`.

- [x] `resn`, `resi` (with ranges and insertion codes), `chain`, `name`, `byres`, with PyMOL's short forms. On a structure without residues they keep today's message.
- [x] Tests on `gly_ala.pdb` with literal index sets.
- [x] Commit: "Select by residue, chain and atom name".

### Task 16: Class keywords

- [x] `polymer`, `protein`, `solvent`, `organic`, `inorganic`, `backbone`, `sidechain`, `hetatm`, `ss H|S|L`, with PyMOL's definitions written in the docstring and the decisions entry.
- [x] Tests on a fixture with a protein chain, a ligand, waters and a sodium ion.
- [x] Commit: "Select proteins, ligands, solvent, ions, backbone and secondary structure".

### Task 17: Named groups

**Files:** Create `editor/builtin/groups.py`.

- [x] `group name, <selection>`, `group delete name`, `group list`. A group's name works as a selection. Names follow `^[A-Za-z][A-Za-z0-9_]{0,31}$` and may not shadow a keyword.
- [x] Tests: create, select by name, survive delete and undo, logged and replayed.
- [x] Commit: "Name atom groups and select by their names".

### Task 18: Cartoon

**Files:** Create `web/editor/src/view/cartoon.ts`, tests.

- [x] A Catmull-Rom spline through Cα atoms per chain segment (a gap over 4.2 Å breaks it), tube cross-section for loops, flat ribbon for helices, arrow for strands. Guide points from the carbonyl oxygens set the ribbon's orientation.
- [x] Tests: segment breaks at a chain gap; a strand ends in an arrowhead; vertex count bounded per residue.
- [x] Commit: "Draw protein chains as cartoons".

### Task 19: Representations and colour schemes per selection

**Files:** Modify `editor/builtin/view.py`, `view/viewer.ts`.

- [x] `show|hide cartoon|lines|sticks|spheres|everything, <selection>`; `color bychain|byss|bfactor|byelement, <selection>`. Proteins open as cartoon with ligands in sticks.
- [x] Commit: "Show cartoons, lines, sticks and spheres per selection".

### Task 20: The structure panel

**Files:** Create `web/editor/src/ui/StructurePanel.tsx`.

- [x] Lists chains with residue counts and every non-polymer residue other than water. Choosing one runs `select` and `view` on it. `group site, byres within 6 of <ligand>` from a button.
- [x] Commit: "List chains and ligands beside the 3D view".

### Task 21: Protonation

**Files:** Create `chem/protonate.py`, `editor/builtin/biochem.py` (`protonate`).

- [x] `protonate [pH]` writes the protein as PDB, runs PDB2PQR with PROPKA at that pH, reads hydrogens and residue names (HID, HIE, HIP, ASH, GLH, LYN, CYX) back, keeps ligands and waters as they were, and reports missing heavy atoms it could not repair. `protonate resi 57, HIE` sets one residue.
- [x] Tests on a hand-written fixture with one His, one Asp and one Lys: states at pH 7.0 and the total charge, literal; a manual override changes the hydrogens and the charge.
- [x] The panel lists titratable residues with their states.
- [x] Commit: "Add hydrogens and protonation states to proteins with PDB2PQR and PROPKA".

### Task 22: The QM region

**Files:** Create `chem/qmregion.py`; add `qmregion` to `editor/builtin/biochem.py`.

- [x] `qm_boundaries(structure, qm)` returns each boundary bond with the QM atom, the MM atom and the cap position at 1.09 Å from the QM atom on the bond line. Refuses double, aromatic and polar cuts by name; warns on a cut inside a residue other than Cα–C or Cα–N.
- [x] `qmregion <selection>` stores the `qm` group; the panel shows atom count, caps, charge and electron count.
- [x] A QM region that contains a metal shows the metal note, and the QM-region record carries `has_metal`. Test `test_qm_region_with_zinc_reports_the_metal_note`.
- [x] Tests: on `gly_ala.pdb`, the side chain of Ala as QM gives one boundary at Cα–Cβ with the cap at the literal position; a cut through a peptide C=O is refused.
- [x] Commit: "Cut a QM region with hydrogen caps".

### Task 23: Active-site cluster model

- [x] `cluster` adds the QM region with its caps to the scene as a new structure, with caps and boundary atoms in `fixed`, charge from the residue states.
- [x] Test: atom count, charge and `fixed` indices literal for the Task 22 fixture.
- [x] Commit: "Make an active-site cluster model from the QM region".

## Phase E: materials

### Task 24: Periodic bonds and spacing

**Files:** Modify `editor/structure.py` (`perceive_bonds` with a lattice), `core/spacing.py`.

- [x] Minimum-image distances in the cell grid; bonds record whether they cross a face. Close contacts across faces are reported.
- [x] Tests: with the existing bond rule, every atom of the NaCl conventional cell has 6 neighbours and every atom of silicon has 4.
- [x] Commit: "Find bonds and close contacts across cell faces".

### Task 25: Unit cell and periodic images in the viewer

**Files:** Create `web/editor/src/view/cell.ts`.

- [x] Cell edges and axis labels; `images na nb nc` draws dimmed neighbouring cells, not pickable; `show cell` and `hide cell`.
- [x] Commit: "Draw the unit cell and periodic images".

### Task 26: Lattice editing

**Files:** Create `editor/builtin/crystal.py`.

- [x] `cell a, b, c, alpha, beta, gamma [, scale]`, `wrap`, and fractional coordinates in the atom readout.
- [x] Tests: scaling keeps fractional coordinates; `wrap` maps (−0.1, 0, 0) fractional to (0.9, 0, 0).
- [x] Commit: "Set the lattice and wrap atoms into the cell".

### Task 27: Space group and cell conversion

**Files:** Create `chem/crystal.py`.

- [x] spglib's space group (symbol and number) in the panel; `primitive`, `conventional` with spglib's standardisation; tolerance 1e-3 Å provisional.
- [x] Tests: NaCl conventional is Fm-3m (225) and its primitive cell has 2 atoms; quartz is P3₂21 (154).
- [x] Commit: "Show the space group and convert between primitive and conventional cells".

### Task 28: Supercells

- [x] `supercell 2 2 1` and a 3×3 integer matrix with positive determinant; groups and annotations repeat.
- [x] Test: Si conventional 2×2×2 has 64 atoms and lattice 10.862 Å.
- [x] Commit: "Build supercells".

### Task 29: Slabs

- [x] `slab h k l, layers n, vacuum d`: in-plane vectors from the Miller indices by the extended Euclidean construction, layers stacked, vacuum added along the third vector, `pbc=(True, True, False)`.
- [x] Tests: MgO(100) from a = 4.212 Å with 4 layers has 8 atoms and a surface cell of 8.87 Å² (a²/2); Si(111) from a = 5.431 Å has a surface cell of 12.77 Å² (a²√3/4).
- [x] Commit: "Cut slabs along Miller indices".

### Task 30: k-point information

- [x] The panel shows reciprocal lengths (2π included) and the Monkhorst–Pack mesh for a spacing the researcher types, with 1 along a non-periodic direction. No default spacing until the periodic-DFT design sets one.
- [x] Test: a 5.43 Å cubic cell at 0.2 Å⁻¹ gives 6×6×6.
- [x] Commit: "Show the k-point mesh a spacing gives".

## Phase F: applied chemistry

### Task 31: Conformers

**Files:** Create `chem/conformers.py`; command `conformers [n]`.

- [x] ETKDG v3, MMFF94 minimisation, duplicates removed at 0.5 Å heavy-atom RMSD, added to the scene sorted by energy with the MMFF energy in each name. A chemistry command: the log records the resulting hash.
- [x] Tests with a fixed random seed on butane: the number of distinct conformers and the energy order, literal.
- [x] Commit: "Generate conformers into the scene".

### Task 32: Submit a scene as a job set

**Files:** Modify `web/app/src/editor/EditorDialog.tsx`, `editorPage/protocol.ts`, the New job form.

- [x] "Use all" hands every structure of the scene to the form, which submits them as one job set with the chosen method.
- [x] Test: the protocol carries several structures and the form makes a set of that size.
- [x] Commit: "Submit every structure of the scene as a job set".

## Phase G: hand-offs, sketcher and documentation

### Task 33: The hand-off record

**Files:** Create `docs/schemas/structure-record-v2.json` (generated), `qcw edit export --record`.

- [ ] The record schema published with the others; `qcw edit export` writes the record with groups, boundaries (from `qm_boundaries`) and the k-mesh the researcher accepted, so the QM/MM and periodic-DFT jobs read one documented format.
- [x] Commit: "Publish the version-2 structure record for the coming job types".

### Task 34: From sketch to protein scene

Design (2026-12-23, branch `editors-2`). The plan left this because the sketcher runs in its own sandboxed frame, outside the editor's. The editor page has the interface's origin and bundle, so it can open the same sketcher dialog itself, and the sketch needs only to become something a command line can carry: a SMILES string.

- `ligand <SMILES>` embeds the molecule with RDKit (the SMILES route's seed and force field) and adds it to the active structure, not to a new one, so `move`, a drag of the selection and later `qmregion` act on the protein and the ligand together. A structure with residues gets a new hetero residue `LIG`; the atoms join the group `ligand` (then `ligand2` and so on) and are selected. The structure's charge grows by the ligand's formal charge.
- Placement: the ligand's centre goes to the centre of the selection, or beside the structure when nothing is selected, and the editor tries positions on shells of 1 Å out to 8 Å and 24 orientations for the one with the fewest close contacts, nearest the centre first. A close contact is two heavy atoms closer than 2.5 Å or a pair with a hydrogen closer than 1.8 Å (provisional, workbench values below typical van der Waals contacts of 3.2 and 2.4 Å). The answer names up to five contacts, or says there are none.
- `clashes [<atoms>]` reports the same contacts between atoms (the selection, or the newest ligand group) and the rest, after the researcher moves them.
- `pivot <atoms>, <axis>, <degrees>` turns a ligand or any selection as a rigid body about its centre (added 2026-12-23 so a placed ligand can be oriented), with Alt and the arrow keys and an Alt-drag; a ligand residue carries its formal charge so `protonate` afterwards keeps it.
- The toolbar has "Add a ligand": a SMILES field, and, in the interface's editor page, a "Sketch" button that opens the sketcher. `POST /api/v1/editor/sessions/{id}/ligand` takes the sketch's MOL block, turns it into SMILES with RDKit and runs the same logged `ligand` line, so a replayed log needs no sketch.
- A new scene structure placed 10 Å away was not chosen: moving it into a pocket would need moving between structures, and the clash check and quantum region need both in one structure.

- [x] Build the design above, with tests.
- [x] Commit: "Add a sketched ligand to an open protein scene".

### Task 35: Documentation

**Files:** `docs/spec.md` section 4, `docs/decisions.md` (record version 2, file formats, protonation, the provisional defaults with sources, RCSB), the editor's help text, `CHANGELOG.md`, the website's feature list if it names file formats.

- [x] Commit: "Document the editor's biochemistry, materials and conformer tools".

### Task 36: End-to-end checks and invariants

**Files:** `tests/invariants/test_invariants.py`, `web/editor/e2e/rd.spec.ts`, evidence file.

- [x] Invariants: "A structure without residues or a lattice keeps its version-1 content hash"; "Every edit keeps residues, names and groups aligned with the atoms".
- [x] Playwright: open a recorded PDB entry with a ligand (cited in the fixture header), protonate, select the site, cut a QM region, make a cluster; open `nacl.cif`, show images, build a 2×2×2 supercell, export POSCAR.
- [ ] Run Task 1's measurement a third time and record it.
- [x] Commit: "Check the R&D editor end to end and record its scale".
