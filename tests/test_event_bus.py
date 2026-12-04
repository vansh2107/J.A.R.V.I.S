"""Tests for the central event bus.

The bus is the backbone of the ecosystem: JARVIS, VISION, and FRIDAY all
publish and subscribe through it. Delivery is asynchronous, so these tests
use an explicit wait rather than sleeping, which keeps them fast and free
of flakiness.
"""

from __future__ import annotations

import threading
import time

import pytest

from event_bus import Event, EventBus, EventPriority


@pytest.fixture()
def bus(tmp_path) -> EventBus:
    """A bus with its own log file, so tests never share state."""
    return EventBus(log_file=str(tmp_path / "events" / "history.jsonl"))


def _wait_for(predicate, timeout: float = 5.0) -> bool:
    """Poll until the predicate holds or the timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_publish_delivers_to_a_subscriber(bus: EventBus) -> None:
    """A subscribed handler receives the published event."""
    received: list[Event] = []
    bus.subscribe("app_opened", received.append)
    bus.publish("app_opened", {"app": "spotify"})
    assert _wait_for(lambda: len(received) == 1)
    assert received[0].payload == {"app": "spotify"}


def test_publish_normalizes_the_topic(bus: EventBus) -> None:
    """A PascalCase publish reaches a snake_case subscription."""
    received: list[Event] = []
    bus.subscribe("app_opened", received.append)
    bus.publish("AppOpened", {"app": "brave"})
    assert _wait_for(lambda: len(received) == 1)
    assert received[0].event_type == "app_opened"


def test_wildcard_subscriber_receives_every_topic(bus: EventBus) -> None:
    """A '*' subscription sees events of any type."""
    received: list[Event] = []
    bus.subscribe("*", received.append)
    bus.publish("user_idle")
    bus.publish("app_opened")
    assert _wait_for(lambda: len(received) == 2)


def test_unsubscribe_stops_delivery(bus: EventBus) -> None:
    """After unsubscribing, the handler is no longer called."""
    received: list[Event] = []
    bus.subscribe("app_opened", received.append)
    bus.publish("app_opened")
    assert _wait_for(lambda: len(received) == 1)

    bus.unsubscribe("app_opened", received.append)
    bus.publish("app_opened")
    time.sleep(0.2)
    assert len(received) == 1


def test_a_failing_handler_does_not_break_delivery(bus: EventBus) -> None:
    """One broken subscriber must not stop the others."""
    delivered: list[Event] = []

    def broken(_event: Event) -> None:
        raise RuntimeError("handler failure")

    bus.subscribe("app_opened", broken)
    bus.subscribe("app_opened", delivered.append)
    bus.publish("app_opened")
    assert _wait_for(lambda: len(delivered) == 1)


def test_legacy_two_argument_handler_still_works(bus: EventBus) -> None:
    """The legacy (name, payload) callback signature is still supported."""
    received: list[tuple] = []

    def legacy(event_type, payload):
        received.append((event_type, payload))

    bus.subscribe("app_opened", legacy)
    bus.publish("app_opened", {"app": "vscode"})
    assert _wait_for(lambda: len(received) == 1)
    assert received[0] == ("app_opened", {"app": "vscode"})


def test_publish_returns_an_event_id(bus: EventBus) -> None:
    """A published event carries a unique identifier."""
    first = bus.publish("user_idle")
    second = bus.publish("user_idle")
    assert first
    assert first != second


def test_event_serialises_to_a_dict(bus: EventBus) -> None:
    """An event converts to a JSON-friendly dictionary."""
    event = Event(event_type="app_opened", payload={"app": "spotify"})
    data = event.to_dict()
    assert data["event_type"] == "app_opened"
    assert data["payload"] == {"app": "spotify"}
    assert data["priority"] == "MEDIUM"


def test_priority_orders_the_dispatch_queue(tmp_path) -> None:
    """A critical event is dequeued ahead of a background one.

    Priority governs the order events leave the priority queue. It does not
    govern the order handlers *finish*, because handlers run concurrently in
    a thread pool — so this test asserts on the queue's ordering, which is
    what the bus actually controls.

    The dispatcher is stopped for the duration so the queue is not drained
    underneath the assertion.
    """
    bus = EventBus(log_file=str(tmp_path / "events" / "history.jsonl"))
    bus._shutdown = True  # keep the dispatcher thread from draining the queue

    bus.publish("ordered", {"name": "background"}, priority=EventPriority.BACKGROUND)
    bus.publish("ordered", {"name": "critical"}, priority=EventPriority.CRITICAL)

    queued = []
    while not bus._pq.empty():
        queued.append(bus._pq.get_nowait())

    names = [event.payload["name"] for _prio, _seq, event, _cbs in queued]
    assert names == ["critical", "background"]


def test_priority_queue_orders_by_priority_then_arrival(tmp_path) -> None:
    """Within one priority, events keep their publication order."""
    bus = EventBus(log_file=str(tmp_path / "events" / "history.jsonl"))
    bus._shutdown = True  # keep the dispatcher from draining the queue

    for index in range(3):
        bus.publish("ordered", {"name": f"same-{index}"}, priority=EventPriority.MEDIUM)
    bus.publish("ordered", {"name": "urgent"}, priority=EventPriority.CRITICAL)

    queued = []
    while not bus._pq.empty():
        queued.append(bus._pq.get_nowait())

    names = [event.payload["name"] for _prio, _seq, event, _cbs in queued]
    assert names == ["urgent", "same-0", "same-1", "same-2"]


def test_correlated_events_can_be_replayed(bus: EventBus) -> None:
    """Events sharing a correlation id are retrievable from the log."""
    bus.publish("app_opened", {"n": 1}, correlation_id="corr-1")
    bus.publish("user_idle", {"n": 2}, correlation_id="corr-1")
    bus.publish("user_idle", {"n": 3}, correlation_id="other")

    assert _wait_for(lambda: len(bus.replay("corr-1")) == 2)
    replayed = bus.replay("corr-1")
    assert {event.payload["n"] for event in replayed} == {1, 2}


def test_replay_of_an_unknown_correlation_is_empty(bus: EventBus) -> None:
    """Replaying an id that never happened returns nothing."""
    bus.publish("app_opened", correlation_id="corr-1")
    assert _wait_for(lambda: bus.replay("corr-1"))
    assert bus.replay("nope") == []


def test_publish_is_safe_from_multiple_threads(bus: EventBus) -> None:
    """Concurrent publishers must not corrupt the bus."""
    received: list[Event] = []
    bus.subscribe("burst", received.append)
    barrier = threading.Barrier(6)

    def worker(index: int) -> None:
        barrier.wait()
        for step in range(10):
            bus.publish("burst", {"worker": index, "step": step})

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert _wait_for(lambda: len(received) == 60, timeout=15.0)
    assert len(received) == 60
