<div align="center">

<img src="https://raw.githubusercontent.com/quachem/quachem-workbench/main/docs/branding/quacken.svg" alt="Quacken, the Quachem Workbench logo: a teal duck-kraken with a coral beak" width="180">

<p><a href="https://quachem.org">Website</a> · <a href="https://quachem.org/docs/">Docs</a> · <a href="https://github.com/quachem/quachem-workbench/blob/main/docs/spec.md">Specification</a> · <a href="https://github.com/quachem/quachem-workbench/blob/main/docs/decisions.md">Decisions</a> · <a href="https://github.com/quachem/quachem-workbench/blob/main/RELEASING.md">Releasing</a> · <a href="https://github.com/quachem/quachem-website">Website source</a></p>

<p><a href="https://github.com/quachem/quachem-workbench/actions/workflows/host-tests.yml"><img src="https://github.com/quachem/quachem-workbench/actions/workflows/host-tests.yml/badge.svg?branch=main" alt="Host tests"></a> <a href="https://github.com/quachem/quachem-workbench/actions/workflows/slurm-cluster.yml"><img src="https://github.com/quachem/quachem-workbench/actions/workflows/slurm-cluster.yml/badge.svg?branch=main" alt="Slurm cluster tests"></a> <a href="https://github.com/quachem/quachem-workbench/blob/main/LICENSE"><img src="https://img.shields.io/badge/licence-Apache--2.0-0C7781" alt="Licence: Apache-2.0"></a> <a href="https://github.com/quachem/quachem-workbench/releases"><img src="https://img.shields.io/github/v/release/quachem/quachem-workbench?include_prereleases&label=release" alt="Latest release"></a></p>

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

