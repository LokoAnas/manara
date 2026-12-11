"""Staff PIN guard (§4.4)."""
from __future__ import annotations

from fastapi import Header, HTTPException

from .config import settings


async def require_staff(x_staff_pin: str | None = Header(default=None)) -> bool:
    if x_staff_pin != settings.staff_pin:
        raise HTTPException(
            status_code=401,
            detail={"error": "unauthorized", "message": "Falsche oder fehlende PIN."},
        )
    return True


def pin_ok(pin: str | None) -> bool:
    return pin == settings.staff_pin
