from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from qchem_workbench.jobs.windows import WindowError, next_opening, parse_window, window_open

MST = timezone(timedelta(hours=-7))


def at(day, hour, minute=0):
    """A time in November 2026 at UTC-7. 2026-11-23 is a Monday."""
    return datetime(2026, 11, day, hour, minute, tzinfo=MST)


NIGHT = (parse_window("mon-fri 20:00-07:00"),)


def test_a_window_within_one_day_is_open_from_its_start_until_just_before_its_end():
    w = (parse_window("daily 09:00-17:00"),)
    assert window_open(w, at(24, 9, 0), MST) is True
    assert window_open(w, at(24, 16, 59), MST) is True
    assert window_open(w, at(24, 17, 0), MST) is False
    assert window_open(w, at(24, 8, 59), MST) is False


def test_a_window_across_midnight_stays_open_until_its_end_the_next_morning():
    assert window_open(NIGHT, at(27, 23, 0), MST) is True  # Friday night
    assert window_open(NIGHT, at(28, 6, 59), MST) is True  # Saturday morning, from Friday
    assert window_open(NIGHT, at(28, 20, 0), MST) is False  # Saturday is not a start day
    assert window_open(NIGHT, at(23, 6, 0), MST) is False  # Monday morning; Sunday is not one


def test_no_run_windows_means_the_target_may_always_start_jobs():
    assert window_open((), at(24, 3), MST) is True


def test_the_next_opening_of_a_closed_window_is_its_next_start():
    assert next_opening(NIGHT, at(24, 7, 30), MST) == at(24, 20, 0)
    assert next_opening(NIGHT, at(28, 9, 0), MST) == at(30, 20, 0)  # Saturday to Monday
    assert next_opening(NIGHT, at(27, 23, 0), MST) is None  # open now


def test_daily_day_lists_and_day_ranges_parse_to_their_days():
    assert parse_window("daily 01:00-02:00").days == frozenset(range(7))
    assert parse_window("sat,sun 00:00-24:00").days == frozenset({5, 6})
    assert parse_window("mon-wed,fri 01:00-02:00").days == frozenset({0, 1, 2, 4})
    assert parse_window("fri-mon 01:00-02:00").days == frozenset({4, 5, 6, 0})


def test_window_text_that_cannot_be_parsed_names_the_expected_form():
    with pytest.raises(WindowError, match="mon-fri 20:00-07:00"):
        parse_window("weeknights after 8")


def test_a_window_that_opens_and_closes_at_the_same_time_is_rejected():
    with pytest.raises(WindowError, match="same time"):
        parse_window("daily 08:00-08:00")


def test_a_window_follows_local_wall_clock_time_across_the_start_of_daylight_saving_time():
    edmonton = ZoneInfo("America/Edmonton")
    w = (parse_window("daily 03:00-04:00"),)
    # On 2026-03-08 Edmonton clocks move from 02:00 MST to 03:00 MDT at 09:00 UTC.
    assert window_open(w, datetime(2026, 3, 8, 9, 30, tzinfo=UTC), edmonton) is True  # 03:30 MDT
    assert window_open(w, datetime(2026, 3, 7, 9, 30, tzinfo=UTC), edmonton) is False  # 02:30 MST
    assert window_open(w, datetime(2026, 3, 7, 10, 30, tzinfo=UTC), edmonton) is True  # 03:30 MST
