"""WebSocket endpoints (§4.6)."""
from __future__ import annotations

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .. import events
from ..security import pin_ok

router = APIRouter()
PING_SECONDS = 20


async def _serve(ws: WebSocket, channel: str) -> None:
    await ws.accept()
    events.register(channel, ws)

    async def ping() -> None:
        while True:
            await asyncio.sleep(PING_SECONDS)
            await ws.send_json({"type": "ping", "ts": None, "data": {}})

    pinger = asyncio.create_task(ping())
    try:
        while True:
            await ws.receive_text()  # clients send nothing; this detects close
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        pinger.cancel()
        with contextlib.suppress(Exception):
            await pinger
        events.unregister(channel, ws)


@router.websocket("/ws/staff")
async def ws_staff(websocket: WebSocket, pin: str | None = None) -> None:
    if not pin_ok(pin):
        await websocket.close(code=4401)
        return
    await _serve(websocket, "staff")


@router.websocket("/ws/public")
async def ws_public(websocket: WebSocket) -> None:
    await _serve(websocket, "public")
