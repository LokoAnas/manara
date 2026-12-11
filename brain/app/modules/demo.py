"""WP12 - demo world: reset, seed, inject. Everything is flagged as simulated."""
from __future__ import annotations

import asyncio
import json
import logging
import random
from datetime import timedelta
from pathlib import Path

from .. import db, geo
from ..ai import embed
from ..config import settings
from ..events import publish
from ..kb.ingest import ingest
from ..kb.retrieve import invalidate
from ..util import iso, now, sha256
from . import announce, matching, needs as needs_mod, power, radar
from .helpers import identity_hash
from .ask import answer_question

log = logging.getLogger("leuchtfeuer.demo")

SCENARIO = settings.data_path / "scenario"
CLOCK_LABEL = "So 04.01. 19:00"


def _load(name: str) -> dict:
    path = SCENARIO / name
    if not path.exists():
        log.warning("scenario file missing: %s", path)
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


async def reset() -> dict:
    db.reset_db()
    invalidate()
    geo.reload()
    chunks = ingest()
    await publish("demo.reset", {"clock": CLOCK_LABEL, "kb_chunks": chunks})
    return {"ok": True, "kb_chunks": chunks, "clock": CLOCK_LABEL}


def _seed_notices() -> int:
    data = _load("notices.json").get("notices", [])
    for item in data:
        db.insert(
            "notices",
            {
                "number": item["number"], "kind": item["kind"], "text_de": item["text_de"],
                "created_at": iso(now() - timedelta(minutes=item.get("minutes_ago", 60))),
                "is_active": 1, "origin_node": settings.node_id,
            },
        )
    return len(data)


def _seed_needs() -> int:
    data = _load("needs.json").get("needs", [])
    for item in data:
        extract = needs_mod.NeedExtract(
            person_name=item.get("person_name"), address=item.get("address"),
            floor=item.get("floor"), lives_alone=item.get("lives_alone"),
            age=item.get("age"), person_lang=item.get("person_lang"),
            category=item["category"], summary_de=item["summary_de"],
            urgency_suggestion="normal",
        )
        urgency, reason = needs_mod.triage(extract, item["raw_text"])
        lat, lon, street = geo.locate(item.get("address"))
        created = iso(now() - timedelta(minutes=item.get("minutes_ago", 30)))
        db.insert(
            "needs",
            {
                "public_code": db.next_public_code("N", "needs"),
                "created_at": created, "updated_at": created, "source": "demo",
                "reporter_lang": item.get("reporter_lang", "de"), "raw_text": item["raw_text"],
                "summary_de": item["summary_de"], "category": item["category"],
                "urgency": urgency, "urgency_reason": reason,
                "person_name": item.get("person_name"), "address": item.get("address"),
                "floor": item.get("floor"), "lat": lat, "lon": lon,
                "lives_alone": int(item["lives_alone"]) if item.get("lives_alone") is not None else None,
                "age": item.get("age"), "person_lang": item.get("person_lang"),
                "contact": item.get("contact"), "consent": 1, "status": "open",
                "dedupe_key": needs_mod.dedupe_key(item.get("address"), item["category"]),
                "origin_node": settings.node_id,
            },
        )
    return len(data)


def _seed_helpers() -> int:
    data = _load("helpers.json").get("helpers", [])
    for item in data:
        lat, lon, _ = geo.locate(item.get("street"))
        created = iso(now() - timedelta(minutes=item.get("minutes_ago", 30)))
        db.insert(
            "helpers",
            {
                "public_code": db.next_public_code("H", "helpers"),
                "created_at": created, "name": item["name"], "contact": item.get("contact"),
                "identity_hash": identity_hash(item["name"], item.get("contact"), item.get("birth_year")),
                "raw_skills": item.get("raw_skills"), "skills": json.dumps(item["skills"]),
                "languages": json.dumps(item["languages"]), "has_car": int(item["has_car"]),
                "available_until": iso(now() + timedelta(minutes=item.get("available_until_minutes", 180))),
                "lat": lat, "lon": lon, "status": "available", "consent": 1,
                "origin_node": settings.node_id,
            },
        )
    return len(data)


async def _seed_background_questions(limit: int = 30) -> int:
    """Background question load, spread over the last 90 minutes, radar only."""
    data = _load("questions_wave.json").get("background", [])[:limit]
    rnd = random.Random(7)
    order = list(range(len(data)))
    rnd.shuffle(order)  # mix the topics instead of 12 water questions in a row
    for slot, index in enumerate(order):
        item = data[index]
        # all inside the radar's 60-minute window, oldest first
        minutes = 55 - int(slot * (50 / max(1, len(data))))
        created = iso(now() - timedelta(minutes=minutes, seconds=rnd.randint(0, 50)))
        qid = db.insert(
            "questions",
            {
                "created_at": created, "lang": item["lang"], "text_original": item["text"],
                "is_simulated": 1, "confidence": 0.0,
            },
        )
        await radar.process_question(qid)
        db.update("questions", qid, {"created_at": created})
    return len(data)


