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
