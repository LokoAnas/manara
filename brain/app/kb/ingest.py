"""WP1 - split data/kb/*.md and data/kb/*.json into chunks and embed them.

Markdown: '# Title', '> Quelle: ...', '## Section' blocks (the original German KB).
JSON:     {"doc_id", "title", "lang", "entries": [{"id", "title", "text",
          "keywords", "source": {"name", "url"}}]} - one entry = one section.
          The source of each entry is looked up again at retrieval time
          (json_entry_meta), so no schema change is needed.

CLI:  python -m app.kb.ingest ../data/kb      (idempotent: wipes and reinserts)
"""
from __future__ import annotations

import json
import logging
import re
import sys
from functools import lru_cache
from pathlib import Path

from .. import db
from ..ai import embed
from ..config import settings

log = logging.getLogger("leuchtfeuer.kb")

MAX_CHARS = 800
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def split_sections(markdown: str) -> tuple[str, list[tuple[str, str]]]:
    """-> (doc_title, [(section_title, body), ...]). The '> Quelle:' line is
    kept out of the body but remembered in the title line of the document."""
    lines = markdown.splitlines()
    title = "Dokument"
    sections: list[tuple[str, list[str]]] = []
    current: tuple[str, list[str]] | None = None
    for line in lines:
        if line.startswith("# "):
            title = line[2:].strip()
            continue
        if line.startswith("> "):
            continue
        if line.startswith("## "):
            if current:
                sections.append(current)
            current = (line[3:].strip(), [])
            continue
        if current:
            current[1].append(line)
    if current:
        sections.append(current)
    return title, [(name, "\n".join(body).strip()) for name, body in sections if body]


def chunk_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Pack sentences up to max_chars, overlapping by one sentence."""
    sentences = [s.strip() for s in SENTENCE_RE.split(text) if s.strip()]
    chunks: list[str] = []
    buffer: list[str] = []
    for sentence in sentences:
        candidate = " ".join([*buffer, sentence])
        if buffer and len(candidate) > max_chars:
            chunks.append(" ".join(buffer))
            buffer = [buffer[-1], sentence]  # one sentence overlap
        else:
            buffer.append(sentence)
    if buffer:
        chunks.append(" ".join(buffer))
    return chunks


def load_json_doc(path: Path) -> dict:
    """Read one JSON KB file; raises ValueError on a malformed entry."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.setdefault("doc_id", path.stem)
    doc.setdefault("title", path.stem)
    doc.setdefault("lang", "en")
    for entry in doc.get("entries", []):
        missing = [k for k in ("id", "title", "text", "source") if not entry.get(k)]
        if missing or not entry["source"].get("url"):
            raise ValueError(f"{path.name}: entry {entry.get('id')!r} lacks {missing or ['source.url']}")
    return doc


@lru_cache(maxsize=4)
def _json_meta(kb_dir: str) -> dict[str, dict]:
    meta: dict[str, dict] = {}
    for path in sorted(Path(kb_dir).glob("*.json")):
        doc = load_json_doc(path)
        for entry in doc.get("entries", []):
            meta[f"{doc['doc_id']}#{entry['id']}"] = {
                "source_name": entry["source"]["name"],
                "source_url": entry["source"]["url"],
                "reliability": doc.get("reliability", "verified_guidance"),
                "lang": doc["lang"],
            }
    return meta


def json_entry_meta(doc_id: str) -> dict | None:
    """Source name/url for a chunk ingested from a JSON KB file."""
    if "#" not in doc_id:
        return None
    return _json_meta(str(settings.data_path / "kb")).get(doc_id)


# row = (doc_id, doc_title, section, chunk, lang, text_to_embed)
Row = tuple[str, str, str, str, str, str]


def _markdown_rows(path: Path) -> list[Row]:
    title, sections = split_sections(path.read_text(encoding="utf-8"))
    return [
        (path.stem, title, section, chunk, "de", f"{title} – {section}: {chunk}")
        for section, body in sections
        for chunk in chunk_text(body)
    ]


def _json_rows(path: Path) -> list[Row]:
    doc = load_json_doc(path)
    rows: list[Row] = []
    for entry in doc.get("entries", []):
        keywords = ", ".join(entry.get("keywords", []))
        for chunk in chunk_text(entry["text"]):
            rows.append((
                f"{doc['doc_id']}#{entry['id']}", doc["title"], entry["title"], chunk, doc["lang"],
                f"{doc['title']} – {entry['title']}: {chunk} ({keywords})",
            ))
    return rows


def ingest(kb_dir: Path | None = None) -> int:
    kb_dir = Path(kb_dir or settings.data_path / "kb")
    files = sorted([*kb_dir.glob("*.md"), *kb_dir.glob("*.json")])
    if not files:
        log.warning("no markdown or json files in %s", kb_dir)
        return 0

    rows: list[Row] = []
    for path in files:
        rows.extend(_json_rows(path) if path.suffix == ".json" else _markdown_rows(path))

    if not rows:
        return 0

    vectors = embed.embed_passages([r[5] for r in rows])
    db.execute("DELETE FROM kb_chunks")
    db.executemany(
        "INSERT INTO kb_chunks (doc_id, doc_title, section, text, lang, embedding) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(r[0], r[1], r[2], r[3], r[4], embed.to_blob(v)) for r, v in zip(rows, vectors)],
    )
    _json_meta.cache_clear()
    from .retrieve import invalidate

    invalidate()
    log.info("ingested %d chunks from %d files", len(rows), len(files))
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    db.init_db()
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    print(f"{ingest(target)} chunks ingested (backend={embed.backend()})")
