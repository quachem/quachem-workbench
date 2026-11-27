"""One asyncio event loop in a daemon thread.

The job manager and the API call executors from ordinary threads, and asyncssh needs an event
loop. The service runs every SSH connection on this one loop, and synchronous code hands it
coroutines with run(). A timeout cancels the coroutine, so a stalled remote command never
blocks the scheduler for longer than its timeout.

The thread starts when the loop is first given work, so a service with no remote target never
runs it.
"""

import asyncio
import concurrent.futures
import threading
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class LoopThread:
    def __init__(self, name: str = "qcw-ssh"):
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._start_lock = threading.Lock()

    @property
    def started(self) -> bool:
        return self._thread.ident is not None

    def _ensure_started(self) -> None:
        if self._thread.ident is not None:
            return
        with self._start_lock:
            if self._thread.ident is None:
                if self.loop.is_closed():
                    raise RuntimeError("the loop thread was stopped")
                self._thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(self, coro: Coroutine[Any, Any, T]) -> "concurrent.futures.Future[T]":
        try:
            self._ensure_started()
        except RuntimeError:
            coro.close()
            raise
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def run(self, coro: Coroutine[Any, Any, T], timeout: float | None = None) -> T:
        if threading.current_thread() is self._thread:
            coro.close()
            raise RuntimeError("LoopThread.run was called on its own loop; await the coroutine")
        future = self.submit(coro)
        try:
            return future.result(timeout)
        except concurrent.futures.TimeoutError:
            future.cancel()
            raise TimeoutError(f"the operation took longer than {timeout} s") from None

    def call_soon(self, fn: Callable[..., Any], *args: Any) -> None:
        self._ensure_started()
        self.loop.call_soon_threadsafe(fn, *args)

    def stop(self, timeout: float = 5.0) -> None:
        if self.loop.is_closed():
            return
        with self._start_lock:
            if self._thread.ident is None:  # never given work, so nothing runs on it
                self.loop.close()
                return

        async def cancel_all() -> None:
            tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

        try:
            self.run(cancel_all(), timeout)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout)
        if not self._thread.is_alive():
            self.loop.close()
