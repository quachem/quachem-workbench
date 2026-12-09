#!/usr/bin/env bash
# Print name=version for the Ubuntu packages the engine image installs, as the Ubuntu snapshot
# service holds them at the given time. Run it when moving to a new snapshot time, then run
# scripts/apt-debs.sh to write the .deb lists that the image installs for these pins.
# Usage: bash scripts/apt-versions.sh 20261124T000000Z > container/engine/apt-packages.txt
#
# The versions are resolved in the image's CUDA base. The arm64 image installs the same
# versions, and scripts/apt-debs.sh fails when one of them has no arm64 file.
set -euo pipefail
snapshot="$1"
base="nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a"
MSYS_NO_PATHCONV=1 docker run --rm --entrypoint "" -e SNAPSHOT="$snapshot" "$base" bash -c '
  set -euo pipefail
  rm -f /etc/apt/sources.list.d/cuda*.list
  # The snapshot redirects to HTTPS and the base may have no CA certificates, so TLS peer
  # verification is off for this host only. apt still checks the signed InRelease with the
  # Ubuntu archive keyring.
  printf "Acquire::https::snapshot.ubuntu.com::Verify-Peer \"false\";\n" > /etc/apt/apt.conf.d/99-qcw-snapshot
  printf "Types: deb\nURIs: https://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" "$SNAPSHOT" > /etc/apt/sources.list.d/ubuntu.sources
  apt-get update -qq >/dev/null
  echo "# Ubuntu packages of the engine image, from snapshot $SNAPSHOT (scripts/apt-versions.sh)."
  echo "# scripts/apt-debs.sh writes the .deb files each base installs for them (apt-debs-*.txt)."
  for p in python3 python3-venv ca-certificates patch; do
    v="$(apt-cache policy "$p" | awk "/Candidate:/ {print \$2}")"
    if [ -z "$v" ] || [ "$v" = "(none)" ]; then echo "no candidate for $p" >&2; exit 1; fi
    echo "$p=$v"
  done'
