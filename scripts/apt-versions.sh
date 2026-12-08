#!/usr/bin/env bash
# Print name=version for the Ubuntu packages the engine image installs, as the Ubuntu snapshot
# service holds them at the given time, for one architecture (amd64 by default, or arm64).
# Usage: bash scripts/apt-versions.sh 20261124T000000Z > container/engine/apt-packages.txt
#        bash scripts/apt-versions.sh 20261124T000000Z arm64 > container/engine/apt-packages-arm64.txt
#
# The amd64 list is resolved in the image's own CUDA base. The arm64 list is resolved on an
# x86-64 machine through apt multiarch (dpkg --add-architecture arm64), so it needs no
# emulation: the snapshot of the primary archive serves both architectures from the same URL
# (docs/evidence/2026-12-04-arm64-inputs). A package built for all architectures, such as
# ca-certificates, has no arm64 candidate, so the script resolves it without the suffix.
set -euo pipefail
snapshot="$1"
arch="${2:-amd64}"
case "$arch" in
  amd64) base="nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a" ;;
  # ubuntu:24.04, the amd64 manifest of the index the arm64 image starts from.
  arm64) base="ubuntu@sha256:b7521181b30c566b297c6b60a0a59124213353c05552c67c76285ffef2866486" ;;
  *) echo "unsupported architecture: $arch (amd64 or arm64)" >&2; exit 1 ;;
esac
MSYS_NO_PATHCONV=1 docker run --rm --entrypoint "" -e SNAPSHOT="$snapshot" -e ARCH="$arch" \
  "$base" bash -c '
  set -euo pipefail
  rm -f /etc/apt/sources.list.d/cuda*.list
  # The same apt setup as the Dockerfile: the snapshot redirects to HTTPS and the plain Ubuntu
  # base has no CA certificates, so TLS peer verification is off for this host only. apt still
  # checks the signed InRelease with the Ubuntu archive keyring.
  printf "Acquire::https::snapshot.ubuntu.com::Verify-Peer \"false\";\n" > /etc/apt/apt.conf.d/99-qcw-snapshot
  printf "Types: deb\nURIs: https://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" "$SNAPSHOT" > /etc/apt/sources.list.d/ubuntu.sources
  if [ "$ARCH" != amd64 ]; then dpkg --add-architecture "$ARCH"; fi
  apt-get update -qq >/dev/null
  candidate() { apt-cache policy "$1" | awk "/Candidate:/ {print \$2}"; }
  echo "# Ubuntu packages of the $ARCH engine image, from snapshot $SNAPSHOT (scripts/apt-versions.sh)."
  for p in python3 python3-venv ca-certificates patch; do
    v="$(candidate "$p:$ARCH")"
    if [ -z "$v" ] || [ "$v" = "(none)" ]; then v="$(candidate "$p")"; fi
    if [ -z "$v" ] || [ "$v" = "(none)" ]; then echo "no $ARCH candidate for $p" >&2; exit 1; fi
    echo "$p=$v"
  done'
