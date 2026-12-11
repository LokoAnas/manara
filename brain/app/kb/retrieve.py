"""WP1 - retrieval over KB chunks plus every active notice."""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np

from .. import db
from ..ai import embed
from ..config import settings
from ..util import truncate_sentence

MAX_NOTICES = 6


@dataclass
class Source:
    id: str           # "kb:12" | "notice:3"
    type: str         # "kb" | "notice"
    title: str        # 'Aushang Nr. 3' | 'Ratgeber "Stromausfall" – Abschnitt: …'
    text: str
    score: float

    def as_dict(self) -> dict:
        return asdict(self)

    def public(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "snippet": truncate_sentence(self.text, 180),
        }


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
        out.append(
            Source(
                id=f"kb:{row['id']}",
                type="kb",
                title=f"Ratgeber „{row['doc_title']}“ – {row['section']}",
                text=row["text"],
                score=round(score, 4),
            )
        )
    return out


def retrieve(query: str, k: int = 4) -> list[Source]:
    """Notices always come first: they are the freshest official truth."""
    return [*notice_sources(), *kb_sources(query, k)]


def numbered(sources: list[Source]) -> str:
    return "\n".join(f"[{s.id}] {s.title}: {s.text}" for s in sources)
