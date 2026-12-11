"""WP4 - scoring, matcher and routes. Pure code, no LLM (PLAN golden rule 2)."""
from __future__ import annotations

import logging

from .. import db
from ..config import settings
from ..events import publish
from ..util import haversine_km, iso
from . import helpers as helpers_mod
from . import needs as needs_mod

log = logging.getLogger("leuchtfeuer.matching")

PREFERRED_SKILLS: dict[str, list[str]] = {
    "medical_power": ["nurse", "doctor", "electrician"],
    "medical_urgent": ["doctor", "nurse", "first_aid"],
    "medication": ["nurse", "driver"],
    "mobility": ["heavy_lifting", "elder_care"],
    "heat": ["general", "elder_care"],
    "food_water": ["general", "driver"],
    "child_care": ["child_care"],
    "information": ["general", "translator"],
    "check_on_person": ["general", "translator"],
    "other": ["general"],
}
CAR_HELPS = {"medical_power", "medication", "heat", "food_water"}
MIN_SCORE = 50.0
MAX_ACTIVE_TASKS = 3

SKILL_LABEL_DE = {
    "nurse": "Pflegekraft", "doctor": "Ärztin/Arzt", "first_aid": "Ersthelfer",
    "driver": "Fahrer", "heavy_lifting": "kann tragen", "electrician": "Elektriker",
    "translator": "Übersetzer", "child_care": "Kinderbetreuung",
    "elder_care": "Altenpflege", "general": "allgemeine Hilfe",
}
LANG_LABEL_DE = {
    "de": "Deutsch", "de-LS": "Deutsch", "en": "Englisch", "ar": "Arabisch",
    "tr": "Türkisch", "uk": "Ukrainisch", "ru": "Russisch", "pl": "Polnisch",
}


def skill_fit(need_category: str, skills: list[str]) -> float:
    preferred = PREFERRED_SKILLS.get(need_category, ["general"])
    if any(s in preferred for s in skills):
        return 1.0
    if "general" in skills:
        return 0.5
    return 0.0


def lang_match(need_lang: str | None, languages: list[str]) -> float:
    if not need_lang:
        return 1.0
    return 1.0 if need_lang in languages else 0.0


def distance_km(need: dict, helper: dict) -> float | None:
    if None in (need.get("lat"), need.get("lon"), helper.get("lat"), helper.get("lon")):
        return None
    return haversine_km(need["lat"], need["lon"], helper["lat"], helper["lon"])


def distance_score(km: float | None) -> float:
    if km is None:
        return 0.5
    return max(0.0, 1.0 - km / 2.0)


def score(need: dict, helper: dict, active_tasks: int = 0) -> tuple[float, dict]:
    km = distance_km(need, helper)
    parts = {
        "skill_fit": skill_fit(need.get("category", "other"), helper.get("skills", [])),
        "lang_match": lang_match(need.get("person_lang"), helper.get("languages", [])),
        "distance_score": distance_score(km),
        "car_bonus": 1.0 if (helper.get("has_car") and need.get("category") in CAR_HELPS) else 0.0,
        "availability": 1.0 if helpers_mod.is_available_long_enough(helper) else 0.0,
        "km": km,
        "active_tasks": active_tasks,
    }
    total = (
        40 * parts["skill_fit"]
        + 20 * parts["lang_match"]
        + 20 * parts["distance_score"]
        + 10 * parts["car_bonus"]
        + 10 * parts["availability"]
        - 15 * active_tasks
    )
    return round(max(0.0, total), 1), parts


def reason_text(need: dict, helper: dict, parts: dict) -> str:
    """German reason assembled from the score parts, never from an LLM."""
    bits: list[str] = []
    preferred = PREFERRED_SKILLS.get(need.get("category", "other"), [])
    match = next((s for s in helper.get("skills", []) if s in preferred), None)
    if match:
        bits.append(SKILL_LABEL_DE.get(match, match))
    elif "general" in helper.get("skills", []):
        bits.append(SKILL_LABEL_DE["general"])
    need_lang = need.get("person_lang")
    if need_lang and need_lang in helper.get("languages", []):
        bits.append(f"spricht {LANG_LABEL_DE.get(need_lang, need_lang)}")
    km = parts.get("km")
    if km is not None:
        bits.append(f"{int(km * 1000)} m" if km < 1 else f"{km:.1f} km")
    if helper.get("has_car"):
        bits.append("hat Auto")
    return " · ".join(bits) or "verfügbar"


def open_needs_for_matching() -> list[dict]:
    return [
        n for n in needs_mod.list_needs(status="open", newest_first=False)
        if not db.q1(
            "SELECT id FROM tasks WHERE need_id = ? AND status IN ('proposed','confirmed','accepted','done')",
            (n["id"],),
        )
    ]


