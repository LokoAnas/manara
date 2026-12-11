"""Contracts for the resident voice path, without downloading model weights."""
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.ai import llm, stt, tts
from app.config import Settings, settings
from app.modules import power


def test_local_config_overrides_template(tmp_path, monkeypatch):
    monkeypatch.delenv("AI_MODE")
    monkeypatch.delenv("EMBED_BACKEND")  # conftest pins it; this test wants 'auto'
    example = tmp_path / ".env.example"
    local = tmp_path / ".env"
    example.write_text("AI_MODE=mock")
    local.write_text("AI_MODE=live")
    assert [p.name for p in Settings.model_config["env_file"]] == [example.name, local.name]
    config = Settings(_env_file=(example, local))
    # .env wins, so this is live mode, which resolves to a real embedding
    # backend rather than the mock-mode hash one.
    assert config.embed_backend_resolved == "server"


@pytest.mark.asyncio
@pytest.mark.parametrize("partial,preview,expected", [
    (True, "Whisper-Tiny", "Whisper-Tiny"),
    (True, "", "Whisper-Large-v3-Turbo"),
    (False, "Whisper-Tiny", "Whisper-Large-v3-Turbo"),
])
async def test_whisper_upload_and_cleanup(tmp_path, monkeypatch, partial, preview, expected):
    monkeypatch.setattr(settings, "stt_preview_model", preview)
    monkeypatch.setattr(settings, "ai_mode", "live")
    source = tmp_path / "input.webm"
    wav = tmp_path / "converted.wav"
    wav.write_bytes(b"test")
    monkeypatch.setattr(stt, "to_wav16k", AsyncMock(return_value=wav))

    async def post(client, url, *, data, files, headers):
        assert url.endswith("/audio/transcriptions")
        assert data == {"model": expected, "language": "de"}
        assert files["file"][1].read() == b"test"
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"text": " Hallo "})

    monkeypatch.setattr(stt.httpx.AsyncClient, "post", post)
    assert await stt.transcribe(source, "de-LS", partial=partial) == "Hallo"
    assert not wav.exists()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,model", [
    ("performance", "Gemma-4-E2B-it-GGUF"),  # the models actually pulled on the
    ("saver", "Qwen3-1.7B-GGUF"),            # laptop, see .env.example
])
async def test_qwen_request(monkeypatch, mode, model):
    config = Settings(_env_file=None)
    monkeypatch.setattr(settings, "ai_mode", "live")
    for profile in ("performance", "saver"):
        field = "llm_model_" + profile
        monkeypatch.setattr(settings, field, getattr(config, field))
    monkeypatch.setitem(power._state, "mode", mode)
    create = AsyncMock(return_value=SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))]))
    monkeypatch.setattr(llm, "_client", lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    assert await llm.chat([{"role": "user", "content": "Question"}]) == "{}"
    assert create.call_args.kwargs["model"] == model
    # both spellings go out, because the server names the switch differently
    # across builds
    extra = create.call_args.kwargs["extra_body"]
    assert extra["chat_template_kwargs"]["enable_thinking"] is False
    assert extra["reasoning_effort"] == "none"


def test_live_piper_does_not_replay_demo_chime(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "media_dir", str(tmp_path))
    monkeypatch.setattr(settings, "piper_voices_dir", str(tmp_path))
    voice = tmp_path / "en_US-lessac-medium.onnx"
    voice.touch()
    demo = tts._synth("en", "Hello")
    monkeypatch.setattr(settings, "ai_mode", "live")

    def synth(cmd, **kwargs):
        assert cmd[:5] == [sys.executable, "-m", "piper", "-m", str(voice)]
        assert cmd[-1] == "Hello"
        (tmp_path / "tts" / cmd[6]).write_bytes(b"test")

    monkeypatch.setattr(tts.subprocess, "run", synth)
    live = tts._synth("en", "Hello")
    assert live and live != demo


def test_history_is_limited_and_typed():
    from pydantic import ValidationError
    from app.routers.public import AskIn

    turn = {"question": "When?", "answer": "At noon."}
    assert AskIn(text="Hi").history == []
    assert len(AskIn(text="Where?", history=[turn] * 4).history) == 4
    with pytest.raises(ValidationError):
        AskIn(text="Where?", history=[turn] * 5)
    with pytest.raises(ValidationError):
        AskIn(text="Where?", history=[dict(turn, answer="a" * 1601)])


@pytest.mark.asyncio
async def test_history_resolves_followups_but_is_not_evidence(monkeypatch):
    from app.modules import ask
    import json

    history = [{"question": "Where can I charge my phone?", "answer": "The town hall."}]
    queries = []
    def lookup(query, k=4):
        queries.append(query)
        return []

    monkeypatch.setattr(ask, "retrieve", lookup)
    prompt = AsyncMock(return_value=ask.AskOut(answer="Invented", used_sources=["notice:999"], confidence=1))
    monkeypatch.setattr(ask.llm, "run_prompt", prompt)
    out = await ask.answer_question("What time?", "en", history=history)
    assert history[0]["question"] in queries[1]
    assert json.loads(prompt.call_args.args[1]["history"]) == history
    assert out["suggest_action"] == "ask_staff"
    assert out["sources"] == []
    await ask.answer_question("What time?", "en")
    assert json.loads(prompt.call_args.args[1]["history"]) == []
