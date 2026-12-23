#!/usr/bin/env bash
# Write the lists of Ubuntu .deb files that an image installs: every package that apt would
# install for the pins in its apt-packages.txt, with its pool path and SHA-256, for each base
# the image starts from.
# Usage: bash scripts/apt-debs.sh 20261124T000000Z                 the engine image
#        bash scripts/apt-debs.sh 20261124T000000Z engine-sources  the engine's source list only
#        bash scripts/apt-debs.sh 20261124T000000Z gpu-build-arm64 the arm64 GPU build tools
#        bash scripts/apt-debs.sh 20261125T000000Z slurm-test      the Slurm test cluster's image
#
# engine:     container/engine/apt-debs-<base>-<arch>.txt, which container/engine/os-packages.sh
#             installs, and then container/engine/source-debs.txt as engine-sources writes it.
# gpu-build-arm64: container/engine/apt-build-debs-arm64.txt, the build tools of the arm64 GPU
#             build stage (apt-packages-build.txt), which os-packages.sh installs there. It runs
#             the arm64 CUDA base, so it needs an arm64 machine (CI's arm64 runner) or emulation.
# engine-sources: container/engine/source-debs.txt from the engine's apt-debs lists: the source
#             package of every binary package in them (apt-cache show, the Source field) and the
#             files of each source package (.dsc, original and Debian tarballs) with their pool
#             path and SHA-256 from the snapshot's signed Sources indexes. scripts/engine_sources.py
#             index then writes the images' source links from it.
# slurm-test: container/slurm-test/apt-debs-amd64.txt, which container/slurm-test/install-debs.sh
#             installs.
#
# The amd64 lists come from apt's own install plan in each pinned base image (the plain Ubuntu
# base for the cpu images, the CUDA base for the gpu images), so each list is exactly the set
# missing from that base. Each arm64 list takes the same package versions as the amd64 list of
# its base and reads their arm64 files from the same snapshot through apt multiarch
# (dpkg --add-architecture arm64), so it runs on an x86-64 machine with no emulation; it fails
# when a version has no arm64 file. The pinned CUDA base is one multi-architecture index whose
# amd64 and arm64 images come with the same Ubuntu packages, and the image build fails if an
# arm64 list misses a dependency. The build tools' list is apt's install plan on the CUDA base
# for apt-packages.txt and apt-packages-build.txt together in the arm64 CUDA base, less the
# packages of the arm64 gpu list, because the build stage starts from the gpu base after the gpu
# list is installed. The SHA-256 of each file comes from the snapshot's package
# indexes, which apt checks against the archive's signed InRelease.
# The snapshot service often answers 500, 502 or 503 for a while, so the index update is
# retried for up to an hour.
set -euo pipefail
snapshot="$1"
target="${2:-engine}"
cd "$(dirname "$0")/.."
engine=container/engine
slurm=container/slurm-test
# ubuntu:24.04, the amd64 manifest of the index in the Dockerfile.
cpu_base="ubuntu@sha256:b7521181b30c566b297c6b60a0a59124213353c05552c67c76285ffef2866486"
# ubuntu:24.04, the index in container/slurm-test/Dockerfile (run for amd64).
slurm_base="ubuntu:24.04@sha256:562111b88caa79c71391c0c4d3c2114a7d5c35915c20561fd893cb1e07929e6b"
gpu_base="nvidia/cuda:12.6.3-devel-ubuntu24.04@sha256:392c0df7b577ecae17a17f6ba7f2009c217bb4422f8431c053ae9af61a8c148a"

# The script run inside a container of a base. Its first argument is closure, arm64 or sources.
# closure: print "<pool path> <sha256> <name>=<version>" for every package apt installs for the
#          pins (read from stdin), in apt's order.
# arm64:   read a closure list from stdin and print the arm64 file of each of its packages.
# sources: read closure lists from stdin and print "binary <name>=<version> <source>=<version>"
#          for each package, then "<pool path> <sha256> <source>=<version>" for each file of each
#          source package.
inner='
set -euo pipefail
mode="$1"
input="$(cat)"
types=deb
if [ "$mode" = sources ]; then types="deb deb-src"; fi
rm -f /etc/apt/sources.list.d/cuda*.list
printf "Acquire::https::snapshot.ubuntu.com::Verify-Peer \"false\";\nAcquire::Retries \"5\";\n" > /etc/apt/apt.conf.d/99-qcw
printf "Types: %s\nURIs: https://snapshot.ubuntu.com/ubuntu/%s\nSuites: noble noble-updates noble-security\nComponents: main universe\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" "$types" "$SNAPSHOT" > /etc/apt/sources.list.d/ubuntu.sources
if [ "$mode" = arm64 ]; then dpkg --add-architecture arm64; fi
attempt=1
until apt-get update -qq >/dev/null 2>&1; do
  if [ "$attempt" -ge 60 ]; then echo "the snapshot did not serve its indexes" >&2; exit 1; fi
  echo "apt-get update failed (attempt $attempt); retrying in 60 s" >&2
  attempt=$((attempt + 1)); sleep 60
