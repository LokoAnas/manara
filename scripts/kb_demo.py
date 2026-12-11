#!/usr/bin/env python
"""Demo + check for the English knowledge base and the SIMULATED incidents.

Runs every question in data/scenario/kb_sample_questions.json through the real
Ask pipeline (emergency check -> retrieval -> AI -> validation) on a throwaway
database, so it needs no running server and never touches the demo database.

Usage (from the repo root):
  brain/.venv/Scripts/python scripts/kb_demo.py                    # Windows
  brain/.venv/bin/python     scripts/kb_demo.py                    # macOS/Linux
  ... scripts/kb_demo.py --update-examples   # refresh example_answer in the JSON

AI mode comes from .env (mock by default). Exit code 1 if any check fails.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "data" / "scenario" / "kb_sample_questions.json"
sys.path.insert(0, str(ROOT / "brain"))
os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp(prefix="lf-kbdemo-")) / "kbdemo.db")

from app import db  # noqa: E402
from app.kb.incidents import SIMULATED_LABEL  # noqa: E402
from app.kb.ingest import ingest  # noqa: E402
from app.kb.retrieve import invalidate  # noqa: E402
from app.modules import demo  # noqa: E402
from app.modules.ask import answer_question  # noqa: E402


def check(result: dict, expect: dict) -> list[str]:
    problems: list[str] = []
    answer = result["answer"]
    if result["suggest_action"] != expect["action"]:
        problems.append(f"action {result['suggest_action']!r} != {expect['action']!r}")
    cited_types = {s["type"] for s in result["sources"]}
    for kind in expect["cites"]:
        if kind not in cited_types:
            problems.append(f"no {kind} source cited")
    if not expect["cites"] and result["sources"]:
        problems.append("cited sources although none expected")
    words = expect.get("answer_contains_any") or []
    if words and not any(w.lower() in answer.lower() for w in words):
        problems.append(f"answer lacks any of {words}")
    rule = expect["simulated_label"]
    if rule == "starts" and not answer.startswith(SIMULATED_LABEL):
        problems.append("answer must start with the SIMULATED label")
    if rule == "contains" and SIMULATED_LABEL not in answer:
        problems.append("answer must contain the SIMULATED label")
    if rule == "absent" and SIMULATED_LABEL in answer:
        problems.append("guidance answer must not carry the SIMULATED label")
    # whatever the expectation: an incident is never cited without the label
    if "incident" in cited_types and SIMULATED_LABEL not in answer:
        problems.append("incident cited without the SIMULATED label")
    return problems


async def main(update: bool) -> int:
    db.reset_db()
    invalidate()
    chunks = ingest()
    demo._seed_notices()  # the 4 fictional demo notices, as after "Seed"
    data = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    print(f"KB chunks: {chunks}  ·  label: {SIMULATED_LABEL}\n")

    failures = 0
    for item in data["questions"]:
        result = await answer_question(item["question"], item["lang"])
        problems = check(result, item["expect"])
        failures += bool(problems)
        print(f"{'PASS' if not problems else 'FAIL'}  {item['question']}")
        print(f"      action={result['suggest_action']}  sources=" + ", ".join(
            f"{s['id']} ({s.get('reliability')}{', ' + s['source_name'] if s.get('source_name') else ''})"
            for s in result["sources"]
        ))
        print("      " + result["answer"].replace("\n", "\n      "))
        for problem in problems:
            print(f"      ! {problem}")
        print()
        if update:
            item["example_answer"] = result["answer"]

    if update:
        QUESTIONS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"example answers written to {QUESTIONS.relative_to(ROOT)}")
    total = len(data["questions"])
    print(f"{total - failures}/{total} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(asyncio.run(main("--update-examples" in sys.argv)))
