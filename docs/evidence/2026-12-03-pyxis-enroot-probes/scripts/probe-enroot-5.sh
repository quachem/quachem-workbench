#!/usr/bin/env bash
# Third check of a Pyxis/enroot Slurm cluster: run containers with /etc/slurm mounted (the site's
# task prolog runs inside the container), and build a .sqsh with mksquashfs from a flat root
# filesystem tarball, the way the workbench would build its engine image without `enroot import`.
# Runs one batch job (2 CPU, 2 GB, 10 minutes).
#
# Usage, in Git Bash:  bash probe-enroot-5.sh <ssh host> <slurm account>
set -euo pipefail

host="${1:?name the SSH host}"
account="${2:?name the Slurm account}"
here="$(cd "$(dirname "$0")" && pwd)"
stamp="$(date -u +%Y-%m-%dT%H%M%SZ)"
out="${here}/enroot-probe5-${host}-${stamp}.txt"

echo "Connecting to ${host}. Answer the login prompts in this terminal."
{
  echo "# Recorded ${stamp} from host alias ${host} by probe-enroot-5.sh"
  ssh -o ConnectTimeout=30 "$host" "ACCOUNT='${account}' bash -s" <<'REMOTE'
section() { printf '\n=== %s\n' "$1"; }
P="$HOME/qcw-enroot-probe5"
rm -rf "$P"; mkdir -p "$P/bundle"
echo "a file the job should see" > "$P/bundle/hello.txt"
SITE_IMG=$(scontrol -o show job "$(squeue -u "$USER" -h -o '%i %j' | awk '$2 ~ /^login/ {print $1; exit}')" | grep -o -- '--container-image=[^ ]*' | head -1 | cut -d= -f2-)
echo "site image: $SITE_IMG"

cat > "$P/job.sh" <<JOB
#!/bin/bash
#SBATCH --job-name=qcw-probe5
#SBATCH --output=$P/job.out
#SBATCH --account=$ACCOUNT
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=2G
#SBATCH --time=00:10:00
#SBATCH --no-requeue
s() { printf '\n--- %s\n' "\$1"; }
echo "node: \$(hostname)"
s "the site task prolog"; cat /etc/slurm/task_prolog.sh
MOUNTS=/etc/slurm,$P/bundle:/bundle

s "A: site image with /etc/slurm mounted"
srun --container-image=$SITE_IMG --container-mounts=\$MOUNTS --no-container-remap-root sh -c 'id; head -2 /etc/os-release; cat /bundle/hello.txt; echo A > /bundle/from-A.txt && echo "wrote to /bundle"'; echo "exit: \$?"

s "B: build a .sqsh with mksquashfs from a flat rootfs tarball"
W="\${SLURM_TMPDIR:-/tmp}/qcw-build"; mkdir -p "\$W/root"
curl -sS -m 60 -o "\$W/rootfs.tar.gz" https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.3-base-amd64.tar.gz && ls -l "\$W/rootfs.tar.gz"
tar -xzf "\$W/rootfs.tar.gz" -C "\$W/root" 2>&1 | tail -3; echo "tar exit: \$?"
mkdir -p "\$W/root/bundle"; : > "\$W/root/etc/fstab"; echo engine > "\$W/root/qcw-image-marker"
time mksquashfs "\$W/root" "\$W/ubuntu.sqsh" -noappend -all-root -comp zstd -processors \${SLURM_CPUS_PER_TASK:-2} 2>&1 | tail -4
ls -l "\$W/ubuntu.sqsh" && sha256sum "\$W/ubuntu.sqsh"

s "C: run the built .sqsh with /etc/slurm mounted"
srun --container-image="\$W/ubuntu.sqsh" --container-mounts=\$MOUNTS --no-container-remap-root sh -c 'cat /qcw-image-marker || echo NOT IN THE IMAGE; id; head -2 /etc/os-release; cat /bundle/hello.txt; echo C > /bundle/from-C.txt && echo "wrote to /bundle"'; echo "exit: \$?"

s "D: the built .sqsh with the container filesystem read-only and no home mount"
srun --container-image="\$W/ubuntu.sqsh" --container-mounts=\$MOUNTS --no-container-mount-home --container-readonly --no-container-remap-root sh -c 'touch /etc/x 2>&1 || echo "root filesystem is read-only"; ls \$HOME 2>&1 | head -2'; echo "exit: \$?"

s "E: the .sqsh copied to /cache would be visible on every node"
ls -ld /cache 2>&1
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