done
# The Inst line of an upgrade can end with the packages it breaks until they are upgraded too
# ("Inst gcc-14-base [old] (new ... [arm64]) [libgcc-s1:arm64 ]"), so the trailing list is
# allowed.
# Filename and SHA-256 of one package version from the indexes, or nothing.
file() { apt-cache show "$1" 2>/dev/null | awk "/^Filename:/ {f=\$2} /^SHA256:/ {s=\$2} /^$/ {if (f) exit} END {if (f && s) print f, s}"; }
if [ "$mode" = closure ]; then
  pins="$(printf "%s\n" "$input" | grep -v "^#" | grep .)"
  plan="$(apt-get install -s -y --no-install-recommends $pins | sed -n "s/^Inst \([^ ]*\) \(\[[^]]*\] \)\?(\([^ ]*\) .*\[\([^]]*\)\])\( \[[^]]*\]\)\?$/\1 \3 \4/p")"
  [ -n "$plan" ] || { echo "apt plans no packages" >&2; exit 1; }
  # Every Inst line must have been read, or the list would miss a package.
  insts="$(apt-get install -s -y --no-install-recommends $pins | grep -c "^Inst ")"
  [ "$insts" = "$(printf "%s\n" "$plan" | grep -c .)" ] \
    || { echo "apt plans $insts packages, and only some Inst lines were read" >&2; exit 1; }
  printf "%s\n" "$plan" | while read -r name version arch; do
    found="$(file "$name:$arch=$version")"
    [ -n "$found" ] || found="$(file "$name=$version")"
    [ -n "$found" ] || { echo "no index entry for $name=$version ($arch)" >&2; exit 1; }
    echo "$found $name=$version"
  done
  for pin in $pins; do
    printf "%s\n" "$plan" | awk -v p="$pin" "\$1\"=\"\$2 == p {ok=1} END {exit !ok}" \
      || dpkg-query -W -f="\${Package}=\${Version}\n" "${pin%%=*}" 2>/dev/null | grep -qx "$pin" \
      || { echo "$pin is neither installed nor planned" >&2; exit 1; }
  done
elif [ "$mode" = sources ]; then
  # The source package of a binary package is its Source field, which also names the source
  # version when that differs from the binary version, or else the binary package itself.
  : > /tmp/binaries
  for pin in $(printf "%s\n" "$input" | grep -v "^#" | awk "NF {print \$3}" | sort -u); do
    entry="$(apt-cache show "$pin" 2>/dev/null | awk "/^\$/ {exit} {print}")"
    [ -n "$entry" ] || { echo "no index entry for $pin" >&2; exit 1; }
    field="$(printf "%s\n" "$entry" | sed -n "s/^Source: //p")"
    name="${field%% *}"; name="${name:-${pin%%=*}}"
    case "$field" in
      *"("*")") version="${field#*(}"; version="${version%)}" ;;
      *) version="${pin#*=}" ;;
    esac
    echo "binary $pin $name=$version" >> /tmp/binaries
  done
  cat /tmp/binaries
  # The files of one source version: its Sources entry names the folder and each file with its
  # SHA-256.
  cat > /tmp/files.awk <<"AWK"
function emit(  f) {
  if (pkg == p && ver == v) for (f in files) print dir "/" f, files[f], s
  delete files; pkg = ""; ver = ""; sums = 0
}
/^Package:/ {pkg = $2}
/^Version:/ {ver = $2}
/^Directory:/ {dir = $2}
/^[^ ]/ {sums = ($1 == "Checksums-Sha256:")}
/^ / && sums {files[$3] = $1}
/^$/ {emit()}
END {emit()}
AWK
  for source in $(awk "{print \$3}" /tmp/binaries | sort -u); do
    found="$(apt-cache showsrc --only-source "${source%%=*}" \
      | awk -v p="${source%%=*}" -v v="${source#*=}" -v s="$source" -f /tmp/files.awk | sort -u)"
    case "$found" in
      *".dsc "*) ;;
      *) echo "no source files for $source" >&2; exit 1 ;;
    esac
    printf "%s\n" "$found"
  done
