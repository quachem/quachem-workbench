"""qcw start rebuilds a source checkout's interface bundle that is older than its source."""

import os
import subprocess

from qchem_workbench.cli.interface_build import (
    bundle_problem,
    ensure_current,
    serves_checkout_bundle,
)

T_BUILD = 1_800_000_000


def checkout(tmp_path, *, source_time: int, built_time: int | None, lock_time: int = 1_700_000_000,
             installed_time: int | None = 1_750_000_000):
    """A web/ folder with one interface source file, the lock file, and optionally a bundle and
    an npm install, each with a fixed modification time."""
    web = tmp_path / "web"
    files = {"package.json": source_time, "app/src/main.tsx": source_time,
             "package-lock.json": lock_time}
    if built_time is not None:
        files["app/dist/index.html"] = built_time
    if installed_time is not None:
        files["node_modules/.package-lock.json"] = installed_time
    for name, mtime in files.items():
        path = web / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
        os.utime(path, (mtime, mtime))
    return web


def test_a_bundle_newer_than_every_source_file_is_current(tmp_path):
    assert bundle_problem(checkout(tmp_path, source_time=T_BUILD - 60, built_time=T_BUILD)) is None


def test_a_source_file_changed_after_the_build_makes_the_bundle_stale(tmp_path):
    web = checkout(tmp_path, source_time=T_BUILD + 60, built_time=T_BUILD)
    assert bundle_problem(web) == (
        "the interface source has changed since the interface was last built")


def test_a_checkout_without_a_bundle_needs_a_build(tmp_path):
    web = checkout(tmp_path, source_time=T_BUILD, built_time=None)
    assert bundle_problem(web) == "the interface has not been built in this source checkout"


def test_the_licence_manifest_the_build_writes_never_counts_as_source(tmp_path):
    web = checkout(tmp_path, source_time=T_BUILD - 60, built_time=T_BUILD)
    manifest = web / "app" / "public" / "third-party-licences.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    os.utime(manifest, (T_BUILD + 5, T_BUILD + 5))
    assert bundle_problem(web) is None


class Npm:
    """Records each npm command and answers with the exit code given for it."""

    def __init__(self, codes=None):
        self.calls, self.codes = [], codes or {}

    def __call__(self, argv, cwd, capture_output, text, **options):
        self.calls.append(argv[1:])
        return subprocess.CompletedProcess(argv, self.codes.get(argv[1], 0), "", "boom")


def test_a_current_bundle_runs_no_npm_command(tmp_path):
    npm = Npm()
    web = checkout(tmp_path, source_time=T_BUILD - 60, built_time=T_BUILD)
    assert ensure_current(lambda _: None, web, run=npm, npm="npm") is None
    assert npm.calls == []


def test_a_stale_bundle_is_rebuilt_with_npm_run_build(tmp_path):
    npm, said = Npm(), []
    web = checkout(tmp_path, source_time=T_BUILD + 60, built_time=T_BUILD)
    assert ensure_current(said.append, web, run=npm, npm="npm") is None
    assert npm.calls == [["run", "build"]]
    assert said[-1] == "the interface is rebuilt"


def test_a_lock_file_newer_than_the_install_runs_npm_ci_before_the_build(tmp_path):
    npm = Npm()
    web = checkout(tmp_path, source_time=T_BUILD + 60, built_time=T_BUILD, lock_time=T_BUILD + 30)
    ensure_current(lambda _: None, web, run=npm, npm="npm")
    assert npm.calls == [["ci"], ["run", "build"]]


def test_a_missing_install_runs_npm_ci_before_the_build(tmp_path):
    npm = Npm()
    web = checkout(tmp_path, source_time=T_BUILD, built_time=None, installed_time=None)
    ensure_current(lambda _: None, web, run=npm, npm="npm")
    assert npm.calls == [["ci"], ["run", "build"]]


def test_a_failed_build_is_reported_with_its_exit_code(tmp_path):
    web = checkout(tmp_path, source_time=T_BUILD + 60, built_time=T_BUILD)
    problem = ensure_current(lambda _: None, web, run=Npm({"run": 2}), npm="npm")
    assert problem.startswith(f"`npm run build` in {web} failed (exit 2):")


def test_without_npm_the_problem_says_to_install_node(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    web = checkout(tmp_path, source_time=T_BUILD + 60, built_time=T_BUILD)
    problem = ensure_current(lambda _: None, web, run=Npm())
    assert "npm (Node.js) is not on the PATH" in problem


def test_a_web_folder_set_with_qcw_web_dir_is_left_alone(tmp_path, monkeypatch):
    web = checkout(tmp_path, source_time=T_BUILD + 60, built_time=T_BUILD)
    monkeypatch.setenv("QCW_WEB_DIR", str(tmp_path / "elsewhere"))
    assert serves_checkout_bundle(web) is False


def test_an_install_without_a_checkout_web_folder_is_left_alone(tmp_path, monkeypatch):
    monkeypatch.delenv("QCW_WEB_DIR", raising=False)
    assert serves_checkout_bundle(tmp_path / "no-web") is False
