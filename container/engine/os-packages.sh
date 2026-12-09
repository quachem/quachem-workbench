#!/bin/sh
# The operating-system step of both engine bases (os-cpu and os-gpu in the Dockerfile): the
# pinned Ubuntu packages for one architecture, the unprivileged qcw user and the folders the
# runner writes to. Both bases run the same step, so the core venv, built on os-cpu, finds the
# same /usr/bin/python3.12 on either base.
# Usage: sh os-packages.sh <amd64|arm64> <folder holding the apt lists> <snapshot time>
#
# Ubuntu packages come from the Ubuntu snapshot service at a fixed time, so a rebuild installs
# the same versions (https://snapshot.ubuntu.com). The snapshot of the primary archive serves
# both amd64 and arm64, so only the pinned list differs by architecture. The CUDA apt source is
# removed because the image installs no CUDA packages beyond the base. The lists pin the
# versions, and tests/engine/test_engine_image.py checks them. pip comes from the pinned
# python3-venv, and patch applies the PySCF patch.
# The snapshot redirects to HTTPS, and plain Ubuntu has no CA certificates until this step
# installs them, so apt skips TLS peer verification for snapshot.ubuntu.com during this step
# only. apt still checks the InRelease signature with the Ubuntu archive keyring and each
# package's SHA-256 from the signed indexes.
set -eu
arch="$1"
lists="$2"
snapshot="$3"
case "$arch" in
  amd64) list="$lists/apt-packages.txt" ;;
  arm64) list="$lists/apt-packages-arm64.txt" ;;
  *) echo "unsupported architecture: $arch" >&2; exit 1 ;;
esac
rm -f /etc/apt/sources.list.d/cuda*.list
printf 'Acquire::https::snapshot.ubuntu.com::Verify-Peer "false";\n' > /etc/apt/apt.conf.d/99-qcw-snapshot
# The snapshot service often answers 500, 502 or 503 for a while (seen in CI on 2026-12-09), so
# apt retries each download with a growing delay, and the index update runs up to five times.
printf 'Acquire::Retries "8";\n' >/etc/apt/apt.conf.d/99-qcw-retries
printf 'Types: deb\nURIs: https://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n' "$snapshot" > /etc/apt/sources.list.d/ubuntu.sources
attempt=1
until apt-get update; do
  if [ "$attempt" -ge 5 ]; then
    echo "The Ubuntu snapshot service did not serve the package indexes after $attempt attempts." >&2
    exit 1
  fi
  attempt=$((attempt + 1))
  sleep 60
done
grep -v '^#' "$list" | xargs apt-get install -y --no-install-recommends
rm -f /etc/apt/apt.conf.d/99-qcw-snapshot /etc/apt/apt.conf.d/99-qcw-retries
rm -rf /var/lib/apt/lists/*

# The engine runs as an unprivileged user. HOME and the CuPy kernel cache are writable by any
# UID, because on Linux the executor runs the container as the researcher's own UID so that the
# files it writes into the bundle belong to them. The executor mounts the named volume
# qcw-cupy-cache at /cache, which Docker fills from this directory on first use.
useradd --uid 10001 --user-group --create-home --home-dir /home/qcw qcw
chmod 1777 /home/qcw
mkdir -p /cache/cupy /bundle
chmod 1777 /cache /cache/cupy
