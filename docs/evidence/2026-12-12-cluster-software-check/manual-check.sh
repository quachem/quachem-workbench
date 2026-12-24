#!/bin/bash
# Quachem Workbench cluster-software manual check (PR #68, commit 2416904).
# Steps 1-3 do what the targets page does: the proposed setup, "Check again", the runner copy.
# Step 4 submits the job script the Slurm executor writes, with the Slurm account given as $1.
set -eo pipefail  # no -u: Lmod reads unset variables
ACCOUNT="${1:?give the Slurm account, for example: bash manual-check.sh def-someone}"
W="$HOME/qcw-check"; J="$W/jobs/5d1c7e5a-1b2c-4d3e-8f90-a1b2c3d4e5f6"
mkdir -p "$W" "$J/qcw-state" "$J/output"

echo "== 1. setup (the commands the workbench proposes on this cluster)"
( module load python/3.13.2 scipy-stack
  python3 -m venv "$HOME/quachem/env"
  source "$HOME/quachem/env/bin/activate"
  pip install --no-index pyscf geometric pyscf-dispersion pydantic basis-set-exchange dftd4 )

echo "== 2. environment check (Check again)"
cat > "$W/check.sh" <<'QCW_CHECK'
# qcw-environment 1
printf 'home=%s\n' "$HOME"
if type module >/dev/null 2>&1; then
  if [ -n "${LMOD_VERSION:-}" ]; then echo module_system=lmod; else echo module_system=environment-modules; fi
  module -t avail python 2>&1 | sed -n 's#^\(python/[0-9][0-9.]*\).*#python_module=\1#p'
  module -t avail scipy-stack 2>&1 | sed -n 's#^\(scipy-stack[^ (]*\).*#stack_module=\1#p'
fi
if command -v python3 >/dev/null 2>&1; then printf 'system_python=%s\n' "$(python3 -c 'import platform; print(platform.python_version())' 2>/dev/null)"; fi
if command -v avail_wheels >/dev/null 2>&1; then echo wheelhouse=avail_wheels; avail_wheels pyscf geometric pyscf-dispersion pydantic basis-set-exchange numpy scipy h5py pydantic-core dftd4 gpu4pyscf cupy 2>/dev/null | awk 'NR > 2 && NF >= 3 {print "wheel=" $1 "=" $2 "=" $3}'; fi
if [ -n "${PIP_CONFIG_FILE:-}" ] && grep -qs find-links "$PIP_CONFIG_FILE"; then echo wheelhouse=pip_config; fi
printf 'environment=%s\n' "$HOME/quachem/env"
(
  module load python/3.13.2 >/dev/null 2>&1 || { echo 'problem=module python/3.13.2 could not be loaded'; exit 0; }
  module load scipy-stack >/dev/null 2>&1 || { echo 'problem=module scipy-stack could not be loaded'; exit 0; }
  if [ -d "$HOME/quachem/env" ]; then echo environment_exists=1; else exit 0; fi
  . "$HOME/quachem/env"/bin/activate >/dev/null 2>&1 || { echo 'problem=the environment could not be activated'; exit 0; }
  python - <<'QCW_PROBE'
import platform, sys
from importlib.metadata import PackageNotFoundError, version
print('env_python=' + platform.python_version())
for n in 'pyscf gpu4pyscf gpu4pyscf-cuda12x cupy cupy-cuda12x geometric pyscf-dispersion dftd4 pydantic basis-set-exchange numpy scipy h5py'.split():
    try:
        print('package=' + n + '=' + version(n))
    except PackageNotFoundError:
        pass
QCW_PROBE
)
QCW_CHECK
bash -l "$W/check.sh"

echo "== 3. runner files to ~/quachem/runner/0.7.0 with SHA256SUMS"
R="$HOME/quachem/runner/0.7.0"; T="$W/src"; rm -rf "$T" "$R"; mkdir -p "$T" "$R"
curl -fsSL https://github.com/quachem/quachem-workbench/archive/24169041250018d4ea1b2427f7ef461aea36cf30.tar.gz | tar -xz -C "$T" --strip-components=2 --wildcards '*/src/qchem_workbench/__init__.py' '*/src/qchem_workbench/core' '*/src/qchem_workbench/runner' '*/src/qcw_script'
cp -r "$T/qchem_workbench" "$T/qcw_script" "$R/"
( cd "$R" && find qchem_workbench qcw_script -type f ! -path '*__pycache__*' | LC_ALL=C sort | xargs sha256sum > SHA256SUMS && wc -l SHA256SUMS )

