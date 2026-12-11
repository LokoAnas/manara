"""WP5 - announcement studio: translate, Leichte Sprache, audio, flyer, notice."""
from __future__ import annotations

import asyncio
import base64
import io
import logging

import numpy as np
from pydantic import BaseModel

from .. import db
from ..ai import embed, llm
from ..ai.llm import AIError
from ..ai.tts import speak
from ..config import settings
from ..events import publish
from ..util import iso, number_guard, truncate_sentence

log = logging.getLogger("leuchtfeuer.announce")

LANG_NAMES = {
    "de": "Deutsch", "de-LS": "Leichte Sprache", "en": "English", "ar": "العربية",
    "tr": "Türkçe", "uk": "Українська", "ru": "Русский", "pl": "Polski",
}
LANG_NAMES_EN = {
    "de": "German", "de-LS": "German in Leichte Sprache", "en": "English",
    "ar": "Arabic", "tr": "Turkish", "uk": "Ukrainian", "ru": "Russian", "pl": "Polish",
}
RTL = {"ar"}
ORDER = ["de-LS", "en", "ar", "tr", "uk", "ru", "pl"]
INFO_SCREEN_CHARS = 120
QUALITY_WARN = 0.85


class TextOut(BaseModel):
    text: str = ""


class BackOut(BaseModel):
    text_de: str = ""


# --------------------------------------------------------------------------- #
# notices
# --------------------------------------------------------------------------- #
def next_notice_number() -> int:
    row = db.q1("SELECT MAX(number) AS n FROM notices")
    return int(row["n"] or 0) + 1


async def create_notice(text_de: str, kind: str = "info", translations: dict[str, dict] | None = None) -> dict:
    number = next_notice_number()
    notice_id = db.insert(
        "notices",
        {
            "number": number, "kind": kind if kind in ("info", "warning", "service", "correction") else "info",
            "text_de": text_de, "created_at": iso(), "is_active": 1,
            "origin_node": settings.node_id,
        },
    )
    for lang, payload in (translations or {}).items():
        db.execute(
            "INSERT OR REPLACE INTO notice_translations (notice_id, lang, text, audio_path) VALUES (?,?,?,?)",
            (notice_id, lang, payload.get("text") or text_de, payload.get("audio_path")),
        )
    row = db.q1("SELECT * FROM notices WHERE id = ?", (notice_id,))
    await publish(
        "notice.published",
        {"id": notice_id, "number": number, "kind": row["kind"]},
        channels=("staff", "public"),
    )
    return row


def list_notices(lang: str = "de") -> list[dict]:
    rows = db.q("SELECT * FROM notices WHERE is_active = 1 ORDER BY number DESC")
    out = []
    for row in rows:
        translation = db.q1(
            "SELECT text, audio_path FROM notice_translations WHERE notice_id = ? AND lang = ?",
            (row["id"], lang),
        )
        text = translation["text"] if translation else row["text_de"]
        audio = translation["audio_path"] if translation else None
        out.append(
            {
                "id": row["id"], "number": row["number"], "kind": row["kind"],
                "text": text, "created_at": row["created_at"],
                "audio_url": audio, "is_translated": bool(translation),
                "ticker": truncate_sentence(text, INFO_SCREEN_CHARS),
            }
        )
    return out


# --------------------------------------------------------------------------- #
# announcement pipeline
# --------------------------------------------------------------------------- #
async def create_announcement(text_de: str, langs: list[str] | None = None, publish_as_notice: bool = True) -> int:
    langs = [l for l in (langs or ORDER) if l in LANG_NAMES and l != "de"] or ORDER
    announcement_id = db.insert(
        "announcements",
        {
            "created_at": iso(), "text_de": text_de,
            "publish_as_notice": int(bool(publish_as_notice)), "status": "processing",
        },
    )
    db.execute(
        "INSERT OR REPLACE INTO announcement_variants (announcement_id, lang, text, status, quality) "
        "VALUES (?, 'de', ?, 'text_ready', 1.0)",
        (announcement_id, text_de),
    )
    for lang in langs:
        db.execute(
            "INSERT OR REPLACE INTO announcement_variants (announcement_id, lang, status) VALUES (?, ?, 'pending')",
            (announcement_id, lang),
        )
    return announcement_id


async def translate_one(text_de: str, lang: str) -> tuple[str, bool]:
    """Returns (text, number_guard_ok). Retries once when digits went missing."""
    prompt = "leichte_sprache" if lang == "de-LS" else "translate"
    variables = {"text_de": text_de, "lang": lang, "lang_name": LANG_NAMES_EN.get(lang, lang)}
    for attempt in range(2):
        out = await llm.run_prompt(prompt, variables, TextOut)
        ok, missing = number_guard(text_de, out.text)
        if ok:
            return out.text, True
        log.warning("number guard failed for %s (missing %s), attempt %d", lang, missing, attempt + 1)
    return out.text, False


async def back_translation_quality(text: str, lang: str, original_de: str) -> tuple[str | None, float | None]:
    try:
        back = await llm.run_prompt(
            "back_translate", {"text": text, "lang_name": LANG_NAMES_EN.get(lang, lang)}, BackOut
        )
    except (AIError, Exception) as exc:
        log.warning("back translation failed for %s: %s", lang, exc)
        return None, None
    vectors = embed.embed_passages([original_de, back.text_de])
    quality = float(np.dot(vectors[0], vectors[1]))
    return back.text_de, round(quality, 3)


