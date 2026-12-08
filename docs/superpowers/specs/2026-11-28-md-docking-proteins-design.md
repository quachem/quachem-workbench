# Molecular dynamics, docking and protein calculations: design

Status: **design for the developer's review, written 2026-11-27.** Nothing in this document is approved, and no code follows from it until the developer approves it. Every chemistry default below is provisional until the chemist collaborator reviews it, and every new dependency waits for the developer's yes, one at a time (section 8).

## Summary

After version 1.0, Quachem Workbench adds three capabilities that researchers ask of a "simple, powerful computational chemistry" application: molecular dynamics (MD), protein-ligand docking, and calculations on proteins. Each needs an engine beside PySCF and GPU4PySCF.

- **Molecular dynamics** runs on OpenMM 8.6.1. Small molecules get the Open Force Field "Sage" 2.3.0 parameters, whose charges come from a graph model (NAGL), so the workbench needs no GPL program for charges. Proteins get Amber ff14SB from the files that OpenMM itself ships, with TIP3P water. A researcher picks a system (a molecule in a water box, a pure liquid, or a protein), and the app runs a fixed minimise, heat, equilibrate and production protocol and shows RMSD, energies, temperature, density and a trajectory player.
- **Docking** runs on AutoDock Vina 1.2.7 (Apache-2.0). Meeko prepares the ligand and receptor, PDBFixer and PROPKA prepare the protein, and PoseBusters checks every pose for physical validity. The researcher sets the search box in the 3D view, and the app shows the ranked poses with their scores, contacts and validity checks.
- **Protein calculations** start with fetching a structure from the RCSB PDB (data under CC0), preparing it, and running MD on it. QM on proteins comes as two workflows: an active-site cluster model, which uses the existing PySCF engine unchanged, and QM/MM single points and QM-region optimisations with electrostatic embedding, built on PySCF's `qmmm` module with MM terms from OpenMM. The developer moved QM/MM before version 1.0 on 2026-12-08; its own design is `2026-12-08-qmmm-design.md`.
- **Engines run as separate container images**: `qcw-md` for MD and protein preparation, and `qcw-dock` for docking, which needs no GPU and no NVIDIA base image. The existing executors (local Docker, SSH, Slurm with Apptainer) run any of them once a job bundle names its engine. QM/MM adds the OpenMM wheel (about 14 MB) to the existing engine image.
- **Phasing**: MD first, because protein work depends on it, then docking, then protein workflows. Each becomes its own implementation plan.

The decisions that most need the developer's eye are collected in section 10.

## 1. Who this is for and what they do

The positioning holds: bench chemists and students first, computational chemists second. These researchers have usually seen MD and docking in a paper or a course and want to run one without learning an engine's input format, building a topology by hand, or writing a Slurm script. The jobs below define the scope; anything that serves none of them waits.

1. **Watch a molecule move in water.** A student draws a drug-like molecule, solvates it, runs 10 to 50 ns, and looks at its conformations, its RMSD over time and the energy traces that show the simulation was stable.
2. **Measure a liquid property.** A chemist builds a box of a pure liquid (for example ethanol), runs NPT, and reads the density and enthalpy of vaporisation with error bars, beside the experimental value when the validation set has one.
3. **Check whether a protein structure is stable.** A biochemist fetches a PDB entry, prepares it, runs 50 to 200 ns, and reads backbone RMSD, per-residue fluctuation (RMSF) and radius of gyration.
4. **Dock a ligand into a binding site.** A medicinal chemist loads a receptor from the PDB, draws or imports a ligand, sets the box around the co-crystal ligand or a set of residues, docks, and inspects the top poses with their scores and contacts.
5. **Dock a small library.** The same chemist docks tens to a few thousand ligands from a SMILES file against one receptor and gets a ranked table, through the existing job sets.
6. **Refine a pose or study a reaction site with QM.** A computational chemist takes a docked or simulated complex and computes the active site with DFT, either as a cluster model or with QM/MM.

## 2. Engine choices

### 2.1 Molecular dynamics: OpenMM

**Proposed: OpenMM 8.6.1** (released 2026-09-11), with its CUDA platform on NVIDIA GPUs, its OpenCL platform as the fallback, and its CPU platform when no GPU is present.

The reasons:

