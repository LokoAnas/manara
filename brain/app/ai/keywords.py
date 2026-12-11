"""Loader + deterministic classifiers over keywords.json (PLAN Appendix D)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..util import normalize_text

KEYWORDS_FILE = Path(__file__).with_name("keywords.json")

CATEGORY_ORDER = [
    "medical_power",
    "medical_urgent",
    "medication",
    "mobility",
    "heat",
    "food_water",
    "child_care",
    "check_on_person",
    "information",
]


@lru_cache
def data() -> dict:
    return json.loads(KEYWORDS_FILE.read_text(encoding="utf-8"))


def _hit(haystack: str, needles: list[str]) -> str | None:
    for needle in needles:
        n = normalize_text(needle)
        if n and n in haystack:
            return needle
    return None


def is_emergency(text: str, lang: str | None = None) -> tuple[bool, str | None]:
    """Deterministic emergency pre-check (<5 ms). Checks every language, because
    people mix languages. Returns (hit, matched_keyword)."""
    haystack = normalize_text(text)
    table = data()["emergency"]
    langs = [lang] if lang in table else list(table)
    for code in langs:
        match = _hit(haystack, table[code])
        if match:
            return True, match
    if lang in table:  # also scan the rest, mixed-language messages are common
        for code in table:
            if code == lang:
                continue
            match = _hit(haystack, table[code])
            if match:
                return True, match
    return False, None


def classify_category(text: str) -> str:
    """Keyword category classifier. Highest-priority category wins."""
    haystack = normalize_text(text)
    table = data()["categories"]
    for category in CATEGORY_ORDER:
        if _hit(haystack, table.get(category, [])):
            return category
    return "other"


def classify_skills(text: str) -> list[str]:
    haystack = normalize_text(text)
    table = data()["skills"]
    found = [skill for skill, words in table.items() if _hit(haystack, words)]
    if not found:
        found = ["general"]
    elif "general" not in found and len(found) == 0:
        found.append("general")
    return found
