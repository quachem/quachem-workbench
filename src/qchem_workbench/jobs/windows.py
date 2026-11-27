"""Run windows of a compute target (spec section 3, Scheduling).

A run window is a time of the week when the target may start jobs, in the computer's local
wall-clock time. "mon-fri 20:00-07:00" opens at 20:00 on each listed day and closes at 07:00 the
next morning; the listed days are the days a window opens. A window gates when a job starts, and
a running job is not stopped when its window closes.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta, tzinfo

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_FORM = ("'<days> HH:MM-HH:MM', for example 'mon-fri 20:00-07:00', 'daily 22:00-06:00' or "
         "'sat,sun 00:00-24:00'")
_PATTERN = re.compile(r"^\s*(?P<days>[a-z,\-]+)\s+(?P<start>\d{2}:\d{2})-(?P<end>\d{2}:\d{2})\s*$")


class WindowError(ValueError):
    """A run window cannot be read."""


@dataclass(frozen=True)
class RunWindow:
    text: str
    days: frozenset[int]  # the days the window opens; Monday is 0
    start: int  # minutes after midnight, 0 to 1439
    end: int  # minutes after midnight, 1 to 1440


def _minutes(text: str, *, allow_24: bool) -> int:
    hours, minutes = int(text[:2]), int(text[3:])
    if minutes > 59 or hours > 24 or (hours == 24 and (minutes or not allow_24)):
        raise WindowError(f"{text} is not a time of day")
    return hours * 60 + minutes


def _days(text: str) -> frozenset[int]:
    if text == "daily":
        return frozenset(range(7))
    days: set[int] = set()
    for part in text.split(","):
        first, _, last = part.partition("-")
        if first not in DAYS or (last and last not in DAYS):
            raise WindowError(f"{part!r} is not a day or a range of days such as mon-fri")
        a = DAYS.index(first)
        b = DAYS.index(last) if last else a
        days.update(range(a, b + 1) if a <= b else [*range(a, 7), *range(0, b + 1)])
    return frozenset(days)


def parse_window(text: str) -> RunWindow:
    match = _PATTERN.match(text.lower())
    if not match:
        raise WindowError(f"run window {text!r} is not of the form {_FORM}")
    start = _minutes(match["start"], allow_24=False)
    end = _minutes(match["end"], allow_24=True)
    if start == end:
        raise WindowError(f"run window {text!r} opens and closes at the same time")
    return RunWindow(text=text.strip(), days=_days(match["days"]), start=start, end=end)


def to_local(moment: datetime, tz: tzinfo | None) -> datetime:
    """moment in the given zone, or in the computer's local time when tz is None. The moment
    is converted through UTC, so a wall-clock time that the zone skips (the hour the clocks go
    forward) reads as the time that actually follows it."""
    moment = moment.astimezone(UTC)
    return moment.astimezone(tz) if tz is not None else moment.astimezone()


def window_open(windows: Sequence[RunWindow], moment: datetime, tz: tzinfo | None = None) -> bool:
    if not windows:
        return True
    local = to_local(moment, tz)
    minute = local.hour * 60 + local.minute
    day = local.weekday()
    for w in windows:
        if w.start < w.end:
            if day in w.days and w.start <= minute < w.end:
                return True
        elif (day in w.days and minute >= w.start) or ((day - 1) % 7 in w.days
                                                       and minute < w.end):
            return True
    return False


def next_opening(windows: Sequence[RunWindow], moment: datetime,
                 tz: tzinfo | None = None) -> datetime | None:
    """The next time after moment at which a window opens; None when a window is open now or
    no window is set."""
    if not windows or window_open(windows, moment, tz):
        return None
    local = to_local(moment, tz)
    candidates = []
    for offset in range(8):
        day = local.date() + timedelta(days=offset)
        for w in windows:
            if day.weekday() in w.days:
                naive = datetime.combine(day, time(w.start // 60, w.start % 60))
                aware = naive.replace(tzinfo=tz) if tz is not None else naive.astimezone()
                # On the day the clocks go forward an opening time can fall in the skipped hour;
                # it then reads as a later wall-clock time, which counts only when it is still
                # inside a window.
                if aware > moment and window_open(windows, aware, tz):
                    candidates.append(aware)
    return min(candidates) if candidates else None
