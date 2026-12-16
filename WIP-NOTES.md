# uv setup mode: work in progress (paused 2026-12-16)

Delete this file before opening the pull request.

## Goal

A second way to set up `~/quachem/env` on a Slurm target with runtime `cluster`. The default `setup = "cluster"` is unchanged. `setup = "uv"` installs a pinned uv (checksum verified), uv's own Python 3.12 in `~/quachem/python`, and the engine image's `build.lock` and `requirements.lock` with every hash checked. The cluster then runs the image's PySCF 2.15.1, which allows r²SCAN-3c, ωB97X-3c and UV-Vis on clusters whose own PySCF is 2.14 (Alliance CVMFS, Eureka). No module is loaded. The setup step runs on the login node, the only node with internet, and compiles nothing.

## Proven by a spike (not in the repo)

On Rocky Linux 8 (glibc 2.28, no Python) the exact command sequence in `propose_uv_setup` installed everything, and a water B3LYP/def2-SVP single point ran with `pyscf.dft.dft3c` present. The setup used about 890 MB (752 MB venv, 101 MB Python, 39 MB uv). The downloads come from github.com (uv, the Python build, the pyscf-properties archive) and pypi.org.

## Done in this branch (uncommitted work is committed as WIP)

- `jobs/targets.py`: `RemoteConfig.setup: "cluster" | "uv"`. An environment of your own (`environment`) is used whatever `setup` says.
- `remote/runner_files.py`: the lock files travel with the runner under `locks/` (covered by SHA256SUMS); `engine_locks()` reads them from the wheel (`qchem_workbench/engine_locks`, force-included in `pyproject.toml`) or from `container/engine` in a checkout; `lock_path()`.
- `remote/environment.py`: UV constants (0.13.15 and SHA-256 per machine); the check also reports `machine`, `glibc`, `downloader`, whether the login node reaches github.com and pypi.org, and the env's `sys.base_prefix`; `propose_uv_setup()` with its refusals (GPU target, unknown machine, old glibc, no curl or wget, unreachable host); `made_by_uv()`; the status says when `~/quachem/env` was made the other way, and "Ready: uv environment, …"; the setup copies the runner first for uv; `environment_reference` records `setup` (`own` for an environment of your own).
- `core/bundle.py`: `EngineEnvironment.setup`; `describe()` says "made with uv".
- `remote/jobscript.py` exports `QCW_ENVIRONMENT_SETUP`; `runner/run.py` reads it.
- `core/validation_status.py`: the uv note "Results from PySCF X installed with uv on the cluster are unvalidated."
- `cli/admin_cmds.py`: `qcw targets set --setup cluster|uv`.

## Still to do

1. Fix `tests/unit/test_cluster_software.py:85` (the export line now ends with `QCW_ENVIRONMENT_SETUP=`), then run the whole host suite.
2. Unit tests: the uv commands for x86_64 and aarch64, curl and wget; each refusal; `parse_check` of the new lines (`reach_*=000`, `wget4`, `wget8`); the mismatch status; the lock files in the runner archive; the uv note; `setup` in provenance.
3. API output: expose `remote.setup` and the reachability facts in the target's environment output (api/app.py near line 466, api/models.py near 1025); regenerate the OpenAPI document and schemas (RELEASING.md lists the commands); update `web/app/src/api/schema.d.ts` and the mock.
4. UI (`web/app/src/screens/ClusterEnvironment.tsx`): a choice between "Use the cluster's packages" and "Use uv and the engine's packages", saved with PATCH /targets/{name} (whole `remote`). Show Graham the wording before it goes in.
5. `qcw targets setup-env --with uv|cluster` as a shortcut (PATCH, then the setup).
6. CI: the Slurm test cluster runs the uv setup end to end (it has internet).
7. Docs: `docs/decisions.md` ("Cluster software on Slurm": the uv mode, uv's licence MIT or Apache-2.0 from LICENSE-APACHE and LICENSE-MIT in astral-sh/uv, the pinned version and hashes, the download hosts, the login-node step); the website page "How Quachem runs on your cluster"; CHANGELOG.
8. Eureka, after Graham signs in (one login, kept open): check reachability, run the uv setup, run an r²SCAN-3c water job and compare with the image result. Find out why the earlier agent said PySCF 2.15 needed a source build there.
9. Later: GPU in uv mode (gpu.lock plus CUDA libraries; test on the local RTX 3070 in Docker); the one-page summary for security teams.
