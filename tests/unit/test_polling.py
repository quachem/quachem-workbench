from datetime import UTC, datetime, timedelta

from qchem_workbench.remote.polling import PollGate

T0 = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


def test_a_new_gate_is_due_and_after_a_poll_waits_the_minimum_interval():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    assert gate.due() is True
    gate.started()
    gate.finished(changed=True)
    clock.now = T0 + timedelta(seconds=119)
    assert gate.due() is False
    clock.now = T0 + timedelta(seconds=120)
    assert gate.due() is True


def test_the_interval_doubles_while_nothing_changes_up_to_the_maximum():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    intervals = []
    for _ in range(5):
        gate.started()
        gate.finished(changed=False)
        intervals.append(gate.interval)
        clock.now = gate.next_at
    assert intervals == [240, 480, 600, 600, 600]


def test_a_change_returns_the_interval_to_the_minimum():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    for changed in (False, False, True):
        gate.started()
        gate.finished(changed=changed)
        clock.now = gate.next_at
    assert gate.interval == 120


def test_a_nudge_shortens_the_wait_but_never_below_the_minimum_since_the_last_poll():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    gate.started()
    gate.finished(changed=False)
    gate.started()
    gate.finished(changed=False)  # interval 480 from T0
    clock.now = T0 + timedelta(seconds=30)
    gate.nudge()
    assert gate.next_at == T0 + timedelta(seconds=120)
    assert gate.due() is False


def test_the_last_poll_time_survives_a_restart(tmp_path):
    clock = Clock()
    gate = PollGate(120, 600, clock, state_file=tmp_path / "poll.json")
    gate.started()
    gate.finished(changed=False)
    again = PollGate(120, 600, clock, state_file=tmp_path / "poll.json")
    clock.now = T0 + timedelta(seconds=60)
    assert (again.last, again.interval, again.due()) == (T0, 240, False)


def test_of_many_threads_that_ask_at_once_only_one_starts_the_poll():
    import threading

    gate = PollGate(120, 600, Clock())
    barrier = threading.Barrier(20)
    started = []

    def ask():
        barrier.wait()
        started.append(gate.begin_if_due())
    threads = [threading.Thread(target=ask) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert started.count(True) == 1 and gate.last == T0


def _polled_by_jobs_at_t0(clock):
    gate = PollGate(120, 600, clock)
    assert gate.begin_if_due("jobs") is True
    gate.finished(changed=True)
    return gate


def test_a_party_that_asked_during_another_partys_interval_gets_the_next_due_poll():
    clock = Clock()
    gate = _polled_by_jobs_at_t0(clock)
    clock.now = T0 + timedelta(seconds=60)
    assert gate.begin_if_due("image-build") is False  # not due yet; now owed the next poll
    clock.now = T0 + timedelta(seconds=120)
    assert gate.begin_if_due("jobs") is False
    clock.now = T0 + timedelta(seconds=180)
    assert gate.begin_if_due("image-build") is True
    assert gate.last == T0 + timedelta(seconds=180)


def test_the_party_that_polled_last_polls_again_when_no_other_party_asked():
    clock = Clock()
    gate = _polled_by_jobs_at_t0(clock)
    clock.now = T0 + timedelta(seconds=120)
    assert gate.begin_if_due("jobs") is True


def test_an_owed_poll_that_is_not_claimed_within_the_minimum_interval_goes_to_the_next_asker():
    clock = Clock()
    gate = _polled_by_jobs_at_t0(clock)
    clock.now = T0 + timedelta(seconds=60)
    assert gate.begin_if_due("image-build") is False
    clock.now = T0 + timedelta(seconds=240)  # due at 120 s, held for the watcher until 240 s
    assert gate.begin_if_due("jobs") is False
    clock.now = T0 + timedelta(seconds=241)
    assert gate.begin_if_due("jobs") is True


def test_a_party_that_withdrew_is_owed_no_poll():
    clock = Clock()
    gate = _polled_by_jobs_at_t0(clock)
    clock.now = T0 + timedelta(seconds=60)
    assert gate.begin_if_due("image-build") is False
    gate.withdraw("image-build")
    clock.now = T0 + timedelta(seconds=120)
    assert gate.begin_if_due("jobs") is True


def test_two_parties_that_keep_asking_take_turns_at_the_due_polls():
    clock = Clock()
    gate = PollGate(120, 600, clock)
    winners = []
    for second in range(0, 1200, 5):  # the job poll asks every 5 s, the watcher every 120 s
        clock.now = T0 + timedelta(seconds=second)
        for party in ("jobs", "image-build") if second % 120 == 0 else ("jobs",):
            if gate.begin_if_due(party):
                gate.finished(changed=True)
                winners.append((second, party))
    assert winners == [(0, "jobs"), (120, "image-build"), (240, "jobs"), (360, "image-build"),
                       (480, "jobs"), (600, "image-build"), (720, "jobs"), (840, "image-build"),
                       (960, "jobs"), (1080, "image-build")]


def test_the_next_poll_of_the_party_that_polled_last_is_reported_after_the_hold_for_another():
    clock = Clock()
    gate = _polled_by_jobs_at_t0(clock)
    assert gate.next_at_for("jobs") == T0 + timedelta(seconds=120)
    clock.now = T0 + timedelta(seconds=60)
    gate.begin_if_due("image-build")  # the watcher takes part from now on
    assert gate.next_at_for("jobs") == T0 + timedelta(seconds=240)
    assert gate.next_at_for("image-build") == T0 + timedelta(seconds=120)
    gate.withdraw("image-build")
    assert gate.next_at_for("jobs") == T0 + timedelta(seconds=120)
