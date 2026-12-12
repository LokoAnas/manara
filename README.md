# Manara — Leuchtfeuer

Offline AI help desk for a Berlin *Katastrophenschutz-Leuchtturm*. During a
blackout the mobile network dies within about 30 minutes. People walk to the
Leuchtturm, join the laptop's open Wi-Fi, and get a website that answers
questions in 8 languages, takes help requests, and signs up volunteers. One
laptop does all of it: hotspot, web server and AI. No internet, no cloud,
no app to install.

Full specification: [`LEUCHTFEUER_PLAN.md`](LEUCHTFEUER_PLAN.md) (WP0–WP13).

## State of the build

WP0-WP13 are built, and the whole PLAN §2 demo runs **live** (`AI_MODE=live`)
against the Lemonade server on the AMD laptop: real answers, real speech
recognition, real cross-lingual retrieval.

| Running live | Still mocked |
|---|---|
| answer wording, need extraction, rumour checks, situation report (Gemma-4) | speech output — Piper voices are not downloaded, so `speak()` returns a chime |
| speech-to-text in 8 languages (Whisper-Large-v3-Turbo) | |
| cross-lingual retrieval and question clustering (Qwen3-Embedding, 1024 dims) | |
| triage, dedupe, address lookup, helper matching, routes | |
| announcement pipeline, number guard, flyer + QR | |
| trending questions, spike alert, battery mode, USB export/import | |
| citizen web app (8 languages, RTL, offline), staff dashboard, Berlin map | |

`AI_MODE=mock` still works everywhere with no server and no models: the same
demo plays end to end with fake-but-correctly-shaped answers.

## Quick start (mock mode, nothing to download but the base libraries)

```bash
cd brain && uv venv --python 3.12 && uv pip install -r requirements.txt && cd ..
cp .env.example .env            # AI_MODE=mock is the default here
brain/.venv/bin/python -m app.kb.ingest data/kb   # run from the brain/ directory
scripts/run_brain.sh
```

```bash
cd web && npm install && npm run dev
```

- Citizen app: <http://localhost:5173/>
- Staff dashboard: <http://localhost:5173/#/staff> — PIN `4711`
- Captive-portal landing: <http://localhost:5173/#/welcome>

Seed the demo world:

```bash
curl -X POST localhost:8081/api/demo/reset -H 'X-Staff-Pin: 4711'
curl -X POST localhost:8081/api/demo/seed  -H 'X-Staff-Pin: 4711'
```

> **Port note:** `.env.example` uses the contract port **8080**. The local
> `.env` uses **8081** because another service already listens on 8080 on this
> machine. On the venue laptop the Brain itself serves the phones on 8080 —
> it mounts the built `web/dist`, so `npm run dev` is for development only.

## Checks

```bash
brain/.venv/bin/python scripts/check_env.py        # ffmpeg, Lemonade, voices, DB
cd brain && .venv/bin/python -m pytest tests -q    # 77 unit tests
brain/.venv/bin/python scripts/smoke_test.py       # the whole PLAN §2 demo
brain/.venv/bin/python scripts/eval_retrieval.py   # 25-question retrieval eval
brain/.venv/bin/python scripts/kb_demo.py          # English KB + SIMULATED incidents, 12 sample questions
```

`smoke_test.py` walks the demo story: ask in German and Arabic, the no-info
fallback, the emergency card, Mrs. Weber's case, duplicate detection, helper
sign-up, matching, confirmation, the 8-language announcement with the number
guard, the flyer, the rumour wave, the situation report, battery saver mode,
and the USB bundle import including duplicates and the Tom conflict.

## Talk on the resident home page

Choose a language and tap **Start conversation** on the home page.
The browser requests the microphone once. Speak, then pause for about 1.2 seconds.
No additional tap is needed. Each utterance lasts at most 30 seconds. The browser
submits the transcript automatically and reads the validated answer aloud.
Speak over the answer or tap Interrupt to take the next turn. Use headphones
if the device picks up its own speaker.

During speech the browser sends a first audio preview after about 0.6 seconds,
then refreshes it roughly every 0.8 seconds as recognition allows. Draft words
can change. Only the final transcript goes to the question service. Set
`STT_PREVIEW_MODEL` to a faster installed multilingual recognizer if needed.
By default the preview shares the final Whisper model. Mock mode skips drafts. It keeps the latest exchange and a brief preview
of the previous one on screen until the conversation ends.

