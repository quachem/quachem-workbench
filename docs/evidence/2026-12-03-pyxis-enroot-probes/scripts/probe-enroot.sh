#!/usr/bin/env bash
# Check whether a Slurm cluster's batch jobs can run a container through Pyxis and enroot,
# before the workbench gains an enroot runtime for Slurm targets.
#
# Usage, in Git Bash:
#   bash probe-enroot.sh <ssh host> <slurm account> [partition]
#
# It opens one SSH connection, so you sign in once in this terminal. On the cluster it:
#   - reads which container tools exist on the login node and what `enroot import` accepts;
#   - submits up to two small batch jobs (1 CPU, 1 GB, 5 minutes each) and waits for them:
#       job A runs the site's own login image with `srun --container-image` and a mounted folder;
#       job B runs a copy of that image in your home folder, as the workbench would run its own
#       uploaded .sqsh file (skipped when the site image is larger than 3 GB);
#   - inside each job, checks for enroot, mksquashfs and apptainer, and whether the compute node
#     can reach the internet;
#   - deletes its folder ~/qcw-enroot-probe at the end.
# The output is saved next to this script and printed as it arrives.
set -euo pipefail

host="${1:?name the SSH host, for example: bash probe-enroot.sh hpc def-account}"
account="${2:?name the Slurm account to charge the two test jobs to}"
partition="${3:-}"
here="$(cd "$(dirname "$0")" && pwd)"
stamp="$(date -u +%Y-%m-%dT%H%M%SZ)"
out="${here}/enroot-probe-${host}-${stamp}.txt"

echo "Connecting to ${host}. Answer the login prompts in this terminal."
echo "The output is saved to ${out}"
echo

{
  echo "# Recorded ${stamp} from host alias ${host} by probe-enroot.sh"
  ssh -o ConnectTimeout=30 "$host" "ACCOUNT='${account}' PARTITION='${partition}' bash -s" <<'REMOTE'
section() { printf '\n=== %s\n' "$1"; }
P="$HOME/qcw-enroot-probe"
rm -rf "$P"; mkdir -p "$P/bundle"
echo "a file the job should see" > "$P/bundle/hello.txt"

section "login node"
hostname; sinfo --version 2>&1
for t in enroot mksquashfs unsquashfs apptainer singularity module srun sbatch; do
  printf '%-12s %s\n' "$t" "$(command -v "$t" 2>/dev/null || echo 'not found')"
done
section "enroot version and import help"
(enroot version 2>&1; enroot import --help 2>&1) | head -40 || true
section "pyxis options in srun --help"
srun --help 2>&1 | grep -i -E 'container' || echo "no container options in srun --help"

section "the site image used by this login"
LOGIN=$(squeue -u "$USER" -h -o '%i %j' 2>/dev/null | awk '$2 ~ /^login/ {print $1; exit}')
echo "login job: ${LOGIN:-none}"
IMG=""
if [ -n "${LOGIN:-}" ]; then
  IMG=$(scontrol -o show job "$LOGIN" 2>/dev/null | grep -o -- '--container-image=[^ ]*' | head -1 | cut -d= -f2-)
fi
echo "image: ${IMG:-not found}"
if [ -n "$IMG" ] && [ -r "$IMG" ]; then ls -l "$IMG"; else echo "image file not readable from here"; fi

write_job() {  # $1 name, $2 image path
  cat > "$P/$1.sh" <<JOB
#!/bin/bash
#SBATCH --job-name=qcw-probe-$1
#SBATCH --output=$P/$1.out
#SBATCH --account=$ACCOUNT
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
#SBATCH --time=00:05:00
#SBATCH --no-requeue
${PARTITION:+#SBATCH --partition=$PARTITION}
echo "node: \$(hostname)"
for t in enroot mksquashfs apptainer singularity; do printf '%-12s %s\n' "\$t" "\$(command -v "\$t" 2>/dev/null || echo 'not found')"; done
if command -v curl >/dev/null; then curl -sS -m 8 -o /dev/null -w 'internet from the node: HTTP %{http_code}\n' https://pypi.org/simple/ 2>&1 || echo "internet from the node: no"; else echo "no curl on the node"; fi
echo "--- inside the container"
srun --container-image=$2 --container-mounts=$P/bundle:/bundle --no-container-remap-root sh -c 'id; head -2 /etc/os-release; ls -l /bundle; cat /bundle/hello.txt; echo written > /bundle/from-container.txt && echo "wrote to /bundle"'
echo "srun exit: \$?"
JOB
}

run_job() {  # $1 name
  section "job $1"
  cat "$P/$1.sh"
  echo "--- sbatch --wait"
  sbatch --wait "$P/$1.sh" 2>&1 || echo "sbatch exit: $?"
  echo "--- job output"
  cat "$P/$1.out" 2>&1 || echo "no output file"
  ls -l "$P/bundle"
}

if [ -n "$IMG" ] && [ -r "$IMG" ]; then
  write_job A "$IMG"; run_job A
  SIZE=$(stat -c %s "$IMG")
  if [ "$SIZE" -le 3221225472 ]; then
    cp "$IMG" "$P/copy.sqsh"
    write_job B "$P/copy.sqsh"; run_job B
  else
    section "job B skipped: the site image is $SIZE bytes"
  fi
else
  section "jobs skipped: no readable site image to test with"
fi

section "clean up"
rm -rf "$P" && echo "removed $P"
section "done"
REMOTE
} 2>&1 | tee "$out"

echo
echo "Saved to ${out}. Tell Claude it is there. It contains your user name, host names and"
echo "paths, which are replaced with placeholders before anything from it is committed."
