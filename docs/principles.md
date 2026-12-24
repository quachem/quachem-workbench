# Project principles

These rules govern how Quachem Workbench is built and what it claims. Every contributor, person or AI coding assistant, follows them, and a change that breaks one is not merged.

## Claims and evidence

- **Correctness claims need evidence.** The project states a capability only after a test or benchmark shows it, and the statement names that test or benchmark. The evidence is kept in `docs/evidence/` and the decision record.
- **Validation does not gate a feature.** A feature ships when it works. Until a published validation report compares a capability with reference data, the workbench shows the note "<Feature> is unvalidated. Please check your work." wherever a researcher uses it: on the New job form, the approval screen and the job page, among the result's warnings and on the command line. Each feature gets its entry in the validation pipeline when it ships, naming its reference data, its tier and its status (queued, running or done), and [validation-status.md](validation-status.md) lists every entry. Calling a capability validated still needs that evidence.
- **Validation is a deliverable.** The validation suite and its published results matter as much as the application and get the same care. Validation compares the workbench's results with published reference data and cites the source of each reference value.
- **Chemistry defaults are provisional** until a chemist collaborator reviews them. Each default (method, basis set, grid, convergence setting) is marked as provisional and records its source, and `docs/chemist-review.md` lists them all for review.

## Dependencies and identity

- **Licences are checked before code.** The licence of every dependency is confirmed from its own repository before the project uses it, and each finding is recorded with its source in `docs/decisions.md`.
- **Independent identity.** The project describes itself in its own name, branding and interface. It mentions commercial chemistry packages only where file formats need it, such as when it reads files that researchers bring from other programs. The project never runs Gaussian, because Gaussian's licence restricts competitors and their users. Published results are reference data whatever program produced them, so the project uses published numbers and geometries computed with Gaussian or any other program and cites each to its source.

## Tests

- **Tests cover what looking cannot:** numerical results, data handling, job state and security. Page layout and wording are checked by eye.
- Each test is named for one behaviour and its outcome, and uses visible fixtures with literal expected values.
- The invariants suite (`tests/invariants/`) names each guarantee in plain English, for example that the workbench never polls a cluster more often than every two minutes.

## Scope and proportion

- **Usefulness first.** The project judges scope and design by what serves a researcher, and builds a feature properly or not at all.
- **Proportion.** The workbench handles the failures a real deployment meets. Rare edge cases are listed as documented limits in the decision record.
- **Constraints first.** Before the project designs storage, hosting or data handling, it asks what rules the deployment imposes, such as privacy, data retention and institutional policy.

## How the code is written

The developer directs the work, writes the specification and uses the app by hand. An AI coding assistant writes most of the code to written plans in `docs/superpowers/plans/`, and a separate AI review checks each group of changes against its plan before it is merged. The website's [How Quachem is built](https://quachem.org/docs/how-it-is-built/) page describes this for researchers.
