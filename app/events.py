"""In-process Server-Sent Events broadcaster for the staff dashboard (single uvicorn worker)."""
from __future__ import annotations

import asyncio
import json

_subscribers: set[asyncio.Queue] = set()
_loop: asyncio.AbstractEventLoop | None = None


def bind_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def _put(event: str) -> None:
    for q in list(_subscribers):
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            _subscribers.discard(q)  # a stuck client; it will reconnect and get a snapshot


def format_event(kind: str, data: dict) -> str:
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def publish(kind: str, data: dict) -> None:
    """Safe to call from worker threads (STT/turn handling runs in the threadpool)."""
    event = format_event(kind, data)
    if _loop is None:
        return
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        running = None
    if running is _loop:
        _put(event)
    else:
        _loop.call_soon_threadsafe(_put, event)