else
  printf "%s\n" "$input" | grep -v "^#" | while read -r path sha pin; do
    case "$path" in
      *_all.deb) echo "$path $sha $pin" ;;
      *) found="$(file "${pin%%=*}:arm64=${pin#*=}")"
         [ -n "$found" ] || { echo "no arm64 file for $pin" >&2; exit 1; }
         echo "$found $pin" ;;
    esac
  done
fi
'

header() {  # header <installer> <base>
  echo "# The Ubuntu .deb files that $1 installs on $2,"
  echo "# from snapshot $snapshot of https://snapshot.ubuntu.com/ubuntu, in apt's install order:"
  echo "# <pool path> <sha256> <package>=<version>. Written by scripts/apt-debs.sh from apt-packages.txt."
}
run() {  # run <base> <mode> [platform] < input
  MSYS_NO_PATHCONV=1 docker run --rm -i --platform "${3:-linux/amd64}" --entrypoint "" \
    -e SNAPSHOT="$snapshot" "$1" bash -c "$inner" inner "$2"
}

# source-debs.txt: the source of every package in the engine's apt-debs lists, read through the
# plain base (the source indexes are the same for every base and architecture).
write_sources() {
  local out
  out="$(cat "$engine"/apt-debs-*.txt | run "$cpu_base" sources)"
  {
    echo "# The Ubuntu source packages of every .deb file in container/engine/apt-debs-*.txt, from snapshot"
    echo "# $snapshot of https://snapshot.ubuntu.com/ubuntu. Written by scripts/apt-debs.sh."
    echo "# binary <package>=<version> <source>=<version>: the source package each binary package is built from."
    printf '%s\n' "$out" | grep '^binary ' | LC_ALL=C sort
    echo "# <pool path> <sha256> <source>=<version>: the files of each source package."
    printf '%s\n' "$out" | grep -v '^binary ' | LC_ALL=C sort -k3,3 -k1,1
  } > "$engine/source-debs.txt"
  wc -l "$engine/source-debs.txt"
}


case "$target" in
  engine)
    cpu="$(run "$cpu_base" closure < "$engine/apt-packages.txt")"
    gpu="$(run "$gpu_base" closure < "$engine/apt-packages.txt")"
    arm="$(printf '%s\n' "$cpu" | run "$cpu_base" arm64)"
    gpu_arm="$(printf '%s\n' "$gpu" | run "$cpu_base" arm64)"
    installer="$engine/os-packages.sh"
    { header "$installer" "the plain Ubuntu base for amd64 (engine-cpu)"; printf '%s\n' "$cpu"; } > "$engine/apt-debs-cpu-amd64.txt"
    { header "$installer" "the CUDA base for amd64 (engine-gpu)"; printf '%s\n' "$gpu"; } > "$engine/apt-debs-gpu-amd64.txt"
    { header "$installer" "the plain Ubuntu base for arm64 (engine-cpu)"; printf '%s\n' "$arm"; } > "$engine/apt-debs-cpu-arm64.txt"
    { header "$installer" "the CUDA base for arm64 (engine-gpu)"; printf '%s\n' "$gpu_arm"; } > "$engine/apt-debs-gpu-arm64.txt"
    wc -l "$engine"/apt-debs-*.txt
    write_sources
    ;;
  gpu-build-arm64)
    # apt's own install plan in the arm64 CUDA base, because the build tools' dependencies differ
    # by architecture (gcc-13-aarch64-linux-gnu for gcc-13-x86-64-linux-gnu, no libquadmath0).
    tools="$(cat "$engine/apt-packages.txt" "$engine/apt-packages-build.txt" \
      | run "$gpu_base" closure linux/arm64)"
    tools="$(printf '%s\n' "$tools" | awk 'NR == FNR {have[$3] = 1; next} !($3 in have)' \
      <(grep -v '^#' "$engine/apt-debs-gpu-arm64.txt") -)"
    { header "$engine/os-packages.sh" "the arm64 CUDA base after apt-debs-gpu-arm64.txt (the build stage gpu-build-arm64; build tools only, never in an image)"
      printf '%s\n' "$tools"; } > "$engine/apt-build-debs-arm64.txt"
    wc -l "$engine/apt-build-debs-arm64.txt"
    ;;
  engine-sources)
    write_sources
    ;;
  slurm-test)
    debs="$(run "$slurm_base" closure < "$slurm/apt-packages.txt")"
    { header "$slurm/install-debs.sh" "the Ubuntu base for amd64"; printf '%s\n' "$debs"; } > "$slurm/apt-debs-amd64.txt"
    wc -l "$slurm/apt-debs-amd64.txt"
    ;;
  *) echo "unknown image: $target (engine, engine-sources, gpu-build-arm64 or slurm-test)" >&2; exit 64 ;;
esac
