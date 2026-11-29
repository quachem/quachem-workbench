<div align="center">

<img src="docs/branding/quacken.svg" alt="Quacken, the Quachem Workbench logo: a teal duck-kraken with a coral beak" width="180">

<h1>Quachem Workbench</h1>

<p>Quachem Workbench is a simple, powerful computational chemistry application that is open source and free.<br>You can draw or paste a molecule, choose a method, and run the calculation on your own computer or your university's supercomputer without writing a Slurm script.</p>

<p><a href="https://quachem.org">Website</a> · <a href="https://quachem.org/docs/">Docs</a> · <a href="docs/spec.md">Specification</a> · <a href="docs/decisions.md">Decisions</a> · <a href="RELEASING.md">Releasing</a> · <a href="https://github.com/quachem/quachem-website">Website source</a></p>

<p><a href="https://github.com/quachem/quachem-workbench/actions/workflows/host-tests.yml"><img src="https://github.com/quachem/quachem-workbench/actions/workflows/host-tests.yml/badge.svg?branch=main" alt="Host tests"></a> <a href="https://github.com/quachem/quachem-workbench/actions/workflows/slurm-cluster.yml"><img src="https://github.com/quachem/quachem-workbench/actions/workflows/slurm-cluster.yml/badge.svg?branch=main" alt="Slurm cluster tests"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/licence-Apache--2.0-0C7781" alt="Licence: Apache-2.0"></a> <a href="https://quachem.org/roadmap/"><img src="https://img.shields.io/badge/status-0.1.0%20early%20preview-F97760" alt="Status: 0.1.0 early preview"></a></p>

</div>

