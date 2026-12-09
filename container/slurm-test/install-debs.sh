#!/bin/sh
# Install the Slurm test cluster image's Ubuntu packages (test infrastructure only).
# Usage: sh install-debs.sh <list> <snapshot time>
#
# apt-packages.txt pins the packages the image asks for, and scripts/apt-debs.sh (slurm-test)
# resolves those pins against the Dockerfile's pinned base in the Ubuntu snapshot and writes
# apt-debs-amd64.txt: every .deb file apt would install, with its pool path and SHA-256 from the
# snapshot's signed indexes. This step downloads exactly those files and installs them, so the
# build reads no package index and installs the same files on every rebuild.
#
# The download follows container/engine/os-packages.sh. The snapshot service often answers 500,
# 502 or 503 for long periods, so each file is tried from the snapshot's pool, Launchpad's copy
# of the primary archive and archive.ubuntu.com's pool in turn (which drops a version once a
# newer one is published), in up to seven rounds with growing waits. apt-helper refuses a file
# whose SHA-256 differs from the list. The base has no CA certificates until this step installs
# them, so TLS peer verification is off for the snapshot and Launchpad hosts during this step
# only; the pinned SHA-256 carries the integrity check.
#
# Eight files download at once (xargs -P 8), because a source that fails can take a minute per
# file to give up: one file at a time, a build during the outage of 9 December 2026 took 36
# minutes, longer than the CI job's limit.
set -eu
if [ "$1" = fetch ]; then  # sh install-debs.sh fetch <snapshot time> <pool path> <sha256>
  snapshot="$2"
  path="$3"
  sha="$4"
  name="${path##*/}"
  debs=/tmp/qcw-debs
  for wait in 10 30 60 120 240 300 0; do
    for url in "https://snapshot.ubuntu.com/ubuntu/$snapshot/$path" \
               "https://launchpad.net/ubuntu/+archive/primary/+files/$name" \
               "http://archive.ubuntu.com/ubuntu/$path"; do
      if /usr/lib/apt/apt-helper -q -o Acquire::Retries=0 \
           -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 \
           -o Acquire::https::snapshot.ubuntu.com::Verify-Peer=false \
           -o Acquire::https::launchpad.net::Verify-Peer=false \
           -o Acquire::https::launchpadlibrarian.net::Verify-Peer=false \
           download-file "$url" "$debs/$name" "SHA256:$sha" >/dev/null 2>&1; then
        echo "$name from $url"
        exit 0
      fi
      rm -f "$debs/$name" "$debs/$name.FAILED"
    done
    [ "$wait" -eq 0 ] || { echo "$name: no source answered; retrying in $wait s" >&2; sleep "$wait"; }
  done
  echo "No source served $name with SHA-256 $sha." >&2
  exit 1
fi

list="$1"
snapshot="$2"
debs=/tmp/qcw-debs
mkdir -p "$debs"
chown _apt "$debs" 2>/dev/null || true
grep -v '^#' "$list" | grep . | cut -d' ' -f1,2 \
  | xargs -P 8 -L 1 sh "$0" fetch "$snapshot" \
  || { echo "Some .deb files could not be downloaded; see the messages above." >&2; exit 1; }
files="$(grep -v '^#' "$list" | grep . | cut -d' ' -f1 | sed "s|^.*/|$debs/|")"
# With the package indexes removed apt knows no other source, so it installs these files and
# nothing else, in the order their pre-dependencies need, and fails if one is missing.
rm -rf /var/lib/apt/lists/*
# shellcheck disable=SC2086
apt-get install -y --no-install-recommends $files
rm -rf "$debs"