The workbench is an early preview. You install the app with one command, and a second one downloads the ready-built calculation engine for your computer. [Getting started](https://quachem.org/docs/getting-started/) has the full steps.

### What you need

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs the app and, if you need it, Python.
- [Docker](https://www.docker.com/), which runs the engine for jobs on your own computer. On Windows this is Docker Desktop with the WSL2 backend.
- An NVIDIA GPU on an Intel or AMD computer is optional. Without one, and on arm64 computers such as Apple silicon Macs, jobs run on the CPU.

You don't need a C compiler, because all compiled engine code runs inside the engine container.

### Install

```sh
uv tool install quachem      # the app
qcw engine build             # download the engine image
```

- If your shell can't find `qcw`, run `uv tool update-shell` and open a new terminal.
- `qcw engine build` downloads the engine image that the release publishes on the GitHub Container Registry (`ghcr.io/quachem/engine`): the gpu image on an Intel or AMD computer with an NVIDIA GPU, and the cpu image otherwise. It checks the image ID against the release record, and `qcw engine info` shows the image and the GPU the engine can use.
- When a job needs the QM/MM or Materials add-ons, the workbench downloads the larger cpu-full or gpu-full image by itself.
- `uv tool upgrade quachem` installs a newer release, and the [release notes](https://github.com/quachem/quachem-workbench/releases) say when to run `qcw engine build` again.
- To run the workbench from its source code, follow [docs/development.md](https://github.com/quachem/quachem-workbench/blob/main/docs/development.md).

### Run

- `qcw start` starts the workbench and opens it in your browser, signed in. Leave the terminal open, and press Ctrl+C there to stop it. `qcw open` reopens a closed tab.
- `qcw start --demo` adds a `stub` target that returns labelled stand-in results without running a calculation, so you can learn the screens before the engine image is downloaded.
- Each GPU job uses at most a share of the GPU's memory, 6 GB on an 8 GB card by default, so the desktop stays usable. `qcw targets set local --gpu-memory 4` changes the share (in GB).

### Use

- **In the browser:** on the New job form, draw, paste or look up a molecule, choose a calculation and a method, choose where it runs, and submit. The Jobs page shows the queue, and each result page has the energies, spectra, structure, a methods paragraph and the provenance. [Your first calculation](https://quachem.org/docs/first-calculation/) walks through one job.
- **From the command line:** download [water-opt-freq.toml](https://github.com/quachem/quachem-workbench/blob/main/examples/water-opt-freq.toml), and `qcw run water-opt-freq.toml` submits the job, waits for it and prints the results, and `--json` gives machine-readable output. `qcw jobs list` and `qcw jobs result JOB_ID` read jobs afterwards.
- **Your own PySCF script:** `qcw run job.toml` runs a script that a job file names, and [Your own PySCF scripts](https://quachem.org/docs/script-jobs/) explains the format.
- **On a workstation or cluster:** `qcw targets discover start` sets up a Slurm cluster from its address, `qcw targets add-ssh` and `qcw targets add-slurm` add a remote target with settings you give, and docs/guides/remote-targets.md covers the setup. A cluster uses its own Python and PySCF modules and needs no container image; docs/guides/cluster-software.md explains how, with a section for cluster administrators. docs/guides/open-ondemand.md covers clusters that you reach through an Open OnDemand website.
- **For agents and scripts:** `qcw guide` covers the workflows, JSON output, exit codes, approvals and actor labels.

### Platforms

The project has verified these steps on Windows 11 with Docker Desktop and an RTX 3070, and on an Apple silicon Mac with Docker Desktop, where a water calculation matched the same calculation on an x86-64 computer (docs/evidence/arm64-engine-manual-checks.md). Continuous integration runs the host tests on Windows and Linux, the project runs them on a Mac before each merge, and continuous integration builds the engine images and runs the engine tests that need no GPU on amd64 and arm64 Linux. Nobody has yet followed the steps by hand on Linux.

## What works today

- Molecule input from SMILES, structure files, PubChem names and a 2D sketcher, with a 3D editor that runs in the app and from `qcw edit`.
- Optimisations, harmonic frequencies, IR spectra compared with measured peaks, single points, and isomer ranking across a job set, for closed-shell organic molecules in the gas phase.
- UV-Vis spectra from TDDFT, TDA, TDHF or CIS, in the gas phase or an implicit solvent, compared with measured bands or a measured spectrum. Full TDDFT is validated against published reference data (docs/evidence/2026-12-31-uv-vis-validation).
- 1H and 13C NMR chemical shifts from GIAO shieldings, against TMS computed at the same level, for one structure or for candidate structures with an RDKit conformer search, compared with your measured shifts on the job's NMR tab, the set page or the command line (`qcw jobs nmr-shifts`, `qcw sets nmr-submit`). At four levels the shieldings are converted with a line fitted to the measured shifts of the DELTA50 set (leave-one-out RMSD 0.12 to 0.14 ppm for 1H and 1.8 to 2.1 ppm for 13C, on the molecules it was fitted to); elsewhere they are taken against TMS, which was 5 to 9 ppm off on average for 13C (docs/evidence/2026-12-24-nmr-delta50). NMR shifts are not yet validated on an independent set.
- Transition-state searches from a guess structure, checked for one imaginary frequency and followed along the reaction path (IRC) to both ends, relaxed scans of one or two coordinates, and reaction sets with barriers, rates and an energy diagram, in the app and from the command line (`qcw sets reaction-submit examples/ts-hcn-isomerisation.toml`, or `qcw sets reaction-create` for jobs that have finished). These results are not yet validated against published reference data, and open-shell transition states are not supported.
- Six methods (r2SCAN-3c, B3LYP-D3(BJ), PBE0-D3(BJ), ωB97X-3c, ωB97X-V and Hartree-Fock), with every chemistry default marked provisional until a chemist reviews it.
- Jobs on this computer's GPU or CPU, on Linux workstations over SSH, and on Slurm clusters with the cluster's own Python and PySCF modules as ordinary sbatch jobs, or with the engine image through Apptainer or Pyxis and enroot, with a queue, approvals and scheduled starts (docs/guides/cluster-software.md).
- Your own PySCF scripts as jobs, written in the New job form or named in a job file, on any target with no network and a read-only job folder, with reported values, output files and full provenance. Every script an agent submits waits for your approval unless you turn that off in the workbench window (docs/guides/script-jobs.md).
- QM/MM for proteins: prepare a protein from a PDB or mmCIF file (missing atoms, PROPKA protonation, hydrogens and a water layer), then compute a quantum region with DFT in the field of the Amber force field's charges, as a single point or an optimisation, with RCD or Z1 boundary charges. QM/MM is unvalidated (docs/guides/qmmm.md).
- Periodic DFT for crystals and slabs from CIF, POSCAR or the 3D editor: energies, band gaps, densities of states and band structures, relaxation of the atoms or the cell, an HSE06 or PBE0 band gap, polymorph comparison, adsorption energies, and an equation of state with its bulk modulus. Crystals with helium, neon or any metal except lithium, magnesium, aluminium and zinc run on the CPU for now, and the others can use a GPU. On the CPU, small crystals of soft elements such as silicon take minutes to hours, a single point of an oxide of up to about ten atoms takes several hours on 8 threads by the app's estimate, and larger oxides are not practical yet. Periodic DFT is unvalidated (docs/guides/crystals.md).
- Exports with a generated methods paragraph, and the provenance of every result.
- A finished calculation saved as the plain PySCF script that runs it again, to read, change or run as your own script job.
- A command line with an interactive mode for people and a non-interactive mode (`--actor`, `--no-input` or `--json`) for agents and scripts.

## Roadmap

- **Planned:** published validation of NMR shifts, transition states, QM/MM and periodic DFT, crystals with more metals on the GPU, and a chemist's review of every default.
- **Planned for crystals, after their validation:** equations of state and elastic constants, spin, DFT+U, charged cells, phonons, a dipole correction for slabs, and spin-orbit coupling, in that order.
- **Later:** molecular dynamics, docking, other protein calculations and larger molecules, in an order that chemists' feedback will set.

The [roadmap](https://quachem.org/roadmap/) has the details and what has changed on the main branch since the latest release.

## Performance

The wall time and peak GPU memory of the UV-Vis step for molecules of 10, 21 and 34 atoms, on one RTX 3070 and on the CPU, in the gas phase and in ethanol, are in docs/evidence/2026-11-28-uv-vis-benchmark.

## Validation and chemistry review

The validation suite compares the workbench with the Psi4 test suite, published GMTKN55 results and reference values, and the NIST Shimanouchi and CCCBDB data. Its first full run, made on 27 and 28 November 2026 on one RTX 3070, is published in docs/evidence/2026-11-28-validation-workstation with its open findings. UV-Vis spectra are compared with published TDDFT values, best theoretical estimates and measured dye spectra in docs/evidence/2026-12-31-uv-vis-validation. If you are a chemist, you can help by checking one or more chemistry defaults on the [chemistry review page](https://quachem.org/docs/chemistry-review/), and docs/chemist-review.md lists every check with its details.

## Development

docs/development.md gives the commands for the host, engine, validation, interface and Slurm cluster tests, the 3D editor, remote targets and the recorded test runs. docs/guides/remote-targets.md is the setup guide for workstations and clusters, and docs/walkthroughs/ follows a researcher's tasks through the app as it was in November 2026. The website at [quachem.org](https://quachem.org) is developed in [quachem/quachem-website](https://github.com/quachem/quachem-website).

## Licence

Quachem Workbench is licensed under the Apache License 2.0 (LICENSE). The engine image contains third-party software under its own licences, including a modified Libxc under the MPL-2.0, as NOTICE describes.
