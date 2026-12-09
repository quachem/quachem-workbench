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

The workbench is an early preview that installs from source, and [Getting started](https://quachem.org/docs/getting-started/) gives the steps. It runs on Windows, Linux and Macs with an Intel or Apple silicon processor, with the engine in Docker, and the host needs no C compiler, because all engine work runs in the engine container. GPU jobs need an NVIDIA GPU on an x86-64 computer, and the verified GPU setup is Windows 11 with Git Bash, Docker Desktop (WSL2 backend) and an RTX 3070. On arm64 computers, such as Apple silicon Macs, jobs run on the CPU until GPU support for arm64 (NVIDIA GH200) is added. Continuous integration runs the host tests on Windows, macOS and Linux, and builds the engine images and runs the engine tests that need no GPU on amd64 and arm64 Linux runners (`.github/workflows/engine-image.yml`). A real job on an Apple silicon Mac is listed in docs/evidence/arm64-engine-manual-checks.md and has not run yet.

- Install the app with `uv sync --extra app`; if `uv` is not on the path, run each command as `python -m uv` instead.
- Get the engine image with `uv run qcw engine build`, which downloads the image that the release publishes on the GitHub Container Registry for this computer and checks its image ID against the release record: the gpu image on an x86-64 computer with an NVIDIA GPU, and the cpu image otherwise. When a job needs the QM/MM or Materials add-ons, the workbench downloads the cpu-full or gpu-full image by itself. A version without published images, such as a checkout between releases, builds the image with `uv run qcw engine build --from-source`, whose first gpu build compiles Libxc.
- Start the workbench with `uv run qcw start`, which runs the service in the terminal and opens the browser signed in. Ctrl+C stops it.
- Try the app without the engine with `uv run qcw start --demo`, whose `stub` target writes labelled stand-in results and runs no calculation.
- Run the example job from the command line with `uv run qcw run examples/water-opt-freq.toml`, and add `--json` for machine-readable output.
- Agents and scripts start with `uv run qcw guide`, which covers the workflows, JSON output, exit codes, approvals and actor labels.

## What works today

- Molecule input from SMILES, structure files, PubChem names and a 2D sketcher, with a 3D editor that runs in the app and from `qcw edit`.
- Optimisations, harmonic frequencies, IR spectra compared with measured peaks, single points, and isomer ranking across a job set, for closed-shell organic molecules in the gas phase.
- UV-Vis spectra from TDDFT, TDA, TDHF or CIS, in the gas phase or an implicit solvent, compared with measured bands or a measured spectrum. These results are not yet validated against published reference data.
- Six methods (r2SCAN-3c, B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-3c, ωB97X-V and Hartree-Fock), with every chemistry default marked provisional until a chemist reviews it.
- Jobs on this computer's GPU or CPU, on Linux workstations over SSH, and on Slurm clusters with Apptainer, or with Pyxis and enroot, with a queue, approvals and scheduled starts.
- Your own PySCF scripts as jobs, written in the New job form or named in a job file, on any target with no network and a read-only job folder, with reported values, output files and full provenance. Every script an agent submits waits for your approval unless you turn that off in the workbench window (docs/guides/script-jobs.md).
- Exports with a generated methods paragraph, and the provenance of every result.
- A command line with an interactive mode for people and a non-interactive mode (`--actor`, `--no-input` or `--json`) for agents and scripts.

## Roadmap

- **Planned:** validation of the UV-Vis spectra, saving a job as a PySCF script, then NMR chemical shifts, then transition-state searches for reaction barriers, QM/MM for enzyme active sites and bound ligands, plus an installer that needs no source checkout and a chemist's review of every default.
- **Later:** molecular dynamics, docking, other protein calculations and larger molecules, in an order that chemists' feedback will set.

The [roadmap](https://quachem.org/roadmap/) has the details and what has changed on the main branch since the latest release.

## Validation and chemistry review

The validation suite compares the workbench with the Psi4 test suite, published GMTKN55 results and reference values, and the NIST Shimanouchi and CCCBDB data. Its first full run, made on 27 and 28 November 2026 on one RTX 3070, is published in docs/evidence/2026-11-28-validation-workstation with its open findings. If you are a chemist, you can help by checking one or more chemistry defaults on the [chemistry review page](https://quachem.org/docs/chemistry-review/), and docs/chemist-review.md lists every check with its details.

## Development

docs/development.md gives the commands for the host, engine, validation, interface and Slurm cluster tests, the 3D editor, remote targets and the recorded test runs. docs/guides/remote-targets.md is the setup guide for workstations and clusters, and docs/walkthroughs/ follows a researcher's tasks through the app as it was in November 2026. The website at [quachem.org](https://quachem.org) is developed in [quachem/quachem-website](https://github.com/quachem/quachem-website).

## Licence

Quachem Workbench is licensed under the Apache License 2.0 (LICENSE). The engine image contains third-party software under its own licences, including a modified Libxc under the MPL-2.0, as NOTICE describes.
