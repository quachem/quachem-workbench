---
title: Docs
description: Step-by-step guides for chemists who use Quachem Workbench on their own computer or a university cluster, and documentation for developers.
---

Quachem Workbench is a simple, powerful computational chemistry application that is open source and free. The docs contain step-by-step guides for bench chemists, students, teachers and computational researchers, and pages for developers who work on the code. Each guide is a short list of steps, with a description of what the app shows after each step.

## For researchers

1. [Getting started from source](/docs/getting-started/): install the workbench and open it.
2. [Your first calculation](/docs/first-calculation/): optimise a molecule and read its result.
3. [Checking a structure by IR](/docs/check-a-structure-by-ir/): compare a predicted spectrum with your measured peaks.
4. [Ranking isomers by energy](/docs/rank-isomers/): compare the energies of several molecules in one table.
5. [Writing up results](/docs/writing-up-results/): copy the methods paragraph and export a project.
6. [Remote workstations and clusters](/docs/remote-targets/): run jobs on a workstation over SSH or on a Slurm cluster.
7. [The command line and AI agents](/docs/command-line-and-agents/): script jobs with `qcw` and let an AI agent submit them.
8. [Check the chemistry](/docs/chemistry-review/): review the chemistry defaults and send the project your answers.

## For developers

- [Architecture](/docs/developers/architecture/): how the service, engine and interface fit together.
- [Validation](/docs/developers/validation/): how the validation suite checks the workbench against published reference data.
- [Contributing](/docs/developers/contributing/): set up the repository and run the tests.

The screenshots in these guides were taken with the demo service, which fills in placeholder values without running a calculation, and the app labels every such result. The app is being renamed from its working name, qchem-workbench, to Quachem Workbench, so some screens and commands still show the working name.