def _seed_tom_task() -> int:
    """Tom is already out on a job here; Steglitz has him booked too, which is
    what makes the WP9 import conflict real rather than staged."""
    tom = db.q1("SELECT * FROM helpers WHERE name LIKE 'Tom%'")
    need = db.q1(
        "SELECT * FROM needs WHERE category = 'medical_power' AND status = 'open' ORDER BY id DESC LIMIT 1"
    )
    if not tom or not need:
        return 0
    db.insert(
        "tasks",
        {
            "need_id": need["id"], "helper_id": tom["id"], "score": 88.0,
            "reason": "Elektriker · hat Auto · Powerbank dabei", "route_order": 1,
            "status": "confirmed", "created_at": iso(), "updated_at": iso(),
        },
    )
    db.update("needs", need["id"], {"status": "assigned", "updated_at": iso()})
    db.update("helpers", tom["id"], {"status": "busy"})
    return 1


async def seed() -> dict:
    counts = {
        "notices": _seed_notices(),
        "needs": _seed_needs(),
        "helpers": _seed_helpers(),
    }
    counts["tasks"] = _seed_tom_task()
    counts["questions"] = await _seed_background_questions()
    await publish("demo.seeded", counts)
    log.info("demo seeded: %s", counts)
    return {"ok": True, "counts": counts, "clock": CLOCK_LABEL}


async def inject_rumor_wave(seconds: float = 30.0, answer: bool = False) -> dict:
    """Feed the generator questions through the normal pipeline over `seconds`."""
    wave = _load("questions_wave.json").get("wave", [])
    gap = seconds / max(1, len(wave))
    created_ids: list[int] = []
    for item in wave:
        if answer:
            result = await answer_question(item["text"], item["lang"], is_simulated=1)
            qid = result["question_id"]
        else:
            qid = db.insert(
                "questions",
                {
                    "created_at": iso(), "lang": item["lang"], "text_original": item["text"],
                    "is_simulated": 1, "confidence": 0.0,
                },
            )
            await publish("question.created", {"id": qid, "lang": item["lang"], "text_original": item["text"]})
        await radar.process_question(qid)
        created_ids.append(qid)
        if gap > 0:
            await asyncio.sleep(gap)
    return {"ok": True, "questions": len(created_ids), "rumors": radar.list_rumors()}


async def inject_battery_drop(start: int = 80, end: int = 40) -> dict:
    await power.set_simulated(start, plugged=False)
    for percent in range(start, end - 1, -10):
        await power.set_simulated(percent, plugged=False)
        await asyncio.sleep(0.4)
    return power.snapshot()


async def run_full_demo() -> dict:
    """reset + seed + match + announcement + rumour wave. Used by the smoke test."""
    await reset()
    result = await seed()
    await matching.run_matcher()
    announcement_id = await announce.create_announcement(
        "Warme Mahlzeiten ab 20:00 Uhr im Leuchtturm. Bitte eigenen Becher mitbringen."
    )
    await announce.process_announcement(announcement_id)
    await inject_rumor_wave(seconds=0)
    return {**result, "announcement_id": announcement_id}


