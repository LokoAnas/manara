"""Speech to text. Live: ffmpeg -> Lemonade Whisper. Mock: fixed transcripts."""
from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
from pathlib import Path

import httpx

from ..config import settings
from .llm import AIError
from .mock import transcript as mock_transcript

log = logging.getLogger("leuchtfeuer.stt")

SUPPORTED_UPLOAD = {".webm", ".ogg", ".oga", ".m4a", ".mp4", ".wav", ".mp3", ".aac", ".caf"}


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


async def to_wav16k(src: Path) -> Path:
    """Convert any phone recording to 16 kHz mono wav."""
    if src.suffix.lower() == ".wav":
        return src
    if not ffmpeg_available():
        raise AIError("ffmpeg not installed")
    dst = Path(tempfile.gettempdir()) / f"{src.stem}-16k.wav"
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-y", "-i", str(src), "-ar", "16000", "-ac", "1", str(dst),
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )
    await proc.communicate()
    if proc.returncode != 0 or not dst.exists():
        dst.unlink(missing_ok=True)
        raise AIError("ffmpeg conversion failed")
    return dst


async def transcribe(wav_path: Path, lang: str | None = None, *, partial: bool = False) -> str:
    if settings.is_mock:
        await asyncio.sleep(0.4)
        return mock_transcript(lang)

    wav = await to_wav16k(Path(wav_path))
    url = settings.lemonade_base_url.rstrip("/") + "/audio/transcriptions"
    model = settings.stt_preview_model if partial and settings.stt_preview_model else settings.stt_model
    data = {"model": model}
    if lang:
        data["language"] = lang.split("-")[0]
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_s) as client:
            with wav.open("rb") as fh:
                response = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {settings.lemonade_api_key}"},
                    data=data,
                    files={"file": (wav.name, fh, "audio/wav")},
                )
            response.raise_for_status()
            payload = response.json()
    except Exception as exc:
        raise AIError(f"transcription failed: {exc}") from exc
    finally:
        if wav != wav_path:
            wav.unlink(missing_ok=True)
    return (payload.get("text") or "").strip()
