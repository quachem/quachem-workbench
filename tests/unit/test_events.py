import asyncio
import threading

from qchem_workbench.api.events import EventBus, stream


async def _never():
    return False


async def _collect(chunks):
    return [chunk async for chunk in chunks]


def test_a_subscriber_receives_the_events_published_after_it_subscribed():
    async def main():
        bus = EventBus(epoch="e1")

        async def publish_later():
            await asyncio.sleep(0.01)
            bus.publish("job", {"n": 1})
            bus.publish("job", {"n": 2})

        task = asyncio.create_task(publish_later())
        out = await _collect(stream(bus, None, is_disconnected=_never, max_events=2))
        await task
        return out

    assert asyncio.run(main()) == ['id: e1:1\nevent: job\ndata: {"n":1}\n\n',
                                   'id: e1:2\nevent: job\ndata: {"n":2}\n\n']


def test_a_reconnecting_subscriber_receives_the_events_it_missed():
    bus = EventBus(epoch="e1")
    for n in range(3):
        bus.publish("job", {"n": n})
    out = asyncio.run(_collect(stream(bus, "e1:1", is_disconnected=_never, max_events=2)))
    assert [chunk.splitlines()[0] for chunk in out] == ["id: e1:2", "id: e1:3"]


def test_a_subscriber_from_an_earlier_service_run_is_told_to_resync():
    bus = EventBus(epoch="e2")
    bus.publish("job", {"n": 1})
    out = asyncio.run(_collect(stream(bus, "e1:7", is_disconnected=_never, max_events=1)))
    assert out == ["event: resync\ndata: {}\n\n"]


def test_a_subscriber_older_than_the_buffer_is_told_to_resync():
    bus = EventBus(epoch="e1", backlog=2)
    for n in range(5):
        bus.publish("job", {"n": n})
    out = asyncio.run(_collect(stream(bus, "e1:1", is_disconnected=_never, max_events=1)))
    assert out == ["event: resync\ndata: {}\n\n"]


def test_an_event_published_from_another_thread_reaches_the_subscriber():
    async def main():
        bus = EventBus(epoch="e1")
        threading.Timer(0.02, bus.publish, args=("job", {"from": "thread"})).start()
        return await _collect(stream(bus, None, is_disconnected=_never, max_events=1))

    assert asyncio.run(main()) == ['id: e1:1\nevent: job\ndata: {"from":"thread"}\n\n']


def test_a_finished_stream_removes_its_subscriber():
    bus = EventBus(epoch="e1")
    bus.publish("job", {})
    asyncio.run(_collect(stream(bus, "e1:0", is_disconnected=_never, max_events=1)))
    assert bus.subscriber_count() == 0
