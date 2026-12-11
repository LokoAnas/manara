"""WP7 - situation report. Stats come from SQL, the LLM only phrases them."""
from __future__ import annotations

import json
import logging

from pydantic import BaseModel

from .. import db
from ..ai import llm
from ..ai.llm import AIError
from ..config import settings
from ..util import digit_runs, iso, minutes_ago
from . import power, radar

log = logging.getLogger("leuchtfeuer.report")


class ReportOut(BaseModel):
    text: str = ""


def collect_stats() -> dict:
    def count(sql: str, params=()) -> int:
        row = db.q1(sql, params)
        return int(row["n"]) if row else 0

    open_by_urgency = {
        r["urgency"]: r["n"]
        for r in db.q(
            "SELECT urgency, COUNT(*) AS n FROM needs WHERE status IN ('open','assigned','in_progress') "
            "AND duplicate_of IS NULL GROUP BY urgency"
        )
    }
    by_category = [
        {"category": r["category"], "count": r["n"]}
        for r in db.q(
            "SELECT category, COUNT(*) AS n FROM needs WHERE status IN ('open','assigned','in_progress') "
            "AND duplicate_of IS NULL GROUP BY category ORDER BY n DESC"
        )
    ]
    topics = radar.topic_counts(60)[:3]
    most_urgent = db.q1(
        "SELECT public_code, summary_de, address FROM needs WHERE status = 'open' AND duplicate_of IS NULL "
        "ORDER BY CASE urgency WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, "
        "created_at ASC LIMIT 1"
    )
    power_state = power.snapshot()

    return {
        "time": iso()[11:16],
        "node_name": settings.node_name,
        "needs_open": sum(open_by_urgency.values()),
        "needs_critical": open_by_urgency.get("critical", 0),
        "needs_high": open_by_urgency.get("high", 0),
        "needs_normal": open_by_urgency.get("normal", 0),
        "needs_low": open_by_urgency.get("low", 0),
        "needs_by_category": by_category,
        "needs_done": count("SELECT COUNT(*) AS n FROM needs WHERE status = 'done'"),
        "helpers_total": count("SELECT COUNT(*) AS n FROM helpers"),
        "helpers_active": count("SELECT COUNT(*) AS n FROM helpers WHERE status = 'busy'"),
        "helpers_free": count("SELECT COUNT(*) AS n FROM helpers WHERE status = 'available'"),
        "tasks_open": count("SELECT COUNT(*) AS n FROM tasks WHERE status IN ('proposed','confirmed','accepted')"),
        "tasks_done": count("SELECT COUNT(*) AS n FROM tasks WHERE status = 'done'"),
        "questions_60m": count("SELECT COUNT(*) AS n FROM questions WHERE created_at >= ?", (minutes_ago(60),)),
        "top_topics": topics,
        "top_topics_text": ", ".join(f"{t['label_de']} {t['count']}" for t in topics) or "keine",
        "rumors_open": count("SELECT COUNT(*) AS n FROM rumors WHERE status IN ('new','acknowledged')"),
        "power_percent": power_state["percent"],
        "power_mode": power_state["mode"],
        "power_plugged": power_state["plugged"],
        "power_text": (
            f"{'Netz' if power_state['plugged'] else 'Akku'} {power_state['percent']} Prozent, "
            f"Modus {power_state['mode']}"
        ),
        "most_urgent": (
            f"{most_urgent['public_code']} {most_urgent['summary_de']}"
            + (f", {most_urgent['address']}" if most_urgent.get("address") else "")
            if most_urgent else None
        ),
    }


def template_report(stats: dict) -> str:
    lines = [
        f"Lagemeldung {stats['time']} Uhr, {stats['node_name']}.",
        f"Offene Faelle {stats['needs_open']}, davon kritisch {stats['needs_critical']}, hoch {stats['needs_high']}.",
        f"Helfer im Einsatz {stats['helpers_active']}, verfuegbar {stats['helpers_free']}, "
        f"Auftraege erledigt {stats['tasks_done']}.",
        f"Haeufigste Fragen letzte 60 Minuten: {stats['top_topics_text']}.",
        f"Offene Geruechte: {stats['rumors_open']}.",
        f"Stromversorgung: {stats['power_text']}.",
    ]
    if stats.get("most_urgent"):
        lines.append(f"Dringendster Fall: {stats['most_urgent']}.")
    return "\n".join(lines)


def allowed_numbers(stats: dict) -> set[str]:
    """Every digit run that appears anywhere in the stats may be used."""
    return set(digit_runs(json.dumps(stats, ensure_ascii=False, default=str)))


def numbers_are_grounded(text: str, stats: dict) -> tuple[bool, list[str]]:
    allowed = allowed_numbers(stats)
    invented = [d for d in digit_runs(text) if d not in allowed]
    return (not invented), invented


async def build_report(lang: str = "de") -> dict:
    stats = collect_stats()
    text = template_report(stats)
    source = "template"
    try:
        out = await llm.run_prompt(
            "situation_report",
            {"stats_json": json.dumps(stats, ensure_ascii=False, default=str), "stats": stats},
            ReportOut,
        )
        grounded, invented = numbers_are_grounded(out.text, stats)
        if out.text.strip() and grounded:
            text, source = out.text.strip(), "llm"
        else:
            log.warning("report rejected, invented numbers: %s", invented)
            llm.note_fallback()
    except (AIError, Exception) as exc:
        log.warning("situation report failed: %s", exc)
        llm.note_fallback()
    return {"text": text, "stats": stats, "source": source, "lang": lang}
