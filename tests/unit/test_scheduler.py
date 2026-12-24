from datetime import UTC, datetime, timedelta, timezone

from qchem_workbench.jobs.scheduler import Candidate, Hold, Start, TargetView, plan
from qchem_workbench.jobs.targets import TargetConfig

NOW = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)  # Tuesday 12:00 at UTC-7
MST = timezone(timedelta(hours=-7))
LOCAL = TargetConfig(name="local")


def job(job_id, **fields):
    fields.setdefault("priority", 0)
    fields.setdefault("position", 0.0)
    return Candidate(job_id=job_id, target="local", created_at=NOW, **fields)


def view(**fields):
    return {"local": TargetView(config=fields.pop("config", LOCAL), **fields)}


def test_a_job_with_a_future_start_time_is_held_with_the_local_start_time():
    p = plan(NOW, [job("a", not_before=NOW + timedelta(hours=8))], view(), {}, tz=MST)
    assert p.starts == ()
    assert p.holds["a"] == (Hold("start_time", "scheduled to start at 2026-11-24 20:00 local "
                                               "time"),)


def test_a_job_starts_once_its_start_time_has_passed():
    p = plan(NOW, [job("a", not_before=NOW - timedelta(minutes=1))], view(), {}, tz=MST)
    assert p.starts == (Start("a", "local", None, None),)


def test_a_target_that_owns_delayed_starts_receives_the_job_early_with_its_begin_time():
    later = NOW + timedelta(hours=8)
    p = plan(NOW, [job("a", not_before=later)], view(owns_delayed_start=True), {}, tz=MST)
    assert p.starts == (Start("a", "local", None, later),)


def test_a_job_outside_the_run_window_is_held_until_the_window_opens():
    night = TargetConfig(name="local", run_windows=("mon-fri 20:00-07:00",))
    p = plan(NOW, [job("a")], view(config=night), {}, tz=MST)
    assert p.holds["a"] == (Hold("run_window", "outside the run windows of target local "
                                 "(mon-fri 20:00-07:00); the next window opens at 2026-11-24 "
                                 "20:00 local time"),)


def test_a_job_waits_until_every_dependency_has_succeeded():
    waiting = plan(NOW, [job("a", depends_on=("d1", "d2"))], view(),
                   {"d1": "succeeded", "d2": "pending"}, tz=MST)
    assert waiting.holds["a"] == (Hold("dependency", "waiting for 1 job(s) it depends on to "
                                                     "finish: d2"),)
    ready = plan(NOW, [job("a", depends_on=("d1", "d2"))], view(),
                 {"d1": "succeeded", "d2": "succeeded"}, tz=MST)
    assert [s.job_id for s in ready.starts] == ["a"]


def test_a_job_whose_dependency_failed_is_reported_with_that_dependency():
    p = plan(NOW, [job("a", depends_on=("d1", "d2"))], view(),
             {"d1": "succeeded", "d2": "failed"}, tz=MST)
    assert p.dependency_failures == {"a": "d2"}
    assert p.starts == () and "a" not in p.holds


def test_higher_priority_starts_first_then_queue_position():
    config = TargetConfig(name="local", max_concurrent=3)
    p = plan(NOW, [job("low", position=1.0), job("high", priority=5, position=9.0),
                   job("early", position=0.5)], view(config=config), {}, tz=MST)
    assert [s.job_id for s in p.starts] == ["high", "early", "low"]


def test_no_more_jobs_start_than_the_concurrency_limit_allows():
    config = TargetConfig(name="local", max_concurrent=2)
    p = plan(NOW, [job(x, position=float(i)) for i, x in enumerate("abc")],
             view(config=config, running=1), {}, tz=MST)
    assert [s.job_id for s in p.starts] == ["a"]
    full = (Hold("target_full", "target local runs at most 2 job(s) at once, and that many are "
                                "running or starting"),)
    assert p.holds["b"] == full and p.holds["c"] == full


def test_a_gpu_job_takes_a_free_gpu_and_waits_when_every_gpu_is_busy():
    config = TargetConfig(name="local", max_concurrent=4)
    targets = view(config=config, running=1, gpu_devices=("0", "1"),
                   gpus_in_use=frozenset({"0"}))
    p = plan(NOW, [job("g1", wants_gpu=True, position=1.0), job("g2", wants_gpu=True,
                                                                 position=2.0),
                   job("c", position=3.0)], targets, {}, tz=MST)
    assert [(s.job_id, s.gpu_device) for s in p.starts] == [("g1", "1"), ("c", None)]
    assert p.holds["g2"] == (Hold("gpu_busy", "every GPU of target local is in use (0, 1)"),)


