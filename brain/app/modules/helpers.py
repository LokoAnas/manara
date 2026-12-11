"""WP4 - helper sign-up, skill normalisation, identity merge."""
from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field

from .. import db, geo
from ..ai import llm
from ..ai.keywords import classify_skills
from ..ai.llm import AIError
from ..config import settings
from ..events import publish
from ..util import iso, normalize_phone, now, parse_iso, sha256

log = logging.getLogger("leuchtfeuer.helpers")

SKILLS = [
    "nurse", "doctor", "first_aid", "driver", "heavy_lifting", "electrician",
    "translator", "child_care", "elder_care", "general",
]


class SkillsOut(BaseModel):
    skills: list[str] = Field(default_factory=list)


class HelperIn(BaseModel):
    name: str
    contact: str | None = None
    birth_year: int | None = None
    skills_text: str = ""
    languages: list[str] = Field(default_factory=lambda: ["de"])
    has_car: bool = False
    available_until: str | None = None
    street: str | None = None
    consent: bool = True


def identity_hash(name: str, contact: str | None, birth_year: int | None) -> str:
    phone = normalize_phone(contact)
    if phone:
        return sha256(phone)
    return sha256(f"{(name or '').strip().lower()}|{birth_year or ''}")


async def normalize_skills(text: str) -> list[str]:
    if not (text or "").strip():
        return ["general"]
    try:
        out = await llm.run_prompt("normalize_skills", {"text": text}, SkillsOut)
        skills = [s for s in out.skills if s in SKILLS]
    except (AIError, Exception) as exc:
        log.warning("normalize_skills failed, keyword fallback: %s", exc)
        llm.note_fallback()
        skills = []
    if not skills:
        skills = [s for s in classify_skills(text) if s in SKILLS]
    return skills or ["general"]


async def create_helper(payload: HelperIn) -> dict:
    skills = await normalize_skills(payload.skills_text)
    ident = identity_hash(payload.name, payload.contact, payload.birth_year)
    lat, lon, _ = geo.locate(payload.street)

    existing = db.q1("SELECT * FROM helpers WHERE identity_hash = ?", (ident,))
    data = {
        "name": payload.name.strip(),
        "contact": payload.contact,
        "identity_hash": ident,
        "raw_skills": payload.skills_text,
        "skills": json.dumps(sorted(set(skills))),
        "languages": json.dumps(payload.languages or ["de"]),
        "has_car": int(bool(payload.has_car)),
        "available_until": payload.available_until,
        "lat": lat, "lon": lon,
        "consent": int(bool(payload.consent)),
    }
    if existing:  # double sign-up -> merge, keep the first record (PLAN WP4.7)
        merged = dict(data)
        merged["skills"] = json.dumps(
            sorted(set(json.loads(existing["skills"])) | set(skills))
        )
        merged["status"] = existing["status"]
        db.update("helpers", existing["id"], merged)
        row = get_helper(existing["id"])
        await publish("helper.created", {**row, "merged": True})
        return row

    helper_id = db.insert(
        "helpers",
        {
            "public_code": db.next_public_code("H", "helpers"),
            "created_at": iso(),
            "status": "available",
            "origin_node": settings.node_id,
            **data,
        },
    )
    row = get_helper(helper_id)
    await publish("helper.created", row)
    return row


def _decode(row: dict) -> dict:
    row = dict(row)
    for field in ("skills", "languages"):
        try:
            row[field] = json.loads(row.get(field) or "[]")
        except (TypeError, ValueError):
            row[field] = []
    row["has_car"] = bool(row.get("has_car"))
    return row


def get_helper(helper_id: int) -> dict:
    row = db.q1("SELECT * FROM helpers WHERE id = ?", (helper_id,))
    return _decode(row) if row else {}


def by_code(public_code: str) -> dict | None:
    row = db.q1("SELECT * FROM helpers WHERE public_code = ?", (public_code,))
    return _decode(row) if row else None


def list_helpers(status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM helpers" + (" WHERE status = ?" if status else "") + " ORDER BY created_at DESC"
    return [_decode(r) for r in db.q(sql, (status,) if status else ())]


def available_helpers() -> list[dict]:
    return [h for h in list_helpers() if h["status"] in ("available", "busy")]


def is_available_long_enough(helper: dict, minutes: int = 45) -> bool:
    until = parse_iso(helper.get("available_until"))
    if until is None:
        return True  # unknown availability is not held against a volunteer
    return (until - now()).total_seconds() > minutes * 60


def active_task_count(helper_id: int) -> int:
    row = db.q1(
        "SELECT COUNT(*) AS n FROM tasks WHERE helper_id = ? "
        "AND status IN ('proposed','confirmed','accepted')",
        (helper_id,),
    )
    return int(row["n"]) if row else 0


async def set_status(helper_id: int, status: str) -> dict:
    if status in ("available", "busy", "off"):
        db.update("helpers", helper_id, {"status": status})
    return get_helper(helper_id)
