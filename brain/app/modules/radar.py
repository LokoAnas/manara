"""WP6 - question radar, online clustering, rumour check.

Clustering, trending and the spike alert are pure code. The LLM only
canonicalises a question, judges a claim against sources and words the
correction - and every one of those has a deterministic fallback.
"""
from __future__ import annotations

import logging
from collections import Counter
from typing import Literal

import numpy as np
from pydantic import BaseModel

from .. import db
from ..ai import embed, llm
from ..ai.llm import AIError
from ..config import settings
from ..events import publish
from ..kb.retrieve import numbered, retrieve
from ..util import iso, minutes_ago, now, parse_iso, truncate_sentence

log = logging.getLogger("leuchtfeuer.radar")

TOPICS = [
    "water", "power_eta", "heat", "food", "medical", "phone_network",
    "transport", "safety", "shelter", "money_compensation", "other",
]
TOPIC_LABEL_DE = {
    "water": "Wasser", "power_eta": "Strom-Prognose", "heat": "Wärme",
    "food": "Essen", "medical": "Medizin", "phone_network": "Mobilfunk",
    "transport": "Verkehr", "safety": "Sicherheit", "shelter": "Unterkunft",
    "money_compensation": "Geld/Entschädigung", "other": "Sonstiges",
}
TREND_60M = 5
TREND_15M = 2
SPIKE_FACTOR = 3.0
SPIKE_MIN = 8
RUMOR_COOLDOWN_MIN = 15


class Canonical(BaseModel):
    canonical_de: str = ""
    topic: str = "other"
    is_claim: bool = False


class ClaimCheck(BaseModel):
    claim_de: str = ""
    verdict: Literal["supported", "contradicted", "unknown"] = "unknown"
    evidence_source_id: str | None = None
    explanation_de: str = ""


class Correction(BaseModel):
    text_de: str = ""


# --------------------------------------------------------------------------- #
# clustering
# --------------------------------------------------------------------------- #
def assign_cluster(vector: np.ndarray, label: str, topic: str, is_claim: bool) -> tuple[int, bool]:
    """Nearest centroid above the threshold, else a new cluster. Returns
    (cluster_id, created)."""
    rows = db.q("SELECT id, centroid, count_total FROM clusters")
    best_id, best_score = None, 0.0
    for row in rows:
        centroid = embed.from_blob(row["centroid"])
        if centroid is None or centroid.shape != vector.shape:
            continue
        score = float(np.dot(centroid, vector))
        if score > best_score:
            best_id, best_score = row["id"], score

    if best_id is not None and best_score >= settings.cluster_join_threshold:
        row = db.q1("SELECT * FROM clusters WHERE id = ?", (best_id,))
        count = row["count_total"] + 1
        centroid = embed.from_blob(row["centroid"])
        merged = centroid * (count - 1) / count + vector / count
        norm = float(np.linalg.norm(merged)) or 1.0
        db.update(
            "clusters", best_id,
            {
                "centroid": embed.to_blob(merged / norm),
                "count_total": count,
                "last_seen": iso(),
                "is_claim": int(bool(row["is_claim"] or is_claim)),
            },
        )
        return best_id, False

    cluster_id = db.insert(
        "clusters",
        {
            "label_de": label or "Frage", "topic": topic,
            "centroid": embed.to_blob(vector), "count_total": 1,
            "first_seen": iso(), "last_seen": iso(), "is_claim": int(is_claim),
        },
    )
    return cluster_id, True


def cluster_counts(cluster_id: int) -> tuple[int, int]:
    def count(minutes: int) -> int:
        row = db.q1(
            "SELECT COUNT(*) AS n FROM questions WHERE cluster_id = ? AND created_at >= ?",
            (cluster_id, minutes_ago(minutes)),
        )
        return int(row["n"]) if row else 0

    return count(60), count(15)


def is_trending(cluster_id: int) -> bool:
    c60, c15 = cluster_counts(cluster_id)
    return c60 >= TREND_60M and c15 >= TREND_15M


def claim_majority(cluster_id: int) -> bool:
    rows = db.q("SELECT id FROM questions WHERE cluster_id = ?", (cluster_id,))
    if not rows:
        return False
    row = db.q1("SELECT is_claim FROM clusters WHERE id = ?", (cluster_id,))
    return bool(row and row["is_claim"])


