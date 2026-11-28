# Changelog

Each release has one entry, newest first, written from its GitHub release notes. The steps for a release are in [RELEASING.md](RELEASING.md).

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
