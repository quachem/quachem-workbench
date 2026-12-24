# Editors for biochemistry, materials and applied chemistry: design

Status: **design written 2026-12-08; the developer approved the decisions and the dependencies below on 2026-12-08.** Every chemistry default is provisional until the chemist collaborator reviews it. The plan is `docs/superpowers/plans/2026-12-08-editors-for-rd.md`.

## Decisions (decided 2026-12-08)

1. **Decided: keep the workbench's own three.js viewer and extend it, instead of adopting Mol\*.** Mol\* (MIT) draws proteins very well, but its npm package unpacks to 84 MB, its viewer build is several megabytes against the editor page's 900,000-byte budget, and it brings its own interface and state. Editing through the service's command language would then mean keeping two models of the structure in step. The viewer is extended with instanced drawing, a cartoon for protein backbones and a unit-cell view. That adds no browser dependency and keeps one editor for every field.
2. **Decided: add gemmi to the service to read and write PDB, mmCIF and crystallographic CIF.** RDKit reads PDB but not mmCIF or CIF, and the RCSB now serves large entries only as mmCIF. Writing a CIF reader with symmetry expansion is a project of its own. gemmi is MPL-2.0, a file-level copyleft that the project already accepts for Libxc and XCFun, and the workbench uses its wheel unmodified.
3. **Decided: add spglib to the service for space groups and cells.** It finds the space group, the primitive cell and the standard conventional cell, which the editor shows and which the periodic-DFT job needs for k-point symmetry. It is BSD-3-Clause.
4. **Decided: protein protonation is part of the first version, with PDB2PQR and PROPKA on the service.** QM/MM and active-site models need every hydrogen and a protonation state for each titratable residue. The MD design placed these tools with the later MD work. Both are pure Python and finish in seconds for a typical protein, so the service can run them while the researcher waits, without a job or OpenMM. PROPKA is LGPL-2.1, imported unmodified. The alternative, using only the hydrogens a file already has, was rejected because most crystal structures lack them.
5. **Decided: lift the element and spin limits in the editor, not in the engine.** Version 1 refuses transition metals and open-shell systems. Materials and metalloenzymes need both, so the editor must build and show them. The editor accepts every element and multiplicity, and each job type states what it can compute. The QM/MM design computes transition metals in the DFT region from its first version, and the periodic-DFT design decides for periodic jobs. Whenever a metal atom enters a structure or the QM region, the editor shows the note "Metals are unvalidated. Please check your work." (every transition metal, the lanthanides and the actinides count as metals, and the editor shows the note once per structure until it is dismissed). The note is shown because no metal calculation has validation evidence yet; that evidence is planned.
6. **Decided: version 2 of the structure record.** The record gains optional residues, atom names, named atom groups and a lattice. The content hash of a molecule stays as it is; a structure with a lattice adds the lattice and periodic directions to its hash, because they change the calculation. Every job type below reads this record.

## What works today

Read from `origin/main` at `b712317`.

- **The 3D editor** (`web/editor`, three.js 0.187) draws atoms and bonds in ball-and-stick, stick or sphere style, with labels, hydrogens shown or hidden, colours per atom, and the scene's other structures dimmed beside the active one. The browser draws, picks and previews drags; every committed edit is a command line that the service (`src/qchem_workbench/editor`) parses and applies, so `qcw edit` and agents share the same language.
- **Commands:** add, element, bond, unbond, charge, select, delete, undo, redo, fragment, distance, angle, dihedral, rotate, move, clean (MMFF94 or UFF), addh, validate, pointgroup, symmetrize, replicate, scene, view, zoom, center, turn, style, color, show, hide, tool, bind, keys and help.
- **Selections** follow PyMOL's algebra: `all`, `none`, `sele`, `hydrogens`, `elem`, `index`, `not`, `and`, `or`, `within … of` (on a grid of cells), `neighbor` and `bymolecule`. The residue keywords (`resn`, `resi`, `chain`, `name`, `segi`, `model`, `byres`) are recognised and refused with "this structure does not carry" residue information. `docs/spec.md` section 4 promises them for structures that carry it.
- **Files:** the editor opens `.xyz`, `.json` (a structure record), `.sdf` and `.mol`. The New job form also takes SMILES and `.pdb`, read by RDKit into a plain molecule of at most 300 atoms (`chem/prepare.py`, `MAX_ATOMS`), so residues, chains and atom names are dropped. Nothing exports PDB, mmCIF, CIF or POSCAR.
- **The structure model** (`core/molecule.py`, `StructureRecord` schema version 1; `editor/structure.py`, `Structure`) holds elements, Cartesian coordinates, charge, multiplicity, bonds with orders, a name and a parent hash. It has no residues, atom names, lattice or periodic directions. A record holds at most 20,000 atoms.
- **Rendering:** `view/viewer.ts` makes one mesh per atom and per bond line, and redraws every mesh after each change ("Structures in this editor are small"). Every answer from the service carries every structure of the scene in full (`EditorStateOut`). The service runs RDKit's valence and charge checks on the whole structure after every edit (`chem/editing.py`, `chemistry_problems`). On the developer's workstation, timed on peptides with hydrogens, bond perception took 12, 45 and 206 ms and the checks 24, 104 and 602 ms at 327, 1,623 and 6,483 atoms, so an edit to a protein waits more than half a second on the checks alone. The browser side has not been measured above a few hundred atoms; Task 1 of the plan measures it.
- **The 2D sketcher** is Ketcher 3.21 in a sandboxed frame, used from the New job form for small molecules.

