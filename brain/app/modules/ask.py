"""WP2 - Module 1: Ask. Voice or text question in, sourced answer out."""
from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field

from .. import db
from ..ai import llm
from ..ai.keywords import is_emergency
from ..ai.llm import AIError
from ..ai.tts import speak
from ..kb.incidents import SIMULATED_LABEL
from ..kb.retrieve import Source, numbered, retrieve
from ..events import publish
from ..util import iso

log = logging.getLogger("leuchtfeuer.ask")

LANG_NAMES = {
    "de": "Deutsch", "de-LS": "Leichte Sprache (Deutsch)", "en": "English",
    "ar": "Arabic", "tr": "Turkish", "uk": "Ukrainian", "ru": "Russian", "pl": "Polish",
}

# Deterministic texts. Mirrors web/src/i18n/<lang>.json, kept here so the API is
# usable without the web app (curl, flyer, other clients).
NO_INFO = {
    "de": "Dazu habe ich keine bestätigte Information. Bitte fragen Sie am Tresen nach.",
    "de-LS": "Dazu weiß ich nichts Sicheres.\nBitte fragen Sie am Tresen.",
    "en": "I have no confirmed information about this. Please ask the staff at the counter.",
    "ar": "لا تتوفر لدي معلومات مؤكدة حول ذلك. يرجى سؤال الموظفين عند المكتب.",
    "tr": "Bu konuda doğrulanmış bilgim yok. Lütfen danışmadaki görevliye sorun.",
    "uk": "Щодо цього я не маю підтвердженої інформації. Будь ласка, запитайте персонал.",
    "ru": "По этому вопросу у меня нет подтверждённой информации. Спросите, пожалуйста, персонал.",
    "pl": "Nie mam potwierdzonych informacji na ten temat. Proszę zapytać przy ladzie.",
}
EMERGENCY = {
    "de": "Sagen Sie SOFORT dem Personal am Tresen Bescheid. Wenn ein Telefon funktioniert: 112 anrufen.",
    "de-LS": "Sagen Sie es SOFORT dem Personal am Tresen.\nWenn ein Telefon geht: Rufen Sie 112 an.",
    "en": "Tell the staff at the counter NOW. If any phone works: call 112.",
    "ar": "أبلغ الموظفين عند المكتب فورًا. إذا كان هناك هاتف يعمل: اتصل بالرقم 112.",
    "tr": "HEMEN danışmadaki görevliye haber verin. Çalışan bir telefon varsa: 112'yi arayın.",
    "uk": "НЕГАЙНО повідомте персонал за стійкою. Якщо телефон працює: телефонуйте 112.",
    "ru": "НЕМЕДЛЕННО сообщите персоналу за стойкой. Если телефон работает: звоните 112.",
    "pl": "NATYCHMIAST powiadom personel przy ladzie. Jeśli telefon działa: zadzwoń 112.",
}


class AskOut(BaseModel):
    answer: str = ""
    used_sources: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    suggest_action: str = "none"


def text(table: dict[str, str], lang: str) -> str:
    return table.get(lang) or table["de"]


def store_question(
    *, lang: str, text_original: str, answer: str, sources: list[str],
    confidence: float, is_simulated: int = 0,
) -> int:
    return db.insert(
        "questions",
        {
            "created_at": iso(), "lang": lang, "text_original": text_original,
            "answer": answer, "sources": json.dumps(sources, ensure_ascii=False),
            "confidence": confidence, "is_simulated": is_simulated,
        },
    )


def label_simulated(answer: str, used_ids: list[str]) -> str:
    """Deterministic guard: an answer built on a simulated incident always
    starts with the SIMULATED label, whatever the model wrote."""
    if any(sid.startswith("incident:") for sid in used_ids) and SIMULATED_LABEL not in answer:
        return f"{SIMULATED_LABEL}: {answer}"
    return answer


async def answer_question(
    text_in: str, lang: str = "de", *, is_simulated: int = 0,
    history: list[dict[str, str]] | None = None,
) -> dict:
    text_in = (text_in or "").strip()
    if not text_in:
        raise ValueError("empty question")

    # 1. deterministic emergency pre-check, no LLM
    emergency, keyword = is_emergency(text_in, lang)
    if emergency:
        answer = text(EMERGENCY, lang)
        qid = store_question(
            lang=lang, text_original=text_in, answer=answer, sources=["emergency"],
            confidence=1.0, is_simulated=is_simulated,
        )
        log.info("emergency keyword hit: %s", keyword)
        await publish("question.created", {"id": qid, "lang": lang, "text_original": text_in, "topic": "medical"})
        return {
            "question_id": qid, "answer": answer, "sources": [], "confidence": 1.0,
            "suggest_action": "emergency", "audio_url": None,
        }

    # 2. retrieve
    sources: list[Source] = retrieve(text_in)
    # Keep fresh hits first. A short follow-up may omit the subject entirely.
    recent = (history or [])[-4:]
    if recent and len(text_in.split()) <= 12:
        context = recent[-1]["question"] + " " + text_in
        seen = {s.id for s in sources}
        sources.extend(s for s in retrieve(context, k=2) if s.id not in seen)
    ids = [s.id for s in sources]

    # 3. ask the model
    try:
        out = await llm.run_prompt(
            "ask_answer",
            {
                "lang": lang, "lang_name": LANG_NAMES.get(lang, lang),
                "sources_numbered": numbered(sources), "question": text_in,
                "available_source_ids": ids,
                "sources": [s.as_dict() for s in sources],
                "simulated_label": SIMULATED_LABEL,
                "history": json.dumps(recent, ensure_ascii=False),
            },
            AskOut,
        )
    except AIError as exc:
        log.warning("ask LLM failed: %s", exc)
        llm.note_fallback()
        out = AskOut()

    # 4. validate: every cited source must exist, confidence must be high enough
    used = [sid for sid in out.used_sources if sid in ids]
    if not used or out.confidence < 0.5 or not out.answer.strip():
        answer, used, confidence, action = text(NO_INFO, lang), [], 0.0, "ask_staff"
    else:
        answer, confidence, action = out.answer.strip(), out.confidence, out.suggest_action
        answer = label_simulated(answer, used)

    # 5. store + notify
    qid = store_question(
        lang=lang, text_original=text_in, answer=answer, sources=used,
        confidence=confidence, is_simulated=is_simulated,
    )
    await publish("question.created", {"id": qid, "lang": lang, "text_original": text_in})

    cited = [s.public() for s in sources if s.id in used]
    return {
        "question_id": qid, "answer": answer, "sources": cited,
        "confidence": round(confidence, 2),
        "suggest_action": action if action in ("none", "report_need", "ask_staff") else "none",
        "audio_url": None,
    }


async def generate_audio(question_id: int) -> str | None:
    row = db.q1("SELECT id, lang, answer FROM questions WHERE id = ?", (question_id,))
    if not row or not row["answer"]:
        return None
    url = await speak(row["answer"], row["lang"])
    if url:
        db.execute("UPDATE questions SET audio_path = ? WHERE id = ?", (url, question_id))
    return url


def audio_url(question_id: int) -> str | None:
    row = db.q1("SELECT audio_path FROM questions WHERE id = ?", (question_id,))
    return row["audio_path"] if row and row["audio_path"] else None
