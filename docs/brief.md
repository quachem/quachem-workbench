# Project brief

This brief records the starting idea for the workbench and the topics the specification must settle. It is input to `docs/spec.md`; once the project lead approves the specification, the specification supersedes this brief wherever the two differ.

## The idea

A researcher describes a molecule and a calculation in a few lines (or builds the molecule visually), the workbench runs it on an established open engine, and the workbench shows the results.

- **Engine:** the workbench builds on PySCF and GPU4PySCF, which already implement Hartree-Fock, DFT and MP2 and run on NVIDIA GPUs. The workbench orchestrates, validates and presents results, and it does not reimplement solvers.
- **Value added:** a short declarative input (molecule, method, basis, task), a molecule builder and 3D viewer, sensible defaults, job management, and readable results.
- **First version, deliberately small:** single-point energies, geometry optimisation, and vibrational frequencies for small molecules, with HF and common DFT functionals.
- **Validation:** the suite compares results against public reference data (for example NIST CCCBDB and the GMTKN55 benchmark sets) with stated tolerances, and the project publishes the comparison as a reproducible report.
- **Users:** computational chemists and researchers, starting with University of Alberta researchers. The project lead has a UAlberta Research Computing contact, and a later version could run jobs on university systems. That integration is out of scope until the core works.
- **Collaborator:** the project needs a chemist to judge defaults (methods, basis sets, convergence settings) and to review the validation. The project lead is looking for one.

## Why the project exists

The project lead wants a good, functional application that researchers actually use. The project is also public work that shows what the project lead can build.

The project earns its reputation through two things: researchers actually using it, and public evidence that its results are correct.

## Planning checklist

The project lead's workflow is a thorough back-and-forth on the specification, after which the agent builds from it. The specification in `docs/spec.md` covers these nine topics, with the project lead making the choices that are theirs:

1. Name, checked for clashes with existing scientific software and trademarks.
2. Target users and the three or four jobs they come to do, written as concrete examples.
3. Delivery: local desktop app, local web app, or hosted service, and how jobs reach a GPU (local CUDA, a remote machine, Slurm).
4. Architecture: components, interfaces, the job and result data model, storage, and how runs stay reproducible (engine version, inputs and settings recorded with every result).
5. The first version's exact scope, and what is deliberately left out.
6. The validation plan: datasets, molecules, quantities, tolerances, and how the report is produced.
7. Test strategy and the invariants the system guarantees.
8. Licence decisions, recorded in `docs/decisions.md` with sources.
9. Development environment, verified by running it, including whether the project lead's machine has an NVIDIA GPU that CUDA can use for GPU4PySCF.

Planning is complete when `docs/spec.md` covers all nine topics with the project lead's decisions recorded, open questions are listed with owners, and the project lead has approved it.
