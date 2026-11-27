#!/usr/bin/env bash
# Record a Slurm cluster's real command output, for the parsing tests' fixtures
# (Plan 3 manual check 7) and for filling in a target's settings.
#
# Usage, from the repository root in Git Bash:
#   bash scripts/record-slurm-output.sh hpc
#
# It opens one SSH connection to the host you name (an alias from ~/.ssh/config
# works), so you log in once in this terminal. Every command it runs only reads
# information: nothing is submitted, cancelled or written on the cluster.
# The output is saved under docs/evidence/ and printed as it arrives.
set -euo pipefail

host="${1:?name the SSH host, for example: bash scripts/record-slurm-output.sh hpc}"
stamp="$(date -u +%Y-%m-%dT%H%M%SZ)"
out="docs/evidence/slurm-output-${host}-${stamp}.txt"
mkdir -p docs/evidence

echo "Connecting to ${host}. Answer the login prompts in this terminal."
echo "The output is saved to ${out}"
echo

{
  echo "# Recorded ${stamp} from host alias ${host} by scripts/record-slurm-output.sh"
  ssh -o ConnectTimeout=30 "$host" 'bash -s' <<'REMOTE'
section() { printf '\n=== %s\n' "$1"; }
section "hostname"; hostname
section "slurm version"; sinfo --version 2>&1
section "partitions (sinfo -s)"; sinfo -s 2>&1
section "partition limits"; scontrol show partition -o 2>&1 | head -20
section "my queued and running jobs (squeue -u, the workbench's format)"
squeue -u "$USER" -h -o '%i:%j:%T:%r' 2>&1 | head -10
section "most recent finished job of mine in the last 60 days"
J=$(sacct -u "$USER" -X -n -P -S now-60days -o JobID 2>/dev/null | grep -E '^[0-9]+$' | tail -1)
echo "job id: ${J:-none found}"
if [ -n "${J:-}" ]; then
  section "sacct -j (the workbench's format)"
  sacct -j "$J" -X -n -P -o JobID,JobName,State,ExitCode,Reason 2>&1
  section "scontrol -o show job (may be gone once Slurm forgets the job)"
  scontrol -o show job "$J" 2>&1 | head -c 2000; echo
fi
section "accounting enabled? (sacct on a job id that does not exist)"
sacct -j 1 -X -n -P -o JobID,State 2>&1 | head -3
section "tools on PATH"
for t in sbatch squeue sacct scancel scontrol apptainer singularity tar sha256sum df; do
  printf '%-12s %s\n' "$t" "$(command -v "$t" 2>/dev/null || echo 'not found')"
done
section "apptainer modules"
(module -t avail apptainer singularity 2>&1 || echo "no module command") | head -10
section "storage"
echo "HOME=$HOME"
for d in "/scratch/$USER" "/scratch" "/project" "/work/$USER"; do [ -d "$d" ] && df -h "$d" 2>/dev/null | tail -1 | sed "s|^|$d: |"; done
section "GPUs reported by Slurm"
sinfo -o '%P %G' 2>&1 | head -10
section "done"
REMOTE
} 2>&1 | tee "$out"

echo
echo "Saved to ${out}. Tell Claude it is there; it contains your user name and job names,"
echo "which are replaced with placeholders before any line becomes a test fixture."
