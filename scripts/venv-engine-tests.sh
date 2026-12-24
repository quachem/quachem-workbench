#!/usr/bin/env bash
# Run the runner's CPU engine tests in a plain Python environment, outside the engine image, with
# the oldest package versions the runner supports (tests/engine/floor-requirements.txt). This is
# how a cluster-software target runs the runner: the repository's src/ on PYTHONPATH, as the
# shipped runner files are, and QCW_ENVIRONMENT_PATH naming the environment.
# Needs Linux and Python 3.12 or later (PySCF publishes Linux and macOS wheels only). Arguments go
# to pytest; for example: bash scripts/venv-engine-tests.sh -k water
# QCW_FLOOR_VENV names the venv folder (default: .venv-floor in the repository, which git ignores).
# Locally, without Linux: docker run --rm -v "$PWD:/repo" -w /repo -e QCW_FLOOR_VENV=/tmp/floor
#   python:3.12-slim bash scripts/venv-engine-tests.sh
set -euo pipefail
cd "$(dirname "$0")/.."
venv="${QCW_FLOOR_VENV:-$PWD/.venv-floor}"
python3 -m venv "$venv"
"$venv/bin/python" -m pip install -q --upgrade pip
"$venv/bin/python" -m pip install -q -r tests/engine/floor-requirements.txt
"$venv/bin/python" -m pip list --format=freeze | grep -iE '^(pyscf|numpy|scipy|pydantic|geometric|basis.set.exchange|pyscf.dispersion)=='
QCW_ENVIRONMENT_PATH="$venv" PYTHONPATH="$PWD/src" OMP_NUM_THREADS="$(nproc)" \
  "$venv/bin/python" -m pytest -p no:cacheprovider tests/engine -m "not gpu" "$@"
