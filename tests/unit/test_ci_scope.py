"""The CI scope script (.github/scripts/ci-scope.sh) decides which test jobs a change runs. A wrong
answer skips tests silently, so these tests check its answers for sample changes, and check that
its list of the packages the Slurm cluster tests load is still the list they load."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / ".github" / "scripts" / "ci-scope.sh"
BASH = shutil.which("bash")
needs_bash = pytest.mark.skipif(BASH is None or shutil.which("git") is None,
                                reason="needs bash and git")


def test_the_slurm_package_list_names_every_app_package_the_slurm_cluster_tests_load():
    listed = set(re.search(r'SLURM_PACKAGES="([^"]*)"', SCRIPT.read_text("utf-8")).group(1).split())
    probe = ("import importlib, pathlib, sys\n"
             "sys.path.insert(0, 'tests')\n"
             "for f in sorted(pathlib.Path('tests/slurm_cluster').glob('*.py')):\n"
             "    importlib.import_module('slurm_cluster.' + f.stem)\n"
             "print(' '.join(sorted({m.split('.')[1] for m in sys.modules\n"
             "                       if m.startswith('qchem_workbench.')})))\n")
    loaded = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, capture_output=True,
                            text=True, check=True).stdout.split()
    assert set(loaded) <= listed, f"add {sorted(set(loaded) - listed)} to SLURM_PACKAGES"


def _scope(tmp_path, changed: str) -> dict[str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org",
           "GITHUB_EVENT_NAME": "pull_request", "GITHUB_OUTPUT": str(tmp_path / "out")}

    def git(*args):
        return subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True,
                              check=True).stdout.strip()

    git("init", "-q")
    (repo / "first").write_text("1")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    path = repo / changed
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("changed")
    git("add", ".")
    git("commit", "-qm", "change")
    subprocess.run([BASH, str(SCRIPT), "host-tests.yml", base], cwd=repo, env=env,
                   capture_output=True, text=True, check=True)
    lines = (tmp_path / "out").read_text().split()
    return dict(line.split("=", 1) for line in lines)


@needs_bash
@pytest.mark.parametrize(("changed", "expected"), [
    ("README.md", {"code": "false", "web": "false", "slurm": "false"}),
    ("docs/spec.md", {"code": "false", "web": "false", "slurm": "false"}),
    ("docs/schemas/qcw.job.v1.json", {"code": "true", "web": "false", "slurm": "false"}),
    ("src/qchem_workbench/chem/molecule.py", {"code": "true", "web": "false", "slurm": "false"}),
    ("src/qchem_workbench/remote/slurm.py", {"code": "true", "web": "false", "slurm": "true"}),
    ("web/app/src/App.tsx", {"code": "true", "web": "true", "slurm": "false"}),
    ("container/slurm-test/Dockerfile", {"code": "true", "web": "false", "slurm": "true"}),
    ("scripts/slurm-test-cluster.sh", {"code": "true", "web": "false", "slurm": "true"}),
    (".github/workflows/host-tests.yml", {"code": "true", "web": "true", "slurm": "true"}),
])
def test_a_change_runs_the_jobs_that_can_be_affected_by_it(tmp_path, changed, expected):
    out = _scope(tmp_path, changed)
    assert ({k: out[k] for k in expected}, out["tested"]) == (expected, "false")


@needs_bash
@pytest.mark.parametrize(("changed", "engine"), [
    ("container/engine/Dockerfile", "true"),
    ("src/qchem_workbench/runner/run.py", "true"),
    ("src/qchem_workbench/core/result.py", "true"),
    ("tests/engine/test_engine_image.py", "true"),
    ("scripts/engine-tests.sh", "true"),
    ("scripts/check_engine_layers.py", "true"),
    ("scripts/engine_sources.py", "true"),
    (".github/workflows/engine-image.yml", "true"),
    (".github/scripts/free-disk.sh", "true"),
    ("web/app/src/App.tsx", "false"),
    ("docs/spec.md", "false"),
    ("src/qchem_workbench/remote/slurm.py", "false"),
])
def test_a_change_runs_the_engine_image_tests_only_when_it_can_change_the_engine(
        tmp_path, changed, engine):
    assert _scope(tmp_path, changed)["engine"] == engine