async def _process_variant(announcement_id: int, lang: str, text_de: str, lock: asyncio.Semaphore) -> None:
    async with lock:
        try:
            text, guard_ok = await translate_one(text_de, lang)
        except (AIError, Exception) as exc:
            log.warning("translation failed for %s: %s", lang, exc)
            llm.note_fallback()
            db.execute(
                "UPDATE announcement_variants SET status='failed', text=?, quality=0 "
                "WHERE announcement_id=? AND lang=?",
                (text_de, announcement_id, lang),
            )
            await publish("announcement.progress", {"announcement_id": announcement_id, "lang": lang, "status": "failed"})
            return

        db.execute(
            "UPDATE announcement_variants SET text=?, status='text_ready' WHERE announcement_id=? AND lang=?",
            (text, announcement_id, lang),
        )
        await publish("announcement.progress", {"announcement_id": announcement_id, "lang": lang, "status": "text_ready"})

        back, quality = await back_translation_quality(text, lang, text_de)
        if not guard_ok:
            quality = 0.0
        db.execute(
            "UPDATE announcement_variants SET back_translation_de=?, quality=? WHERE announcement_id=? AND lang=?",
            (back, quality, announcement_id, lang),
        )

    audio = await speak(text, lang)
    db.execute(
        "UPDATE announcement_variants SET audio_path=?, status=? WHERE announcement_id=? AND lang=?",
        (audio, "audio_ready" if audio else "text_ready", announcement_id, lang),
    )
    await publish(
        "announcement.progress",
        {"announcement_id": announcement_id, "lang": lang, "status": "audio_ready" if audio else "text_ready"},
    )


async def process_announcement(announcement_id: int) -> dict:
    row = db.q1("SELECT * FROM announcements WHERE id = ?", (announcement_id,))
    if not row:
        return {}
    text_de = row["text_de"]
    langs = [
        r["lang"] for r in db.q(
            "SELECT lang FROM announcement_variants WHERE announcement_id = ? AND lang != 'de'",
            (announcement_id,),
        )
    ]
    langs.sort(key=lambda l: ORDER.index(l) if l in ORDER else 99)

    german_audio = await speak(text_de, "de")
    db.execute(
        "UPDATE announcement_variants SET audio_path=?, status='audio_ready' WHERE announcement_id=? AND lang='de'",
        (german_audio, announcement_id),
    )
    await publish("announcement.progress", {"announcement_id": announcement_id, "lang": "de", "status": "audio_ready"})

    lock = asyncio.Semaphore(max(1, settings.llm_max_concurrency))
    await asyncio.gather(*(_process_variant(announcement_id, l, text_de, lock) for l in langs))

    db.update("announcements", announcement_id, {"status": "ready"})
    if row["publish_as_notice"]:
        variants = {
            v["lang"]: {"text": v["text"], "audio_path": v["audio_path"]}
            for v in db.q(
                "SELECT lang, text, audio_path FROM announcement_variants WHERE announcement_id = ?",
                (announcement_id,),
            )
            if v["text"]
        }
        await create_notice(text_de, kind=_kind_for(announcement_id), translations=variants)
    return get_announcement(announcement_id)


_KINDS: dict[int, str] = {}


def _kind_for(announcement_id: int) -> str:
    return _KINDS.get(announcement_id, "info")


def set_kind(announcement_id: int, kind: str) -> None:
    _KINDS[announcement_id] = kind


def get_announcement(announcement_id: int) -> dict:
    row = db.q1("SELECT * FROM announcements WHERE id = ?", (announcement_id,))
    if not row:
        return {}
    variants = db.q(
        "SELECT lang, text, back_translation_de, quality, audio_path, status "
        "FROM announcement_variants WHERE announcement_id = ?",
        (announcement_id,),
    )
    order = ["de", *ORDER]
    variants.sort(key=lambda v: order.index(v["lang"]) if v["lang"] in order else 99)
    for v in variants:
        v["lang_name"] = LANG_NAMES.get(v["lang"], v["lang"])
        v["dir"] = "rtl" if v["lang"] in RTL else "ltr"
        v["audio_url"] = v.pop("audio_path")
        v["warn"] = bool(v["quality"] is not None and v["quality"] < QUALITY_WARN)
        v["ticker"] = truncate_sentence(v["text"] or "", INFO_SCREEN_CHARS)
    return {**row, "variants": variants}


def list_announcements(limit: int = 20) -> list[dict]:
    rows = db.q("SELECT id FROM announcements ORDER BY id DESC LIMIT ?", (limit,))
    return [get_announcement(r["id"]) for r in rows]


# --------------------------------------------------------------------------- #
# flyer
# --------------------------------------------------------------------------- #
def qr_data_uri(payload: str) -> str:
    import qrcode

    img = qrcode.make(payload, border=2)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def flyer_context(announcement_id: int) -> dict:
    data = get_announcement(announcement_id)
    return {
        "node_name": settings.node_name,
        "created_at": data.get("created_at", iso())[11:16],
        "date": data.get("created_at", iso())[:10],
        "text_de": data.get("text_de", ""),
        "variants": [v for v in data.get("variants", []) if v["lang"] != "de" and v["text"]],
        "qr_wifi": qr_data_uri("WIFI:T:nopass;S:LEUCHTFEUER-HILFE;;"),
        "qr_site": qr_data_uri(settings.public_base_url),
        "site_url": settings.public_base_url.replace("http://", ""),
    }
