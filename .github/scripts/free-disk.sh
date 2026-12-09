#!/usr/bin/env bash
# Frees disk on a GitHub-hosted Ubuntu runner before an engine image build, and stops with a
# plain message when less than the given number of gigabytes is free afterwards.
# The runner images install toolchains that the engine build never uses (.NET, the Android SDK,
# GHC and the CodeQL bundle); removing them and pruning Docker frees the space Docker needs.
#
# Usage: free-disk.sh GB
set -euo pipefail
need="${1:?usage: free-disk.sh GB}"
sudo rm -rf /usr/share/dotnet /usr/local/lib/android /opt/ghc /usr/local/.ghcup \
  /opt/hostedtoolcache/CodeQL
docker system prune --all --force --volumes >/dev/null
docker_root="$(docker info --format '{{.DockerRootDir}}')"
df -h / "$docker_root"
free=$(( $(df --output=avail -k "$docker_root" | tail -n 1) / 1024 / 1024 ))
echo "Free for Docker ($docker_root): $free GB"
if [ "$free" -lt "$need" ]; then
  echo "The engine image build needs $need GB free; this runner has $free GB." >&2
  exit 1
fi
