#!/usr/bin/env bash
# Second check of a Pyxis/enroot Slurm cluster: why containers fail in batch jobs, and where
# a large engine image could be stored. Runs one batch job (1 CPU, 2 GB, 10 minutes).
#
# Usage, in Git Bash:  bash probe-enroot-2.sh <ssh host> <slurm account>
set -euo pipefail

host="${1:?name the SSH host}"
account="${2:?name the Slurm account}"
here="$(cd "$(dirname "$0")" && pwd)"
stamp="$(date -u +%Y-%m-%dT%H%M%SZ)"
out="${here}/enroot-probe2-${host}-${stamp}.txt"

echo "Connecting to ${host}. Answer the login prompts in this terminal."
{
  echo "# Recorded ${stamp} from host alias ${host} by probe-enroot-2.sh"
  ssh -o ConnectTimeout=30 "$host" "ACCOUNT='${account}' bash -s" <<'REMOTE'
section() { printf '\n=== %s\n' "$1"; }
P="$HOME/qcw-enroot-probe2"
rm -rf "$P"; mkdir -p "$P/bundle"
echo "a file the job should see" > "$P/bundle/hello.txt"

section "how the login pod was started"
LOGIN=$(squeue -u "$USER" -h -o '%i %j' | awk '$2 ~ /^login/ {print $1; exit}')
scontrol show job "$LOGIN" 2>&1 | grep -E 'SubmitLine|Command=|WorkDir|Partition|TRES' || true

section "storage seen from the login pod"
df -h "$HOME" /cache /tmp 2>&1
for d in /project /projects /scratch /work /nearline /localscratch /cache; do
  [ -e "$d" ] && { printf '%s: ' "$d"; ls -ld "$d"; touch "$d/.qcw-w" 2>/dev/null && { echo "  writable"; rm -f "$d/.qcw-w"; } || echo "  not writable"; }
done
diskusage_report 2>&1 | head -20 || true

section "slurm task prolog setting"
scontrol show config 2>&1 | grep -iE 'TaskProlog|Prolog|PlugStack|Container' || true

cat > "$P/job.sh" <<JOB
#!/bin/bash
#SBATCH --job-name=qcw-probe2
#SBATCH --output=$P/job.out
#SBATCH --account=$ACCOUNT
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:10:00
#SBATCH --no-requeue
s() { printf '\n--- %s\n' "\$1"; }
echo "node: \$(hostname)"
s "task prolog file on the node"
ls -l /etc/slurm/ 2>&1 | head -30
s "storage on the node"
df -h "\$HOME" /tmp "\${SLURM_TMPDIR:-/tmp}" 2>&1
echo "SLURM_TMPDIR=\${SLURM_TMPDIR:-unset} TMPDIR=\${TMPDIR:-unset}"
for d in /localscratch /scratch /tmp "\${SLURM_TMPDIR:-}"; do [ -n "\$d" ] && [ -d "\$d" ] && { touch "\$d/.qcw-w" 2>/dev/null && { echo "\$d writable"; rm -f "\$d/.qcw-w"; } || echo "\$d not writable"; }; done
s "enroot on the node"
enroot version 2>&1
enroot import --help 2>&1 | head -30
cat /etc/enroot/enroot.conf 2>/dev/null | grep -vE '^\s*(#|\$)' | head -30
s "plain srun, no container"
srun sh -c 'echo plain srun ok on \$(hostname)'; echo "exit: \$?"
s "srun with a tiny public image (alpine)"
srun --container-image=docker://alpine:3.20 --container-mounts=$P/bundle:/bundle --no-container-remap-root sh -c 'id; head -2 /etc/os-release; cat /bundle/hello.txt; echo written > /bundle/from-container.txt && echo "wrote to /bundle"'; echo "exit: \$?"
s "enroot directly, without srun"
cd "\${SLURM_TMPDIR:-/tmp}" && enroot import -o alpine.sqsh docker://alpine:3.20 2>&1 | tail -3 && ls -l alpine.sqsh && enroot create -n qcwprobe alpine.sqsh 2>&1 | tail -2 && enroot start --mount $P/bundle:/bundle qcwprobe sh -c 'cat /bundle/hello.txt; id'; echo "exit: \$?"
enroot remove -f qcwprobe 2>/dev/null; rm -f alpine.sqsh
JOB

section "batch job"
sbatch --wait "$P/job.sh" 2>&1 || echo "sbatch exit: $?"
cat "$P/job.out" 2>&1 || echo "no output file"
ls -l "$P/bundle"

section "clean up"
rm -rf "$P" && echo "removed $P"
section "done"
REMOTE
} 2>&1 | tee "$out"
echo
echo "Saved to ${out}."
