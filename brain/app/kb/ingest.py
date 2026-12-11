"""WP1 - split data/kb/*.md into chunks and embed them.

CLI:  python -m app.kb.ingest ../data/kb      (idempotent: wipes and reinserts)
"""
from __future__ import annotations

import logging
import re
import sys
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


def ingest(kb_dir: Path | None = None) -> int:
    kb_dir = Path(kb_dir or settings.data_path / "kb")
    files = sorted(kb_dir.glob("*.md"))
    if not files:
        log.warning("no markdown files in %s", kb_dir)
        return 0

    rows: list[tuple[str, str, str, str]] = []
    for path in files:
        title, sections = split_sections(path.read_text(encoding="utf-8"))
        for section, body in sections:
            for chunk in chunk_text(body):
                rows.append((path.stem, title, section, chunk))

    if not rows:
        return 0

    vectors = embed.embed_passages([f"{r[1]} – {r[2]}: {r[3]}" for r in rows])
    db.execute("DELETE FROM kb_chunks")
    db.executemany(
        "INSERT INTO kb_chunks (doc_id, doc_title, section, text, lang, embedding) "
        "VALUES (?, ?, ?, ?, 'de', ?)",
        [(r[0], r[1], r[2], r[3], embed.to_blob(v)) for r, v in zip(rows, vectors)],
    )
    from .retrieve import invalidate

    invalidate()
    log.info("ingested %d chunks from %d files", len(rows), len(files))
    return len(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    db.init_db()
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    print(f"{ingest(target)} chunks ingested (backend={embed.backend()})")
