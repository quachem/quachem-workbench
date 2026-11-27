import pytest

from qchem_workbench.editor.sessions import (
    EVICT_AFTER_SECONDS,
    IDLE_SECONDS,
    MAX_SESSIONS,
    EditorSessions,
    SessionNotFound,
    SessionsFull,
)
from qchem_workbench.editor.state import active_structure


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_the_store_keeps_at_most_32_sessions_for_at_most_a_day_idle():
    assert (MAX_SESSIONS, IDLE_SECONDS) == (32, 86400)


def test_a_new_session_holds_the_structures_it_was_given(water):
    handle = EditorSessions().create([water])
    assert active_structure(handle.session.state) is water


def test_a_session_id_is_32_lowercase_hexadecimal_characters():
    session_id = EditorSessions().create().session_id
    assert len(session_id) == 32 and set(session_id) <= set("0123456789abcdef")


def test_a_session_without_structures_starts_with_one_empty_structure():
    handle = EditorSessions().create()
    assert active_structure(handle.session.state).elements == ()


def test_a_closed_session_cannot_be_found_again():
    sessions = EditorSessions()
    handle = sessions.create()
    sessions.close(handle.session_id)
    with pytest.raises(SessionNotFound, match="there is no editor session"):
        sessions.get(handle.session_id)


def test_closing_a_session_that_is_not_open_raises_session_not_found():
    with pytest.raises(SessionNotFound):
        EditorSessions().close("0" * 32)


def test_a_session_idle_for_longer_than_a_day_ends():
    clock = Clock()
    sessions = EditorSessions(clock=clock)
    handle = sessions.create()
    clock.now += 24 * 3600 + 1
    with pytest.raises(SessionNotFound):
        sessions.get(handle.session_id)
    assert len(sessions) == 0


def test_a_session_used_within_the_day_stays_open():
    clock = Clock()
    sessions = EditorSessions(clock=clock)
    handle = sessions.create()
    clock.now += 20 * 3600
    sessions.get(handle.session_id)
    clock.now += 20 * 3600
    assert sessions.get(handle.session_id) is handle


def test_at_the_limit_the_session_unused_for_30_minutes_and_longest_ago_ends_to_make_room():
    clock = Clock()
    sessions = EditorSessions(limit=2, clock=clock)
    first = sessions.create()
    clock.now += 1
    second = sessions.create()
    clock.now += 1
    sessions.get(first.session_id)  # first is now the more recently used
    clock.now += 30 * 60
    sessions.create()
    assert len(sessions) == 2
    sessions.get(first.session_id)
    with pytest.raises(SessionNotFound):
        sessions.get(second.session_id)
    assert second.closed.is_set()


def test_at_the_limit_a_new_session_is_refused_while_every_session_was_used_in_30_minutes():
    clock = Clock()
    sessions = EditorSessions(limit=2, clock=clock)
    first, second = sessions.create(), sessions.create()
    clock.now += 30 * 60 - 1
    with pytest.raises(SessionsFull, match="the service holds 2 editor sessions, each used in "
                                           "the last 30 minutes"):
        sessions.create()
    assert sessions.get(first.session_id) is first and sessions.get(second.session_id) is second


def test_closing_a_session_marks_it_closed_for_a_replay_that_still_runs():
    sessions = EditorSessions()
    handle = sessions.create()
    sessions.close(handle.session_id)
    assert handle.closed.is_set()


def test_a_session_waits_30_minutes_before_it_can_be_evicted():
    assert EVICT_AFTER_SECONDS == 1800
