#!/bin/bash
# Shared setup for the local drivers run_serial.sh and run_benchmark.sh. Source it; do not run it.
#
# Expects: ID (instance id), L0 (launch time, epoch seconds), CAP (seconds from launch), OUT
# (output folder name), and the current directory as the work folder holding bundles/ and the
# engine image archive. Every setup step that fails terminates the instance at once (fail), so a
# broken step never leaves a paid instance idle until the cap.
#
# Settings (environment):
#   QCW_IMAGE_DIGEST     engine image digest the archive holds (default: qcw-engine:0.4.0 as benchmarked)
#   QCW_IMAGE_REFERENCE  image reference recorded in each result (default qcw-engine:0.4.0)
#   QCW_ENGINE_ARCHIVE   `docker save <image> | zstd` output (default engine.tar.zst)
#   QCW_SSH_KEY          SSH private key registered with lam.py addkey

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DIGEST=${QCW_IMAGE_DIGEST:-sha256:1b1ab36f63fa462d221d043df6cb87ac4ac80870158e37289288c00cae23a010}
IMAGE_REF=${QCW_IMAGE_REFERENCE:-qcw-engine:0.4.0}
ARCHIVE=${QCW_ENGINE_ARCHIVE:-engine.tar.zst}
K=${QCW_SSH_KEY:-~/.ssh/id_ed25519_qcw_cloud}

# Deadlines inside the cap: stop waiting for jobs, then terminate, then the on-machine timer.
JOBS_END=$((L0 + CAP - 240)); TERM_AT=$((L0 + CAP - 150)); TIMER_AT=$((L0 + CAP - 60))

# A fresh known-hosts file for each run. Cloud providers reuse addresses, and a stale entry in
# ~/.ssh/known_hosts makes the host-key check fail; that is what stopped the first H100 attempt.
export QCW_KH=$PWD/known_hosts_$OUT; : > "$QCW_KH"
S="ssh -i $K -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=$QCW_KH"
mkdir -p "$OUT"

lam() { python "$HERE/lam.py" "$@"; }
log() { echo "$(date -u +%T) $*"; }
now() { date +%s; }
# Terminate and wait for the API to confirm. Only the first output line is parsed, because
# lam.py prints the error body after the status line for an unknown id.
term() {
  log "terminate ($1)"; lam terminate "$ID" | head -1
  for i in $(seq 1 30); do st=$(lam status "$ID" | head -1 | awk '{print $2}'); log "status $st"
    case "$st" in terminating|terminated|None|"") break;; esac; sleep 10; done
  exit 0; }
fail() { term "FAILED: $1"; }
trap 'term "interrupted"' INT TERM

# Wait for the instance, place the termination key, copy the work files, set the on-machine
# timer, record the host and load the engine image. Arguments: files to copy besides bundles/.
setup_instance() {
  until lam status "$ID" | head -1 | grep -q " active "; do
    [ "$(now)" -ge $TERM_AT ] && fail "never became active"; sleep 10; done
  H=$(lam status "$ID" | head -1 | awk '{print $3}'); log "active"
  local ok=0
  for i in $(seq 1 40); do $S ubuntu@"$H" true 2>/dev/null && { ok=1; break; }
    [ "$(now)" -ge $TERM_AT ] && break; sleep 8; done
  [ $ok = 1 ] || fail "ssh never ready"; log "ssh ready"
  lam pushkey "$H" | head -1 | grep -q '^0 ' || fail "could not place the termination key"
  tar czf - bundles -C "$HERE" "$@" selfterm.sh setup.sh | $S ubuntu@"$H" 'tar xzf - && chmod +x *.sh' \
    || fail "copy of bundles failed"
  $S ubuntu@"$H" "sudo bash setup.sh $ID $((TIMER_AT - $(now)))s" | grep -q qcw-selfterm \
    || fail "self-terminate timer not set"
  log "on-machine timer set"
  $S ubuntu@"$H" 'nproc; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader; lscpu | grep "Model name"; free -g | sed -n 2p' \
    > "$OUT/host.txt" || fail "host query failed"
  log "upload start"
  timeout $((JOBS_END - $(now))) $S -c aes128-gcm@openssh.com ubuntu@"$H" 'zstd -d -T0 | sudo docker load' \
    < "$ARCHIVE" || fail "image upload failed"
  $S ubuntu@"$H" "sudo docker image inspect $DIGEST >/dev/null" || fail "image not present after upload"
  log "upload done"
}
