"""Live job updates as Server-Sent Events (spec section 4, component api).

Each event has the ID "<epoch>:<sequence>". The epoch changes with every service start, so a
browser that reconnects after a restart, or after more events than the buffer holds, receives
"resync" and fetches the current state instead of missing changes.
"""

import asyncio
import json
import threading
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable

Event = tuple[int, str, dict]


class EventBus:
    def __init__(self, epoch: str, backlog: int = 1000):
        self.epoch = epoch
        self._lock = threading.Lock()
        self._seq = 0
        self._backlog: deque[Event] = deque(maxlen=backlog)
        self._subscribers: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}

    def event_id(self, seq: int) -> str:
        return f"{self.epoch}:{seq}"

    def publish(self, kind: str, payload: dict) -> str:
        with self._lock:
            self._seq += 1
            event = (self._seq, kind, payload)
            self._backlog.append(event)
            subscribers = list(self._subscribers.items())
        for queue, loop in subscribers:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                pass  # that subscriber's event loop has closed
        return self.event_id(event[0])

    def subscribe(self, last_id: str | None) -> tuple[asyncio.Queue, list[Event], bool]:
        queue: asyncio.Queue = asyncio.Queue()
        loop = asyncio.get_running_loop()
        with self._lock:
            backlog: list[Event] = []
            resync = False
            if last_id is not None:
                epoch, _, seq_text = last_id.partition(":")
                if epoch != self.epoch or not seq_text.isdigit():
                    resync = True
                else:
                    seq = int(seq_text)
                    oldest = self._backlog[0][0] if self._backlog else self._seq + 1
                    if seq < oldest - 1:
                        resync = True
                    else:
                        backlog = [e for e in self._backlog if e[0] > seq]
            self._subscribers[queue] = loop
        return queue, backlog, resync

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers.pop(queue, None)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)


def format_event(bus: EventBus, event: Event) -> str:
    seq, kind, payload = event
    data = json.dumps(payload, separators=(",", ":"))
    return f"id: {bus.event_id(seq)}\nevent: {kind}\ndata: {data}\n\n"


async def stream(bus: EventBus, last_id: str | None, *,
                 is_disconnected: Callable[[], Awaitable[bool]],
                 max_events: int | None = None, keepalive: float = 15.0) -> AsyncIterator[str]:
    queue, backlog, resync = bus.subscribe(last_id)
    sent = 0
    try:
        if resync:
            yield "event: resync\ndata: {}\n\n"
            sent += 1
        for event in backlog:
            if max_events is not None and sent >= max_events:
                return
            yield format_event(bus, event)
            sent += 1
        while max_events is None or sent < max_events:
            if await is_disconnected():
                return
            try:
                event = await asyncio.wait_for(queue.get(), timeout=keepalive)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield format_event(bus, event)
            sent += 1
    finally:
        bus.unsubscribe(queue)
