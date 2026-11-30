#!/usr/bin/env bash
# Start, check or stop the containerised Slurm test cluster (container/slurm-test).
#
#   bash scripts/slurm-test-cluster.sh up      build the image, start the cluster, wait until
#                                              Slurm and accounting answer, write .state/
#   bash scripts/slurm-test-cluster.sh status  show the containers and sinfo
#   bash scripts/slurm-test-cluster.sh down    stop the cluster and remove its containers,
#                                              network and volume
#
# `up` writes container/slurm-test/.state/cluster.json (host, port, user, key file, host key,
# remote root) and the test user's private key, which tests/slurm_cluster reads. Set
# QCW_SLURMTEST_SSH_BIND=0.0.0.0 and QCW_SLURMTEST_SSH_PORT=<port> to reach the cluster from
# another machine, and QCW_SLURMTEST_HOST to the address written into cluster.json.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
# Docker on Windows takes C:/... paths, which Git Bash would otherwise rewrite.
if command -v cygpath >/dev/null 2>&1; then here="$(cygpath -m "$here")"; fi
dir="$here/container/slurm-test"
state="$dir/.state"
compose=(docker compose -f "$dir/compose.yaml")
export MSYS_NO_PATHCONV=1

case "${1:-}" in
  up)
    # QCW_SLURMTEST_PREBUILT=1 starts the cluster from an image already loaded (CI restores it
    # from its cache), without building it again.
    if [ "${QCW_SLURMTEST_PREBUILT:-}" = 1 ]; then
      "${compose[@]}" up -d
    else
      "${compose[@]}" up -d --build
    fi
    # The login node's health check passes once the compute node is idle and accounting knows
    # the test user (compose.yaml). This loop waits for it, as `up --wait` does in newer Compose.
    for _ in $(seq 150); do
      health="$(docker inspect -f '{{.State.Health.Status}}' qcw-slurmtest-ctl 2>/dev/null || true)"
      c1="$(docker inspect -f '{{.State.Status}}' qcw-slurmtest-c1 2>/dev/null || true)"
      [ "$health" = healthy ] && break
      if [ "$c1" = exited ] || [ "$health" = unhealthy ]; then break; fi
      sleep 2
    done
    if [ "$health" != healthy ]; then
      echo "The Slurm test cluster did not start (login node: ${health:-missing}, compute node: ${c1:-missing})." >&2
      docker logs --tail 20 qcw-slurmtest-c1 >&2 || true
      exit 1
    fi
    mkdir -p "$state"
    rm -f "$state/id_ed25519"
    docker exec qcw-slurmtest-ctl cat /home/qcwtest/.ssh/id_ed25519 > "$state/id_ed25519"
    chmod 600 "$state/id_ed25519" 2>/dev/null || true
    host_key="$(docker exec qcw-slurmtest-ctl cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"
    published="$("${compose[@]}" port ctl 22)"
    port="${published##*:}"
    host="${QCW_SLURMTEST_HOST:-127.0.0.1}"
    cat > "$state/cluster.json" <<JSON
{"host": "$host", "port": $port, "username": "qcwtest", "identity_file": "id_ed25519",
 "host_key": "$host_key", "remote_root": "/home/qcwtest/qcw", "partition": "compute",
 "slurm_version": "$(docker exec qcw-slurmtest-ctl sinfo -V | cut -d' ' -f2)"}
JSON
    echo "Slurm test cluster is up: ssh on $host:$port; details in $state/cluster.json"
    ;;
  status)
    "${compose[@]}" ps
    docker exec qcw-slurmtest-ctl sinfo || true
    ;;
  down)
    "${compose[@]}" down --volumes --remove-orphans
    rm -rf "$state"
    ;;
  *)
    echo "usage: $0 up|status|down" >&2
    exit 64
    ;;
esac
