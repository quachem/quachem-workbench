from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from qchem_workbench.jobs.scheduler import Candidate, Hold, TargetView, delayed_begin, plan
from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.jobs.windows import parse_window

MST = timezone(timedelta(hours=-7))
# 2026-11-24 is a Tuesday.
TUE_20 = datetime(2026, 11, 24, 20, 0, tzinfo=MST)
WED_10 = datetime(2026, 11, 25, 10, 0, tzinfo=MST)
WED_20 = datetime(2026, 11, 25, 20, 0, tzinfo=MST)
NIGHT = (parse_window("daily 20:00-07:00"),)


def _slurm_view(**config):
    return TargetView(config=TargetConfig(name="local", run_windows=("daily 20:00-07:00",),
                                          **config), owns_delayed_start=True)


def _job(job_id="j1", **fields):
    return Candidate(job_id=job_id, target="local", priority=0, position=1.0,
                     created_at=TUE_20 - timedelta(hours=1), **fields)


def test_a_start_time_outside_the_window_begins_at_the_next_window_opening():
    assert delayed_begin(WED_10, NIGHT, TUE_20, MST) == WED_20


def test_a_start_time_inside_the_window_begins_at_the_start_time():
    two_am = datetime(2026, 11, 25, 2, 0, tzinfo=MST)
    assert delayed_begin(two_am, NIGHT, TUE_20, MST) == two_am


def test_no_start_time_and_an_open_window_begins_now():
    assert delayed_begin(None, NIGHT, TUE_20, MST) is None


def test_no_start_time_and_a_closed_window_begins_at_the_next_opening():
    noon = datetime(2026, 11, 24, 12, 0, tzinfo=MST)
    assert delayed_begin(None, NIGHT, noon, MST) == TUE_20


def test_no_run_windows_and_a_future_start_time_begins_at_the_start_time():
    assert delayed_begin(WED_10, (), TUE_20, MST) == WED_10


def test_a_job_for_a_target_that_owns_delayed_starts_is_handed_over_with_the_window_begin():
    result = plan(TUE_20, [_job(not_before=WED_10)], {"local": _slurm_view()}, {}, tz=MST)
    assert [(s.job_id, s.begin_at) for s in result.starts] == [("j1", WED_20)]
    assert result.holds == {}


def test_a_closed_window_does_not_hold_a_job_for_a_target_that_owns_delayed_starts():
    noon = datetime(2026, 11, 24, 12, 0, tzinfo=MST)
    result = plan(noon, [_job()], {"local": _slurm_view()}, {}, tz=MST)
    assert [(s.job_id, s.begin_at) for s in result.starts] == [("j1", TUE_20)]


def test_a_job_that_needs_an_interactive_login_is_held_and_a_later_job_still_starts():
    jobs = [_job("agent", target_hold="job j1 carries the actor label claude-code"),
            _job("own")]
    result = plan(TUE_20, jobs, {"local": _slurm_view(max_concurrent=2)}, {}, tz=MST)
    assert [s.job_id for s in result.starts] == ["own"]
    assert result.holds["agent"] == (
        Hold("interactive_login", "job j1 carries the actor label claude-code"),)


def test_a_start_time_in_the_past_and_an_open_window_begins_now():
    assert delayed_begin(TUE_20 - timedelta(days=2), NIGHT, TUE_20, MST) is None


def test_an_opening_in_the_hour_the_clocks_skip_is_passed_over_for_the_next_real_one():
    edmonton = ZoneInfo("America/Edmonton")
    # On 2026-03-08 clocks in Edmonton go from 02:00 straight to 03:00, so the window
    # 02:00-02:30 does not occur that night.
    window = (parse_window("daily 02:00-02:30"),)
    midnight = datetime(2026, 3, 8, 0, 0, tzinfo=edmonton)
    assert delayed_begin(None, window, midnight, edmonton) == datetime(2026, 3, 9, 2, 0,
                                                                       tzinfo=edmonton)
