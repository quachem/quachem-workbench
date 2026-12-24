# Cluster Software Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A researcher runs workbench jobs (preset calculations and their own scripts) on a Slurm cluster with the cluster's own Python and PySCF modules, as ordinary sbatch jobs, with no engine image on the cluster.

**Design:** `docs/superpowers/specs/2026-12-11-cluster-software-design.md` (merged in PR #65). Where it is silent, the technical choice is recorded in `docs/decisions.md`, "Cluster software on Slurm", as provisional.

**Architecture:** a new runtime `cluster` on SSH and Slurm targets. The bundle and the result name either an `EngineImage` or an `EngineEnvironment` (modules, environment path, interpreter, Python and package versions). `remote/environment.py` probes the cluster, proposes setup commands and runs them; `remote/runner_files.py` ships the runner as plain files to `~/quachem/runner/<version>/` with a checksum file. `remote/jobscript.py` gets a branch with no container line. The runner reads the environment from `QCW_ENVIRONMENT_*` variables, applies the Krylov fix at run time and refuses r2SCAN-3c on the GPU without the gcp patch.

## Global constraints

- No new runtime dependencies. The runner must work on PySCF 2.14.0 and GPU4PySCF 1.8.0.
- Never name the university cluster or any person in committed text: "a university Slurm cluster".
- API changes: regenerate `docs/api/openapi.json`, run `npm run gen:api` in `web/app`, update `port.ts`, `http.ts` and the mock API, add routes to `tests/unit/test_api_contract.py`, regenerate `docs/schemas`; a new CLI command needs `scripts/cli_reference.py` and `cli/coverage.py`.
- Tests are named for one behaviour and its outcome, with literal expected values.
- Commits: `git -c user.name=esot321c -c user.email=86281023+esot321c@users.noreply.github.com commit`, files staged by path, no trailer.

## Tasks

### The backend, the runner and CI

- [x] 1. Targets: runtime `cluster`, `environment` (an absolute path, or none for `~/quachem/env`) and `environment_kind` (`venv` or `conda`); allowed on SSH and Slurm targets; the CLI's `targets add` default for Slurm becomes `cluster`.
- [x] 2. Bundle and provenance: `EngineEnvironment`; `JobBundle` and `Provenance` (and the script provenance) hold exactly one of `image` and `environment`; every consumer reads `runs_in` text through one helper (methods paragraph, scale factors, results API, paper download, validation).
- [x] 3. Runner: environment mode from `QCW_ENVIRONMENT_MODULES`/`QCW_ENVIRONMENT_PATH`; `check-environment` verb with exit codes for missing packages (94) and versions below the floor (95); site wheel package names in the engine versions.
- [x] 4. Runtime Krylov patch (`runner/runtime_patches.py`): patches `_per_rhs_refine` when its source is PySCF 2.15.1's, records the patch, and the Dockerfile stops patching at build time.
- [x] 5. Method gating: r2SCAN-3c is GPU-enabled only with the `gpu4pyscf-3c-gcp` patch record; otherwise an auto job runs on the CPU with the reason, and a GPU request is refused with it.
- [x] 6. Job script branch for `cluster`: `module load` with exit 91, the environment check with exit 92, the runner checksum with exit 93, `PYTHONPATH`, threads, GPU variables, `CUPY_CACHE_DIR` under the job folder, `check-environment`, then the runner.
- [x] 7. Environment probe and setup commands (`remote/environment.py`): parse module system, Python modules, wheel collection, home folder, environment and its package versions; propose commands with and without a wheel collection; run them over the interactive login with streamed output.
- [x] 8. Runner files (`remote/runner_files.py`): a deterministic archive of `qchem_workbench/__init__.py`, `core`, `runner` and `qcw_script` with `SHA256SUMS`, shipped once per version and recorded per target.
- [x] 9. Executors: Slurm and SSH executors submit cluster jobs with the environment reference, save `job.sh` in the local job folder, and map exit codes 91 to 95 to their own failure reasons with the message from `qcw-state/env_error`.
- [x] 10. API and CLI: `environment` state on `TargetOut`; `POST /targets/{name}/environment/check`, `POST /targets/{name}/environment/setup`, `GET /jobs/{id}/job-script`; `qcw targets setup-env NAME [--show] [--yes]`, `qcw targets check-env NAME`, `qcw jobs job-script ID`.
- [x] 11. The unvalidated note on results from cluster software.
- [x] 12. CI: a host-tests job that runs the CPU engine tests in a plain venv with `pyscf==2.14.0`; the Slurm test cluster gets Python 3.12, and a water single point runs end to end in cluster-software mode.

### The web interface (in the same pull request, because the API types changed with it)

- [x] 13. Add-target form: "The cluster's own software (recommended)" and "Use the Quachem engine image (needs Apptainer or enroot)".
- [x] 14. The environment section on the target panel: Graham's wording verbatim, Yes, "Show the commands", "Use an existing environment", "Check again", the streamed output and the ready line.
- [x] 15. "View job script" on the job page; the result panels show the environment record.

### Documentation and the website (the website changes go with the release, after APP_REF)

- [x] 16. `docs/guides/cluster-software.md` ("How Quachem runs on your cluster"), `docs/guides/remote-targets.md`, README, CHANGELOG, spec.md and decisions.md.
- [ ] 17. Website pages in `quachem/quachem-website` through their own pull request.

### Release

- [ ] 18. After the manual check on the university cluster (water optimisation and frequencies on the CPU, compared with the image result to 1e-6 Eh), cut 0.8.0 by `RELEASING.md`.
