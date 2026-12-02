# Changelog

Each release has one entry, newest first, written from its GitHub release notes. The steps for a release are in [RELEASING.md](RELEASING.md).

## 0.2.3 (early preview)

Quachem Workbench 0.2.3 changes wording only: the docs, plans and chemist review packet say "the developer" where they said "the project lead". The engine and the app behave as in 0.2.2, and no engine rebuild is needed. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.3).

## 0.2.2 (early preview)

Quachem Workbench 0.2.2 changes documentation only. The engine and the app behave as in 0.2.1. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.2).

### Documentation

- The chemist review packet is now a request for review. The items that benefit most from a chemist's review are labelled "Priority". The page is at https://quachem.org/docs/chemistry-review/.
- The decision record states the resources that the engine image-build job uses.

### Upgrading

- No engine rebuild is needed.

## 0.2.1 (early preview)

Quachem Workbench 0.2.1 lets the validation suite fetch the corrected GMTKN55 pages again, and gives the engine image its own version so that this release needs no new engine build. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.1).

### Fixes

- The GMTKN55 maintainers corrected the r2SCAN-3c ACONF and Amino20x4 results pages on 2026-11-30 after the project's report. The checksums that 0.2.0 pinned refused the corrected pages, so `validation fetch` failed. The suite now pins the corrected pages and fetches them again.
- The published validation run's tier A1 is rescored against the corrected pages, and Amino20x4 now passes 80 of 80 reactions. The rescored report is in [`docs/evidence/2026-11-28-validation-workstation/a1-rescored-2026-11-30/`](https://github.com/quachem/quachem-workbench/tree/v0.2.1/docs/evidence/2026-11-28-validation-workstation/a1-rescored-2026-11-30).

### Upgrading

- The engine image now has its own version, separate from the workbench version. The default image stays `qcw-engine:0.2.0`, so you do not need to run `qcw engine build` for this release, and the engine images already on your remote targets stay in use.

### For contributors

- An invariant test fails when the engine image's build inputs change without a new engine version, and RELEASING.md says when to bump it.
- CI caches the Slurm test cluster image, and the image build retries failed package downloads.
- `docs/principles.md` states the published-data rule more clearly: the project never runs Gaussian, and it uses published reference data from any program with a citation.

### How it was tested

- The host unit and invariant tests pass, and the engine-input hash is the same on Windows, Linux and the v0.2.0 tree.

## 0.2.0 (early preview)

Quachem Workbench 0.2.0 makes the app easier to use, fixes CPU frequency jobs that could fail, and publishes the first full validation run. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.2.0).

### What changed

- A usability pass made 43 changes across the app. The molecule box checks SMILES strings and lists as you type and says what is wrong, and you can enter the molecules of a job set as a list. Tables open a row with one click.
- The New job form offers the supported basis sets with a coverage check, lets you pick the jobs a new job waits for, and adds and connects a remote target in a dialog.
- A job set shows as one row of the Jobs list. Its page ranks the isomers by energy with a chart and a warning for a structure that is not a minimum, overlays their IR spectra, and compares them with a measured spectrum or peak list.
- The 3D editor opens inside the app from New job and the Structure tab, and a job that uses an edited structure keeps the editor's command log in its provenance.
- You can download a job or a whole job set for a paper as one ZIP with structures, summaries, results, spectra and one methods paragraph.
- Each job held for approval gives its own reason, and you can approve a whole submission in one step.
- The IR tab starts from one rule for the scale factor: the factor you saved, else the workbench's fitted factor for the job's engine image, else a published factor, else 1. The paper ZIP uses the same factor and names its source.
- `qcw` notices a running service whose code folder is gone or has changed, and offers to restart it.
- The command line has an interactive mode for people and a non-interactive mode for agents and scripts. `--actor`, `--no-input` or `--json` selects the non-interactive mode, and every command accepts `--actor` and `--no-input` before or after its name.
- A job that meets a CUDA error while the GPU starts up now stops before its calculation with the failure reason `gpu_unavailable` and the CUDA message.

### Fixes

