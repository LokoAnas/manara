"""WP3 - address lookup against data/scenario/streets.csv with rapidfuzz."""
from __future__ import annotations

import csv
import logging
import re
from dataclasses import dataclass
from functools import lru_cache

from rapidfuzz import fuzz, process

from .config import settings
from .util import normalize_text

log = logging.getLogger("leuchtfeuer.geo")

STREETS_FILE = settings.data_path / "scenario" / "streets.csv"
_HOUSE_RE = re.compile(r"(\d+)\s*([a-zA-Z])?")


@dataclass(frozen=True)
class Street:
    street: str
    house_from: int
    house_to: int
    lat: float
    lon: float


@lru_cache
def streets() -> list[Street]:
    if not STREETS_FILE.exists():
        log.warning("streets.csv missing at %s", STREETS_FILE)
        return []
    rows: list[Street] = []
    with STREETS_FILE.open(encoding="utf-8") as fh:
        # the file starts with '#' comment lines; DictReader must not take one
        # of them as the header row
        lines = [ln for ln in fh if not ln.lstrip().startswith("#")]
        for row in csv.DictReader(lines):
            if not row.get("street") or row["street"].startswith("#"):
                continue
            try:
                rows.append(
                    Street(
                        street=row["street"].strip(),
                        house_from=int(row.get("house_from") or 1),
                        house_to=int(row.get("house_to") or 200),
                        lat=float(row["lat"]),
                        lon=float(row["lon"]),
                    )
                )
            except (ValueError, KeyError):
                continue
    return rows


def reload() -> None:
    streets.cache_clear()


def split_address(address: str) -> tuple[str, int | None]:
    """'Goethestr. 12, 4. OG' -> ('Goethestr.', 12)"""
    text = (address or "").split(",")[0].strip()
    match = _HOUSE_RE.search(text)
    number = int(match.group(1)) if match else None
    name = text[: match.start()].strip() if match else text
    return name.strip(" .,"), number


def canonical_street(name: str) -> str:
    """'Goethestr.' and 'Goethestraße' must collapse to one key."""
    n = normalize_text(name)
    n = re.sub(r"\bstr\b", "strasse", n)   # "Goethe str." -> "goethe strasse"
    n = re.sub(r"str$", "strasse", n)        # "Goethestr."  -> "goethestrasse"
    return n.replace(" ", "").strip()


_expand = canonical_street


def locate(address: str | None) -> tuple[float | None, float | None, str | None]:
    """(lat, lon, matched_street). No match -> (None, None, None)."""
    if not address:
        return None, None, None
    rows = streets()
    if not rows:
        return None, None, None
    name, number = split_address(address)
    if not name:
        return None, None, None
    needle = _expand(name)
    choices = {i: _expand(s.street) for i, s in enumerate(rows)}
    match = process.extractOne(
        needle, choices, scorer=fuzz.WRatio, score_cutoff=80
    )
    if not match:
        return None, None, None
    idx = match[2]
    candidates = [s for s in rows if _expand(s.street) == choices[idx]]
    chosen = candidates[0]
    if number is not None:
        for street in candidates:
            if street.house_from <= number <= street.house_to:
                chosen = street
                break
    # nudge by house number so pins on one street do not stack exactly
    offset = ((number or 1) % 20) * 0.00012
    return round(chosen.lat + offset, 6), round(chosen.lon + offset, 6), chosen.street


def street_names() -> list[str]:
    seen, out = set(), []
    for s in streets():
        if s.street not in seen:
            seen.add(s.street)
            out.append(s.street)
    return out


def bbox() -> dict | None:
    rows = streets()
    if not rows:
        return None
    lats = [s.lat for s in rows]
    lons = [s.lon for s in rows]
    return {"min_lat": min(lats), "max_lat": max(lats), "min_lon": min(lons), "max_lon": max(lons)}