The last four exchanges are sent with each follow-up to resolve references.
Earlier turns are never evidence. The server retrieves current sources and
keeps the existing emergency and citation checks. Ending the conversation
clears the browser's turn history. The existing question log is unchanged.
End conversation, Escape, hiding the page, navigating away or one minute
of idle listening releases the microphone.

Continuous mode needs localhost or HTTPS and AudioWorklet. On plain HTTP
the home screen offers an audio file. **Ask a question** retains editable
dictation, file input and typing. To run the microphone timing tests, use
`node --test web/tests/turn-capture.test.mjs` from the repository root.

Mock mode returns a sample transcript and a chime. For real speech, run
Lemonade and install FFmpeg on the host. Existing installations should set
these entries in the local `.env` file before rebuilding the index.
The shared text model applies to all prompts on the selected power profile.

```dotenv
AI_MODE=live
LEMONADE_BASE_URL=http://192.168.51.233:13305/api/v1
LLM_MODEL_PERFORMANCE=Gemma-4-E2B-it-GGUF
LLM_MODEL_SAVER=Qwen3-1.7B-GGUF
STT_MODEL=Whisper-Large-v3-Turbo
EMBED_BACKEND=server
EMBED_SERVER_MODEL=Qwen3-Embedding-0.6B-GGUF
EMBED_SERVER_DIM=1024
PIPER_VOICES_DIR=./data/voices
```

## Going live (from the repository root)

```bash
brew install ffmpeg             # needed for speech-to-text
# .env: AI_MODE=live, EMBED_BACKEND=server
cd brain && .venv/bin/python -m app.kb.ingest ../data/kb    # re-embed, 1024 dims
scripts/run_brain.sh
```

Nothing has to be installed on the brain machine for this: chat, transcription
and embeddings all run on the laptop. `scripts/download_models.sh` is only for
the `live` backend, which puts `sentence-transformers` (~2 GB of PyTorch) and
Piper voices on this box as well.

The knowledge base **must** be re-ingested after any backend change: hash
vectors are 256 dims, the server's are 1024, and the scores live on different
scales — `KB_MIN_SCORE_*` and `CLUSTER_JOIN_*` follow the backend. The server
cut-offs (0.33 / 0.60) were measured against `data/kb`: off-topic questions
peak at 0.32, real hits start at 0.35, and the same question in German, English
and Arabic scores 0.64-0.83 against itself.

## Lemonade server (AMD laptop)

The laptop at `192.168.51.233` serves an OpenAI-compatible API on port 13305.
It only listens on the LAN after:

```bash
lemonade-server config set host=0.0.0.0 max_loaded_models=2 auto_evict=true
```

`max_loaded_models` counts per model type, so an LLM and Whisper do not evict
each other. Smoke test it from any box on the venue network:

```bash
curl -s -m 60 -H "Authorization: Bearer $LEMONADE_API_KEY" -H 'Content-Type: application/json' -d '{"model":"Gemma-4-E2B-it-GGUF","messages":[{"role":"user","content":"Reply with JSON only: {\"ok\": true}"}],"max_tokens":200,"reasoning_effort":"none"}' http://192.168.51.233:13305/api/v1/chat/completions
```

Three things that bite:

* **Hidden thinking eats the budget.** Gemma-4 and Qwen3.5 otherwise return
  `finish_reason: "length"` with `content: ""` and the whole answer in
  `reasoning_content`, so every JSON parse fails. `brain/app/ai/llm.py` sends
  `reasoning_effort: "none"` plus `chat_template_kwargs.enable_thinking: false`
  on every call and reads `reasoning_content` as a fallback.
* **`/embeddings` returns 501 for a model labelled `chat`.** Lemonade decides
  from the model's labels whether to start llama-server in embedding mode, and
  it reserves `--embeddings`: putting it in `llamacpp.args` is rejected and
  blocks *every* llamacpp load, chat included. Pull a model that carries the
  `embeddings` label instead — `lemonade-server pull Qwen3-Embedding-0.6B-GGUF`
  — and leave `llamacpp.args` empty.
* **The link is slow.** ~120 ms RTT with 150 ms spikes on venue Wi-Fi, worse as
  the room fills, hence `LLM_TIMEOUT_S=90`.

Check `/api/health` for `ai_mode=live`, the embedding backend and the model in use.

## Repository map

