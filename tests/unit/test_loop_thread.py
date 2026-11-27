import threading

import pytest

from qchem_workbench.remote.loop import LoopThread


async def _double(value):
    return value * 2


async def _forever():
    import asyncio

    await asyncio.Event().wait()


def test_a_coroutine_run_on_the_loop_thread_returns_its_value():
    loop = LoopThread("test-loop")
    try:
        assert loop.run(_double(21), timeout=5) == 42
    finally:
        loop.stop()


def test_a_coroutine_that_outlasts_its_timeout_is_cancelled_and_raises_timeout_error():
    loop = LoopThread("test-loop")
    try:
        with pytest.raises(TimeoutError, match="longer than 0.1 s"):
            loop.run(_forever(), timeout=0.1)
    finally:
        loop.stop()


def test_stopping_the_loop_ends_its_thread_even_with_a_task_still_waiting():
    loop = LoopThread("test-loop-stop")
    loop.submit(_forever())
    loop.stop()
    assert not [t for t in threading.enumerate() if t.name == "test-loop-stop"]


def test_run_called_from_the_loop_thread_itself_is_refused():
    loop = LoopThread("test-loop")

    async def inner():
        try:
            loop.run(_double(1))
        except RuntimeError as exc:
            return str(exc)

    try:
        assert "await the coroutine" in loop.run(inner(), timeout=5)
    finally:
        loop.stop()


def test_the_loop_thread_starts_only_when_it_is_first_given_work():
    loop = LoopThread("test-loop-lazy")
    try:
        assert not loop.started
        assert not [t for t in threading.enumerate() if t.name == "test-loop-lazy"]
        assert loop.run(_double(2), timeout=5) == 4
        assert loop.started
    finally:
        loop.stop()


def test_a_loop_that_was_never_given_work_stops_without_starting_a_thread():
    loop = LoopThread("test-loop-idle")
    loop.stop()
    assert loop.loop.is_closed() and not loop.started
    with pytest.raises(RuntimeError, match="stopped"):
        loop.run(_double(1), timeout=1)
