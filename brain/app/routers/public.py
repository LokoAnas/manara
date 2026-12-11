"""Public API (§4.4). No personal data of other people is ever returned."""
from __future__ import annotations

import logging
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .. import db, geo, texts
from ..ai import llm
from ..ai.embed import backend as embed_backend
from ..ai.llm import AIError
from ..ai.stt import SUPPORTED_UPLOAD, transcribe
from ..config import settings
from ..modules import announce, ask, helpers as helpers_mod, matching, needs as needs_mod, power, radar
from ..util import iso

log = logging.getLogger("leuchtfeuer.public")
router = APIRouter(prefix="/api", tags=["public"])


# --------------------------------------------------------------------------- #
@router.get("/health")
async def health() -> dict:
    return {
        "ok": True,
        "node_id": settings.node_id,
        "node_name": settings.node_name,
        "ai_mode": settings.ai_mode,
        "embed_backend": embed_backend(),
        "model_in_use": power.current_llm_model(),
        "llm": llm.stats(),
        "langs": settings.lang_list,
        "public_base_url": settings.public_base_url,
        "time": iso(),
    }


@router.get("/notices")
async def notices(lang: str = "de") -> dict:
    return {"notices": announce.list_notices(lang)}


@router.get("/incidents")
async def incidents() -> dict:
    """Simulated demo incidents. Every item carries the SIMULATED label."""
    from ..kb import incidents as incidents_mod

    items = [incidents_mod.public(i) for i in incidents_mod.load_incidents()]
    return {"label": incidents_mod.SIMULATED_LABEL, "is_simulated": True, "incidents": items}


@router.get("/streets")
async def streets() -> dict:
    """Contract addition: street autocomplete for the guided need form."""
    return {"streets": geo.street_names()}


# --------------------------------------------------------------------------- #
@router.post("/audio")
async def audio(
    file: UploadFile = File(...), lang: str = Form("de"), partial: bool = Form(False),
) -> dict:
    suffix = Path(file.filename or "rec.webm").suffix.lower() or ".webm"
    if suffix not in SUPPORTED_UPLOAD:
        suffix = ".webm"
    audio_id = uuid.uuid4().hex[:12]
    tmp = Path(tempfile.gettempdir()) / f"lf-{audio_id}{suffix}"
    tmp.write_bytes(await file.read())
    try:
        transcript = await transcribe(tmp, lang, partial=partial)
    except AIError as exc:
        log.warning("transcription failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail={"error": "stt_unavailable", "message": "Spracherkennung nicht verfügbar. Bitte tippen."},
        ) from exc
    finally:
        tmp.unlink(missing_ok=True)
    return {"audio_id": audio_id, "transcript": transcript, "lang": lang, "simulated": settings.is_mock}


class PreviousTurn(BaseModel):
    question: str = Field(min_length=1, max_length=1200)
    answer: str = Field(min_length=1, max_length=1600)


class AskIn(BaseModel):
    history: list[PreviousTurn] = Field(default_factory=list, max_length=4)
    text: str
    lang: str = "de"


@router.post("/ask")
async def ask_endpoint(payload: AskIn, background: BackgroundTasks) -> dict:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail={"error": "empty", "message": "Keine Frage übergeben."})
    result = await ask.answer_question(
        payload.text, payload.lang, history=[turn.model_dump() for turn in payload.history],
    )
    background.add_task(_post_question, result["question_id"])
    return result


async def _post_question(question_id: int) -> None:
    try:
        await ask.generate_audio(question_id)
    except Exception as exc:
        log.warning("tts for question %s failed: %s", question_id, exc)
    try:
        await radar.process_question(question_id)
    except Exception as exc:
        log.warning("radar for question %s failed: %s", question_id, exc)


@router.get("/ask/{question_id}/audio")
async def ask_audio(question_id: int) -> dict:
    return {"audio_url": ask.audio_url(question_id)}