Quachem Workbench is an open quantum-chemistry workbench for GPUs. It is built on PySCF and GPU4PySCF, and its command-line tool is `qcw`. Version 0.1.0 is an early preview for chemists to try and check, and you install it from source as [Getting started](https://quachem.org/docs/getting-started/) describes. The [roadmap](https://quachem.org/roadmap/) lists what works today and what is planned, and chemists can check the defaults on the [chemistry review page](https://quachem.org/docs/chemistry-review/). The approved specification is docs/spec.md, and the first full validation run, made on 27 and 28 November 2026 on one RTX 3070, is published in docs/evidence/2026-11-28-validation-workstation.

## Development setup

The setup below is verified on Windows 11 with Git Bash, Docker Desktop (WSL2 backend) and an NVIDIA GPU. The host needs no C compiler, because all engine work runs in the engine container.

- The commands below call `uv`. When `uv` was installed with `python -m pip install uv` and its Scripts folder is not on the path, `uv` is not found; run each command as `python -m uv` instead, for example `python -m uv sync --extra app` and `python -m uv run qcw start`.
- Install the app and its development tools with `uv sync --extra app`. `.python-version` pins Python 3.12, the oldest version the project supports and the one continuous integration uses, so local runs match it.
- Run the host tests with `uv run pytest tests/unit tests/invariants`.
- Build the engine image with `uv run qcw engine build`.
- The engine image builds its own Libxc: Libxc 7.1.2 with gpu4pyscf's prune patch and the workbench's host-memory patch (`container/engine/patches/`), so GPU jobs under WSL2 run without synchronous kernel launches (docs/decisions.md, "The engine image builds Libxc with the host-memory patch").
- The first engine build compiles Libxc for five CUDA architectures and takes about half an hour; later builds reuse the cached stage.
- `uv run qcw engine info` shows the GPU, the launch mode and the patches the image records. On a machine that runs the engine image directly (a cloud GPU host, for example), `docker run --rm --gpus all <image> engine-info` prints the same GPU fields as one JSON document, because the image holds the runner and not the command line.
- Run the engine tests inside the container with `bash scripts/engine-tests.sh`.
- Run the Docker integration test against the production image with `QCW_DOCKER_TESTS=1 uv run pytest tests/docker -v`.
- Run the example with `uv run qcw run examples/water-opt-freq.toml`; it starts the workbench service when it is not running, submits the job through it and waits.
- Print the result as JSON with `uv run qcw run examples/water-opt-freq.toml --json`, which writes the `qcw.run.v1` schema, and list every published schema with `uv run qcw schemas`.
- Submit without waiting with `uv run qcw submit examples/water-opt-freq.toml --start-at 2026-11-24T20:00`, and follow the jobs with `uv run qcw jobs list` and `uv run qcw jobs wait <job id>`.
- Start the workbench with `uv run qcw start`. It runs the service in this terminal, opens the browser signed in and prints a line for each job and target event; `--no-browser` skips the browser. Ctrl+C stops the service. When jobs are queued, scheduled or running, the first Ctrl+C explains what a stop does to them (jobs running in containers continue, jobs on the demonstration target end, and queued and scheduled jobs wait for the next start), and a second Ctrl+C within 5 seconds stops the service. If a service already runs, `qcw start` follows it, and Ctrl+C stops only the following. If that service runs code from another folder (another install, or a deleted worktree), `qcw start` says so and says what a stop would do to the pending jobs; in interactive mode it asks whether to restart the service, and in non-interactive mode, or in Git Bash's default terminal (mintty), which Python does not see as a console, it prints `qcw service restart` and `qcw start --restart-if-stale` and carries on. `--restart-if-stale` restarts it without asking. `qcw start` does not notice a service from the same folder whose code changed after it started (after `git pull` or a branch switch), so restart that service with `qcw service restart`.
- Try the app without the engine with `uv run qcw start --demo`, then run `uv run qcw run examples/water-opt-freq.toml --target stub` in another terminal; the job gets labelled stand-in results, no calculation is run, and its activity lines appear in the first terminal.
- Run the service in the background instead with `uv run qcw service start`, which agents and scripts use, make it start at login with `uv run qcw service install` (or at boot, with administrator rights, with `--at-boot`), and check it with `uv run qcw service status`.
- Open the workbench window, where jobs above the approval limits are approved, with `uv run qcw open`; when the service is not running, it starts it in the background first and prints one line saying so.
- Agents and scripts start with `uv run qcw guide`, which covers the workflows, `--json`, exit codes, approvals, actor labels and data handling.
- The command line has an interactive mode for people and a non-interactive mode for agents and scripts, with the same commands, options and JSON. A command runs non-interactively, and never asks a question, when an actor label is set (`QCW_ACTOR` or `--actor`), when `--no-input` is given or `QCW_NO_INPUT=1` is set, when the output is `--json`, or when standard input or standard output is not an interactive console. It then uses the safe default or stops with an error that names the option to pass. Every command accepts `--actor` and `--no-input`, before or after the command's name. Otherwise a person is at a console, and a command may ask before a consequential action.
- The checks of autostart, sleep prevention and notifications by hand are in docs/evidence/plan-2b-manual-checks.md.
- Install the validation suite's extra with `uv sync --extra app --extra validation`, and run its tests with `uv run pytest tests/validation`.
- Download and verify the reference data for a validation profile with `uv run python -m qchem_workbench.validation fetch --profile workstation`; the files are kept in `validation-cache/`, which git ignores, and docs/decisions.md records their sources and terms.
- Run a validation profile with `uv run python -m qchem_workbench.validation run --profile smoke`. The command starts a workbench service of its own (a data folder inside `validation-runs/`, with the pinned engine image and desktop notifications set through `qcw settings set`), runs every job through it, stops it at the end, and resumes where it stopped when run again; `--retry-failed` also runs again the jobs saved as failed. Publish the report with `uv run python -m qchem_workbench.validation report --results validation-runs/results-smoke.json`. Results written before 2026-11-28 scored tier A1 against the results pages' "Ref." column, and the report command lists them as an error; `--rescore-a1` scores tier A1 again from the results' reaction energies and the reference files in `validation-cache/`.
- The validation `run` and `report` commands exit 0 when no section failed with an error, and 3 when a tier, method, subset, job or comparison row failed with an error; results outside a tolerance and structures that are not minima are findings in the report and leave the exit code at 0. Exit code 1 means `check-shimanouchi` found transcription problems or the suite hit an internal error, 2 means a known input, checksum or download problem, and 4 means the engine image is unavailable. The `report --scale-factors` option writes the app's fitted scale factors only from a workstation or full run in which no section failed with an error.
- Regenerate the basis-set coverage file after any change to the engine pins with `bash scripts/basis-coverage.sh`.
- Continuous integration runs the host tests and lint on Windows, macOS and Linux for every push and pull request (`.github/workflows/host-tests.yml`), and the Slurm and SSH workstation executors' tests against the containerised Slurm cluster on Linux for pushes to main and pull requests (`.github/workflows/slurm-cluster.yml`).
- Install the web tools with npm install in web/ (Node 24 or later).
- Run the interface against the mock API with npm run dev in web/app and open http://localhost:5173/.
- Build the interface with npm run build in web/ (it runs the licence check, which accepts exactly one reviewed LGPL-style component, the InChI library inside the 2D sketcher, and writes the third-party licence list); the service serves the built bundle at its own address, and `qcw open` signs the browser in to it.
- Run the interface tests with npm test in web/app and the licence check with npm run check-licences in web/.
- Run the browser tests with npm run e2e in web/app: npm run e2e:mock runs the demonstration path against the mock API, and npm run e2e:service runs it, and the 2D sketcher tests, against a real service started with `qcw service start --demo` on a temporary data folder (build the bundle first). The service and its folders are removed after the run, also when a test fails.
- Run the interface against a running service with VITE_QCW_API=real npm run dev in web/app, after node scripts/dev-sign-in.mjs prints the sign-in link.

The website and docs at quachem.org are developed in their own repository, [quachem/quachem-website](https://github.com/quachem/quachem-website), whose README gives the commands and the Cloudflare Pages settings. Its build downloads docs/chemist-review.md from this repository at a pinned commit or tag to write the [chemistry review page](https://quachem.org/docs/chemistry-review/), so after you change the packet, update the website's `PACKET_REF` to publish the change.

The recorded test runs and the engine image IDs are in docs/evidence/plan-1-test-run.md, docs/evidence/plan-2a-test-run.md and docs/evidence/plan-2b-test-run.md, and the first full validation run is in docs/evidence/2026-11-28-validation-workstation.

## The 3D molecule editor

The editor's command language is the Python package `qchem_workbench.editor`, which the workbench service runs for the browser editor and for `qcw edit`. Run its tests with `python -m uv run --extra app pytest tests/unit/editor`, and edit a structure file from the command line with `qcw edit run water.xyz -c "distance 1, 2, 0.96" --out edited.xyz`.

The editor's chemistry commands run on the service with RDKit and the runner's symmetry search: `clean` (MMFF94, or UFF), `addh`, `validate`, `pointgroup`, `symmetrize` and `replicate`, alongside `fragment` and `scene`. The status line shows RDKit's chemistry checks after every command, and `qcw edit commands` lists every command.

The browser editor is the npm workspace package in `web/editor`. To try it, run `npm install` in `web`, then `npm run demo` in `web/editor`, which starts a service on a data folder of its own and the development server, and opens a signed-in Chromium window on ethanol. Closing the window, or Ctrl+C in the terminal, stops both and deletes the data folder.

In `web/editor`, `npm run typecheck`, `npm test` and `npm run e2e` run the type check, the unit tests and the browser test, and `npm run build` builds the editor and checks its bundle. `npm run check-licences` in `web` runs the licence check.

## Remote targets

- The workbench can also run jobs on a Linux workstation reached over SSH (Docker or Apptainer) and on a Slurm cluster reached over SSH (Apptainer), with one SSH connection per target that you open and approve yourself.
- Add a workstation with `uv run qcw targets add-ssh ws --host ws.example.org --user alex --root /home/alex/qcw --runtime docker --image qcw-engine:0.1.0`, and a cluster with `uv run qcw targets add-slurm hpc --host hpc.example.org --user clg_x --root /home/clg_x/scratch/qcw --partition compute --module apptainer/1.4.5`.
- Log in with `uv run qcw targets connect <target> --wait 300`; the host-key, password, Duo and device-code sign-in prompts appear in the workbench window, above whichever screen is open, and the targets screen shows each target's connection.
- Put the engine image on a target with `uv run qcw targets image build <target>`, and follow a target with `uv run qcw targets show <target>`.
- The setup guide for workstations and clusters is docs/guides/remote-targets.md.
- The guide to an Alliance automation node, with the support request to copy, is docs/guides/alliance-automation-node.md.
- The checks of remote targets by hand are listed in docs/evidence/plan-3-manual-checks.md.
- Start the containerised Slurm test cluster with `bash scripts/slurm-test-cluster.sh up` (it needs Docker and builds its image from Ubuntu 24.04's Slurm 23.11 packages the first time), run the Slurm and SSH workstation executors' tests against it with `uv run pytest tests/slurm_cluster -m slurm_cluster -v`, and stop it with `bash scripts/slurm-test-cluster.sh down`; without the cluster those tests are skipped, and with `QCW_SLURM_CLUSTER_REQUIRED=1` they fail instead.
- To test against the cluster on another machine, start it there with `QCW_SLURMTEST_SSH_BIND=0.0.0.0 QCW_SLURMTEST_SSH_PORT=22722 QCW_SLURMTEST_HOST=<address> bash scripts/slurm-test-cluster.sh up`, copy its `container/slurm-test/.state/` folder to this machine, and set `QCW_SLURM_CLUSTER` to the copied `cluster.json`.
