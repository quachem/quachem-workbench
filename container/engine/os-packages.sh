#!/bin/sh
# The operating-system step of both engine bases (os-cpu and os-gpu in the Dockerfile): the
# pinned Ubuntu packages, the unprivileged qcw user and the folders the runner writes to. Both
# bases run the same step, so the core venv, built on os-cpu, finds the same /usr/bin/python3.12
# on either base.
# Usage: sh os-packages.sh <cpu|gpu> <amd64|arm64> <folder holding the lists> <snapshot time>
#        sh os-packages.sh build arm64 <folder> <snapshot time>
# The second form installs only the build tools of the arm64 GPU build stage
# (apt-build-debs-arm64.txt: CMake and gfortran), on a stage that already ran the first form.
#
# apt-packages.txt pins python3, python3-venv, ca-certificates and patch (pip comes from the
# pinned python3-venv, and patch applies the PySCF patch). scripts/apt-debs.sh resolves those
# pins against each pinned base in the Ubuntu snapshot at a fixed time
# (https://snapshot.ubuntu.com) and writes apt-debs-<base>-<arch>.txt: every .deb file that apt
# would install on that base, with its pool path and SHA-256. This step downloads exactly those
# files and installs them, so the build needs no package index and installs the same files on
# every rebuild. tests/engine/test_engine_image.py checks the installed versions.
#
# The snapshot service often answers 500, 502 or 503 for long periods (seen in CI and locally on
# 9 December 2026), so the step tries each file from three sources in turn: the snapshot's
# pool, Launchpad's copy of the primary archive (which keeps every published file) and the live
# archive's pool (archive.ubuntu.com for amd64, ports.ubuntu.com for arm64). When no source
# serves it, the step waits and tries all three again, up to five rounds.
# apt-helper checks every file against its pinned SHA-256 and refuses a mismatch. The SHA-256
# values were read from the archive's signed indexes when the lists were written, so the
# integrity of a file does not depend on the server it came from. The base has no CA
# certificates until this step installs them, so TLS peer verification is off for the snapshot
# and Launchpad hosts during this step only.
set -eu
base="$1"
arch="$2"
lists="$3"
snapshot="$4"
case "$base-$arch" in
  cpu-amd64|gpu-amd64) archive="http://archive.ubuntu.com/ubuntu" ;;
  cpu-arm64|gpu-arm64|build-arm64) archive="http://ports.ubuntu.com/ubuntu-ports" ;;
  *) echo "unsupported base and architecture: $base $arch" >&2; exit 1 ;;
esac
list="$lists/apt-debs-$base-$arch.txt"
if [ "$base" = build ]; then list="$lists/apt-build-debs-$arch.txt"; fi
rm -f /etc/apt/sources.list.d/cuda*.list
debs=/tmp/qcw-debs
mkdir -p "$debs"
chown _apt "$debs" 2>/dev/null || true
helper() {
  /usr/lib/apt/apt-helper -q -o Acquire::Retries=0 \
    -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 \
    -o Acquire::https::snapshot.ubuntu.com::Verify-Peer=false \
    -o Acquire::https::launchpad.net::Verify-Peer=false \
    -o Acquire::https::launchpadlibrarian.net::Verify-Peer=false \
    download-file "$@"
}
# fetch <pool path> <sha256>: download one file to $debs. Each round tries the sources in order
# once, and a round that finds no source waits longer before the next.
fetch() {
  name="${1##*/}"
  # A file in the build's .deb folder (the debs stage in the Dockerfile) is used when its
  # SHA-256 matches, so a download that CI keeps in its cache needs no network.
  if [ -f "$lists/debs/$name" ] && echo "$2  $lists/debs/$name" | sha256sum -c - >/dev/null 2>&1; then
    cp "$lists/debs/$name" "$debs/$name"
    echo "$name from the build's .deb folder"
    return 0
  fi
  for wait in 10 30 60 120 0; do
    for url in "https://snapshot.ubuntu.com/ubuntu/$snapshot/$1" \
               "https://launchpad.net/ubuntu/+archive/primary/+files/$name" \
               "$archive/$1"; do
      if helper "$url" "$debs/$name" "SHA256:$2" >/dev/null 2>&1; then
        echo "$name from $url"
        return 0
      fi
      rm -f "$debs/$name" "$debs/$name.FAILED"
    done
    [ "$wait" -eq 0 ] || { echo "$name: no source answered; retrying in $wait s" >&2; sleep "$wait"; }
  done
  echo "No source served $name with SHA-256 $2." >&2
  return 1
}
files=""
while read -r path sha _; do
  case "$path" in ''|'#'*) continue ;; esac
  fetch "$path" "$sha"
  files="$files $debs/${path##*/}"
done < "$list"
# apt installs the local files in the order their pre-dependencies need. With the package
# indexes removed it knows no other source, so it installs these files and nothing else, and it
# fails if a dependency is missing from the list.
rm -rf /var/lib/apt/lists/*
# shellcheck disable=SC2086
apt-get install -y --no-install-recommends $files
rm -rf "$debs"
if [ "$base" = build ]; then exit 0; fi

# The engine runs as an unprivileged user. HOME and the CuPy kernel cache are writable by any
# UID, because on Linux the executor runs the container as the researcher's own UID so that the
# files it writes into the bundle belong to them. The executor mounts the named volume
# qcw-cupy-cache at /cache, which Docker fills from this directory on first use.
useradd --uid 10001 --user-group --create-home --home-dir /home/qcw qcw
chmod 1777 /home/qcw
mkdir -p /cache/cupy /bundle
chmod 1777 /cache /cache/cupy
