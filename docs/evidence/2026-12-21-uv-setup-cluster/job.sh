#!/bin/bash
#SBATCH --job-name=qcw-5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d10
#SBATCH --output=/home/user/scratch/qcw-uvtest/jobs/5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d10/qcw-state/slurm-%j.out
#SBATCH --chdir=/home/user/scratch/qcw-uvtest/jobs/5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d10
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --no-requeue
#SBATCH --cpus-per-task=8
#SBATCH --time=00:30:00
#SBATCH --mem=8G
#SBATCH --partition=compute
# Written by Quachem Workbench 0.8.0 for job 5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d10.
JOB=/home/user/scratch/qcw-uvtest/jobs/5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d10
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
  if [ ! -f /home/user/quachem/env/bin/activate ]; then qcw_env_error 92 "The environment /home/user/quachem/env does not exist on this node. Set it up again from the target's page, or with qcw targets setup-env."; return; fi
  . /home/user/quachem/env/bin/activate || { qcw_env_error 92 "The environment /home/user/quachem/env could not be activated."; return; }
  if ! command -v python >/dev/null 2>&1; then qcw_env_error 92 "The environment /home/user/quachem/env has no python command."; return; fi
  if ! (cd /home/user/quachem/uvtest/quachem-workbench-748f163/src && sha256sum -c --quiet --status SHA256SUMS) 2>/dev/null; then qcw_env_error 93 "The runner's files in /home/user/quachem/uvtest/quachem-workbench-748f163/src are missing or changed. The workbench copies them again at the next submission."; return; fi
  export PYTHONPATH=/home/user/quachem/uvtest/quachem-workbench-748f163/src${PYTHONPATH:+:$PYTHONPATH}
  export QCW_ENVIRONMENT_PATH=/home/user/quachem/env QCW_ENVIRONMENT_KIND=venv QCW_ENVIRONMENT_MODULES="" QCW_ENVIRONMENT_SETUP=uv
  export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8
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
