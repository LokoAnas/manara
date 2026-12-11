#!/usr/bin/env python
"""Pre-flight check. Never crashes, always prints the table.

Run:  brain/.venv/bin/python scripts/check_env.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "brain"))

ROWS: list[tuple[str, bool, str]] = []


def check(label: str, fn) -> None:
    try:
        ok, detail = fn()
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    ROWS.append((label, bool(ok), str(detail)))


def main() -> int:
    from app.config import settings  # noqa: E402

    check("config / .env", lambda: (True, f"node={settings.node_id} ai_mode={settings.ai_mode}"))
    check("ffmpeg (needed for live STT)", lambda: (
        shutil.which("ffmpeg") is not None,
        shutil.which("ffmpeg") or "not on PATH - brew install ffmpeg",
    ))

    def lemonade():
        import httpx

        url = settings.lemonade_base_url.rstrip("/") + "/models"
        r = httpx.get(url, timeout=3.0)
        names = [m.get("id", "?") for m in r.json().get("data", [])]
        return True, ", ".join(names[:4]) or "no models listed"

    check("Lemonade / LLM server", lemonade)

    def embeddings():
        from app.ai import embed

        vec = embed.embed_query(["test"])
        return True, f"backend={embed.backend()} dim={vec.shape[1]}"

    check("embeddings", embeddings)

    def voices():
        from app.ai.tts import installed_voices

        state = installed_voices()
        have = [k for k, v in state.items() if v]
        missing = [k for k, v in state.items() if not v]
        detail = f"have: {', '.join(have) or '-'} | missing: {', '.join(missing) or '-'}"
        return (not missing) or settings.is_mock, detail + (" (mock uses a chime)" if settings.is_mock else "")

    check("Piper voices", voices)

    def database():
        from app import db

        db.init_db()
        tables = db.q("SELECT name FROM sqlite_master WHERE type='table'")
        return True, f"{len(tables)} tables at {settings.db_file}"

    check("database", database)

    def scenario():
        files = ["streets.csv", "notices.json", "needs.json", "helpers.json", "questions_wave.json"]
        base = settings.data_path / "scenario"
        missing = [f for f in files if not (base / f).exists()]
        return not missing, "all present" if not missing else f"missing: {', '.join(missing)}"

    check("scenario data", scenario)

    def kb():
        files = list((settings.data_path / "kb").glob("*.md"))
        return bool(files), f"{len(files)} markdown files"

    check("knowledge base", kb)

    def web():
        dist = ROOT / "web" / "dist" / "index.html"
        return dist.exists(), "built" if dist.exists() else "not built (cd web && npm run build)"

    check("web app build", web)

    width = max(len(r[0]) for r in ROWS) + 2
    print()
    print(f"{'CHECK'.ljust(width)} STATUS  DETAIL")
    print("-" * (width + 50))
    for label, ok, detail in ROWS:
        print(f"{label.ljust(width)} {'OK  ' if ok else 'FAIL'}    {detail}")
    print()
    hard_fail = [r for r in ROWS if not r[1] and r[0] in ("config / .env", "database", "embeddings")]
    return 1 if hard_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
