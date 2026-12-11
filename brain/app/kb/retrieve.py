"""WP1 - retrieval over KB chunks, every active notice and matching simulated incidents.

Every source carries a `reliability`:
  official_notice     - notices published by the Leuchtturm staff
  verified_guidance   - KB text summarised from public guidance (BBK, Berlin, DRK)
  simulated_incident  - FICTIONAL demo incidents, always labelled as such
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field

import numpy as np

from .. import db
from ..ai import embed
from ..config import settings
from ..util import truncate_sentence
from . import incidents as incidents_mod
from .ingest import json_entry_meta

MAX_NOTICES = 6
MAX_INCIDENTS = 2


@dataclass
class Source:
    id: str           # "kb:12" | "notice:3"
    type: str         # "kb" | "notice"
    title: str        # 'Aushang Nr. 3' | 'Ratgeber "Stromausfall" – Abschnitt: …'
    text: str
    score: float
    reliability: str = "verified_guidance"
    source_name: str | None = None
    source_url: str | None = None
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)

    def public(self) -> dict:
        out = {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "snippet": truncate_sentence(self.text, 180),
            "reliability": self.reliability,
        }
        if self.source_name:
            out["source_name"] = self.source_name
            out["source_url"] = self.source_url
        if self.type == "incident":
            out["is_simulated"] = True
            out["label"] = incidents_mod.SIMULATED_LABEL
        return out


_matrix: np.ndarray | None = None
_meta: list[dict] = []


def invalidate() -> None:
    global _matrix, _meta
    _matrix, _meta = None, []


def _load() -> tuple[np.ndarray | None, list[dict]]:
    global _matrix, _meta
    if _matrix is not None:
        return _matrix, _meta
    rows = db.q("SELECT id, doc_id, doc_title, section, text, embedding FROM kb_chunks")
    vectors, meta = [], []
    for row in rows:
        vector = embed.from_blob(row["embedding"])
        if vector is None:
            continue
        vectors.append(vector)
        meta.append(row)
    if not vectors:
        invalidate()
        return None, []
    _matrix = np.vstack(vectors).astype(np.float32)
    _meta = meta
    return _matrix, _meta


def active_notices(limit: int = MAX_NOTICES) -> list[dict]:
    return db.q(
        "SELECT id, number, kind, text_de, created_at FROM notices "
        "WHERE is_active = 1 ORDER BY number DESC LIMIT ?",
        (limit,),
    )


def notice_sources(limit: int = MAX_NOTICES) -> list[Source]:
    return [
        Source(
            id=f"notice:{row['number']}",
            type="notice",
            title=f"Aushang Nr. {row['number']}",
            text=row["text_de"],
            score=1.0,
            reliability="official_notice",
        )
        for row in active_notices(limit)
    ]


def kb_sources(query: str, k: int = 4) -> list[Source]:
    matrix, meta = _load()
    if matrix is None or not query.strip():
        return []
    vector = embed.embed_query([query])[0]
    scores = matrix @ vector
    order = np.argsort(-scores)[: max(k, 1)]
    out: list[Source] = []
    for idx in order:
        score = float(scores[idx])
        if score < settings.kb_min_score:
            continue
        row = meta[int(idx)]
        info = json_entry_meta(row["doc_id"]) or {}
        label = "Guide" if info.get("lang", "de") == "en" else "Ratgeber"
        out.append(
            Source(
                id=f"kb:{row['id']}",
                type="kb",
                title=f"{label} „{row['doc_title']}“ – {row['section']}",
                text=row["text"],
                score=round(score, 4),
                reliability=info.get("reliability", "verified_guidance"),
                source_name=info.get("source_name"),
                source_url=info.get("source_url"),
            )
        )
    return out


def incident_sources(query: str, k: int = MAX_INCIDENTS) -> list[Source]:
    """Simulated incidents that match the question. Title and text always
    start with the SIMULATED label."""
    return [
        Source(
            id=f"incident:{item['id']}",
            type="incident",
            title=f"{incidents_mod.SIMULATED_LABEL} · {item['title']}",
            text=incidents_mod.incident_text(item),
            score=score,
            reliability="simulated_incident",
            extra={
                "title": item["title"], "description": item["description"],
                "location": item.get("location", {}).get("name"), "category": item.get("category"),
                "severity": item["severity"], "status": item["status"],
            },
        )
        for item, score in incidents_mod.search(query, k, settings.incident_min_score)
    ]


def retrieve(query: str, k: int = 4, *, include_incidents: bool = True) -> list[Source]:
    """Notices always come first: they are the freshest official truth.
    Verified guidance follows; simulated incidents come last. Rumour checks
    pass include_incidents=False: fiction must never confirm or refute a claim."""
    base = [*notice_sources(), *kb_sources(query, k)]
    return [*base, *incident_sources(query)] if include_incidents else base


RELIABILITY_TAG = {
    "official_notice": "OFFICIAL NOTICE",
    "verified_guidance": "VERIFIED GUIDANCE",
    "simulated_incident": "SIMULATED INCIDENT",
}


def numbered(sources: list[Source]) -> str:
    return "\n".join(
        f"[{s.id}] ({RELIABILITY_TAG.get(s.reliability, s.reliability)}) {s.title}: {s.text}"
        for s in sources
    )
