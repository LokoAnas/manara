#!/usr/bin/env python
"""WP13 - retrieval + answer evaluation.

    brain/.venv/bin/python scripts/eval_retrieval.py

Prints the hit rate and average latency. Use it to tune KB_MIN_SCORE_* after
switching to the real embedding model. In mock mode the cross-lingual rows are
expected to fail on KB sources: the hash embedder is not cross-lingual, notices
are always included, so notice-backed rows still pass.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "brain"))

from app import db                      # noqa: E402
from app.ai import embed                # noqa: E402
from app.kb.retrieve import retrieve    # noqa: E402
from app.modules.ask import answer_question  # noqa: E402

EVAL = json.loads((ROOT / "brain" / "tests" / "eval_questions.json").read_text(encoding="utf-8"))


def matches(expected: str, found: list[str]) -> bool:
    if expected == "kb":
        return any(f.startswith("kb:") for f in found)
    return expected in found


async def main() -> int:
    db.init_db()
    if not db.q1("SELECT id FROM notices LIMIT 1"):
        print("No notices in the database. Run the demo seed first:")
        print("  curl -X POST localhost:8081/api/demo/seed -H 'X-Staff-Pin: 4711'")
        return 1

    rows = EVAL["questions"]
    retrieval_hits = 0
    answer_hits = 0
    latencies: list[float] = []

    print(f"{'lang':5} {'retr':5} {'ans':4} {'ms':>6}  question")
    print("-" * 78)
    for row in rows:
        started = time.perf_counter()
        sources = [s.id for s in retrieve(row["text"])]
        retrieval_ms = (time.perf_counter() - started) * 1000
        retrieval_ok = all(matches(e, sources) for e in row["expect"])

        started = time.perf_counter()
        result = await answer_question(row["text"], row["lang"], is_simulated=1)
        latencies.append((time.perf_counter() - started) * 1000)
        cited = [s["id"] for s in result["sources"]]
        answer_ok = all(matches(e, cited) for e in row["expect"])

        retrieval_hits += retrieval_ok
        answer_hits += answer_ok
        print(
            f"{row['lang']:5} {'ok' if retrieval_ok else 'MISS':5} "
            f"{'ok' if answer_ok else '--':4} {retrieval_ms:6.1f}  {row['text'][:48]}"
        )

    n = len(rows)
    print("-" * 78)
    print(f"backend          {embed.backend()}")
    print(f"retrieval hits   {retrieval_hits}/{n}  ({retrieval_hits / n:.0%})")
    print(f"answer hits      {answer_hits}/{n}  ({answer_hits / n:.0%})")
    print(f"avg answer time  {sum(latencies) / n:.0f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
