"""WP3 - Module 2: report a need, deterministic triage, dedupe, geo."""
from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel, Field

from .. import db, geo
from ..ai import llm
from ..ai.keywords import classify_category
from ..ai.llm import AIError
from ..config import settings
from ..events import publish
from ..util import hours_ago, iso, normalize_text, truncate_sentence

log = logging.getLogger("leuchtfeuer.needs")

CATEGORIES = [
    "medical_power", "medical_urgent", "medication", "mobility", "heat",
    "food_water", "child_care", "information", "check_on_person", "other",
]
URGENCY_RANK = {"critical": 3, "high": 2, "normal": 1, "low": 0}
DEDUPE_WINDOW_HOURS = 48

FRIDGE_WORDS = ["insulin", "kuhl", "kuhlschrank", "fridge", "kuehl"]
INFANT_WORDS = ["baby", "saugling", "neugeboren", "infant", "kleinkind"]


class NeedExtract(BaseModel):
    person_name: str | None = None
    address: str | None = None
    floor: str | None = None
    lives_alone: bool | None = None
    age: int | None = None
    person_lang: str | None = None
    category: str = "other"
    symptoms_or_device: str | None = None
    summary_de: str = ""
    urgency_suggestion: Literal["high", "normal", "low"] = "normal"


class NeedIn(BaseModel):
    text: str
    lang: str = "de"
    consent: bool = True
    contact: str | None = None
    for_self: bool = True
    # optional structured fields from the guided form (WP10)
    person_name: str | None = None
    address: str | None = None
    floor: str | None = None
    lives_alone: bool | None = None
    age: int | None = None
    person_lang: str | None = None
    category: str | None = None
    source: str = "citizen"
    extras: dict = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# triage - pure code, the LLM never decides urgency (PLAN golden rule 2)
# --------------------------------------------------------------------------- #
def triage(extract: NeedExtract, raw_text: str = "") -> tuple[str, str]:
    """Rules are evaluated top-down, the highest urgency wins."""
    haystack = normalize_text(f"{raw_text} {extract.summary_de} {extract.symptoms_or_device or ''}")
    category = extract.category if extract.category in CATEGORIES else "other"
    reasons: list[str] = []
    urgency = "low"

    def raise_to(level: str, reason: str) -> None:
        nonlocal urgency
        if URGENCY_RANK[level] > URGENCY_RANK[urgency]:
            urgency = level
        if reason not in reasons:
            reasons.append(reason)

    if category == "medical_power":
        raise_to("critical", "Gerät braucht Strom")
    if category == "medical_urgent":
        raise_to("critical", "akute medizinische Lage")
    if category == "medication" and any(w in haystack for w in FRIDGE_WORDS):
        raise_to("high", "Medikament braucht Kühlung")
    if extract.lives_alone and ((extract.age or 0) >= 75 or category in ("mobility", "heat")):
        raise_to("high", "lebt allein")
    if category == "heat" and any(w in haystack for w in INFANT_WORDS):
        raise_to("high", "Säugling betroffen")
    if category == "check_on_person":
        raise_to("normal", "Person soll aufgesucht werden")
    if category in ("food_water", "information", "child_care"):
        raise_to("normal", "Versorgung/Information")
    if not reasons:
        reasons.append("keine Eskalationsregel erfüllt")

    # the model may only lift low -> normal, never set high or critical
    if urgency == "low" and extract.urgency_suggestion in ("normal", "high"):
        urgency = "normal"
        reasons.append("Hinweis aus der Meldung")

    return urgency, " · ".join(reasons)


def dedupe_key(address: str | None, category: str) -> str | None:
    if not address:
        return None
    street, number = geo.split_address(address)
    if not street:
        return None
    return f"{geo.canonical_street(street)}|{number or ''}|{category}"


def find_duplicate(key: str | None) -> dict | None:
    if not key:
        return None
    return db.q1(
        "SELECT * FROM needs WHERE dedupe_key = ? AND created_at >= ? "
        "AND status NOT IN ('done','cancelled') AND duplicate_of IS NULL "
        "ORDER BY id LIMIT 1",
        (key, hours_ago(DEDUPE_WINDOW_HOURS)),
    )