## What each field needs

**Biochemists** load a protein from the PDB, find the ligand and the residues around it, add hydrogens at a chosen pH, check histidine and other protonation states, and cut a QM region for QM/MM or an active-site cluster model. They think in chains, residues and secondary structure, and they expect cartoons and PyMOL's selection words.

**Materials scientists** load a crystal from CIF or POSCAR, see the unit cell and its lattice parameters, build supercells and slabs, check the space group and the k-point mesh a calculation will need, and write POSCAR or CIF for other codes.

**Applied chemists** work with molecules of 50 to 300 atoms: catalysts with their ligands, drug candidates, oligomers. They need fragments they can name, frozen atoms for optimisations, and conformer searches feeding QM ranking.

## Design

### The structure record, version 2

`StructureRecord` gains optional fields. A record without them is written as version 1, so every existing record, job and hash stays valid.

| Field | Content |
|---|---|
| `atom_names` | One name per atom, such as `CA`, from the file. |
| `residue_index` | One index per atom into `residues`. |
| `b_factors` | One B-factor per atom from a PDB or mmCIF file, for colouring. |
| `residues` | `{chain, name, number, insertion, hetero, secondary}`, where `secondary` is helix, strand or none. |
| `groups` | Named atom sets, such as `ligand`, `qm`, `fixed` or `fragment_a`, with 0-based indices. |
| `lattice` | Three lattice vectors in Å, as rows a, b and c. |
| `pbc` | Which of the three directions are periodic; a slab is periodic in two. |

The content hash adds `lattice` and `pbc` when a lattice is present. Residues, names, B-factors and groups stay out of it, as names and bonds do today. `Structure` in the editor carries the same fields, and the functions that add, remove or reorder atoms (`editor/edits.py`, `editor/fragments.py`, `chem/editing.py`, `chem/symmetry.py`) keep them aligned through two helpers: removing atoms drops their entries and remaps groups, and a new atom joins the residue of the atom it bonds to, or a new residue `UNL` when it bonds to none.

### Reading and writing files

The service reads with gemmi and writes with gemmi or its own short writers.

| Format | Read | Write | Notes |
|---|---|---|---|
| PDB | yes | yes | Residues, chains, atom names, HETATM, HELIX and SHEET. |
| mmCIF | yes | yes | The same, from `_atom_site` and `_struct_conf`. |
| CIF (small molecule and inorganic) | yes | yes, in P1 | The asymmetric unit is expanded with the file's symmetry operations. |
| POSCAR / CONTCAR | yes | yes | The workbench's own reader and writer; selective-dynamics flags become the `fixed` group. |
| Extended XYZ | yes | yes | The `Lattice="…"` comment line. |

Alternate locations keep the highest occupancy, and the editor reports how many it dropped. A CIF site with partial occupancy below one is refused with the site names, because a disordered crystal has no single structure to compute; the researcher picks an ordered model elsewhere first. Fetching by PDB ID downloads mmCIF from files.rcsb.org (data under CC0), through the same network rules as the PubChem name lookup. The 300-atom limit of the New job form's preparation route stays for SMILES embedding; a file with residues or a lattice opens in the 3D editor instead.

