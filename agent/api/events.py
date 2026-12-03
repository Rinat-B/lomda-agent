"""Thread-safe event log for the SSE stream: every event gets an increasing id, so a client that
reconnects (EventSource sends Last-Event-ID) receives only what it missed."""

import json
import threading
import time
from collections import deque
from typing import Iterator

KEEP_EVENTS = 2000
KEEPALIVE_SECONDS = 15


class EventBus:
    def __init__(self, keep: int = KEEP_EVENTS):
        self._events: deque[dict] = deque(maxlen=keep)
        self._next_id = 1
        self._cond = threading.Condition()
        self.listener = None  # called with each event after it is queued (the conversation's transcript)

    def emit(self, type_: str, **data) -> dict:
        with self._cond:
            event = {"id": self._next_id, "type": type_, "time": time.time(), **data}
            self._next_id += 1
            self._events.append(event)
            self._cond.notify_all()
        if self.listener is not None:
            self.listener(event)
        return event

    @property
    def last_id(self) -> int:
        with self._cond:
            return self._next_id - 1

    def since(self, after: int) -> list[dict]:
        with self._cond:
            return [e for e in self._events if e["id"] > after]

    def wait(self, after: int, timeout: float) -> list[dict]:
        """The events after `after`, waiting up to `timeout` seconds for at least one."""
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                found = [e for e in self._events if e["id"] > after]
                left = deadline - time.monotonic()
                if found or left <= 0:
                    return found
                self._cond.wait(left)


def sse_format(event: dict) -> str:
    data = json.dumps(event, ensure_ascii=False, default=str)
    return f"id: {event['id']}\nevent: {event['type']}\ndata: {data}\n\n"


def sse_stream(bus: EventBus, after: int, stop: threading.Event | None = None,
               keepalive: float = KEEPALIVE_SECONDS) -> Iterator[str]:
    """Server-sent events: everything after `after`, then new events as they come."""
    yield "retry: 2000\n\n"
    last = after
    while stop is None or not stop.is_set():
        events = bus.wait(last, keepalive)
        if not events:
            yield ": keepalive\n\n"
            continue
        for event in events:
            last = event["id"]
            yield sse_format(event)
