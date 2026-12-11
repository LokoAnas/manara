"""English JSON knowledge base + SIMULATED incidents."""
import asyncio
import json

from app.config import settings
from app.kb import incidents as incidents_mod
from app.kb.incidents import SIMULATED_LABEL
from app.kb.ingest import ingest, load_json_doc
from app.kb.retrieve import invalidate, retrieve
from app.modules.ask import answer_question, label_simulated

KB_DIR = settings.data_path / "kb"
INCIDENTS = settings.data_path / "scenario" / "incidents.json"


def _ingest():
    invalidate()
    return ingest()


def test_every_json_entry_has_a_source_url():
    files = sorted(KB_DIR.glob("*.json"))
    assert files, "no JSON knowledge base files"
    for path in files:
        doc = load_json_doc(path)  # raises on a missing source
        assert doc["lang"] == "en"
        for entry in doc["entries"]:
            assert entry["source"]["url"].startswith("https://")
            assert entry["source"]["name"]


def test_ingest_reads_markdown_and_json():
    assert _ingest() >= 40  # 18 German markdown chunks + the English entries


def test_kb_source_carries_reliability_and_url():
    _ingest()
    kb = [s for s in retrieve("How much drinking water should I store?") if s.type == "kb"]
    assert kb and kb[0].reliability == "verified_guidance"
    assert kb[0].source_url and "bbk.bund.de" in kb[0].source_url


def test_every_incident_file_entry_is_marked_simulated():
    data = json.loads(INCIDENTS.read_text(encoding="utf-8"))
    assert 8 <= len(data["incidents"]) <= 12
    for item in data["incidents"]:
        assert item["label"] == SIMULATED_LABEL
        assert item["is_simulated"] is True
        for key in ("title", "description", "location", "severity", "status", "timestamp"):
            assert item[key], key


def test_incident_sources_are_labelled():
    _ingest()
    hits = [s for s in retrieve("Is Potsdamer Chaussee blocked?") if s.type == "incident"]
    assert hits
    for source in hits:
        assert source.reliability == "simulated_incident"
        assert source.title.startswith(SIMULATED_LABEL)
        assert source.text.startswith(SIMULATED_LABEL)
        assert source.public()["is_simulated"] is True


def test_rumour_checks_never_see_incidents():
    _ingest()
    sources = retrieve("Is Potsdamer Chaussee blocked?", include_incidents=False)
    assert all(s.type != "incident" for s in sources)


def test_api_shape_always_labelled():
    for item in incidents_mod.load_incidents():
        shown = incidents_mod.public(item)
        assert shown["is_simulated"] is True
        assert shown["title"].startswith(f"[{SIMULATED_LABEL}]")


def test_label_guard_prefixes_unlabelled_incident_answers():
    assert label_simulated("Road is blocked.", ["incident:INC-05"]).startswith(SIMULATED_LABEL)
    assert label_simulated("Call 112.", ["kb:7"]) == "Call 112."


def test_ask_incident_answer_starts_with_label():
    _ingest()
    result = asyncio.run(answer_question("Is the water distribution point at Onkel-Tom-Straße open?", "en"))
    assert result["answer"].startswith(SIMULATED_LABEL)
    assert any(s["type"] == "incident" and s["is_simulated"] for s in result["sources"])


def test_ask_guidance_answer_is_not_labelled():
    _ingest()
    result = asyncio.run(answer_question("What is the emergency number for an ambulance?", "en"))
    assert "112" in result["answer"]
    assert SIMULATED_LABEL not in result["answer"]
    assert all(s["type"] != "incident" for s in result["sources"])
