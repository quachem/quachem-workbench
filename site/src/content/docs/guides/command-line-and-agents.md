---
title: The command line and agents
description: Run batches with qcw, read results as JSON, and let an agent submit jobs that you approve.
---

Everything the interface does is also available from the `qcw` command line, which talks to the same workbench service. Scripts and agents use it with `--json`.

## Run one job and wait

```sh
uv run qcw run examples/water-opt-freq.toml
```

The command starts the service if it is not running, submits the job and waits for the result. Add `--json` to print the result as one JSON document.

## Write an input file

An input file is TOML. Each `[[molecule]]` block is one job, and the jobs of one file form a job set:

```toml
[calculation]
task = "single-point"

[[molecule]]
name = "methanol"
smiles = "CO"

[[molecule]]
name = "formaldehyde"
smiles = "C=O"
```

A file that names no method uses the default, r2SCAN-3c (provisional). `uv run qcw methods` lists the methods and their defaults with sources.

## Submit a batch and follow it

1. Submit without waiting:

   ```sh
   uv run qcw submit batch.toml --project "First steps" --set-name "single points" --json
   ```

   `--start-at 2026-12-01T20:00` delays the start, for example to run overnight.

2. List the jobs: `uv run qcw jobs list --project "First steps"`.
3. Wait for them: `uv run qcw jobs wait <job id> <job id>`.
4. Read a result: `uv run qcw jobs result <job id>`, or with `--json`.
5. Show the set: `uv run qcw sets show <set id>`.

## Exit codes

Scripts can act on the exit code: 0 success, 1 internal error, 2 input or usage error, 3 a job failed, 4 engine unavailable, 5 service unavailable, 6 timed out, 7 disk full, 8 settings file or keyring, 130 interrupted. With `--json`, an error prints a `qcw.error.v1` document. `uv run qcw schemas` lists every published schema.

## Agents

1. Have the agent read the guide written for it: `uv run qcw guide`.
2. Give its jobs an actor label with `QCW_ACTOR=my-agent` or `--actor`. The label is saved with every job it submits.
3. Set approval limits on the **Approvals** page, such as the most atoms in one molecule. Jobs above a limit wait there until you approve them in the browser. The command line cannot approve jobs or change the limits.

A cloud-hosted agent sends the molecules and results it reads to its model provider. For unpublished or restricted work, use an agent that runs a local model.

## Edit a structure from the command line

```sh
uv run qcw edit run methanol.xyz -c "distance 2, 6, 0.97" -c "pointgroup" --out methanol-edited.xyz
```

`uv run qcw edit commands` lists the 3D editor's commands, which work here as they do in the browser.
