"""Text to speech.

Live: Piper voices from PIPER_VOICES_DIR (PLAN Appendix C).
Mock: a short two-tone chime written with the stdlib ``wave`` module, so the
play buttons, the audio polling flow and the dashboard "Play all" playlist are
all demoable with zero downloads. Never raises: returns None instead.
"""
from __future__ import annotations

import asyncio
import logging
import math
import struct
import subprocess
import sys
import wave
from pathlib import Path

from ..config import settings
from ..util import sha256

log = logging.getLogger("leuchtfeuer.tts")

VOICES = {
    "de": "de_DE-thorsten-medium",
    "de-LS": "de_DE-thorsten-medium",
    "en": "en_US-lessac-medium",
    "ar": "ar_JO-kareem-medium",
    "tr": "tr_TR-dfki-medium",
    "uk": "uk_UA-ukrainian_tts-medium",
    "ru": "ru_RU-irina-medium",
    "pl": "pl_PL-gosia-medium",
}
SAMPLE_RATE = 22050


def media_dir() -> Path:
    path = settings.media_path / "tts"
    path.mkdir(parents=True, exist_ok=True)
    return path


def voice_file(lang: str) -> Path | None:
    name = VOICES.get(lang)
    if not name:
        return None
    path = settings.voices_path / f"{name}.onnx"
    return path if path.exists() else None


def installed_voices() -> dict[str, bool]:
    return {lang: voice_file(lang) is not None for lang in VOICES}


def _write_chime(path: Path, lang: str, text: str) -> None:
    """Deterministic placeholder audio: two tones + silence scaled to length."""
    seed = int(sha256(lang)[:4], 16)
    base = 420 + (seed % 7) * 40
    seconds = min(6.0, max(1.2, len(text) / 28))
    frames = bytearray()
    total = int(SAMPLE_RATE * seconds)
    for i in range(total):
        t = i / SAMPLE_RATE
        if t < 0.18:
            freq, amp = base, 0.35
        elif t < 0.36:
            freq, amp = base * 1.5, 0.3
        else:
            freq, amp = base, 0.0  # silence stands in for the spoken body
        envelope = amp * math.exp(-((t % 0.18) * 6))
        frames += struct.pack("<h", int(32767 * envelope * math.sin(2 * math.pi * freq * t)))
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(bytes(frames))


def _run_piper(path: Path, lang: str, text: str) -> bool:
    voice = voice_file(lang)
    if voice is None:
        return False
    try:
        subprocess.run(
            [sys.executable, "-m", "piper", "-m", str(voice), "-f", str(path), "--", text],
            check=True, capture_output=True, timeout=120,
        )
        return path.exists()
    except Exception as exc:
        log.warning("piper failed for %s: %s", lang, exc)
        return False


def _synth(lang: str, text: str) -> str | None:
    digest = sha256(f"{settings.ai_mode}|{VOICES.get(lang)}|{lang}|{text}")[:20]
    path = media_dir() / f"{digest}.wav"
    if path.exists():
        return f"/media/tts/{path.name}"
    if settings.is_mock:
        _write_chime(path, lang, text)
        return f"/media/tts/{path.name}"
    if _run_piper(path, lang, text):
        return f"/media/tts/{path.name}"
    return None


async def speak(text: str, lang: str) -> str | None:
    """Returns a media URL path or None. Cached by sha256(lang+text)."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        return await asyncio.to_thread(_synth, lang, text)
    except Exception as exc:
        log.warning("tts failed (%s): %s", lang, exc)
        return None
