---
title: Contributing
description: Set up the repository, run the tests, and send a change.
---

Bug reports, chemistry reviews, documentation and code are all welcome. Open an [issue](https://github.com/esot321c/quachem-workbench/issues) first for anything larger than a small fix, so the change can be discussed.

## How the project works

- The [specification](https://github.com/esot321c/quachem-workbench/blob/main/docs/spec.md) describes what the workbench does and why.
- The [decision record](https://github.com/esot321c/quachem-workbench/blob/main/docs/decisions.md) records each significant decision with its reasons and sources, including the licence of every dependency. A change that adds a dependency records its licence there.
- A capability is stated only after a test or a benchmark shows it, and the statement names which one. The evidence is kept in `docs/evidence`.
- Chemistry defaults (method, basis set, convergence settings) stay marked as provisional until a chemist collaborator reviews them, and each records its source.

## Set up

Follow [Getting started from source](/guides/getting-started/), then install the development tools and run the host tests:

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

Tests cover what looking cannot: numerical results, data handling, job state and security. Each test is named for one behaviour and its outcome, and the invariants suite states each guarantee in plain English. Page layout and wording are checked by eye.

## This website

The website is in `site/`, built with Astro and Starlight. Run `npm ci` and `npm run dev` in `site/` to preview it, and `npm run build` followed by `npm run check-links` to check it as continuous integration does.
