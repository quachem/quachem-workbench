<div align="center">

<img src="docs/branding/quacken.svg" alt="Quacken, the Quachem Workbench logo: a teal duck-kraken with a coral beak" width="180">

<p><a href="https://quachem.org">Website</a> · <a href="https://quachem.org/docs/">Docs</a> · <a href="docs/spec.md">Specification</a> · <a href="docs/decisions.md">Decisions</a> · <a href="RELEASING.md">Releasing</a> · <a href="https://github.com/quachem/quachem-website">Website source</a></p>

<p><a href="https://github.com/quachem/quachem-workbench/actions/workflows/host-tests.yml"><img src="https://github.com/quachem/quachem-workbench/actions/workflows/host-tests.yml/badge.svg?branch=main" alt="Host tests"></a> <a href="https://github.com/quachem/quachem-workbench/actions/workflows/slurm-cluster.yml"><img src="https://github.com/quachem/quachem-workbench/actions/workflows/slurm-cluster.yml/badge.svg?branch=main" alt="Slurm cluster tests"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/licence-Apache--2.0-0C7781" alt="Licence: Apache-2.0"></a> <a href="https://github.com/quachem/quachem-workbench/releases"><img src="https://img.shields.io/github/v/release/quachem/quachem-workbench?include_prereleases&label=release" alt="Latest release"></a></p>

</div>

# Quachem Workbench

Quachem Workbench is a simple, powerful computational chemistry application that is open source and free, built on PySCF and GPU4PySCF. You can draw or paste a molecule, choose a method, and run the calculation on your own computer or your university's supercomputer without writing a Slurm script.

## Who it is for

- **Chemists who are not computational specialists**, such as synthetic, organic, medicinal and physical chemists who want to optimise a molecule, compare isomer or conformer energies, or check a structure against a measured IR spectrum.
- **Researchers with cluster access** who want to run jobs on their university's Slurm cluster without writing batch scripts.
- **Students and instructors**, who can run real DFT calculations in a course without writing input files.
- **Anyone with unpublished compounds**, because jobs run on your computer, your lab's workstation or your cluster, and your structures and results stay on hardware you control.
- **People who work with AI agents**, because an agent can submit and read jobs through the command line, and a job above your limits waits for your approval.

## Why not ask your own AI assistant?

You can, and it will write a PySCF input or an sbatch script in seconds. Quachem Workbench handles what comes after that script:

