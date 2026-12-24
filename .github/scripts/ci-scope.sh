#!/usr/bin/env bash
# Decides which test jobs a run needs, and writes tested=, code=, web=, slurm= and engine= to
# $GITHUB_OUTPUT.
#
# tested=true: this push to main is the merge of a pull request whose head has the same tree as
# the merge, and this workflow already passed on that head as a pull_request run. The code on main
# is then exactly the code the pull request tested, and the jobs are skipped. When main moved
# while the pull request was open, the trees differ and every job runs.
#
# code= and web= say what the change touches. Prose docs (README, CHANGELOG, RELEASING and docs/
# apart from the generated API files) are read only by the decision-record checks, so a docs-only
# change skips the full suites. A base the run cannot compare (a new branch, a force-push) counts
# as a change to everything.
#
# slurm= says whether the change can affect the Slurm cluster tests: the app packages they load
# (SLURM_PACKAGES, which tests/unit/test_ci_scope.py keeps in step with tests/slurm_cluster), the
# tests and the test cluster themselves, the dependencies and CI.
#
# engine= says whether the change can affect the engine image: its build files, the runner and
# core packages it installs, the engine tests and the scripts and workflow that build and check it.
#
# Usage: ci-scope.sh WORKFLOW_FILE BASE_SHA. GH_TOKEN must be set for the GitHub API.
set -euo pipefail
workflow="$1"
base="${2:-}"
out="${GITHUB_OUTPUT:-/dev/stdout}"
SLURM_PACKAGES="core executors jobs remote runner storage validation"

tested=false
if [ "${GITHUB_EVENT_NAME:-}" = "push" ]; then
  parents=$(git rev-list --parents -n 1 HEAD)
  set -- $parents
  if [ "$#" -eq 3 ] && [ "$(git rev-parse "HEAD^{tree}")" = "$(git rev-parse "$3^{tree}")" ]; then
    passed=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/$workflow/runs?head_sha=$3&event=pull_request&status=success" \
      --jq '.total_count')
    if [ "${passed:-0}" -gt 0 ]; then
      tested=true
      echo "The pull request head $3 has this tree and passed $workflow; the jobs are skipped."
    fi
  fi
fi
echo "tested=$tested" >> "$out"

if [ -z "$base" ] || ! git cat-file -e "$base^{commit}" 2>/dev/null; then
  echo "code=true" >> "$out"; echo "web=true" >> "$out"; echo "slurm=true" >> "$out"
  echo "engine=true" >> "$out"; exit 0
fi
code=false; web=false; slurm=false; engine=false
while IFS= read -r f; do
  [ -z "$f" ] && continue
  echo "changed: $f"
  case "$f" in
    src/qchem_workbench/__init__.py|tests/slurm_cluster/*|tests/conftest.py|container/slurm-test/*|scripts/slurm-test-cluster.sh|pyproject.toml|uv.lock|.github/*) slurm=true ;;
    src/qchem_workbench/*/*)
      pkg=${f#src/qchem_workbench/}; pkg=${pkg%%/*}
      case " $SLURM_PACKAGES " in *" $pkg "*) slurm=true ;; esac ;;
  esac
  case "$f" in
    container/engine/*|src/qchem_workbench/runner/*|src/qchem_workbench/core/*|tests/engine/*) engine=true ;;
    scripts/engine-tests.sh|scripts/check_engine_layers.py|scripts/engine_sources.py) engine=true ;;
    .github/workflows/engine-image.yml|.github/scripts/free-disk.sh) engine=true ;;
  esac
  case "$f" in
    web/*) web=true; code=true ;;  # the Python tests read some interface files
    .github/*) code=true; web=true ;;
    docs/api/*|docs/schemas/*|docs/cli-reference.json) code=true ;;
    README.md|CHANGELOG.md|RELEASING.md|docs/*) ;;
    *) code=true ;;
  esac
done <<< "$(git diff --name-only "$base" HEAD)"
echo "code=$code" >> "$out"; echo "web=$web" >> "$out"; echo "slurm=$slurm" >> "$out"
echo "engine=$engine" >> "$out"