# --------------------------------------------------------------------------- #
# pipeline
# --------------------------------------------------------------------------- #
async def canonicalize(text: str, lang: str) -> Canonical:
    try:
        out = await llm.run_prompt("canonicalize", {"text": text, "lang": lang}, Canonical)
        if out.topic not in TOPICS:
            out.topic = "other"
        if not out.canonical_de:
            out.canonical_de = truncate_sentence(text, 100)
        return out
    except (AIError, Exception) as exc:
        log.warning("canonicalize failed: %s", exc)
        llm.note_fallback()
        return Canonical(canonical_de=truncate_sentence(text, 100), topic="other", is_claim=False)


async def process_question(question_id: int) -> dict | None:
    """Background job called by WP2 after every stored question."""
    row = db.q1("SELECT * FROM questions WHERE id = ?", (question_id,))
    if not row:
        return None

    canonical = await canonicalize(row["text_original"], row["lang"])
    vector = embed.embed_query([canonical.canonical_de])[0]
    cluster_id, _ = assign_cluster(vector, canonical.canonical_de, canonical.topic, canonical.is_claim)
    db.update(
        "questions", question_id,
        {
            "canonical_de": canonical.canonical_de, "topic": canonical.topic,
            "embedding": embed.to_blob(vector), "cluster_id": cluster_id,
        },
    )

    c60, _ = cluster_counts(cluster_id)
    cluster = db.q1("SELECT * FROM clusters WHERE id = ?", (cluster_id,))
    await publish(
        "cluster.updated",
        {
            "cluster_id": cluster_id, "label_de": cluster["label_de"],
            "topic": cluster["topic"], "count_60m": c60,
        },
    )

    if is_trending(cluster_id) and claim_majority(cluster_id):
        await check_rumor(cluster_id)
    return {"cluster_id": cluster_id, "topic": canonical.topic}


def _recent_rumor(cluster_id: int) -> dict | None:
    return db.q1(
        "SELECT * FROM rumors WHERE cluster_id = ? AND created_at >= ? ORDER BY id DESC LIMIT 1",
        (cluster_id, minutes_ago(RUMOR_COOLDOWN_MIN)),
    )


async def check_rumor(cluster_id: int) -> dict | None:
    if _recent_rumor(cluster_id):
        return None
    cluster = db.q1("SELECT * FROM clusters WHERE id = ?", (cluster_id,))
    if not cluster:
        return None

    sources = retrieve(cluster["label_de"], include_incidents=False)
    try:
        check = await llm.run_prompt(
            "claim_check",
            {"label_de": cluster["label_de"], "sources_numbered": numbered(sources)},
            ClaimCheck,
        )
    except (AIError, Exception) as exc:
        log.warning("claim_check failed: %s", exc)
        llm.note_fallback()
        check = ClaimCheck(claim_de=cluster["label_de"], verdict="unknown")

    db.update("clusters", cluster_id, {"verdict": check.verdict})
    if check.verdict == "supported":
        return None  # confirmed information, many asking - not a rumour

    evidence_number = None
    evidence_text = ""
    if check.evidence_source_id and check.evidence_source_id.startswith("notice:"):
        evidence_number = int(check.evidence_source_id.split(":")[1])
        row = db.q1("SELECT text_de FROM notices WHERE number = ?", (evidence_number,))
        evidence_text = row["text_de"] if row else ""

    try:
        correction = await llm.run_prompt(
            "correction",
            {
                "claim_de": check.claim_de, "verdict": check.verdict,
                "source_text": evidence_text, "number": evidence_number or "",
            },
            Correction,
        )
        correction_text = correction.text_de
    except (AIError, Exception) as exc:
        log.warning("correction failed: %s", exc)
        llm.note_fallback()
        correction_text = (
            "Dazu gibt es derzeit keine bestätigte Information. "
            "Bitte fragen Sie am Tresen nach."
        )

    rumor_id = db.insert(
        "rumors",
        {
            "cluster_id": cluster_id, "claim_de": check.claim_de or cluster["label_de"],
            "verdict": check.verdict, "evidence_notice_id": evidence_number,
            "correction_de": correction_text, "status": "new", "created_at": iso(),
        },
    )
    rumor = get_rumor(rumor_id)
    await publish("rumor.detected", rumor)
    return rumor


