import pytest
from pydantic import ValidationError

from qchem_workbench.jobs.targets import TargetConfig, load_targets, save_targets


def test_a_missing_targets_file_gives_the_local_target_running_one_job_at_a_time(tmp_path):
    targets = load_targets(tmp_path / "targets.json")
    assert list(targets) == ["local"]
    assert targets["local"].max_concurrent == 1
    assert targets["local"].min_free_disk_mb == 1024
    assert targets["local"].run_windows == ()


def test_saved_targets_load_back_unchanged(tmp_path):
    targets = {"local": TargetConfig(name="local", max_concurrent=2, cpus_per_job=4,
                                     gpu_devices=("0",), run_windows=("mon-fri 20:00-07:00",))}
    save_targets(tmp_path / "targets.json", targets)
    assert load_targets(tmp_path / "targets.json") == targets


def test_a_target_with_a_run_window_that_cannot_be_read_is_rejected_with_that_window():
    with pytest.raises(ValidationError, match="weeknights"):
        TargetConfig(name="local", run_windows=("weeknights",))


def test_a_demonstration_run_adds_the_stub_target_without_writing_the_file(tmp_path):
    from qchem_workbench.jobs.targets import DEMO_TARGET

    targets = load_targets(tmp_path / "targets.json", demo=True)
    assert list(targets) == ["local", "stub"]
    assert targets["stub"] == DEMO_TARGET
    assert (DEMO_TARGET.kind, DEMO_TARGET.max_concurrent, DEMO_TARGET.min_free_disk_mb) == (
        "stub", 4, 0)
    assert not (tmp_path / "targets.json").exists()


def test_a_stub_target_listed_in_the_file_is_kept_as_written_in_a_demonstration_run(tmp_path):
    listed = {"local": TargetConfig(name="local"),
              "stub": TargetConfig(name="stub", kind="stub", max_concurrent=1)}
    save_targets(tmp_path / "targets.json", listed)
    assert load_targets(tmp_path / "targets.json", demo=True) == listed


def test_each_target_gets_the_executor_its_kind_names():
    from qchem_workbench.executors.local import LocalDockerExecutor
    from qchem_workbench.executors.stub import StubExecutor
    from qchem_workbench.jobs.targets import DEMO_TARGET, build_executors

    executors = build_executors({"local": TargetConfig(name="local"), "stub": DEMO_TARGET},
                                "qcw-engine:test")
    assert isinstance(executors["local"], LocalDockerExecutor)
    assert executors["local"].image == "qcw-engine:test"
    assert isinstance(executors["stub"], StubExecutor)
