"""In-process pub/sub + WebSocket fan-out (§4.6)."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Iterable

from . import db
from .util import iso

log = logging.getLogger("leuchtfeuer.events")

Channel = str
_sockets: dict[Channel, set[Any]] = {"staff": set(), "public": set()}
_listeners: list[Any] = []  # in-process subscribers (tests, background jobs)


def register(channel: Channel, ws: Any) -> None:
    _sockets.setdefault(channel, set()).add(ws)


def unregister(channel: Channel, ws: Any) -> None:
    _sockets.get(channel, set()).discard(ws)


def connection_count() -> dict[str, int]:
    return {k: len(v) for k, v in _sockets.items()}


def subscribe(callback: Any) -> None:
    _listeners.append(callback)


def unsubscribe(callback: Any) -> None:
    if callback in _listeners:
        _listeners.remove(callback)


async def publish(
    type: str, data: dict, channels: Iterable[Channel] = ("staff",)
) -> None:
    message = {"type": type, "ts": iso(), "data": data}
    payload = json.dumps(message, ensure_ascii=False, default=str)

    try:
        db.insert("event_log", {"ts": message["ts"], "type": type, "payload": payload})
    except Exception as exc:  # never let logging break a request
        log.warning("event_log write failed: %s", exc)

    for channel in channels:
        for ws in list(_sockets.get(channel, set())):
            try:
                await ws.send_text(payload)
            except Exception:
                unregister(channel, ws)

    for cb in list(_listeners):
        try:
            res = cb(message)
            if asyncio.iscoroutine(res):
                await res
        except Exception as exc:
            log.warning("listener failed: %s", exc)


def publish_soon(type: str, data: dict, channels: Iterable[Channel] = ("staff",)) -> None:
    """Fire-and-forget from sync code inside a running loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(publish(type, data, channels))
