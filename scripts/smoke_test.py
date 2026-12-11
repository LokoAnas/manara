#!/usr/bin/env python
"""WP13 - end-to-end smoke test against a running Brain.

Usage:  brain/.venv/bin/python scripts/smoke_test.py [http://localhost:8081]
Runs the PLAN §2 demo script and prints one line per step.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = (sys.argv[1] if len(sys.argv) > 1 else "").rstrip("/")
if not BASE:
    port = "8080"
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("BRAIN_PORT="):
                port = line.split("=", 1)[1].strip()
    BASE = f"http://localhost:{port}"

PIN = "4711"
HEAD = {"X-Staff-Pin": PIN}
failures: list[str] = []


def step(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{(' - ' + detail) if detail else ''}")
    if not ok:
        failures.append(name)


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=120.0) as c:
        health = c.get("/api/health").json()
        step("health", health.get("ok") is True, f"ai_mode={health.get('ai_mode')}")

        step("demo reset", c.post("/api/demo/reset", headers=HEAD).json().get("ok") is True)
        seeded = c.post("/api/demo/seed", headers=HEAD).json()
        counts = seeded.get("counts", {})
        step("demo seed", counts.get("needs") == 10 and counts.get("helpers") == 6, str(counts))

        notices = c.get("/api/notices", params={"lang": "de"}).json()["notices"]
        step("notices", len(notices) == 4, f"{len(notices)} Aushänge")

        ask_de = c.post("/api/ask", json={"text": "Ist das Leitungswasser trinkbar?", "lang": "de"}).json()
        step("ask de", bool(ask_de["sources"]), f"sources={[s['id'] for s in ask_de['sources']]}")

        ask_ar = c.post("/api/ask", json={"text": "هل ماء الصنبور صالح للشرب؟", "lang": "ar"}).json()
        step("ask ar", bool(ask_ar["sources"]), f"sources={[s['id'] for s in ask_ar['sources']]}")

        ask_off = c.post("/api/ask", json={"text": "Wann spielt Hertha?", "lang": "de"}).json()
        step("ask fallback", ask_off["suggest_action"] == "ask_staff")

        emergency = c.post("/api/ask", json={"text": "Mein Vater bekommt keine Luft", "lang": "de"}).json()
        step("emergency card", emergency["suggest_action"] == "emergency")

        audio_url = None
        for _ in range(10):
            audio_url = c.get(f"/api/ask/{ask_de['question_id']}/audio").json()["audio_url"]
            if audio_url:
                break
            time.sleep(0.5)
        step("answer audio", bool(audio_url), str(audio_url))

        need = c.post("/api/needs", json={
            "text": "Frau Weber, Goethestr. 12, 4. OG, Sauerstoffgerät, Akku fast leer, lebt allein, 78 Jahre",
            "lang": "de", "consent": True,
        }).json()
        step("need created", need["urgency_public"] == "urgent", need["public_code"])

        duplicate = c.post("/api/needs", json={
            "text": "Goethestraße 12, Sauerstoffgerät ohne Strom", "lang": "de", "consent": True,
        }).json()
        step("duplicate detected", duplicate["duplicate"] is True)

        helper = c.post("/api/helpers", json={
            "name": "Olena Kovalenko Test", "contact": "0176 7654321", "birth_year": 1989,
            "skills_text": "Krankenschwester, spreche Ukrainisch und Deutsch, habe ein Auto",
            "languages": ["uk", "de"], "has_car": True, "street": "Goethestraße 3", "consent": True,
        }).json()
        step("helper signup", "nurse" in helper["normalized_skills"], str(helper["normalized_skills"]))

        proposals = c.post("/api/staff/match/run", headers=HEAD).json()["proposals"]
        step("matcher", bool(proposals), f"{len(proposals)} Vorschläge, bester: {proposals[0]['reason'] if proposals else '-'}")

        if proposals:
            task = c.post(f"/api/staff/tasks/{proposals[0]['id']}/confirm", headers=HEAD).json()
            step("confirm task", task["status"] == "confirmed")
            tasks = c.get(f"/api/helpers/{task['helper_code']}/tasks").json()
            step("helper phone view", bool(tasks["tasks"]), f"lang={tasks['helper']['lang']}")

        ann = c.post("/api/staff/announcements", headers=HEAD, json={
            "text_de": "Warme Mahlzeiten ab 20:00 Uhr im Leuchtturm. Bitte eigenen Becher mitbringen.",
            "publish_as_notice": True,
        }).json()
        aid = ann["announcement_id"]
        variants = []
        for _ in range(60):
            data = c.get(f"/api/staff/announcements/{aid}", headers=HEAD).json()
            variants = data["variants"]
            if data["status"] == "ready":
                break
            time.sleep(1)
        with_number = [v for v in variants if v["text"] and "20:00" in v["text"]]
        step("announcement variants", len(variants) == 8, f"{len(variants)} Sprachen")
        step("number guard", len(with_number) == len([v for v in variants if v['text']]), f"{len(with_number)} mit '20:00'")
        step("variant audio", all(v["audio_url"] for v in variants if v["text"]))

        flyer = c.get(f"/api/staff/announcements/{aid}/flyer", params={"pin": PIN})
        step("flyer", flyer.status_code == 200 and "data:image/png" in flyer.text)

        c.post("/api/demo/inject/rumor_wave", headers=HEAD, params={"seconds": 0})
        rumors = []
        for _ in range(40):
            rumors = c.get("/api/staff/rumors", headers=HEAD).json()["rumors"]
            if rumors:
                break
            time.sleep(0.5)
        step("rumour detected", bool(rumors), rumors[0]["claim_de"][:60] if rumors else "none")
        if rumors:
            step("rumour contradicted", rumors[0]["verdict"] == "contradicted",
                 f"Aushang #{rumors[0]['evidence_notice_id']}")

        radar = c.get("/api/staff/questions/radar", headers=HEAD).json()
        step("radar topics", bool(radar["topics"]), str([t["topic"] for t in radar["topics"]][:4]))

        rep = c.post("/api/staff/report", headers=HEAD, json={"lang": "de"}).json()
        step("situation report", bool(rep["text"]), rep["text"].splitlines()[0])

        pw = c.post("/api/staff/power/simulate", headers=HEAD, json={"percent": 41, "plugged": False}).json()
        step("battery saver", pw["mode"] == "saver", f"{pw['percent']}% {pw['mode']}")

        export = c.get("/api/sync/export", headers=HEAD)
        step("sync export", export.status_code == 200 and export.content.startswith(b"LFB1"))

        bundle = ROOT / "data" / "scenario" / "import_steglitz.lfb"
        if not bundle.exists():
            c.post("/api/demo/bundle", headers=HEAD)
        report_1 = c.post(
            "/api/sync/import", headers=HEAD,
            files={"file": (bundle.name, bundle.read_bytes(), "application/octet-stream")},
        ).json()
        step(
            "sync import",
            report_1["imported"]["needs"] == 31 and report_1["imported"]["helpers"] == 11,
            f"{report_1['imported']} dup={len(report_1['duplicates'])} conflicts={len(report_1['conflicts'])}",
        )
        step("import duplicates", len(report_1["duplicates"]) >= 1,
             report_1["duplicates"][0]["local_code"] if report_1["duplicates"] else "-")
        step("import conflict (Tom)", len(report_1["conflicts"]) >= 1,
             report_1["conflicts"][0]["name"] if report_1["conflicts"] else "none")
        report_2 = c.post(
            "/api/sync/import", headers=HEAD,
            files={"file": (bundle.name, bundle.read_bytes(), "application/octet-stream")},
        ).json()
        step("re-import is a no-op", report_2["imported"]["needs"] == 0 and report_2["imported"]["helpers"] == 0)

    print()
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        return 1
    print("all steps passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
