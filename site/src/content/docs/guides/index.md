---
title: Guides
description: Step-by-step guides for chemists using Quachem Workbench on their own computer or a university cluster, and pages for developers.
---

Quachem Workbench is simple, powerful computational chemistry, open source and free. These guides follow the workbench as it runs today, for bench chemists, students, teachers and computational researchers. Each one is a short list of steps with what the app shows after each.

Until version 0.1.0 ships, you install the workbench from its source code. An installer comes with the first release, and these guides will change to match it.

## For researchers

1. [Getting started from source](/guides/getting-started/): install the workbench and open it.
2. [Your first calculation](/guides/first-calculation/): optimise a molecule and read its result.
3. [Checking a structure by IR](/guides/check-a-structure-by-ir/): compare a predicted spectrum with your measured peaks.
4. [Ranking isomers by energy](/guides/rank-isomers/): compare the energies of several molecules in one table.
5. [Writing up results](/guides/writing-up-results/): copy the methods paragraph and export a project.
6. [Remote workstations and clusters](/guides/remote-targets/): run jobs over SSH and on Slurm.
7. [The command line and agents](/guides/command-line-and-agents/): script jobs with `qcw` and let an agent submit them.

## For developers

- [Architecture](/guides/developers/architecture/): how the service, engine and interface fit together.
- [Validation](/guides/developers/validation/): how the workbench is checked against published reference data.
- [Contributing](/guides/developers/contributing/): set up the repository and run the tests.

The screens in these guides come from the current development build, captured against the demo service, whose stand-in values the app labels on every result. The app is being renamed from its working name, qchem-workbench, to Quachem Workbench, so some screens and commands still show the working name.
