# qchem-workbench

An open-source workbench for quantum chemistry on GPUs, built on PySCF and GPU4PySCF. `qchem-workbench` is a working name.

## Current phase: planning

The project is in planning. Before any planning or specification work, read [docs/brief.md](docs/brief.md), which holds the starting idea and the nine topics the specification must cover. Write the specification to `docs/spec.md` together with the project lead, and start code only after the project lead approves it.

## Hard constraints

- **Independent identity.** Describe the project as an open quantum-chemistry workbench in its own name, branding and interface. Mention commercial packages (Gaussian, GaussView, VASP and others) only for file-format interoperability. Validation compares against published reference data, with sources cited. The project never uses Gaussian or its output, because Gaussian's licence restricts competitors and their users.
- **Licences checked before code.** Confirm the licences of PySCF, GPU4PySCF, the chosen 3D viewer, and every other dependency from their repositories, then choose a compatible licence for this project. Record each finding and its source in `docs/decisions.md`.
- **Correctness claims need evidence.** State a capability only after a test or benchmark shows it, and say which.
- **Validation is a deliverable.** The validation suite and its published results matter as much as the application, and get the same care.
- **Chemistry defaults are provisional** until a chemist collaborator reviews them. Mark each default (method, basis set, convergence setting) as provisional and record its source.

## Development environment

The project lead works on Windows 11 with Git Bash, PowerShell and Docker. The host has no C compiler, so anything needing one (cgo, native Python extensions built from source) runs in Docker or WSL2. PySCF targets Linux and macOS, so it runs in WSL2 or a container. The README records the verified setup.

## Working agreements

- **Usefulness first.** The goal is a good, functional application that researchers actually use. Judge scope and design choices by what serves the researcher, and build features properly rather than deferring them as nice-to-haves.
- **Proportion.** Handle the failures a real deployment will meet, and list rare edge cases as documented limits unless the project lead chooses to handle them. Review rounds stop at diminishing returns: when a round finds only edge cases of edge cases, report and stop.
- **Constraints first.** Before designing storage, hosting or data handling, ask what rules the eventual deployment imposes (privacy, data retention, institutional policy). In the project lead's last project, a privacy rule nobody had stated led the host to keep only the interface and rewrite the backend.
- **Tests cover what looking cannot:** numerical results, data handling, job state, security. Name each test for one behaviour and its outcome, use visible fixtures with literal expected values, and keep an invariants suite whose test names state each guarantee in plain English. Page layout and wording are checked by eye.
- **Commits and pull requests** carry the project lead's identity only, with no co-author trailer and no "Generated with Claude Code" footer. Commit or push only when the project lead asks.
- **READMEs** keep each paragraph and list item on one line.
- **Reviews:** when the project lead asks for independent reviews, run them with different models in parallel, compare the results with your own judgement, and report before changing anything.