async def extract_need(text: str) -> NeedExtract:
    try:
        return await llm.run_prompt("extract_need", {"text": text}, NeedExtract)
    except (AIError, Exception) as exc:  # keyword fallback (PLAN WP3.6)
        log.warning("extract_need failed, using keyword fallback: %s", exc)
        llm.note_fallback()
        return NeedExtract(
            category=classify_category(text),
            summary_de=truncate_sentence(text, 140),
            urgency_suggestion="normal",
        )


async def create_need(payload: NeedIn) -> dict:
    extract = await extract_need(payload.text)

    # structured form fields always beat the extraction
    for field in ("person_name", "address", "floor", "lives_alone", "age", "person_lang"):
        value = getattr(payload, field)
        if value not in (None, ""):
            setattr(extract, field, value)
    if payload.category in CATEGORIES:
        extract.category = payload.category
    if extract.category not in CATEGORIES:
        extract.category = classify_category(payload.text)
    if not extract.summary_de:
        extract.summary_de = truncate_sentence(payload.text, 140)

    urgency, reason = triage(extract, payload.text)
    lat, lon, street = geo.locate(extract.address)
    address = extract.address
    if street and address:
        _, number = geo.split_address(address)
        address = f"{street} {number}".strip() if number else street

    key = dedupe_key(address, extract.category)
    duplicate = find_duplicate(key)

    now = iso()
    need_id = db.insert(
        "needs",
        {
            "public_code": db.next_public_code("N", "needs"),
            "created_at": now, "updated_at": now,
            "source": payload.source if payload.source in ("citizen", "staff", "import", "demo") else "citizen",
            "reporter_lang": payload.lang, "raw_text": payload.text,
            "summary_de": extract.summary_de, "category": extract.category,
            "urgency": urgency, "urgency_reason": reason,
            "person_name": extract.person_name, "address": address, "floor": extract.floor,
            "lat": lat, "lon": lon,
            "lives_alone": int(extract.lives_alone) if extract.lives_alone is not None else None,
            "age": extract.age, "person_lang": extract.person_lang or payload.lang,
            "contact": payload.contact, "consent": int(bool(payload.consent)),
            "status": "open", "dedupe_key": key,
            "duplicate_of": duplicate["id"] if duplicate else None,
            "origin_node": settings.node_id,
        },
    )
    row = get_need(need_id)
    await publish("need.created", row)
    if duplicate and URGENCY_RANK[urgency] > URGENCY_RANK[duplicate["urgency"]]:
        # a duplicate may still raise the urgency of the original case
        db.update("needs", duplicate["id"], {"urgency": urgency, "urgency_reason": reason, "updated_at": now})
        await publish("need.updated", get_need(duplicate["id"]))
    return row


def get_need(need_id: int) -> dict:
    return db.q1("SELECT * FROM needs WHERE id = ?", (need_id,)) or {}


def list_needs(
    status: str | None = None,
    include_duplicates: bool = False,
    newest_first: bool = True,
) -> list[dict]:
    """Display order is urgency then newest first (a fresh critical case must
    be at the top of the wall). The matcher asks for newest_first=False so the
    person who has waited longest is served first."""
    sql = (
        "SELECT * FROM needs WHERE 1=1 "
        + ("" if include_duplicates else "AND duplicate_of IS NULL ")
        + ("AND status = ? " if status else "")
        + "ORDER BY CASE urgency WHEN 'critical' THEN 0 WHEN 'high' THEN 1 "
          "WHEN 'normal' THEN 2 ELSE 3 END, created_at "
        + ("DESC" if newest_first else "ASC")
    )
    return db.q(sql, (status,) if status else ())


async def update_need(need_id: int, changes: dict) -> dict:
    allowed = {k: v for k, v in changes.items() if k in ("urgency", "status", "category", "summary_de") and v}
    if not allowed:
        return get_need(need_id)
    allowed["updated_at"] = iso()
    if "urgency" in allowed:
        allowed["urgency_reason"] = "manuell durch Personal gesetzt"
    db.update("needs", need_id, allowed)
    row = get_need(need_id)
    await publish("need.updated", row)
    return row
