#!/usr/bin/env bash
# Start or stop a real Open OnDemand website in front of the Slurm test cluster
# (container/portal-test). Start the cluster first: bash scripts/slurm-test-cluster.sh up
#
#   bash scripts/portal-test.sh up [version]  build and start the website; version is 4.2
#                                             (default), 4.1, 4.0 or 3.1
#   bash scripts/portal-test.sh down          stop it and remove its container
#
# The website is at http://localhost:8080 on this computer only, and its test account is
# ood@localhost with the password "password". tests/slurm_cluster/test_portal.py uses it.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
if command -v cygpath >/dev/null 2>&1; then here="$(cygpath -m "$here")"; fi
export MSYS_NO_PATHCONV=1
name=qcw-portaltest

case "${1:-}" in
  up)
    version="${2:-4.2}"
    case "$version" in
      3.1) release=3.1.2 ;;
      *) release="$version.0" ;;
    esac
    docker build -q --build-arg "OOD_RELEASE=$release" -t "$name:$version" "$here/container/portal-test"
    docker rm -f "$name" >/dev/null 2>&1 || true
    docker run -d --name "$name" --network qcw-slurmtest-net -v qcw-slurmtest-home:/home \
      -p 127.0.0.1:8080:8080 "$name:$version" >/dev/null
    for _ in $(seq 60); do
      if curl -fsL -o /dev/null http://localhost:8080/ 2>/dev/null; then
        echo "Open OnDemand $version is up at http://localhost:8080"
        exit 0
      fi
      sleep 1
    done
    echo "The website did not start." >&2
    docker logs --tail 20 "$name" >&2
    exit 1
    ;;
  down)
    docker rm -f "$name"
    ;;
  *)
    sed -n '2,11p' "$0" >&2
    exit 2
    ;;
esac
