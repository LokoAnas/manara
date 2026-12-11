"""WP8 - battery mode. Decides which LLM model every call uses."""
from __future__ import annotations

import asyncio
import logging

from ..config import settings
from ..events import publish

log = logging.getLogger("leuchtfeuer.power")

_state: dict = {
    "plugged": True,
    "percent": 100.0,
    "mode": "performance",
    "source": "config",
    "override": None,  # staff forced mode
}


def _read_battery() -> tuple[bool, float, str]:
    if settings.power_simulate:
        return bool(_state["plugged"]), float(_state["percent"]), "simulated"
    try:
        import psutil

        battery = psutil.sensors_battery()
    except Exception:
        battery = None
    if battery is None:
        return True, 100.0, "config"
    return bool(battery.power_plugged), float(battery.percent), "measured"


def decide_mode(plugged: bool, percent: float) -> str:
    if _state["override"]:
        return _state["override"]
    if plugged:
        return "performance"
    return "saver" if percent <= settings.power_saver_threshold else "performance"


def current_llm_model() -> str:
    return (
        settings.llm_model_saver
        if _state["mode"] == "saver"
        else settings.llm_model_performance
    )


def snapshot() -> dict:
    return {
        "plugged": _state["plugged"],
        "percent": round(_state["percent"]),
        "mode": _state["mode"],
        "model_in_use": current_llm_model(),
        "runtime_min_performance": settings.runtime_perf_min,
        "runtime_min_saver": settings.runtime_saver_min,
        "measured_on": settings.runtime_measured_on or None,
        "runtime_label": "gemessen" if settings.runtime_measured_on else "Schätzung",
        "source": _state["source"],
        "override": _state["override"],
        "simulate": bool(settings.power_simulate),
    }


async def refresh(force_event: bool = False) -> dict:
    plugged, percent, source = _read_battery()
    previous = _state["mode"]
    _state.update(plugged=plugged, percent=percent, source=source)
    _state["mode"] = decide_mode(plugged, percent)
    if _state["mode"] != previous or force_event:
        log.info("power mode %s -> %s (%.0f%%)", previous, _state["mode"], percent)
        await publish("power.changed", snapshot())
    return snapshot()


async def set_simulated(percent: float, plugged: bool) -> dict:
    _state.update(percent=float(percent), plugged=bool(plugged))
    return await refresh(force_event=True)


async def set_override(mode: str | None) -> dict:
    _state["override"] = mode if mode in ("performance", "saver") else None
    return await refresh(force_event=True)


async def watch_loop(interval: int = 10) -> None:
    while True:
        try:
            await refresh()
        except Exception as exc:
            log.warning("power refresh failed: %s", exc)
        await asyncio.sleep(interval)
