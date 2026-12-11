"""Small shared helpers. No AI, no I/O beyond time."""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from datetime import datetime, timedelta, timezone

# Demo clock: the scenario plays on "Sunday 4 January, 19:00". We keep real
# wall-clock time for ordering but expose a label for the UI (see demo module).
LOCAL_TZ = datetime.now().astimezone().tzinfo


def now() -> datetime:
    return datetime.now(timezone.utc).astimezone(LOCAL_TZ)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=LOCAL_TZ)
    return dt


def minutes_ago(minutes: int) -> str:
    return iso(now() - timedelta(minutes=minutes))


def hours_ago(hours: int) -> str:
    return iso(now() - timedelta(hours=hours))


def strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )


def normalize_text(text: str) -> str:
    """lowercase, accent-free, collapsed whitespace. Used for keys and matching."""
    t = strip_accents((text or "").lower())
    t = t.replace("ß", "ss")
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    return re.sub(r"\s+", " ", t).strip()


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 6:
        return None
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "49" + digits[1:]
    return digits


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


DIGIT_RUN = re.compile(r"\d+")


def digit_runs(text: str) -> list[str]:
    """Every digit sequence, used by the deterministic number guard (WP5)."""
    return DIGIT_RUN.findall(text or "")


def number_guard(original: str, candidate: str) -> tuple[bool, list[str]]:
    """True when every digit run of the original survives in the candidate."""
    missing = [d for d in digit_runs(original) if d not in (candidate or "")]
    return (not missing, missing)


def truncate_sentence(text: str, limit: int) -> str:
    """Cut at the last sentence end before `limit`, else hard-cut on a word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    window = text[:limit]
    for mark in (". ", "! ", "? ", ".", "!", "?"):
        idx = window.rfind(mark)
        if idx > limit * 0.5:
            return window[: idx + 1].strip()
    return window.rsplit(" ", 1)[0].strip() + "…"
