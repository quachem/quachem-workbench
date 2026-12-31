#!/bin/bash
#SBATCH --job-name=qcw-5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d31
#SBATCH --output=/home/user/scratch/cm/jobs/jobs/5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d31/qcw-state/slurm-%j.out
#SBATCH --chdir=/home/user/scratch/cm/jobs/jobs/5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d31
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --no-requeue
#SBATCH --cpus-per-task=8
#SBATCH --time=00:20:00
#SBATCH --mem=8G
#SBATCH --partition=compute
# Written by Quachem Workbench 0.10.1 for job 5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d31.
JOB=/home/user/scratch/cm/jobs/jobs/5d1c0a2e-7b3f-4c2a-9a61-3e0f2b8c9d31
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
  if ! type module >/dev/null 2>&1 && [ -f /etc/profile ]; then . /etc/profile; fi
  type module >/dev/null 2>&1 || { qcw_env_error 91 "The cluster's PySCF could not be loaded: the module command is not available in a batch job."; return; }
  module load quachem-engine/0.10.1 || { qcw_env_error 91 "The cluster's PySCF could not be loaded: module quachem-engine/0.10.1 could not be loaded."; return; }
  if ! command -v python >/dev/null 2>&1; then qcw_env_error 92 "The environment /home/user/scratch/cm/apps/0.10.1 has no python command."; return; fi
  if ! (cd /home/user/scratch/cm/runner && sha256sum -c --quiet --status SHA256SUMS) 2>/dev/null; then qcw_env_error 93 "The runner's files in /home/user/scratch/cm/runner are missing or changed. The workbench copies them again at the next submission."; return; fi
  export PYTHONPATH=/home/user/scratch/cm/runner${PYTHONPATH:+:$PYTHONPATH}
  export QCW_ENVIRONMENT_PATH=/home/user/scratch/cm/apps/0.10.1 QCW_ENVIRONMENT_KIND=module QCW_ENVIRONMENT_MODULES="quachem-engine/0.10.1" QCW_ENVIRONMENT_SETUP=module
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
