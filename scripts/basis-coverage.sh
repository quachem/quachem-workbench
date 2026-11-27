#!/usr/bin/env bash
# Regenerate src/qchem_workbench/core/basis_coverage.json from the engine-test image. Run it
# after any change to the engine pins; tests/engine/test_engine_basis.py fails until it is run.
set -euo pipefail
# QCW_ENGINE_TEST_TAG names the image, as in scripts/engine-tests.sh.
tag="${QCW_ENGINE_TEST_TAG:-qcw-engine-test:dev}"
cd "$(dirname "$0")/.."
docker build -f container/engine/Dockerfile --target engine-test -t "$tag" .
repo="$PWD"
if command -v cygpath >/dev/null 2>&1; then repo="$(cygpath -w "$PWD")"; fi
MSYS_NO_PATHCONV=1 docker run --rm --network none -v "$repo":/repo -w /repo \
  "$tag" python scripts/basis_coverage.py > src/qchem_workbench/core/basis_coverage.json
