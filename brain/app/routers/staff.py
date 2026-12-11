"""Staff API (§4.4). Every route requires the X-Staff-Pin header."""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from pathlib import Path
from pydantic import BaseModel

from .. import db, geo
from ..ai import llm
from ..config import settings
from ..events import connection_count
from ..modules import (
    announce, helpers as helpers_mod, matching, needs as needs_mod, power, radar, report, sync as sync_mod,
)
from ..security import pin_ok, require_staff
from ..util import iso

log = logging.getLogger("leuchtfeuer.staff")
router = APIRouter(prefix="/api/staff", tags=["staff"], dependencies=[Depends(require_staff)])
# The flyer opens in a new browser tab, which cannot set a header, so this one
# route takes the PIN as a query parameter instead.
open_router = APIRouter(prefix="/api/staff", tags=["staff"])

TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parents[1] / "templates"),
    autoescape=select_autoescape(["html", "xml", "j2"]),
)


# --------------------------------------------------------------------------- #
@router.get("/overview")
async def overview() -> dict:
    needs = needs_mod.list_needs()
    open_needs = [n for n in needs if n["status"] in ("open", "assigned", "in_progress")]
    counts = {
        "needs_open": len(open_needs),
        "needs_critical": len([n for n in open_needs if n["urgency"] == "critical"]),
        "needs_high": len([n for n in open_needs if n["urgency"] == "high"]),
        "needs_done": len([n for n in needs if n["status"] == "done"]),
        "helpers_total": len(helpers_mod.list_helpers()),
        "helpers_busy": len(helpers_mod.list_helpers("busy")),
        "helpers_free": len(helpers_mod.list_helpers("available")),
        "tasks_proposed": len(matching.list_tasks("proposed")),
        "tasks_confirmed": len(matching.list_tasks("confirmed")),
        "questions_60m": radar.radar(60)["total_questions"],
    }
    return {
        "node": {"id": settings.node_id, "name": settings.node_name, "clock": iso()},
        "counts": counts,
        "needs": open_needs[:40],
        "helpers": helpers_mod.list_helpers()[:40],
        "proposals": matching.list_tasks("proposed"),
        "tasks": matching.list_tasks("confirmed") + matching.list_tasks("accepted"),
        "radar": radar.radar(60),
        "notices": announce.list_notices("de")[:6],
        "power": power.snapshot(),
        "ai": {"mode": settings.ai_mode, "model": power.current_llm_model(), **llm.stats()},
        "map": {"bbox": geo.bbox(), "streets": geo.street_names()[:12],
                "leuchtturm": {"lat": settings.leuchtturm_lat, "lon": settings.leuchtturm_lon}},
        "ws": connection_count(),
    }


# --------------------------------------------------------------------------- #
@router.get("/needs")
async def list_needs(status: str | None = None) -> dict:
    return {"needs": needs_mod.list_needs(status)}


class NeedPatch(BaseModel):
    urgency: str | None = None
    status: str | None = None
    category: str | None = None
    summary_de: str | None = None


@router.patch("/needs/{need_id}")
async def patch_need(need_id: int, payload: NeedPatch) -> dict:
    if not needs_mod.get_need(need_id):
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Fall nicht gefunden."})
    return await needs_mod.update_need(need_id, payload.model_dump(exclude_none=True))


@router.get("/helpers")
async def list_helpers(status: str | None = None) -> dict:
    return {"helpers": helpers_mod.list_helpers(status)}


@router.post("/match/run")
async def run_match() -> dict:
    return {"proposals": await matching.run_matcher()}


@router.get("/tasks")
async def list_tasks(status: str | None = None) -> dict:
    return {"tasks": matching.list_tasks(status)}


@router.post("/tasks/{task_id}/confirm")
async def confirm_task(task_id: int) -> dict:
    task = await matching.confirm_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Aufgabe nicht gefunden."})
    return task


class TaskStatus(BaseModel):
    status: str


@router.post("/tasks/{task_id}/status")
async def set_task_status(task_id: int, payload: TaskStatus) -> dict:
    return await matching.set_task_status(task_id, payload.status)


# --------------------------------------------------------------------------- #
class NoticeIn(BaseModel):
    text_de: str
    kind: str = "info"