### Biochemistry

- **Display.** A cartoon for protein chains: a smooth tube through the Cα atoms, widened into ribbons for helices and arrows for strands, from the file's secondary-structure records. Structures without those records get helices and strands from their backbone hydrogen bonds (Kabsch and Sander's definition). Lines, sticks and spheres apply per selection, as in PyMOL (`show sticks, byres within 5 of ligand`). Colours by element, chain, secondary structure or B-factor. Waters hidden by default above 1,000 atoms.
- **Selection keywords.** `resn`, `resi`, `chain`, `name` and `byres` work on structures with residues, and the editor adds PyMOL's `polymer`, `protein`, `solvent`, `organic`, `inorganic`, `backbone`, `sidechain`, `hetatm` and `ss`. A group's name works as a selection, as a named selection does in PyMOL.
- **Ligands and the active site.** A side panel lists the chains and every non-polymer residue other than water. Choosing a ligand selects it and frames it; `group site, byres within 6 of ligand` names the active site. The 6 Å default is provisional.
- **Hydrogens and protonation.** `protonate [pH]` sends the protein to PDB2PQR with PROPKA on the service and reads back the hydrogens and the chosen state of each titratable residue. The panel lists Asp, Glu, His, Lys, Arg, Cys and Tyr with their state, and `protonate resi 57, HIE` sets one by hand. The default pH is 7.0, provisional. The structure's total charge follows from the residue states.
- **Cutting a QM region.** `qmregion <selection>` stores the `qm` group and shows it highlighted. Each bond from a QM atom to an MM atom is a boundary. The editor caps each boundary with a hydrogen on the bond line at 1.09 Å from the QM atom (provisional, the usual C–H length) and lists the boundaries. It refuses a cut through a double, aromatic or polar bond, and warns on a cut that splits a residue anywhere other than Cα–C or Cα–N. The panel shows the QM region's atom count, charge, electron count and caps. `cluster` makes the QM region and its caps a new structure in the scene, with the caps and the boundary atoms in its `fixed` group: an active-site model that today's jobs can already compute.
- **Large systems.** The viewer draws atoms and bonds as instanced meshes, a few draw calls for the whole structure, and lowers sphere detail above 5,000 atoms. Picking reads the instance under the pointer. Labels are limited to the selection above 500 atoms. The service sends coordinates as flat arrays and leaves unchanged structures of the scene out of its answer. On a structure with residues, the chemistry checks run on the residues an edit touched and on non-standard residues, because standard residues match their templates. The target is 20,000 atoms turning smoothly on integrated graphics, which Task 1 measures before and the performance tasks measure after.

### Materials

- **Unit cell.** The cell's edges, with the a, b and c axes labelled. A panel lists a, b, c, α, β, γ, the volume, the density, the space group from spglib and the formula per cell.
- **Periodic images.** `images 1 1 1` draws the neighbouring cells dimmed, and bonds across a cell face are found with the minimum-image rule, so a crystal shows its real bonding. Edits apply in Cartesian coordinates; `wrap` puts every atom back in the cell, and the atom readout shows fractional coordinates.
- **Building.** `cell a, b, c, alpha, beta, gamma [scale]` sets the lattice, with or without scaling the atoms. `supercell 2 2 1`, or a 3×3 matrix, builds a supercell. `primitive` and `conventional` convert through spglib. `slab 1 1 1, layers 4, vacuum 15` cuts a slab along Miller indices with the workbench's own code and sets the third direction non-periodic.
- **k-points.** The panel shows the reciprocal lattice lengths and the Monkhorst–Pack mesh that a given k-spacing gives, with one point along a vacuum direction. The default spacing belongs to the periodic-DFT job design and is provisional there.
- **Checks.** Atoms closer than the existing spacing rule (`core/spacing.py`) across a cell face are reported, as they are within a molecule.

### Applied chemistry