# --------------------------------------------------------------------------- #
# Steglitz import bundle (WP9 demo input)
# --------------------------------------------------------------------------- #
def build_steglitz_bundle(target: Path | None = None) -> Path:
    """31 needs (incl. the Mrs. Weber duplicate), 12 helpers (incl. busy Tom)."""
    from . import sync

    target = Path(target or SCENARIO / "import_steglitz.lfb")
    rnd = random.Random(42)
    streets = [
        "Hindenburgdamm", "Drakestraße", "Curtiusstraße", "Ringstraße", "Baseler Straße",
        "Moltkestraße", "Steglitzer Damm", "Jungfernstieg", "Hildburghauser Straße",
    ]
    categories = [
        ("heat", "normal"), ("food_water", "normal"), ("mobility", "high"),
        ("check_on_person", "normal"), ("medication", "high"), ("information", "low"),
        ("medical_power", "critical"), ("child_care", "normal"),
    ]
    names = [
        "Fischer", "Wagner", "Becker", "Hoffmann", "Schaefer", "Koch", "Bauer", "Richter",
        "Klein", "Wolf", "Neumann", "Schwarz", "Zimmermann", "Braun", "Krause",
    ]

    needs: list[dict] = []
    # #1 is the deliberate duplicate of our own Mrs. Weber case
    needs.append(
        {
            "id": 1, "public_code": "N-0007", "created_at": iso(now() - timedelta(minutes=50)),
            "updated_at": iso(), "reporter_lang": "de",
            "raw_text": "Frau Weber, Goethestraße 12, Sauerstoffgerät ohne Strom, 4. OG",
            "summary_de": "Sauerstoffgerät ohne Strom, 4. OG, Person lebt allein",
            "category": "medical_power", "urgency": "critical",
            "urgency_reason": "Gerät braucht Strom · lebt allein",
            "person_name": "Weber", "address": "Goethestraße 12", "floor": "4. OG",
            "lat": 52.4310, "lon": 13.2560, "lives_alone": 1, "age": 78, "person_lang": "de",
            "contact": None, "consent": 1, "status": "open",
            "dedupe_key": "goethestrasse|12|medical_power",
        }
    )
    for i in range(2, 32):  # codes start at 101 so they cannot collide with N-0007
        category, urgency = categories[i % len(categories)]
        street = streets[i % len(streets)]
        number = 1 + (i * 7) % 60
        lat, lon, _ = geo.locate(f"{street} {number}")
        needs.append(
            {
                "id": i, "public_code": f"N-{100 + i:04d}",
                "created_at": iso(now() - timedelta(minutes=rnd.randint(10, 400))),
                "updated_at": iso(), "reporter_lang": "de",
                "raw_text": f"Meldung aus Steglitz: {category}",
                "summary_de": f"{names[i % len(names)]}, {street} {number}: Bedarf {category}",
                "category": category, "urgency": urgency,
                "urgency_reason": "importiert aus Steglitz",
                "person_name": names[i % len(names)], "address": f"{street} {number}",
                "floor": f"{1 + i % 5}. OG", "lat": lat, "lon": lon,
                "lives_alone": i % 3 == 0, "age": 30 + (i * 3) % 55, "person_lang": "de",
                "contact": None, "consent": 1, "status": "open",
                "dedupe_key": f"{geo.canonical_street(street)}|{number}|{category}",
            }
        )

    helper_names = [
        ("Tom Berger", 1984, "0152 3344556", ["electrician", "driver"], ["de", "en"], True, "busy"),
        ("Anna Lind", 1990, "0171 1112223", ["nurse"], ["de"], False, "available"),
        ("Peter Gross", 1979, None, ["general", "driver"], ["de"], True, "available"),
        ("Mira Sahin", 1995, "0160 5556667", ["translator", "general"], ["tr", "de"], False, "available"),
        ("Jan Vogel", 1988, None, ["first_aid"], ["de"], False, "available"),
        ("Lena Hartmann", 1992, "0151 7778889", ["child_care"], ["de", "en"], False, "available"),
        ("Igor Petrov", 1983, None, ["heavy_lifting", "driver"], ["ru", "de"], True, "available"),
        ("Sofia Rossi", 1996, None, ["general"], ["de", "en"], False, "available"),
        ("Hassan Nouri", 1991, "0157 2223334", ["translator"], ["ar", "de"], False, "available"),
        ("Karin Busch", 1970, None, ["elder_care", "nurse"], ["de"], True, "available"),
        ("Felix Adler", 1999, None, ["general"], ["de"], False, "available"),
        ("Maria Kern", 1986, None, ["doctor"], ["de", "en"], True, "available"),
    ]
    helpers = []
    for index, (name, year, phone, skills, languages, car, status) in enumerate(helper_names, start=1):
        helpers.append(
            {
                "id": index, "public_code": f"H-{index:04d}",
                "created_at": iso(now() - timedelta(minutes=rnd.randint(20, 300))),
                "name": name, "contact": phone,
                "identity_hash": identity_hash(name, phone, year),
                "raw_skills": ", ".join(skills), "skills": json.dumps(skills),
                "languages": json.dumps(languages), "has_car": int(car),
                "available_until": iso(now() + timedelta(hours=4)),
                "lat": None, "lon": None, "status": status, "consent": 1,
            }
        )

    data = {
        "node_id": "steglitz-rathaus", "node_name": "Leuchtturm Rathaus Steglitz",
        "created_at": iso(), "needs": needs, "helpers": helpers,
        "notices": [
            {
                "id": 1, "number": 1, "kind": "info",
                "text_de": "Leuchtturm Rathaus Steglitz ist geöffnet. Ausgabe von Decken ab 18:00 Uhr.",
                "created_at": iso(now() - timedelta(hours=2)), "is_active": 1,
                "origin_node": "steglitz-rathaus",
            }
        ],
        "tasks": [],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(sync.pack(data))
    log.info("wrote %s (%d needs, %d helpers)", target, len(needs), len(helpers))
    return target