- CPU frequency jobs could fail with `LinAlgError: Singular matrix` in PySCF 2.15.1's per-root Krylov fallback. The engine image now carries a patch for it, which the project reported upstream as pyscf/pyscf#3688 with the fix in pyscf/pyscf#3689. Before the patch, the ethylene ωB97X-3c CPU frequency job failed in 6 of 8 attempts, and with it the job completed in 4 of 4 (`docs/evidence/2026-11-28-pyscf-cphf-patch/`).
- The validation suite read some published GMTKN55 values wrongly from the result pages. It now takes each value from the GMTKN55 reference plus the page's deviation and checks every page's reference column.
- Jobs on Linux workstations over SSH could start twice. The helper took its start lock with `mkdir`, and the uutils coreutils of Ubuntu 26.04 let several simultaneous `mkdir` calls succeed. The helper now takes the lock with the shell's exclusive file creation.

### Upgrading

- The default engine image is now `qcw-engine:0.2.0`, so run `qcw engine build` once. Docker reuses most of the earlier build.
- Saved projects and records keep schema version 1. New fields were added, and one existing field changed: when a structure holds separate molecules without a shared 3D frame, `qcw.molecule.v1` and the API's prepared structure give `molecule` and `xyz` as null and list each molecule under `fragments`. Version 0.1.0 joined such molecules into one overlapping structure.

### How it was tested

- Continuous integration runs the host tests on Ubuntu 26.04, Windows Server 2025 and macOS 26, and the Slurm and SSH executors against a containerised Slurm 23.11 cluster.
- The engine tests on the 0.2.0 image: 220 passed on an RTX 3070 under WSL2, with one expected failure: the ethylene ωB97X-3c C–H stretch differs by 1.07 cm⁻¹ between the CPU and the GPU, an open validation finding.
- The first full validation run (1601 jobs on one RTX 3070) is published at https://quachem.org/docs/validation-results/, with its records in `docs/evidence/2026-11-28-validation-workstation/`. Its tolerances stay provisional until a chemist reviews them.

## 0.1.0 (early preview)

Quachem Workbench 0.1.0 is the first public release, an early preview published so that chemists can try the workbench and check its chemistry. [Release notes on GitHub](https://github.com/quachem/quachem-workbench/releases/tag/v0.1.0).

### What 0.1.0 does

- Takes a molecule from a SMILES string, a structure file (XYZ, MOL, SDF or PDB), a PubChem name or the 2D sketcher.
- Offers DFT and Hartree–Fock methods through PySCF and GPU4PySCF, each with plain-language notes on its caveats, and marks every default as provisional until a chemist reviews it.
- Runs optimisations, frequency calculations and single points on an NVIDIA GPU or the CPU, and shows progress while a job runs.
- Runs jobs on your own computer, on a workstation over SSH, or on a university cluster that uses Slurm. The workbench writes and submits the cluster's job script, shows the login prompts in its own window, and copies the files back and forth.
- Shows the predicted IR spectrum beside measured peaks, ranks isomers by energy, and writes a methods paragraph with references for a paper.
- Exports structures, summaries, full results and whole projects, and keeps every project in a folder of readable files on your own computer.
- Has a command line, `qcw`, with JSON output for scripts and agents.

### How it was tested

- Continuous integration runs the host tests on Ubuntu 24.04, Windows Server 2025 and macOS 15, and the Slurm and SSH executors against a containerised Slurm 23.11 cluster.
- The engine tests passed on an RTX 3070 under WSL2 and on an A100, where GPU and CPU energies agreed to 7.4e-12 hartree or better (6.1e-9 hartree for ωB97X-V). The records are in `docs/evidence/`.
- The full validation run against GMTKN55 and the NIST Shimanouchi tables was in progress at the release, and its results will be published on quachem.org when it finishes.

### Installing

- This release installs from source, with the steps at https://quachem.org/docs/getting-started/ and `git clone --branch v0.1.0`. Only the Windows steps had been followed by hand at the release. An installer is planned for a later release.
- If you built an engine image from an earlier development checkout, run `qcw engine build` once, because the default image is now `qcw-engine:0.1.0`. Docker reuses most of the earlier build.