- **Checked results.** The engine is validated against published reference data, and the [validation results](https://quachem.org/docs/validation-results/) are public, so a calculation starts from a setup that reproduces published numbers for the methods it offers.
- **Bugs found once, fixed for everyone.** The engine image carries tested patches for bugs the project found in Libxc and PySCF, which a script written from scratch meets again.
- **A record that outlasts the chat.** Every job keeps its settings, program versions and engine patches, writes a methods paragraph with references, and survives a dropped SSH connection.
- **Polite to your cluster.** One service polls the queue for all your jobs at a rate set for shared login nodes, so an assistant using the workbench never polls the scheduler itself.
- **Your assistant can drive it.** `qcw guide` tells an agent how to submit jobs and read results as JSON, and every job an agent submits is labelled as the agent's.

## Install and run

The workbench is an early preview. You install the app from its source code, and one command downloads the ready-built calculation engine for your computer, so you don't build the engine yourself. [Getting started](https://quachem.org/docs/getting-started/) has the full steps.

### What you need

- [Git](https://git-scm.com/), Python 3.12 or later with [uv](https://docs.astral.sh/uv/), and [Node.js](https://nodejs.org/) 24 or later.
- [Docker](https://www.docker.com/), which runs the engine. On Windows this is Docker Desktop with the WSL2 backend, and you run the commands below in Git Bash.
- An NVIDIA GPU on an Intel or AMD computer is optional. Without one, and on arm64 computers such as Apple silicon Macs, jobs run on the CPU.

You don't need a C compiler, because all compiled engine code runs inside the engine container.

### Install

```sh
git clone https://github.com/quachem/quachem-workbench.git
cd quachem-workbench
git checkout "$(git describe --tags --abbrev=0)"   # the latest release
uv sync --extra app                                  # the app and its Python packages
(cd web && npm ci && npm run build)                  # the browser interface
uv run qcw engine build                              # download the engine image
```

- `qcw engine build` downloads the engine image that the release publishes on the GitHub Container Registry (`ghcr.io/quachem/engine`): the gpu image on an Intel or AMD computer with an NVIDIA GPU, and the cpu image otherwise. It checks the image ID against the release record, and `uv run qcw engine info` shows the image and the GPU the engine can use.
- When a job needs the QM/MM or Materials add-ons, the workbench downloads the larger cpu-full or gpu-full image by itself.
- If your shell can't find `uv`, run each command as `python -m uv` instead.
- A checkout between releases has no published image, and `uv run qcw engine build --from-source` builds one, which takes about half an hour the first time.

### Run

- `uv run qcw start` starts the workbench and opens it in your browser, signed in. Leave the terminal open, and press Ctrl+C there to stop it. `uv run qcw open` reopens a closed tab.
- `uv run qcw start --demo` adds a `stub` target that returns labelled stand-in results without running a calculation, so you can learn the screens before the engine image is downloaded.
- Each GPU job uses at most a share of the GPU's memory, 6 GB on an 8 GB card by default, so the desktop stays usable. `uv run qcw targets set local --gpu-memory 4` changes the share (in GB).

### Use

- **In the browser:** on the New job form, draw, paste or look up a molecule, choose a calculation and a method, choose where it runs, and submit. The Jobs page shows the queue, and each result page has the energies, spectra, structure, a methods paragraph and the provenance. [Your first calculation](https://quachem.org/docs/first-calculation/) walks through one job.
- **From the command line:** `uv run qcw run examples/water-opt-freq.toml` submits the example job, waits for it and prints the results, and `--json` gives machine-readable output. `uv run qcw jobs list` and `uv run qcw jobs result JOB_ID` read jobs afterwards.
- **Your own PySCF script:** `uv run qcw run examples/script-single-point/job.toml` runs a short script as a job, and [Your own PySCF scripts](https://quachem.org/docs/script-jobs/) explains the format.
- **On a workstation or cluster:** `uv run qcw targets add-ssh` and `uv run qcw targets add-slurm` add a remote target, and docs/guides/remote-targets.md covers the setup. A cluster uses its own Python and PySCF modules and needs no container image; docs/guides/cluster-software.md explains how, with a section for cluster administrators.
- **For agents and scripts:** `uv run qcw guide` covers the workflows, JSON output, exit codes, approvals and actor labels.

### Platforms

The project has verified these steps on Windows 11 with Docker Desktop and an RTX 3070, and on an Apple silicon Mac with Docker Desktop, where a water calculation matched the same calculation on an x86-64 computer (docs/evidence/arm64-engine-manual-checks.md). Continuous integration runs the host tests on Windows and Linux, the project runs them on a Mac before each merge, and continuous integration builds the engine images and runs the engine tests that need no GPU on amd64 and arm64 Linux. Nobody has yet followed the steps by hand on Linux.

## What works today

- Molecule input from SMILES, structure files, PubChem names and a 2D sketcher, with a 3D editor that runs in the app and from `qcw edit`.
- Optimisations, harmonic frequencies, IR spectra compared with measured peaks, single points, and isomer ranking across a job set, for closed-shell organic molecules in the gas phase.
- UV-Vis spectra from TDDFT, TDA, TDHF or CIS, in the gas phase or an implicit solvent, compared with measured bands or a measured spectrum. These results are not yet validated against published reference data.
- 1H and 13C NMR chemical shifts from GIAO shieldings, against TMS computed at the same level, for one structure or for candidate structures with an RDKit conformer search, compared with your measured shifts on the job's NMR tab, the set page or the command line (`qcw jobs nmr-shifts`, `qcw sets nmr-submit`). These results are not yet validated against published reference data.
- Transition-state searches from a guess structure, checked for one imaginary frequency and followed along the reaction path (IRC) to both ends, relaxed scans of one or two coordinates, and reaction sets with barriers, rates and an energy diagram, in the app and from the command line (`qcw sets reaction-submit examples/ts-hcn-isomerisation.toml`). These results are not yet validated against published reference data, and open-shell transition states are not supported.
- Six methods (r2SCAN-3c, B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-3c, ωB97X-V and Hartree-Fock), with every chemistry default marked provisional until a chemist reviews it.
- Jobs on this computer's GPU or CPU, on Linux workstations over SSH, and on Slurm clusters with the cluster's own Python and PySCF modules as ordinary sbatch jobs, or with the engine image through Apptainer or Pyxis and enroot, with a queue, approvals and scheduled starts (docs/guides/cluster-software.md).
- Your own PySCF scripts as jobs, written in the New job form or named in a job file, on any target with no network and a read-only job folder, with reported values, output files and full provenance. Every script an agent submits waits for your approval unless you turn that off in the workbench window (docs/guides/script-jobs.md).
- QM/MM for proteins: prepare a protein from a PDB or mmCIF file (missing atoms, PROPKA protonation, hydrogens and a water layer), then compute a quantum region with DFT in the field of the Amber force field's charges, as a single point or an optimisation, with RCD or Z1 boundary charges. QM/MM is unvalidated (docs/guides/qmmm.md).
- Periodic DFT for crystals and slabs from CIF, POSCAR or the 3D editor: energies, band gaps, densities of states and band structures, relaxation of the atoms or the cell, an HSE06 or PBE0 band gap, polymorph comparison and adsorption energies. Periodic jobs run on the CPU for now: small crystals of soft elements such as silicon take minutes to hours, an oxide of up to about ten atoms should take a night or longer by the workbench's estimate, and larger oxides are not practical yet. Periodic DFT is unvalidated (docs/guides/crystals.md).
- Exports with a generated methods paragraph, and the provenance of every result.
- A finished calculation saved as the plain PySCF script that runs it again, to read, change or run as your own script job.
- A command line with an interactive mode for people and a non-interactive mode (`--actor`, `--no-input` or `--json`) for agents and scripts.

## Roadmap

- **Planned:** crystals on the GPU, so that oxides and larger cells become practical, and the validation of periodic DFT; validation of the UV-Vis spectra, the NMR validation tiers, then transition-state searches for reaction barriers, the validation of QM/MM against published results, selecting the quantum region in the 3D editor, plus an installer that needs no source checkout and a chemist's review of every default.
- **Later:** molecular dynamics, docking, other protein calculations and larger molecules, in an order that chemists' feedback will set.

The [roadmap](https://quachem.org/roadmap/) has the details and what has changed on the main branch since the latest release.

## Performance

The wall time and peak GPU memory of the UV-Vis step for molecules of 10, 21 and 34 atoms, on one RTX 3070 and on the CPU, in the gas phase and in ethanol, are in docs/evidence/2026-11-28-uv-vis-benchmark.

## Validation and chemistry review

The validation suite compares the workbench with the Psi4 test suite, published GMTKN55 results and reference values, and the NIST Shimanouchi and CCCBDB data. Its first full run, made on 27 and 28 November 2026 on one RTX 3070, is published in docs/evidence/2026-11-28-validation-workstation with its open findings. The UV-Vis tiers have run on the engines that preceded the current one, and docs/evidence/2026-11-28-uv-vis-validation gives the result of each and what still has to run. If you are a chemist, you can help by checking one or more chemistry defaults on the [chemistry review page](https://quachem.org/docs/chemistry-review/), and docs/chemist-review.md lists every check with its details.

## Development

docs/development.md gives the commands for the host, engine, validation, interface and Slurm cluster tests, the 3D editor, remote targets and the recorded test runs. docs/guides/remote-targets.md is the setup guide for workstations and clusters, and docs/walkthroughs/ follows a researcher's tasks through the app as it was in November 2026. The website at [quachem.org](https://quachem.org) is developed in [quachem/quachem-website](https://github.com/quachem/quachem-website).

## Licence

Quachem Workbench is licensed under the Apache License 2.0 (LICENSE). The engine image contains third-party software under its own licences, including a modified Libxc under the MPL-2.0, as NOTICE describes.