def get_rumor(rumor_id: int) -> dict:
    row = db.q1(
        "SELECT r.*, c.label_de, c.topic, c.count_total FROM rumors r "
        "JOIN clusters c ON c.id = r.cluster_id WHERE r.id = ?",
        (rumor_id,),
    )
    if not row:
        return {}
    c60, c15 = cluster_counts(row["cluster_id"])
    return {**row, "count_60m": c60, "count_15m": c15}


def list_rumors(status: str | None = None) -> list[dict]:
    rows = db.q(
        "SELECT id FROM rumors" + (" WHERE status = ?" if status else "") + " ORDER BY id DESC",
        (status,) if status else (),
    )
    return [get_rumor(r["id"]) for r in rows]


async def set_rumor_status(rumor_id: int, status: str) -> dict:
    if status in ("new", "acknowledged", "corrected", "dismissed"):
        db.update("rumors", rumor_id, {"status": status})
    return get_rumor(rumor_id)


# --------------------------------------------------------------------------- #
# radar view (pure code)
# --------------------------------------------------------------------------- #
def topic_counts(minutes: int = 60) -> list[dict]:
    rows = db.q(
        "SELECT topic, COUNT(*) AS n FROM questions WHERE created_at >= ? AND topic IS NOT NULL "
        "GROUP BY topic ORDER BY n DESC",
        (minutes_ago(minutes),),
    )
    return [
        {"topic": r["topic"], "label_de": TOPIC_LABEL_DE.get(r["topic"], r["topic"]), "count": r["n"]}
        for r in rows
    ]


def sparkline(minutes: int = 60, bucket_minutes: int = 10) -> dict:
    """Counts per topic in fixed buckets, newest bucket last."""
    buckets = minutes // bucket_minutes
    rows = db.q(
        "SELECT topic, created_at FROM questions WHERE created_at >= ?",
        (minutes_ago(minutes),),
    )
    series: dict[str, list[int]] = {}
    reference = now()
    for row in rows:
        created = parse_iso(row["created_at"])
        if created is None:
            continue
        age_min = (reference - created).total_seconds() / 60
        index = buckets - 1 - int(age_min // bucket_minutes)
        if not 0 <= index < buckets:
            continue
        topic = row["topic"] or "other"
        series.setdefault(topic, [0] * buckets)[index] += 1
    return {"bucket_minutes": bucket_minutes, "buckets": buckets, "series": series}


def spikes() -> list[dict]:
    """A topic whose last 60 min are >=3x the 60 min before and >=8 questions."""
    current = Counter({r["topic"]: r["count"] for r in topic_counts(60)})
    previous_rows = db.q(
        "SELECT topic, COUNT(*) AS n FROM questions "
        "WHERE created_at >= ? AND created_at < ? AND topic IS NOT NULL GROUP BY topic",
        (minutes_ago(120), minutes_ago(60)),
    )
    previous = Counter({r["topic"]: r["n"] for r in previous_rows})
    out = []
    for topic, count in current.items():
        before = previous.get(topic, 0)
        factor = count / before if before else float(count)
        if count >= SPIKE_MIN and factor >= SPIKE_FACTOR:
            out.append(
                {
                    "topic": topic, "label_de": TOPIC_LABEL_DE.get(topic, topic),
                    "count": count, "factor": round(factor, 1),
                }
            )
    return sorted(out, key=lambda x: -x["count"])


def top_clusters(limit: int = 5, minutes: int = 60) -> list[dict]:
    rows = db.q(
        "SELECT c.id, c.label_de, c.topic, c.is_claim, c.verdict, COUNT(q.id) AS n "
        "FROM clusters c JOIN questions q ON q.cluster_id = c.id "
        "WHERE q.created_at >= ? GROUP BY c.id ORDER BY n DESC LIMIT ?",
        (minutes_ago(minutes), limit),
    )
    return [
        {
            "cluster_id": r["id"], "label_de": r["label_de"], "topic": r["topic"],
            "count_60m": r["n"], "is_claim": bool(r["is_claim"]),
            "verdict": r["verdict"], "trending": is_trending(r["id"]),
        }
        for r in rows
    ]


def radar(minutes: int = 60) -> dict:
    return {
        "minutes": minutes,
        "topics": topic_counts(minutes),
        "clusters": top_clusters(minutes=minutes),
        "sparkline": sparkline(minutes),
        "spikes": spikes(),
        "rumors": list_rumors(),
        "total_questions": db.q1(
            "SELECT COUNT(*) AS n FROM questions WHERE created_at >= ?", (minutes_ago(minutes),)
        )["n"],
    }