echo "== 4. bundle and job script, then sbatch"
cat > "$J/bundle.json" <<'QCW_BUNDLE'
{
  "schema_version": 1,
  "job_id": "5d1c7e5a-1b2c-4d3e-8f90-a1b2c3d4e5f6",
  "created_at": "2026-12-12T00:00:00Z",
  "molecule": {
    "schema_version": 1,
    "name": "water",
    "elements": [
      "O",
      "H",
      "H"
    ],
    "coordinates_angstrom": [
      [
        0.0,
        0.0,
        0.1173
      ],
      [
        0.0,
        0.7572,
        -0.4692
      ],
      [
        0.0,
        -0.7572,
        -0.4692
      ]
    ],
    "charge": 0,
    "multiplicity": 1,
    "bonds": null,
    "parent_hash": null
  },
  "calculation": {
    "task": "opt-freq",
    "settings": {
      "method": {
        "value": "b3lyp-d3bj",
        "origin": "user",
        "source": "Set in the job input",
        "provisional": false
      },
      "basis": {
        "value": "def2-tzvp",
        "origin": "default",
        "source": "Spec section 4, chemistry defaults table (higher-level options use def2-TZVP)",
        "provisional": true
      },
      "ecp": {
        "value": "basis-defined",
        "origin": "default",
        "source": "Basis-set-exchange 0.12 and PySCF 2.15.1: a basis set is used with the effective core potential that its own definition in basis-set-exchange gives for an element (PySCF's ecp=<basis name> convention); elements with none stay all-electron; for the chemist's review",
        "provisional": true
      },
      "density_fitting": {
        "value": false,
        "origin": "method",
        "source": "The workbench chose exact Coulomb and exchange for non-composite methods; provisional",
        "provisional": true
      },
      "device": {
        "value": "cpu",
        "origin": "user",
        "source": "Set in the job input",
        "provisional": false
      },
      "scf_conv_tol": {
        "value": 1e-9,
        "origin": "default",
        "source": "PySCF 2.15.1 default (scf.hf.SCF.conv_tol)",
        "provisional": true
      },
      "scf_max_cycle": {
        "value": 100,
        "origin": "default",
        "source": "PySCF 2.15.1 allows 50 cycles; the workbench allows 100 before reporting non-convergence",
        "provisional": true
      },
      "grid_level": {
        "value": 3,
        "origin": "default",
        "source": "PySCF 2.15.1 default (dft.gen_grid.Grids.level); a method can set a finer grid for frequency tasks (MethodSpec.hessian_grid_level)",
        "provisional": true
      },
      "opt_max_steps": {
        "value": 100,
        "origin": "default",
        "source": "PySCF 2.15.1 default (geomopt.geometric_solver.kernel maxsteps)",
        "provisional": true
      },
      "temperature_k": {
        "value": 298.15,
        "origin": "default",
        "source": "IUPAC standard ambient temperature",
        "provisional": true
      },
      "pressure_pa": {
        "value": 101325.0,
        "origin": "default",
        "source": "PySCF 2.15.1 default (hessian.thermo.thermo pressure, 1 atm)",
        "provisional": true
      },
      "symmetry_tolerance_bohr": {
        "value": 0.01,
        "origin": "default",
        "source": "NWChem's default atom-equivalence threshold for automatic symmetry detection (geometry directive keyword autosym, default 1d-2; threquiv = 1d-2 in src/geom/geom_input.F, applied to coordinates stored in atomic units); used for the point group and rotational symmetry number of RRHO thermochemistry",
        "provisional": true
      },
      "optimizer": {
        "value": "geometric",
        "origin": "default",
        "source": "geomeTRIC 1.1.1, a required dependency of GPU4PySCF 1.9.2; geomeTRIC against pyberny is an open question for the chemist collaborator",
        "provisional": true
      },
      "opt_convergence": {
        "value": {
          "convergence_energy": 1e-6,
          "convergence_grms": 0.0003,
          "convergence_gmax": 0.00045,
          "convergence_drms": 0.0012,
          "convergence_dmax": 0.0018
        },
        "origin": "default",
        "source": "PySCF 2.15.1 default (geomopt.geometric_solver.kernel docstring; geomeTRIC defaults)",
        "provisional": true
      }
    },
    "uv_vis": null
  },
  "image": null,
  "environment": {
    "modules": [
      "python/3.13.2",
      "scipy-stack"
    ],
    "path": "/HOMEDIR/quachem/env",
    "kind": "venv",
    "python": null,
    "python_version": null,
    "packages": {}
  },
  "target": "cluster",
  "route": "cli",
  "actor": null
}
QCW_BUNDLE
cat > "$J/job.sh" <<'QCW_JOB'
#!/bin/bash
#SBATCH --job-name=qcw-5d1c7e5a-1b2c-4d3e-8f90-a1b2c3d4e5f6
#SBATCH --output=/HOMEDIR/qcw-check/jobs/5d1c7e5a-1b2c-4d3e-8f90-a1b2c3d4e5f6/qcw-state/slurm-%j.out
#SBATCH --chdir=/HOMEDIR/qcw-check/jobs/5d1c7e5a-1b2c-4d3e-8f90-a1b2c3d4e5f6
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --no-requeue
#SBATCH --cpus-per-task=4
#SBATCH --time=01:00:00
#SBATCH --mem=4G
#SBATCH --account=ACCOUNT
# Written by Quachem Workbench 0.7.0 for job 5d1c7e5a-1b2c-4d3e-8f90-a1b2c3d4e5f6.
JOB=/HOMEDIR/qcw-check/jobs/5d1c7e5a-1b2c-4d3e-8f90-a1b2c3d4e5f6
STATE="$JOB/qcw-state"
mkdir -p "$STATE" "$JOB/output"
echo "${SLURM_JOB_ID:-}" > "$STATE/slurm_job_id"
date -u +%Y-%m-%dT%H:%M:%SZ > "$STATE/started_at"
# The cluster's own software: no container.
qcw_env_error() {
  printf "%s\n" "$2" > "$STATE/env_error"
  printf "%s\n" "$2" >&2
  return "$1"
}
qcw_run() {
  if ! type module >/dev/null 2>&1; then
    for f in /etc/profile.d/lmod.sh /etc/profile.d/modules.sh /usr/share/lmod/lmod/init/bash; do
      if [ -f "$f" ]; then . "$f"; fi
    done
  fi
  module load python/3.13.2 || { qcw_env_error 91 "The cluster's PySCF could not be loaded: module python/3.13.2 could not be loaded."; return; }
  module load scipy-stack || { qcw_env_error 91 "The cluster's PySCF could not be loaded: module scipy-stack could not be loaded."; return; }
  if [ ! -f /HOMEDIR/quachem/env/bin/activate ]; then qcw_env_error 92 "The environment /HOMEDIR/quachem/env does not exist on this node. Set it up again from the target's page, or with qcw targets setup-env."; return; fi
  . /HOMEDIR/quachem/env/bin/activate || { qcw_env_error 92 "The environment /HOMEDIR/quachem/env could not be activated."; return; }
  if ! command -v python >/dev/null 2>&1; then qcw_env_error 92 "The environment /HOMEDIR/quachem/env has no python command."; return; fi
  if ! (cd /HOMEDIR/quachem/runner/0.7.0 && sha256sum -c --quiet --status SHA256SUMS) 2>/dev/null; then qcw_env_error 93 "The runner's files in /HOMEDIR/quachem/runner/0.7.0 are missing or changed. The workbench copies them again at the next submission."; return; fi
  export PYTHONPATH=/HOMEDIR/quachem/runner/0.7.0${PYTHONPATH:+:$PYTHONPATH}
  export QCW_ENVIRONMENT_PATH=/HOMEDIR/quachem/env QCW_ENVIRONMENT_KIND=venv QCW_ENVIRONMENT_MODULES="python/3.13.2 scipy-stack"
  export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4
  export CUPY_CACHE_DIR="$JOB/cupy-cache"
  python -m qchem_workbench.runner.envcheck "$STATE/env_error" || return
  python -m qchem_workbench.runner "$JOB"
}
qcw_run
rc=$?
echo "$rc" > "$STATE/exit_code"
date -u +%Y-%m-%dT%H:%M:%SZ > "$STATE/finished_at"
# The runner exits 0 for a completed result and 2 for a failed calculation; both mean it
# finished and wrote output/result.json, which the workbench reads.
if [ "$rc" -eq 0 ] || [ "$rc" -eq 2 ]; then exit 0; fi
exit "$rc"
QCW_JOB
sed -i "s#/HOMEDIR#$HOME#g; s#--account=ACCOUNT#--account=$ACCOUNT#" "$J/job.sh" "$J/bundle.json"
chmod 755 "$J/job.sh"
sbatch --parsable "$J/job.sh"
echo "When the job ends, send: cat $J/qcw-state/exit_code; cat $J/qcw-state/env_error 2>/dev/null; tail -20 $J/qcw-state/slurm-*.out; python3 -c on the result below"
echo "python3 - <<'PY'"
echo "import json; r=json.load(open('$J/output/result.json')); p=r['provenance']"
echo "print(r['status'], repr(r['energy_hartree']), r['optimisation_converged'], r['vibrations']['frequencies_cm1'])"
echo "print(p['environment']['modules'], p['environment']['python_version'], p['environment']['packages'].get('pyscf'), [x['name'] for x in p['engine_patches']], p['device'])"
echo "PY"
