"""WP4 - score components, matcher ordering, routes."""
import json

import pytest

from app import db
from app.modules import helpers as helpers_mod
from app.modules import matching
from app.util import iso, now
from datetime import timedelta


def make_need(**kw) -> dict:
    data = {
        "public_code": db.next_public_code("N", "needs"), "created_at": iso(),
        "updated_at": iso(), "source": "demo", "reporter_lang": "de",
        "raw_text": "x", "summary_de": "x", "category": "medical_power",
        "urgency": "critical", "status": "open", "origin_node": "test",
        "lat": 52.4310, "lon": 13.2560, "person_lang": "de",
    }
    data.update(kw)
    need_id = db.insert("needs", data)
    return db.q1("SELECT * FROM needs WHERE id = ?", (need_id,))


def make_helper(**kw) -> dict:
    skills = kw.pop("skills", ["nurse"])
    languages = kw.pop("languages", ["de"])
    data = {
        "public_code": db.next_public_code("H", "helpers"), "created_at": iso(),
        "name": "Test", "identity_hash": db.next_public_code("X", "helpers"),
        "skills": json.dumps(skills), "languages": json.dumps(languages),
        "has_car": 1, "status": "available", "origin_node": "test",
        "lat": 52.4312, "lon": 13.2562,
        "available_until": iso(now() + timedelta(hours=4)),
    }
    data.update(kw)
    helper_id = db.insert("helpers", data)
    return helpers_mod.get_helper(helper_id)


def test_skill_fit():
    assert matching.skill_fit("medical_power", ["nurse"]) == 1.0
    assert matching.skill_fit("medical_power", ["general"]) == 0.5
    assert matching.skill_fit("medical_power", ["child_care"]) == 0.0


def test_lang_match_unknown_language_counts_as_match():
    assert matching.lang_match(None, ["de"]) == 1.0
    assert matching.lang_match("uk", ["uk", "de"]) == 1.0
    assert matching.lang_match("ar", ["de"]) == 0.0


def test_distance_score_decays_to_zero_at_two_km():
    assert matching.distance_score(0.0) == 1.0
    assert matching.distance_score(1.0) == 0.5
    assert matching.distance_score(2.5) == 0.0
    assert matching.distance_score(None) == 0.5  # unknown position


def test_score_formula_and_active_task_penalty():
    need = make_need()
    helper = make_helper(skills=["nurse"], languages=["de"])
    full, parts = matching.score(need, helper, active_tasks=0)
    loaded, _ = matching.score(need, helper, active_tasks=2)
    assert parts["skill_fit"] == 1.0 and parts["car_bonus"] == 1.0
    assert full > 90
    assert round(full - loaded, 1) == 30.0


def test_reason_text_mentions_skill_language_distance_and_car():
    need = make_need(person_lang="uk")
    helper = make_helper(skills=["nurse"], languages=["uk", "de"])
    _, parts = matching.score(need, helper)
    reason = matching.reason_text(need, helper, parts)
    assert "Pflegekraft" in reason
    assert "Ukrainisch" in reason
    assert "m" in reason or "km" in reason
    assert "hat Auto" in reason


async def test_matcher_prefers_critical_need_and_best_helper():
    critical = make_need(category="medical_power", urgency="critical", person_lang="uk")
    make_need(category="food_water", urgency="normal", summary_de="Essen")
    nurse = make_helper(name="Olena", skills=["nurse"], languages=["uk", "de"])
    make_helper(name="Markus", skills=["general"], languages=["de"], lat=52.46, lon=13.30)

    proposals = await matching.run_matcher()
    assert proposals, "matcher produced no proposal"
    first = proposals[0]
    assert first["need_code"] == critical["public_code"]
    assert first["helper_name"] == "Olena"
    assert first["score"] >= 50
    assert first["status"] == "proposed"


async def test_helper_is_not_overbooked():
    for _ in range(5):
        make_need(category="heat", urgency="normal", person_lang="de")
    make_helper(skills=["general"], languages=["de"])
    proposals = await matching.run_matcher()
    assert len(proposals) <= matching.MAX_ACTIVE_TASKS


async def test_confirm_task_updates_need_and_helper():
    make_need()
    make_helper(skills=["nurse"])
    proposals = await matching.run_matcher()
    task = await matching.confirm_task(proposals[0]["id"])
    assert task["status"] == "confirmed"
    assert db.q1("SELECT status FROM needs WHERE id = ?", (task["need_id"],))["status"] == "assigned"
    assert db.q1("SELECT status FROM helpers WHERE id = ?", (task["helper_id"],))["status"] == "busy"


async def test_routes_are_ordered_from_the_leuchtturm():
    far = make_need(category="heat", urgency="normal", lat=52.4470, lon=13.3250)
    near = make_need(category="heat", urgency="normal", lat=52.4336, lon=13.2592)
    make_helper(skills=["general"], languages=["de"])
    await matching.run_matcher()
    rows = {r["need_id"]: r["route_order"] for r in db.q("SELECT need_id, route_order FROM tasks")}
    assert rows[near["id"]] < rows[far["id"]]
