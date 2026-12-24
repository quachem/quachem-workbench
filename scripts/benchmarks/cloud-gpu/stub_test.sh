#!/bin/bash
# Runs bench_on_instance.sh and parallel_on_instance.sh locally with the stub docker,
# nvidia-smi and python3 commands in stubs/, in a temporary HOME, so changes to the on-instance
# scripts can be checked without renting a GPU. The stub docker run sleeps 2 to 4 s, fails for
# the copy 02-c2 and sleeps 30 s more for L304, which exceeds the 5 s limit given here.
# Usage: stub_test.sh   (prints the summaries and the time log, and keeps the temporary HOME)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(mktemp -d)
mkdir -p "$T/bundles"
for d in 15 12 05 02 14 04 00 L168 L304; do
  mkdir -p "$T/bundles/$d"; echo '{"image": {"digest": "sha256:'"$(printf '0%.0s' $(seq 64))"'"}}' > "$T/bundles/$d/bundle.json"
done
cp "$HERE"/parallel_on_instance.sh "$HERE"/bench_on_instance.sh "$HERE"/summarise.py "$T/"
chmod +x "$HERE"/stubs/*
HOME=$T PATH="$HERE/stubs:$PATH" N_LIST="4 8" LARGE="L168 L304" \
  bash "$T/bench_on_instance.sh" "sha256:$(printf 'a%.0s' $(seq 64))" 5
echo "--- p1-summary.txt"; cat "$T/logs/p1-summary.txt"
echo "--- p2-summary.txt"; cat "$T/logs/p2-summary.txt"
echo "--- p2-L304/times.txt (expect exit 124)"; cat "$T/logs/p2-L304/times.txt"
ls "$T/logs"
echo "temporary HOME: $T"
