---
title: Guides
description: Step-by-step guides for chemists using Quachem Workbench on their own computer or a university cluster, and pages for developers.
---

Quachem Workbench is a simple, powerful computational chemistry application that is open source and free. These guides are for bench chemists, students, teachers and computational researchers. Each guide is a short list of steps, with a description of what the app shows after each step.

## For researchers

1. [Getting started from source](/guides/getting-started/): install the workbench and open it.
2. [Your first calculation](/guides/first-calculation/): optimise a molecule and read its result.
3. [Checking a structure by IR](/guides/check-a-structure-by-ir/): compare a predicted spectrum with your measured peaks.
4. [Ranking isomers by energy](/guides/rank-isomers/): compare the energies of several molecules in one table.
5. [Writing up results](/guides/writing-up-results/): copy the methods paragraph and export a project.
6. [Remote workstations and clusters](/guides/remote-targets/): run jobs on a workstation over SSH or on a Slurm cluster.
7. [The command line and AI agents](/guides/command-line-and-agents/): script jobs with `qcw` and let an AI agent submit them.

## For developers

- [Architecture](/guides/developers/architecture/): how the service, engine and interface fit together.
- [Validation](/guides/developers/validation/): how the validation suite checks the workbench against published reference data.
- [Contributing](/guides/developers/contributing/): set up the repository and run the tests.

The screenshots in these guides were taken with the demo service, which fills in placeholder values without running a calculation, and the app labels every such result. The app is being renamed from its working name, qchem-workbench, to Quachem Workbench, so some screens and commands still show the working name.
