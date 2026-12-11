"""Simulated demo incidents (data/scenario/incidents.json).

These are FICTIONAL. They exist to show how the Leuchtturm can warn residents
about local events. Every incident leaves this module with the label
SIMULATED_LABEL in its title and text, so neither the model, the API nor the
web app can present it as a verified real-world incident.

Retrieval reuses the KB embedder: incidents are embedded once (cached by file
mtime and embed backend) and scored against the question like KB chunks.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np

from ..ai import embed
from ..config import settings

log = logging.getLogger("leuchtfeuer.incidents")

SIMULATED_LABEL = "SIMULATED – NOT A REAL INCIDENT"
INCIDENTS_FILE = "incidents.json"

_cache: dict = {"key": None, "items": [], "matrix": None}


def _path() -> Path:
    return settings.data_path / "scenario" / INCIDENTS_FILE


def _labelled(item: dict) -> dict:
    """Force the simulated marking, whatever the file says."""
    out = dict(item)
    out["label"] = SIMULATED_LABEL
    out["is_simulated"] = True
    return out


def load_incidents() -> list[dict]:
    path = _path()
    if not path.exists():
        return []
    key = (path.stat().st_mtime_ns, embed.backend())
    if _cache["key"] != key:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = [_labelled(i) for i in data.get("incidents", [])]
        matrix = None
        if items:
            vectors = embed.embed_passages([_embed_text(i) for i in items])
            matrix = np.vstack(vectors).astype(np.float32)
        _cache.update(key=key, items=items, matrix=matrix)
        log.info("loaded %d simulated incidents", len(items))
    return _cache["items"]


def _embed_text(item: dict) -> str:
    keywords = ", ".join(item.get("keywords", []))
    location = item.get("location", {}).get("name", "")
    return f"{item['title']}. {location}. {item['description']} ({keywords})"


def incident_text(item: dict) -> str:
    """One self-contained, labelled text block: what the model sees."""
    location = item.get("location", {}).get("name", "unknown location")
    return (
        f"{SIMULATED_LABEL}. {item['title']}. Location: {location}. "
        f"Severity: {item['severity']}. Status: {item['status']}. "
        f"Reported: {item['timestamp']}. {item['description']}"
    )


def public(item: dict) -> dict:
    """API shape for GET /api/incidents."""
    return {
        "id": item["id"],
        "label": SIMULATED_LABEL,
        "is_simulated": True,
        "category": item.get("category"),
        "title": f"[{SIMULATED_LABEL}] {item['title']}",
        "description": item["description"],
        "location": item.get("location"),
        "severity": item["severity"],
        "status": item["status"],
        "timestamp": item["timestamp"],
    }


def search(query: str, k: int = 2, min_score: float | None = None) -> list[tuple[dict, float]]:
    """Best-matching incidents for a question: [(incident, score), ...]."""
    items = load_incidents()
    matrix = _cache["matrix"]
    if not items or matrix is None or not query.strip():
        return []
    threshold = settings.kb_min_score if min_score is None else min_score
    vector = embed.embed_query([query])[0]
    scores = matrix @ vector
    order = np.argsort(-scores)[: max(k, 1)]
    return [(items[int(i)], round(float(scores[i]), 4)) for i in order if float(scores[i]) >= threshold]