async def run_matcher() -> list[dict]:
    """Greedy: needs by (urgency, age), best helper with score >= 50."""
    candidates = helpers_mod.available_helpers()
    load = {h["id"]: helpers_mod.active_task_count(h["id"]) for h in candidates}
    proposals: list[dict] = []

    for need in open_needs_for_matching():
        best: tuple[float, dict, dict] | None = None
        for helper in candidates:
            if load[helper["id"]] >= MAX_ACTIVE_TASKS:
                continue
            value, parts = score(need, helper, load[helper["id"]])
            if value < MIN_SCORE:
                continue
            if best is None or value > best[0]:
                best = (value, helper, parts)
        if best is None:
            continue
        value, helper, parts = best
        now_iso = iso()
        task_id = db.insert(
            "tasks",
            {
                "need_id": need["id"], "helper_id": helper["id"], "score": value,
                "reason": reason_text(need, helper, parts), "status": "proposed",
                "created_at": now_iso, "updated_at": now_iso,
            },
        )
        load[helper["id"]] += 1
        proposal = task_view(task_id)
        proposals.append(proposal)
        await publish("task.created", proposal)

    await compute_routes()
    return proposals


async def compute_routes() -> None:
    """Nearest-neighbour ordering per helper, starting at the Leuchtturm."""
    rows = db.q(
        "SELECT t.id, t.helper_id, n.lat, n.lon FROM tasks t JOIN needs n ON n.id = t.need_id "
        "WHERE t.status IN ('proposed','confirmed','accepted')"
    )
    by_helper: dict[int, list[dict]] = {}
    for row in rows:
        by_helper.setdefault(row["helper_id"], []).append(row)

    for helper_id, tasks in by_helper.items():
        if len(tasks) < 2:
            for task in tasks:
                db.update("tasks", task["id"], {"route_order": 1})
            continue
        remaining = list(tasks)
        cursor = (settings.leuchtturm_lat, settings.leuchtturm_lon)
        order = 1
        while remaining:
            def dist(task: dict) -> float:
                if task["lat"] is None or task["lon"] is None:
                    return 9999.0
                return haversine_km(cursor[0], cursor[1], task["lat"], task["lon"])

            nxt = min(remaining, key=dist)
            db.update("tasks", nxt["id"], {"route_order": order})
            if nxt["lat"] is not None:
                cursor = (nxt["lat"], nxt["lon"])
            remaining.remove(nxt)
            order += 1


def task_view(task_id: int) -> dict:
    row = db.q1(
        "SELECT t.*, n.public_code AS need_code, n.summary_de, n.address, n.floor, "
        "n.urgency, n.category, n.person_lang, n.lat AS need_lat, n.lon AS need_lon, "
        "h.public_code AS helper_code, h.name AS helper_name, h.languages AS helper_languages "
        "FROM tasks t JOIN needs n ON n.id = t.need_id JOIN helpers h ON h.id = t.helper_id "
        "WHERE t.id = ?",
        (task_id,),
    )
    return row or {}


def list_tasks(status: str | None = None) -> list[dict]:
    rows = db.q(
        "SELECT t.id FROM tasks t" + (" WHERE t.status = ?" if status else "") + " ORDER BY t.id DESC",
        (status,) if status else (),
    )
    return [task_view(r["id"]) for r in rows]


async def confirm_task(task_id: int) -> dict:
    task = db.q1("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if not task:
        return {}
    db.update("tasks", task_id, {"status": "confirmed", "updated_at": iso()})
    db.update("needs", task["need_id"], {"status": "assigned", "updated_at": iso()})
    db.update("helpers", task["helper_id"], {"status": "busy"})
    view = task_view(task_id)
    await publish("task.updated", view)
    await publish("need.updated", needs_mod.get_need(task["need_id"]))
    return view


async def set_task_status(task_id: int, status: str) -> dict:
    if status not in ("accepted", "done", "declined", "confirmed", "proposed"):
        return {}
    task = db.q1("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if not task:
        return {}
    db.update("tasks", task_id, {"status": status, "updated_at": iso()})
    if status == "done":
        db.update("needs", task["need_id"], {"status": "done", "updated_at": iso()})
        if helpers_mod.active_task_count(task["helper_id"]) == 0:
            db.update("helpers", task["helper_id"], {"status": "available"})
    elif status == "declined":
        db.update("needs", task["need_id"], {"status": "open", "updated_at": iso()})
        if helpers_mod.active_task_count(task["helper_id"]) == 0:
            db.update("helpers", task["helper_id"], {"status": "available"})
    elif status == "accepted":
        db.update("needs", task["need_id"], {"status": "in_progress", "updated_at": iso()})
    view = task_view(task_id)
    await publish("task.updated", view)
    await publish("need.updated", needs_mod.get_need(task["need_id"]))
    return view
