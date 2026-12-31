#!/usr/bin/env bash
# Installs the Quachem engine's Python packages in one folder that every user of a cluster can
# read, and writes a module file for them. README.md describes each step and how to do the same
# with your own tools.
#
#   ./install.sh --prefix /apps/quachem --dry-run    print every package and command, run nothing
#   ./install.sh --prefix /apps/quachem              install
#
# Options:
#   --prefix DIR      where to install (required); needs no root if you can write there
#   --python PATH     the Python to use, 3.12 or 3.13 (default: python3)
#   --index-url URL   a mirror of pypi.org to download from
#   --gpu             also install the GPU packages (x86-64, CUDA 12); nobody has tested this yet
#   --dry-run         print every package and command, and run nothing
#
# It writes only below DIR: DIR/VERSION and DIR/modulefiles/quachem-engine/VERSION.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
version=$(cat "$here/VERSION")
prefix='' python=python3 index=https://pypi.org/simple gpu=no dry_run=no

stop() { echo "install.sh: $1" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case $1 in
    --prefix) prefix=${2:?--prefix needs a folder}; shift ;;
    --python) python=${2:?--python needs a path}; shift ;;
    --index-url) index=${2:?--index-url needs an address}; shift ;;
    --gpu) gpu=yes ;;
    --dry-run) dry_run=yes ;;
    *) stop "unknown option $1; the options are listed at the top of this file" ;;
  esac
  shift
done

# Print a command, and run it unless this is a dry run.
run() {
  printf '+'
  for word in "$@"; do
    case $word in *[!A-Za-z0-9_./:=,-]*) printf " '%s'" "$word" ;; *) printf ' %s' "$word" ;; esac
  done
  echo
  if [ "$dry_run" = no ]; then "$@"; fi
}

[[ $prefix =~ ^/[A-Za-z0-9_./-]+$ ]] || stop "--prefix must be an absolute path without spaces"
root=$prefix/$version
modulefile=$prefix/modulefiles/quachem-engine/$version
[ ! -e "$root" ] || stop "$root already exists; remove it to install this version again"
"$python" -c 'import sys; sys.exit(sys.version_info[:2] not in ((3, 12), (3, 13)))' ||
  stop "$python is not Python 3.12 or 3.13; name one with --python"
locks=(build.lock requirements.lock)
if [ "$gpu" = yes ]; then
  [ "$(uname -m)" = x86_64 ] || stop "the GPU packages are for x86-64"
  locks+=(gpu.lock)
fi

echo "Packages, from $index unless an address is given:"
(cd "$here" && sed -n '/win32/d; s/^\([A-Za-z0-9_.-]*\) *\(==\|@\) *\([^ ;]*\).*/  \1 \3/p' "${locks[@]}")

# Settings of your own pip and Python stay out of the installation.
unset PYTHONPATH PYTHONHOME "${!PIP_@}"
export PIP_CONFIG_FILE=/dev/null
umask 022

run mkdir -p "$root" "$(dirname "$modulefile")"
run "$python" -m venv "$root"
# pip checks the SHA-256 of every file against the lock files and adds no other package. It takes
# ready-made wheels, except for two packages of plain Python that are published only as source.
pip=("$root/bin/python" -m pip install --no-cache-dir --no-deps --require-hashes
     --index-url "$index" --only-binary :all:)
run "${pip[@]}" -r "$here/build.lock"
run "${pip[@]}" --no-binary geometric,pyscf-properties --no-build-isolation \
  -r "$here/requirements.lock"
if [ "$gpu" = yes ]; then run "${pip[@]}" -r "$here/gpu.lock"; fi

# A small calculation shows that the packages work before the module becomes visible.
run env OMP_NUM_THREADS=1 "$root/bin/python" -c \
  'import pyscf; print("H2 energy:", pyscf.M(atom="H 0 0 0; H 0 0 0.74").RHF().run().e_tot)'

echo "+ write $modulefile"
if [ "$dry_run" = no ]; then
  sed "s#^set root .*#set root $root#" "$here/quachem-engine.tcl" > "$modulefile"
  echo "Installed. Add $prefix/modulefiles to the cluster's MODULEPATH, then: module load quachem-engine/$version"
fi