- **Licence.** `docs-source/licenses/Licenses.txt` at tag 8.6.1 ([link](https://github.com/openmm/openmm/blob/8.6.1/docs-source/licenses/Licenses.txt)) states that "the OpenMM API, the Reference Platform, and the CPU platform may be used under the terms of the MIT License" and that "the CUDA Platform and OpenCL Platform may be used under the terms of the GNU Lesser General Public License". The accompanying `LGPL.txt` is version 3. The bundled components (SFMT, a Hilbert-curve implementation, AsmJit, irrXML, L-BFGS, VkFFT) are permissive, and the PDBx/mmCIF reader is CC BY 3.0, which asks for attribution. The source file header of the HIP (AMD) platform reads LGPL version 3 or later; Licenses.txt does not list HIP. The GPU platforms are shared libraries that OpenMM loads as plugins, which matches how the engine image already ships dftd4, simple-dftd3 and gCP (LGPL-3.0, unmodified, dynamically loaded, with the licence text and a rebuildable image definition; decisions.md, "Dependency licences").
- **Python first.** OpenMM is a Python library, so the runner drives it the way it drives PySCF, from the same `qchem_workbench.runner` package, and progress, cancellation and provenance work as they do for QM jobs.
- **Packaging.** PyPI carries `openmm` 8.6.1 wheels for Linux x86_64 and aarch64 (14 MB for CPython 3.12) and the CUDA plugin as `openmm-cuda-12` (2 MB), installed with the `cuda12` extra. The engine image's pinned, hashed `pip install --no-deps` method therefore carries over.
- **Force fields included.** OpenMM 8.6.1 ships the Amber ff14SB and ff19SB protein files, CHARMM36, water models (TIP3P, OPC, OPC3, SPC/E, TIP4P-Ew) and implicit-solvent models (HCT, OBC1, OBC2, GBn, GBn2) in `openmm/app/data`. The ff14SB file records its origin as `leaprc.protein.ff14SB` from AmberTools 17.6.
- **Small-molecule parameters.** The Open Force Field toolkit builds OpenMM systems directly through OpenFF Interchange.

Alternatives considered:

- **GROMACS** is LGPL-2.1 (the `COPYING` file at tag v2026.4, [link](https://gitlab.com/gromacs/gromacs/-/blob/v2026.4/COPYING)) and fast on GPUs. It is driven through files and command-line tools, and small molecules need a separate parameterisation tool. The common free route for that, through AmberTools, is GPL (see 2.2). It would add a second MD stack without serving a job that OpenMM cannot. A GROMACS file export (`.gro`, `.top`) is still worth offering for interoperability, through OpenFF Interchange, which writes GROMACS files.
- Other GPU MD codes were not evaluated in depth, because OpenMM covers every job in section 1.

### 2.2 Force fields

**Small molecules: OpenFF Sage 2.3.0** (`openff-2.3.0.offxml` in `openff-forcefields` 2026.11.0, dated 2026-01-02 inside the file). This file assigns charges with `<NAGLCharges model_file="openff-gnn-am1bcc-1.0.0.pt" ...>`, a graph neural network trained to reproduce AM1-BCC charges. The earlier Sage 2.2.1 uses `<ToolkitAM1BCC>`, which needs a semi-empirical AM1 calculation.

GAFF and GAFF2 are not offered. Both need AM1-BCC charges from AmberTools' `antechamber` and `sqm` (openmmforcefields' README: "Antechamber from the AmberTools distribution (which uses the sqm semiempirical quantum chemical package) is used to assign AM1-BCC charges"). The conda-forge AmberTools recipe declares `GPL-3.0-or-later AND LGPL-3.0-or-later AND BSD-3-Clause AND MIT` ([meta.yaml](https://github.com/conda-forge/ambertools-feedstock/blob/main/recipe/meta.yaml)). A GPL program in a distributed image conflicts with the project's position on copyleft (decisions.md, "Project licence: Apache-2.0"). Sage with NAGL charges gives a modern, openly fitted force field without it. The cost is that NAGL needs PyTorch, which section 6 weighs.

Sage was fitted with TIP3P water (Boothroyd et al., J. Chem. Theory Comput. 2023, 19, 3251, the Sage 2.0.0 paper), so the defaults below keep TIP3P whenever a small molecule is present.

**Proteins: Amber ff14SB with TIP3P** (Maier et al., J. Chem. Theory Comput. 2015, 11, 3696), from OpenMM's `amber14-all.xml` and `amber14/tip3p.xml`. **Offered: Amber ff19SB with OPC** (Tian et al., J. Chem. Theory Comput. 2020, 16, 528; Izadi, Anandakrishnan and Onufriev, J. Phys. Chem. Lett. 2014, 5, 3863), from `amber19/protein.ff19SB.xml` and `amber19/opc.xml`. ff19SB's authors recommend OPC water. ff14SB with TIP3P stays the default because a complex of a protein and a Sage-parameterised ligand then uses one water model throughout, and because ff14SB/TIP3P is the combination most students meet in the literature. OPC has four sites and costs more per step; the benchmark in section 7.5 measures how much. The chemist collaborator decides between them (section 11).

**Licence of the Amber parameter files.** OpenMM distributes these XML files in its repository, and Licenses.txt lists no separate licence for them. The parameters derive from AmberTools files. Before code, the plan reads AmberTools' own `LICENSE` for its parameter (`dat/leap`) files and records the finding; if those files carry terms beyond OpenMM's, the plan stops and reports.

**Ions:** Joung-Cheatham parameters for TIP3P, as bundled in `amber14/tip3p.xml`; Li-Merz for OPC in `amber19/opc.xml`. The plan confirms the exact ion sets in those files.

### 2.3 Docking: AutoDock Vina

**Proposed: AutoDock Vina 1.2.7** through its Python bindings (`vina` on PyPI, manylinux wheels for CPython 3.8 to 3.12, 7 MB). Its `LICENSE` at tag v1.2.7 is Apache-2.0 ([link](https://github.com/ccsb-scripps/AutoDock-Vina/blob/v1.2.7/LICENSE)). Vina is widely taught, its scoring function and search are published (Trott and Olson, J. Comput. Chem. 2010, 31, 455; Eberhardt et al., J. Chem. Inf. Model. 2021, 61, 3891), and the PoseBusters paper reports its redocking results on public sets, which gives the validation a published comparison (section 7.3).

Alternatives:

| Engine | Licence (verified) | Decision |
|---|---|---|
| smina | Dual GPL-2.0 and Apache-2.0: the repository carries `LICENSE.APACHE` and `LICENSE.GNU` (master branch; smina has no tagged releases) | Excluded. Its source links OpenBabel, which is GPL. |
| gnina 1.3.3 | Dual GPL-2.0 and Apache-2.0 (`LICENSE.APACHE`, `LICENSE.GNU` at v1.3.3). Its README says: "The GPL license is necessitated by the use of OpenBabel ... In order to use gnina under the Apache license only, all references to OpenBabel must be removed from the source code." | Excluded as released. A build without OpenBabel would be a fork the project maintains, and gnina also needs libtorch and CUDA. Revisit if upstream offers an OpenBabel-free build, because its CNN rescoring is valuable. |
| AutoDock-GPU 1.6 | GPL-2.0 (repository licence metadata) | Excluded. |
| Uni-Dock 1.2.0 | Apache-2.0 (`LICENSE` at tag 1.2.0) | **Candidate for GPU screening** in phase 2b. It runs the Vina scoring function on NVIDIA GPUs in batches, which serves job 5 at thousands of ligands. It has no PyPI wheel, so the image builds it from source in a build stage, as the engine image builds Libxc. It needs its own validation against Vina's results before the app offers it. |

### 2.4 Preparation tools

**Receptor:**


- **PDBFixer 1.12** (MIT, `LICENSE` at tag v1.12, [link](https://github.com/openmm/pdbfixer/blob/v1.12/LICENSE)) finds missing residues and heavy atoms, replaces non-standard residues with their standard parents, and removes the heterogens and waters the researcher deselects. It is published on PyPI as a source archive only (`pdbfixer-1.12.0.tar.gz`), which is pure Python, so the image builds it without a compiler.
- **PROPKA 3.5.1** (LGPL-2.1, `LICENSE` at tag v3.5.1, [link](https://github.com/jensengroup/propka/blob/v3.5.1/LICENSE); Olsson et al., J. Chem. Theory Comput. 2011, 7, 525) predicts residue pKa values, from which the app sets the protonation state of each titratable residue at the chosen pH, histidine tautomers included.
- **PDB2PQR 3.8.0** (BSD-3-Clause, `LICENSE.md` at tag v3.8.0, [link](https://github.com/Electrostatics/pdb2pqr/blob/v3.8.0/LICENSE.md); Jurrus et al., Protein Sci. 2018, 27, 112) runs PROPKA and optimises the hydrogen-bond network (flipping Asn, Gln and His side chains and placing hydrogens). It requires `mmcif-pdbx` (CC0-1.0) and `requests`. PDBFixer's own `addMissingHydrogens(pH)` uses fixed residue pKa values from OpenMM's templates, which ignores the protein environment, so the app uses it only when PROPKA cannot run on a structure, and the result then says so.
- **Meeko 0.8.0** (LGPL-2.1, `LICENSE` at tag v0.8.0, [link](https://github.com/forlilab/Meeko/blob/v0.8.0/LICENSE)) writes the receptor's PDBQT file and the flexible-residue files. Meeko requires numpy, gemmi, RDKit, scipy, tomli and tqdm (its `requirements.txt` at v0.8.0).
