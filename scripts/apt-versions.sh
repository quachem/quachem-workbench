#!/usr/bin/env bash
# Print name=version for the Ubuntu packages the engine image installs, as the Ubuntu snapshot
# service holds them at the given time. Output goes to container/engine/apt-packages.txt.
# Usage: bash scripts/apt-versions.sh 20261124T000000Z > container/engine/apt-packages.txt
set -euo pipefail
snapshot="$1"
base="nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a"
MSYS_NO_PATHCONV=1 docker run --rm --entrypoint "" -e SNAPSHOT="$snapshot" "$base" bash -c '
  rm -f /etc/apt/sources.list.d/cuda*.list
  printf "Types: deb\nURIs: http://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" "$SNAPSHOT" > /etc/apt/sources.list.d/ubuntu.sources
  apt-get update -qq >/dev/null
  echo "# Ubuntu packages of the engine image, from snapshot $SNAPSHOT (scripts/apt-versions.sh)."
  for p in python3 python3-venv ca-certificates; do
    echo "$p=$(apt-cache policy "$p" | awk "/Candidate:/ {print \$2}")"
  done'