```
brain/app/      FastAPI service
  ai/           llm, mock, stt, tts, embed, prompts/, keywords.json
  kb/           ingest + retrieval
  modules/      ask, needs, helpers, matching, announce, radar, report,
                power, sync, demo
  routers/      public, staff, sync, demo, ws
web/src/        Vite + React + TS + Tailwind (one build, two apps)
  citizen/      resident screens      staff/   control room
  lib/          api, i18n, ws, recorder, offline queue
pi/             unused: the Raspberry Pi variant of the plan, kept for reference
data/kb/        knowledge base (German, written from public guidance)
data/scenario/  streets, notices, needs, helpers, question wave, .lfb bundle
scripts/        run, check, download models, smoke test, eval, power measurement
```

## Design

The interface uses the vernacular of German civil-protection signage rather
than a dashboard template: flat signal colours that carry meaning (Leitstelle
blue = help others, beacon amber = ask and service, alarm red = critical),
hard 3px rules instead of shadows, full-bleed bands with a function-coloured
stripe, and notices drawn as the paper *Aushang* they replace. One piece of
motion exists: the beam across the top edge, which means the network is alive
and stops when the Brain is unreachable. No webfonts — the box has no
internet, so the system stack *is* the typeface, with tabular numerals for
every figure on the dashboard.

## Honest limits

- **The hash embedder is not cross-lingual.** It is the mock-mode fallback
  only: an Arabic question will not retrieve a German knowledge-base chunk, and
  active notices are always included as sources, so the demo still answers
  correctly. Live runs use Qwen3-Embedding, which is cross-lingual (the same
  question in German, English and Arabic scores 0.64-0.83 against itself).
- **Speech output is still a chime.** The Piper voices in Appendix C are not
  downloaded, so `data/voices/` is empty and `speak()` falls back to the demo
  tone in live mode too. The play buttons, audio polling and "play all" are
  wired and work; dropping the `.onnx` voices in place is the whole fix.
- **Translations in `web/src/i18n/`** for ar, tr, uk, ru, pl are drafts
  (`"_checked": false` in each file). Have a speaker read at least the home,
  ask and need screens before the demo.
- **`data/scenario/streets.csv`** has real Zehlendorf street names but
  approximate coordinates and invented house numbers.
- **All scenario content is fictional** — notices, cases, helpers, the Steglitz
  bundle. Seeded rows are marked `simuliert` in the dashboard.
- **`pi/` is unused and untested** — the laptop serves the Wi-Fi and the site
  directly for the hackathon; the folder is kept for the Pi variant of the plan.
- **Battery runtimes are estimates** until `scripts/measure_power.md` is run;
  the UI labels them *Schätzung* until `RUNTIME_MEASURED_ON` is set.

## Contract changes

Additions to PLAN §4. Nothing was removed or renamed.

| Addition | Why |
|---|---|
| `.env`: `EMBED_BACKEND`, `KB_MIN_SCORE_HASH/LIVE`, `CLUSTER_JOIN_HASH/LIVE` | the hash backend has a different similarity distribution than e5, so the thresholds must be per-backend |
| `.env`: `LEUCHTTURM_LAT/LON`, `RUNTIME_MEASURED_ON` | route origin and map anchor; honest labelling of runtime figures |
| `questions.audio_path` column | cache the answer's TTS url (§4.4 polls `/api/ask/{id}/audio`) |
| `GET /api/streets` | street autocomplete in the need form |
| `GET /api/staff/tasks`, `POST /api/staff/tasks/{id}/status` | dashboard needs to list and correct tasks |
| `POST /api/staff/rumors/{id}/status` | acknowledge or dismiss a rumour without publishing |
| `POST /api/staff/power/override` | staff force a power mode (WP8 asks for it, §4.4 had no route) |
| `GET /api/staff/announcements`, `GET /api/staff/sync/history` | lists for the dashboard |
| `POST /api/demo/bundle` | regenerate the Steglitz `.lfb` from the dashboard |
| `data/kb/*.json` (English KB) | ingest reads JSON next to markdown; every entry has a source name + URL (BBK, Berlin.de, DRK) |
| `data/scenario/incidents.json`, `GET /api/incidents` | 10 fictional incidents, always labelled `SIMULATED – NOT A REAL INCIDENT`; matched into Ask answers, never into rumour checks |
| Ask `sources[]`: `reliability`, `source_name`, `source_url`, `is_simulated` | residents see where guidance comes from and which items are simulated |
| `.env`: `INCIDENT_MIN_SCORE_HASH/LIVE` | incidents need a closer match than KB text |
| flyer takes `?pin=` | it opens in a new browser tab, which cannot send a header |