# --------------------------------------------------------------------------- #
@router.post("/needs")
async def create_need(payload: needs_mod.NeedIn) -> dict:
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail={"error": "consent_required", "message": "Ohne Einwilligung können wir nichts speichern."},
        )
    need = await needs_mod.create_need(payload)
    lang = payload.lang
    duplicate = need.get("duplicate_of") is not None
    urgent = need["urgency"] in ("critical", "high")
    if duplicate:
        next_steps = texts.pick(texts.NEED_DUPLICATE, lang)
    else:
        next_steps = texts.pick(texts.NEED_URGENT if urgent else texts.NEED_NORMAL, lang)
    return {
        "public_code": need["public_code"],
        "summary_for_reporter": need["summary_de"],
        "urgency_public": "urgent" if urgent else "normal",
        "duplicate": duplicate,
        "next_steps": next_steps,
    }


@router.post("/helpers")
async def create_helper(payload: helpers_mod.HelperIn) -> dict:
    if not payload.consent:
        raise HTTPException(
            status_code=400,
            detail={"error": "consent_required", "message": "Ohne Einwilligung können wir nichts speichern."},
        )
    helper = await helpers_mod.create_helper(payload)
    lang = (payload.languages or ["de"])[0]
    return {
        "public_code": helper["public_code"],
        "normalized_skills": helper["skills"],
        "message": texts.pick(texts.HELPER_WELCOME, lang),
    }


class TranslateOut(BaseModel):
    text: str = ""


_summary_cache: dict[tuple[str, str], str] = {}


async def translated_summary(summary_de: str, lang: str) -> str:
    if lang.startswith("de") or not summary_de:
        return summary_de
    key = (lang, summary_de)
    if key in _summary_cache:
        return _summary_cache[key]
    try:
        out = await llm.run_prompt(
            "translate",
            {"text_de": summary_de, "lang": lang, "lang_name": announce.LANG_NAMES_EN.get(lang, lang)},
            TranslateOut,
        )
        value = out.text or summary_de
    except (AIError, Exception):
        llm.note_fallback()
        value = summary_de
    _summary_cache[key] = value
    return value


@router.get("/helpers/{public_code}/tasks")
async def helper_tasks(public_code: str) -> dict:
    helper = helpers_mod.by_code(public_code)
    if not helper:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Helfer-Code unbekannt."})
    lang = (helper.get("languages") or ["de"])[0]
    rows = db.q(
        "SELECT t.id FROM tasks t WHERE t.helper_id = ? AND t.status IN ('confirmed','accepted','done') "
        "ORDER BY COALESCE(t.route_order, 99), t.id",
        (helper["id"],),
    )
    tasks = []
    for row in rows:
        view = matching.task_view(row["id"])
        tasks.append(
            {
                "task_id": view["id"],
                "status": view["status"],
                "need_code": view["need_code"],
                "need_summary": await translated_summary(view["summary_de"], lang),
                "need_summary_de": view["summary_de"],
                "address": view["address"],
                "floor": view["floor"],
                "urgency": view["urgency"],
                "route_order": view["route_order"],
                "reason": view["reason"],
            }
        )
    return {"helper": {"public_code": helper["public_code"], "name": helper["name"], "lang": lang}, "tasks": tasks}


class TaskStatusIn(BaseModel):
    public_code: str
    status: str


@router.post("/tasks/{task_id}/status")
async def task_status(task_id: int, payload: TaskStatusIn) -> dict:
    helper = helpers_mod.by_code(payload.public_code)
    task = db.q1("SELECT * FROM tasks WHERE id = ?", (task_id,))
    if not helper or not task or task["helper_id"] != helper["id"]:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Aufgabe nicht gefunden."})
    if payload.status not in ("accepted", "done", "declined"):
        raise HTTPException(status_code=400, detail={"error": "bad_status", "message": "Status unbekannt."})
    await matching.set_task_status(task_id, payload.status)
    return {"ok": True}