@router.post("/notices")
async def create_notice(payload: NoticeIn, background: BackgroundTasks) -> dict:
    announcement_id = await announce.create_announcement(payload.text_de, publish_as_notice=True)
    announce.set_kind(announcement_id, payload.kind)
    background.add_task(announce.process_announcement, announcement_id)
    return {"announcement_id": announcement_id, "status": "processing"}


class AnnouncementIn(BaseModel):
    text_de: str
    langs: list[str] | None = None
    publish_as_notice: bool = True
    kind: str = "info"


@router.post("/announcements")
async def create_announcement(payload: AnnouncementIn, background: BackgroundTasks) -> dict:
    announcement_id = await announce.create_announcement(
        payload.text_de, payload.langs, payload.publish_as_notice
    )
    announce.set_kind(announcement_id, payload.kind)
    background.add_task(announce.process_announcement, announcement_id)
    return {"announcement_id": announcement_id, "status": "processing"}


@router.get("/announcements")
async def list_announcements() -> dict:
    return {"announcements": announce.list_announcements()}


@router.get("/announcements/{announcement_id}")
async def get_announcement(announcement_id: int) -> dict:
    data = announce.get_announcement(announcement_id)
    if not data:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Aushang nicht gefunden."})
    return data


@open_router.get("/announcements/{announcement_id}/flyer", response_class=HTMLResponse)
async def flyer(announcement_id: int, pin: str = "") -> HTMLResponse:
    if not pin_ok(pin):
        raise HTTPException(status_code=401, detail={"error": "unauthorized", "message": "PIN fehlt."})
    if not announce.get_announcement(announcement_id):
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Aushang nicht gefunden."})
    template = TEMPLATES.get_template("flyer.html.j2")
    return HTMLResponse(template.render(**announce.flyer_context(announcement_id)))


# --------------------------------------------------------------------------- #
@router.get("/questions/radar")
async def questions_radar(minutes: int = 60) -> dict:
    return radar.radar(minutes)


@router.get("/questions")
async def questions(limit: int = 50) -> dict:
    return {
        "questions": db.q(
            "SELECT id, created_at, lang, text_original, canonical_de, topic, cluster_id, is_simulated "
            "FROM questions ORDER BY id DESC LIMIT ?",
            (limit,),
        )
    }


@router.get("/rumors")
async def rumors(status: str | None = None) -> dict:
    return {"rumors": radar.list_rumors(status)}


class RumorStatus(BaseModel):
    status: str


@router.post("/rumors/{rumor_id}/status")
async def rumor_status(rumor_id: int, payload: RumorStatus) -> dict:
    return await radar.set_rumor_status(rumor_id, payload.status)


@router.post("/rumors/{rumor_id}/publish")
async def publish_correction(rumor_id: int, background: BackgroundTasks) -> dict:
    rumor = radar.get_rumor(rumor_id)
    if not rumor:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Gerücht nicht gefunden."})
    announcement_id = await announce.create_announcement(rumor["correction_de"], publish_as_notice=True)
    announce.set_kind(announcement_id, "correction")
    background.add_task(announce.process_announcement, announcement_id)
    await radar.set_rumor_status(rumor_id, "corrected")
    return {"announcement_id": announcement_id, "status": "processing"}


# --------------------------------------------------------------------------- #
class ReportIn(BaseModel):
    lang: str = "de"


@router.post("/report")
async def situation_report(payload: ReportIn) -> dict:
    return await report.build_report(payload.lang)


@router.get("/power")
async def get_power() -> dict:
    return power.snapshot()


class PowerSim(BaseModel):
    percent: float
    plugged: bool = False


@router.post("/power/simulate")
async def simulate_power(payload: PowerSim) -> dict:
    if not settings.power_simulate:
        raise HTTPException(
            status_code=400,
            detail={"error": "simulate_off", "message": "POWER_SIMULATE=0 – echte Akkuwerte aktiv."},
        )
    return await power.set_simulated(payload.percent, payload.plugged)


class PowerOverride(BaseModel):
    mode: str | None = None


@router.post("/power/override")
async def override_power(payload: PowerOverride) -> dict:
    return await power.set_override(payload.mode)


@router.get("/sync/history")
async def sync_history() -> dict:
    return {"history": sync_mod.history()}
