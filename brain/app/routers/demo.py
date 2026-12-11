"""WP12 - demo controller. Staff PIN protected."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from ..modules import demo
from ..security import require_staff

router = APIRouter(prefix="/api/demo", tags=["demo"], dependencies=[Depends(require_staff)])

INJECTIONS = {"rumor_wave", "battery_drop"}


@router.post("/reset")
async def reset() -> dict:
    return await demo.reset()


@router.post("/seed")
async def seed() -> dict:
    return await demo.seed()


@router.post("/inject/{name}")
async def inject(name: str, background: BackgroundTasks, seconds: float = 30.0) -> dict:
    if name not in INJECTIONS:
        raise HTTPException(status_code=404, detail={"error": "unknown_injection", "message": name})
    if name == "rumor_wave":
        background.add_task(demo.inject_rumor_wave, seconds)
        return {"ok": True, "running": "rumor_wave", "seconds": seconds}
    background.add_task(demo.inject_battery_drop)
    return {"ok": True, "running": "battery_drop"}


@router.post("/bundle")
async def build_bundle() -> dict:
    path = demo.build_steglitz_bundle()
    return {"ok": True, "path": str(path), "bytes": path.stat().st_size}
