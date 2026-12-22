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

## Done on 2026-12-17

- Tests: `tests/unit/test_uv_setup.py` (commands, refusals, check lines, mismatch status, locks in the runner archive, provenance and note); CLI `--setup`; the export-line test fixed; API examples, CLI reference, OpenAPI, schemas and web types regenerated.
- API: `EnvironmentOut.made_with`, `machine`, `reaches_github`, `reaches_pypi`; `remote.setup` already comes through `TargetOut.config.remote`.
- CLI: `qcw targets setup-env --with cluster|uv` (saves the setting, then proposes the commands).
- CI: `tests/slurm_cluster/test_cluster_software.py` has two uv tests (setup from the locks; water HF end to end with `setup == "uv"`). The test cluster's image needs curl: `curl` added to `container/slurm-test/apt-packages.txt`; `apt-debs-amd64.txt` must be regenerated with `bash scripts/apt-debs.sh 20261125T000000Z slurm-test` (pin curl's version after), then run the cluster tests locally.
- Docs: decisions.md (uv and python-build-standalone licence rows, "The uv setup" bullet, note text); `docs/guides/cluster-software.md` "Set up with uv instead".

## Still to do

1. Regenerate the Slurm test image's deb list with curl, pin curl, run `tests/slurm_cluster` locally.
2. DONE: UI choice in `ClusterEnvironment.tsx` (wording approved 2026-12-18) and the mock's uv mode.
3. Website page "How Quachem runs on your cluster" (quachem-website): add the uv section when this ships.
4. DONE 2026-12-21 (docs/evidence/2026-12-21-uv-setup-cluster): Eureka, after Graham signs in (one login, kept open): reachability, the uv setup, an r2SCAN-3c water job compared with the image; why the earlier agent said PySCF 2.15 needed a source build there. Also list the CPython archive's licence folder.
5. Later: GPU in uv mode; the one-page summary for security teams.