- **Groups.** `group name, <selection>` names atoms for later use: a fragment for a counterpoise or interaction-energy job, a frozen set for a constrained optimisation, or a ligand. Groups are saved in the record and survive edits.
- **Conformers.** `conformers 20` generates conformers with RDKit's ETKDG, minimises them with MMFF94, drops duplicates by RMSD and adds them to the scene sorted by energy. The scene then submits them as a job set for QM ranking, which the job-set pages already compare. 20 conformers and a 0.5 Å RMSD threshold are provisional.
- **Larger molecules.** Structures of 50 to 300 atoms already work in the editor; the instanced viewer keeps them smooth with labels on.

### How the 2D sketcher fits

The sketcher stays the tool for drawing small molecules and ligands, where a chemist thinks in 2D. A drawn ligand goes into the 3D editor's scene beside a protein, where `move` and `rotate` place it, or it replaces a co-crystal ligand by `group`. Proteins and crystals open only in the 3D editor, which is the primary editor for them. The New job form sends a file with residues or a lattice to the 3D editor.

### What the editor hands to the coming job types

**QM/MM.** The full record version 2: every atom with its residue and atom name, so the job can assign force-field charges; the `qm` group; the boundary list, each with the QM atom, the MM atom and the cap position; the QM region's charge and multiplicity; the protonation states and the pH they came from; and optional `active` and `fixed` groups for an optimisation. How boundary charges are redistributed belongs to the QM/MM job design.

**Active-site cluster.** A plain molecule with a `fixed` group, which today's job types run once optimisations accept frozen atoms (geomeTRIC supports constraints; the engine change belongs to that job).

**Periodic DFT.** The record with `lattice`, `pbc`, Cartesian coordinates, charge and multiplicity, the space group for information, and the k-mesh the researcher accepted. The released engine images refuse unknown bundle fields, so these fields reach only the engine version that adds the periodic job.

## New dependencies

The developer approved each on 2026-12-08. Licences were read from each repository on 2026-12-08.

| Package | Where | Licence and source | Why |
|---|---|---|---|
| gemmi 0.7.5 | service | MPL-2.0, [LICENSE.txt](https://github.com/project-gemmi/gemmi/blob/5cc1c23c6007e0e6cbd69289c6f7c0bff50e943e/LICENSE.txt); bundled headers in `include/gemmi/third_party` (fast_float, half, pocketfft, PEGTL, tinydir) to be recorded one by one in Task 2 | PDB, mmCIF and CIF reading and writing, symmetry operations. Wheels for Windows, macOS and Linux on x86_64 and aarch64, about 3 MB. |
| spglib 2.8.0 | service | BSD-3-Clause, [COPYING](https://github.com/spglib/spglib/blob/3ebd8ac3318793932baeee90b44f453a7c35b5b4/COPYING) | Space group, primitive and conventional cells. About 1 MB. |
| PDB2PQR 3.8.0 | service | BSD-3-Clause, [LICENSE.md](https://github.com/Electrostatics/pdb2pqr/blob/2535e52a9bf7d8fab27e828a9b197efe98c238f5/LICENSE.md) | Hydrogens, protonation states and the hydrogen-bond network. Requires mmcif-pdbx, numpy, propka, requests and typing-extensions. |
| PROPKA 3.5.1 | service | LGPL-2.1, [LICENSE](https://github.com/jensengroup/propka/blob/94142ffc0433ed1095e8160b3531a43bca0340b0/LICENSE) | Residue pKa values. Imported unmodified; ship the LGPL text. |
| mmcif-pdbx 2.1.0 | service | CC0-1.0, [repository](https://github.com/Electrostatics/mmcif_pdbx/tree/3f7259c19bc0ce597e1acf0221cfdc1f71c09e61) | Required by PDB2PQR. |

No browser dependency is needed. The alternative that was not chosen, Mol\* 5.13.0, is MIT ([LICENSE](https://github.com/molstar/molstar/blob/d4dbac43fc2839d6d59c222a428893be465d0cbe/LICENSE)). NGL is MIT but its last release on GitHub dates from 2016, and 3Dmol.js's repository declares no standard licence identifier, so neither is proposed.

## Limits of the first version

DSSP's 3-10 and pi helices and bulges, nucleic-acid cartoons, molecular surfaces, partial occupancy and disorder in crystals, magnetic ordering, building a protein from sequence, and band-structure paths in the Brillouin zone come later. Missing heavy atoms and missing loops in a protein are reported, and PDB2PQR repairs only a few missing side-chain atoms; full repair waits for PDBFixer with the MD work.