def test_with_two_jobs_per_gpu_three_gpu_jobs_fill_one_gpu_twice_and_the_third_waits():
    config = TargetConfig(name="local", max_concurrent=4, jobs_per_gpu=2)
    p = plan(NOW, [job(f"g{i}", wants_gpu=True, position=float(i)) for i in range(3)],
             view(config=config, gpu_devices=("0",)), {}, tz=MST)
    assert [(s.job_id, s.gpu_device) for s in p.starts] == [("g0", "0"), ("g1", "0")]
    assert [h.code for h in p.holds["g2"]] == ["gpu_busy"]


def test_shared_gpus_take_new_jobs_on_the_least_loaded_gpu_first():
    config = TargetConfig(name="local", max_concurrent=8, jobs_per_gpu=3)
    targets = view(config=config, running=2, gpu_devices=("0", "1"), gpu_jobs={"0": 2})
    p = plan(NOW, [job(f"g{i}", wants_gpu=True, position=float(i)) for i in range(5)],
             targets, {}, tz=MST)
    assert [s.gpu_device for s in p.starts] == ["1", "1", "0", "1"]
    assert [h.code for h in p.holds["g4"]] == ["gpu_busy"]


def test_a_held_job_does_not_block_a_later_job_that_can_start():
    p = plan(NOW, [job("first", position=1.0, not_before=NOW + timedelta(hours=1)),
                   job("second", position=2.0)], view(), {}, tz=MST)
    assert [s.job_id for s in p.starts] == ["second"]


def test_a_job_awaiting_approval_is_held_with_that_reason():
    p = plan(NOW, [job("a", approval="pending")], view(), {}, tz=MST)
    assert p.holds["a"] == (Hold("awaiting_approval", "waiting for the researcher's approval "
                                                      "in the workbench window"),)


def test_an_unavailable_target_holds_its_jobs_with_the_reason():
    p = plan(NOW, [job("a")], view(available=False,
                                   unavailable_reason="Docker Desktop is not running"),
             {}, tz=MST)
    assert p.holds["a"] == (Hold("target_unavailable", "Docker Desktop is not running"),)


def test_a_job_whose_project_disk_is_nearly_full_is_held():
    p = plan(NOW, [job("a", disk_ok=False)], view(), {}, tz=MST)
    assert p.holds["a"] == (Hold("disk_low", "the disk that holds the project has less than "
                                             "1024 MB free"),)


def test_a_job_for_a_target_that_is_not_configured_is_held():
    p = plan(NOW, [Candidate(job_id="a", target="cluster", priority=0, position=0.0,
                             created_at=NOW)], view(), {}, tz=MST)
    assert p.holds["a"] == (Hold("target_unavailable", "no compute target named 'cluster' is "
                                                       "configured"),)


def test_a_gpu_job_waits_on_a_gpu_target_that_lists_no_gpu_and_never_starts_on_the_cpu():
    p = plan(NOW, [job("g", wants_gpu=True), job("c", position=1.0)],
             view(gpu_devices=(), gpu_runtime=True, config=TargetConfig(name="local",
                                                                        max_concurrent=2)), {})
    assert [s.job_id for s in p.starts] == ["c"]
    assert p.holds["g"] == (Hold("gpu_unavailable", "target local is set up for GPUs, but it "
                                                    "lists no usable GPU now; the job waits for "
                                                    "one and does not run on the CPU"),)


def test_a_gpu_job_on_a_target_without_gpus_starts_without_a_device():
    p = plan(NOW, [job("g", wants_gpu=True)], view(gpu_devices=(), gpu_runtime=False), {})
    assert p.starts == (Start("g", "local", None, None),)


def test_a_rejected_job_is_held_and_never_started():
    p = plan(NOW, [job("r", approval="rejected")], view(), {})
    assert p.starts == ()
    assert p.holds["r"] == (Hold("rejected", "the researcher rejected this job; it is being "
                                             "cancelled"),)
