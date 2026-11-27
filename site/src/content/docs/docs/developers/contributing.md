---
title: Contributing
description: Set up the repository, run the tests, and send a change.
---

Bug reports, chemistry reviews, documentation and code are all welcome. Report a problem with the [bug report form](https://github.com/esot321c/quachem-workbench/issues/new?template=bug-report.yml), and send a review of a chemistry default with the [chemistry review form](https://github.com/esot321c/quachem-workbench/issues/new?template=chemistry-review.yml), which the [chemistry review page](/docs/chemistry-review/) explains. For anything larger than a small fix, open an [issue](https://github.com/esot321c/quachem-workbench/issues) first, so that the change can be discussed before you write it.

## How the project works

- The [specification](https://github.com/esot321c/quachem-workbench/blob/main/docs/spec.md) describes what the workbench does and why.
- The [decision record](https://github.com/esot321c/quachem-workbench/blob/main/docs/decisions.md) records each significant decision with its reasons and sources, including the licence of every dependency. If your change adds a dependency, record its licence there.
- The project states a capability only after a test or a benchmark shows it, and names that test or benchmark. The evidence is kept in `docs/evidence`.
- Chemistry defaults (method, basis set, convergence settings) stay marked as provisional until a chemist collaborator reviews them, and each records its source.

## Set up

Follow [Getting started from source](/docs/getting-started/), then install the development tools and run the host tests:

```sh
uv sync --extra app
uv run pytest tests/unit tests/invariants
uv run ruff check .
```

## Test what you change

| Area | Command |
|---|---|
| Host tests | `uv run pytest tests/unit tests/invariants` |
| Engine tests, inside the container | `bash scripts/engine-tests.sh` |
| Interface unit tests | `npm test` in `web/app` |
| Browser tests against the mock API | `npm run e2e:mock` in `web/app` |
| Licence check of the web packages | `npm run check-licences` in `web` |
| Slurm and SSH executors | `bash scripts/slurm-test-cluster.sh up`, then `uv run pytest tests/slurm_cluster -m slurm_cluster` |
| Validation suite | `uv sync --extra validation`, then `uv run pytest tests/validation` |

Tests cover what you cannot check by looking, which means numerical results, data handling, job state and security. Name each test for one behaviour and its outcome. The invariants suite states each guarantee in plain English. Check page layout and wording by eye.

## This website

The website is in `site/`, built with Astro and Starlight. Run `npm ci` and `npm run dev` in `site/` to preview it, and `npm run build` followed by `npm run check-links` to check it as continuous integration does.
