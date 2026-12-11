# LEUCHTFEUER — Implementation Plan

> Offline AI hub for a Berlin *Katastrophenschutz-Leuchtturm*. One laptop runs the AI, a Raspberry Pi provides the Wi-Fi and the website, and residents' phones need no internet and no app.
>
> Built for: LOCAL HACK — Copernicus Berlin × AMD, 11 Dec 2026 (hacking 12:00–17:00).

---

## 0. How to use this file

This file is the **single source of truth**. It is split into **Work Packages (WP0–WP13)**. Each WP can be given to Claude (or a teammate) on its own.

**Prompt template for Claude (copy, change the WP number):**

```
Read PLAN.md. Follow §3 (Architecture), §4 (Shared contracts) and §5 (Conventions) strictly.
Implement ONLY Work Package WP<N>. Only create/modify the files listed under "Files" for WP<N>
(you may add one line to register a router in brain/app/main.py).
Do not change the database schema, API shapes or event names from §4 — if something is missing,
add it in the smallest way and list it at the end under "Contract changes".
When done: list what you built, how to run it, and how to check every acceptance criterion.
```

**Build order:** WP0 must exist first (about 30 min). Then WPs can run in parallel. Dependencies are listed in each WP.

**Priority tags:**
- **P0** = demo dies without it
- **P1** = the "wow"
- **P2** = stretch; fake it or put it on a slide

| WP | Name | Priority | Suggested owner |
|---|---|---|---|
| WP0 | Foundation (repo, config, DB, event bus, AI client, mock mode) | P0 | A |
| WP1 | Knowledge base + retrieval | P0 | A |
| WP2 | Module 1 — Ask | P0 | A |
| WP3 | Module 2 — Report a need + triage | P0 | B |
| WP4 | Module 3 — Helpers, matching, routes | P1 | B |
| WP5 | Module 4 — Announcement studio (translate, Leichte Sprache, audio, flyer) | P0 | B |
| WP6 | Module 5 — Question radar + rumour check | P1 | A |
| WP7 | Module 6 — Staff dashboard + situation report | P0 | C |
| WP8 | Module 7 — Battery mode | P2 | B |
| WP9 | Module 8 — Node sync (USB file; QR stretch) | P2 | B |
| WP10 | Citizen web app (phones) | P0 | C |
| WP11 | Raspberry Pi network box + captive portal | P0 | D |
| WP12 | Demo scenario, seed data, demo controller | P0 | D |
| WP13 | QA, fallbacks, pitch kit | P0 | D |

---

## 1. Product in one paragraph

During a blackout, mobile networks die within about 30 minutes. People walk to the Leuchtturm (district emergency centre). There, a Raspberry Pi broadcasts the open Wi-Fi network **"LEUCHTFEUER-HILFE"**. Phones that join see the Leuchtfeuer website. Residents can:
- ask questions by voice or text in their own language,
- report needs for themselves or neighbours,
- sign up as helpers.

The laptop's local AI answers only from official notices and guides. It turns messy reports into prioritised cases and matches helpers to needs. It translates one German announcement into 7 languages plus audio and a flyer. It notices trending questions and rumours, and writes a one-click situation report for the fire brigade. No internet, no cloud. Sensitive data never leaves the laptop.

**Golden rules:**
1. **The AI never invents facts.** Answers come only from loaded sources and are shown with the source. If nothing matches → "Please ask the staff at the counter."
2. **Code computes, the AI phrases.** Counts, triage priority, matching scores and stats come from deterministic code. The LLM only extracts, translates and writes text.
3. **The demo never dies.** Every AI call has a mock/fallback path (`AI_MODE=mock`).

---

## 2. Demo story (the acceptance test for the whole system)

Scenario: **Sunday 4 January, 19:00, Leuchtturm Rathaus Zehlendorf, laptop on battery.**

1. Amira (phone, Arabic UI) asks by voice: "Is tap water safe?" → Arabic answer + source "Notice #3" + audio.
2. Jonas reports: "Mrs. Weber, Goethestr. 12, 4th floor, oxygen machine, battery almost empty, lives alone" → dashboard shows 🔴 CRITICAL.
3. Olena signs up: "Nurse, Ukrainian + German, car, free until midnight" → match proposed: Olena → Mrs. Weber, with a route.
4. Coordinator types "Warm meals from 20:00, bring a cup" → 7 language versions + Leichte Sprache + audio playing + printable flyer.
5. A rumour wave ("generators sent to Ukraine?", mixed languages) → rumour alert + official notice #4 that contradicts it + draft correction.
6. "Situation report" button → 5-line report, printable.
7. Battery panel: on battery → saver model active, runtime estimate.
8. USB import from "Steglitz" node → 31 needs, 12 helpers, 2 duplicates found, 1 conflict.
9. **Internet unplugged on stage — everything keeps working.**

---

## 3. Architecture

### 3.1 Physical setup

```
                 open Wi-Fi "LEUCHTFEUER-HILFE" (10.42.0.0/24)
 📱 📱 📱  ─────────────────────────────────────────────▶  🍓 Raspberry Pi 4 (+ Alfa USB Wi-Fi)
 phones                                                     10.42.0.1
                                                            - Wi-Fi access point (NetworkManager)
                                                            - DNS catch-all → 10.42.0.1 (dnsmasq)
                                                            - nginx: serves the web app (static)
                                                              + captive-portal probes
                                                              + reverse proxy /api /ws /media → laptop
                                                              + degraded mode if laptop is down
                                                                    │
                                                  Ethernet cable    │  10.43.0.0/24
                                                  (or Wi-Fi client, │  fallback: see WP11)
                                                                    ▼
                                                         💻 Laptop "Brain"  10.43.0.2
                                                            - FastAPI backend  :8080
                                                            - SQLite
                                                            - Lemonade Server  (LLM, STT)  :13305*
                                                            - Piper TTS (CPU, all languages)
                                                            - multilingual embeddings (CPU)
```
*\* Verify the Lemonade port with `lemonade status` or the docs. Recent docs say 13305; older versions used 8000. That's why the Brain uses 8080.*

**Plan B, no Pi (if WP11 fails):** phone hotspot with mobile data OFF. The laptop and phones join it, and phones open `http://<laptop-ip>:8080`. The Brain also serves the built web app, so nothing else changes.

### 3.2 Software components

| Component | Runs on | Tech |
|---|---|---|
| **Brain API** | laptop | Python 3.11+, FastAPI, Uvicorn, SQLite (sqlite3 or SQLModel), Pydantic v2, httpx/openai SDK |
| **AI layer** | laptop | Lemonade (OpenAI-compatible) for LLM + Whisper STT; `sentence-transformers` `intfloat/multilingual-e5-small` for embeddings (CPU); `piper-tts` for speech in all languages; `ffmpeg` for audio conversion |
| **Web app** (citizen + staff) | built on laptop, served by Pi (and by Brain as fallback) | Vite + React + TypeScript + Tailwind. **Everything bundled, no CDNs, no Google fonts** (offline!) |
| **Network box** | Pi | Raspberry Pi OS Bookworm, NetworkManager (AP, shared mode), dnsmasq (via NM), nginx |
| **Realtime** | laptop → browsers | WebSocket `/ws/staff`, `/ws/public` |

### 3.3 Data flow, Ask example

```
phone ──POST /api/audio (webm/m4a)──▶ Pi nginx ──▶ Brain: ffmpeg → wav 16k → Lemonade Whisper → transcript
phone ──POST /api/ask {text, lang}──▶ Brain: embed(query) → top-k KB chunks + active notices
                                      → LLM (answer JSON with source ids) → validate → store question
                                      → background: canonicalize + embed + cluster (rumour radar)
                                      → background: Piper TTS → /media/tts/<hash>.wav
phone ◀── {answer, sources[], audio_url (may be null → poll)}
staff dashboard ◀── WS event question.created / cluster.updated / rumor.detected
```

### 3.4 Model plan (verify names on the day with `lemonade list`)

| Role | Planned | **As built on the venue laptop** | Notes |
|---|---|---|---|
| LLM "performance" | `Gemma-4-E2B-it-GGUF` (listed in AMD's Lemonade getting-started guide) | `Gemma-4-E2B-it-GGUF` | multilingual quality matters most |
| LLM "saver" (battery) | smaller GGUF (e.g. Qwen3 1.7B/0.6B GGUF) | `Qwen3-1.7B-GGUF` | switched by WP8 |
| STT | Lemonade Whisper model (e.g. `Whisper-Large-v3-Turbo` — **verify name**) | `Whisper-Large-v3-Turbo` | multilingual |
| Embeddings | `intfloat/multilingual-e5-small` via sentence-transformers (CPU) | `Qwen3-Embedding-0.6B-GGUF` over Lemonade's `/v1/embeddings`, 1024 dims | see Appendix F.2: nothing to install on the brain machine |
| TTS | Piper voices (see Appendix C) | Piper, voices not downloaded yet — falls back to the demo chime | Kokoro doesn't cover our languages |

`Qwen3.5-4B-GGUF` is also on the laptop and is a drop-in for the performance
slot. **All models and voices must be downloaded while online, before the
demo.**

---

## 4. Shared contracts (do not change without telling the team)

### 4.1 Config — `.env` (copy from `.env.example`)

```ini
NODE_ID=zehlendorf-rathaus
NODE_NAME=Leuchtturm Rathaus Zehlendorf
BRAIN_HOST=0.0.0.0
BRAIN_PORT=8080
PUBLIC_BASE_URL=http://10.42.0.1          # what phones see (Pi). Plan B: http://<laptop-ip>:8080
STAFF_PIN=4711
DB_PATH=./data/leuchtfeuer.db
MEDIA_DIR=./data/media

AI_MODE=live                               # live | mock
LEMONADE_BASE_URL=http://localhost:13305/api/v1
LEMONADE_API_KEY=lemonade
LLM_MODEL_PERFORMANCE=Gemma-4-E2B-it-GGUF
LLM_MODEL_SAVER=Gemma-4-E2B-it-GGUF        # AMD laptop: Qwen3-4B-Hybrid
STT_MODEL=Whisper-Large-v3-Turbo           # verify with `lemonade list`
EMBED_MODEL=intfloat/multilingual-e5-small
PIPER_VOICES_DIR=./data/voices
LLM_TIMEOUT_S=60
LLM_MAX_CONCURRENCY=2                      # small laptops: keep 1–2

LANGS=de,de-LS,en,ar,tr,uk,ru,pl           # de-LS = Leichte Sprache
POWER_SIMULATE=0                           # 1 = demo slider instead of real battery
POWER_SAVER_THRESHOLD=50                   # % battery when unplugged → saver model
RUNTIME_PERF_MIN=170                       # measured runtime estimates (fill in after measuring!)
RUNTIME_SAVER_MIN=380
SYNC_HMAC_KEY=change-me-district-key
```

### 4.2 Languages

| code | name (native) | dir | Piper voice key |
|---|---|---|---|
| `de` | Deutsch | ltr | `de` |
| `de-LS` | Leichte Sprache | ltr | `de` |
| `en` | English | ltr | `en` |
| `ar` | العربية | **rtl** | `ar` |
| `tr` | Türkçe | ltr | `tr` |
| `uk` | Українська | ltr | `uk` |
| `ru` | Русский | ltr | `ru` |
| `pl` | Polski | ltr | `pl` |

### 4.3 Database schema — `brain/app/schema.sql`

```sql
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS notices (
  id INTEGER PRIMARY KEY,
  number INTEGER NOT NULL,                 -- shown as "Notice #3"
  kind TEXT NOT NULL CHECK(kind IN ('info','warning','service','correction')),
  text_de TEXT NOT NULL,
  created_at TEXT NOT NULL,                -- ISO 8601
  is_active INTEGER NOT NULL DEFAULT 1,
  origin_node TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notice_translations (
  notice_id INTEGER NOT NULL, lang TEXT NOT NULL,
  text TEXT NOT NULL, audio_path TEXT,
  PRIMARY KEY (notice_id, lang)
);
CREATE TABLE IF NOT EXISTS kb_chunks (
  id INTEGER PRIMARY KEY,
  doc_id TEXT NOT NULL, doc_title TEXT NOT NULL, section TEXT,
  text TEXT NOT NULL, lang TEXT NOT NULL DEFAULT 'de',
  embedding BLOB                            -- float32 numpy bytes, normalized
);
CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY,
  created_at TEXT NOT NULL, lang TEXT NOT NULL,
  text_original TEXT NOT NULL,
  canonical_de TEXT, topic TEXT, intent TEXT,   -- filled by background job
  embedding BLOB, cluster_id INTEGER,
  answer TEXT, sources TEXT,                     -- JSON array of source ids
  confidence REAL, is_simulated INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS clusters (
  id INTEGER PRIMARY KEY,
  label_de TEXT NOT NULL, topic TEXT,
  centroid BLOB NOT NULL, count_total INTEGER NOT NULL DEFAULT 0,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  is_claim INTEGER, verdict TEXT CHECK(verdict IN ('supported','contradicted','unknown') OR verdict IS NULL)
);
CREATE TABLE IF NOT EXISTS rumors (
  id INTEGER PRIMARY KEY,
  cluster_id INTEGER NOT NULL,
  claim_de TEXT NOT NULL,
  verdict TEXT NOT NULL CHECK(verdict IN ('contradicted','unknown')),
  evidence_notice_id INTEGER,
  correction_de TEXT,
  status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','acknowledged','corrected','dismissed')),
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS needs (
  id INTEGER PRIMARY KEY,
  public_code TEXT NOT NULL UNIQUE,         -- "N-0042"
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  source TEXT NOT NULL CHECK(source IN ('citizen','staff','import','demo')),
  reporter_lang TEXT, raw_text TEXT NOT NULL,
  summary_de TEXT NOT NULL,
  category TEXT NOT NULL,                   -- see §4.5
  urgency TEXT NOT NULL CHECK(urgency IN ('critical','high','normal','low')),
  urgency_reason TEXT,
  person_name TEXT, address TEXT, floor TEXT,
  lat REAL, lon REAL,
  lives_alone INTEGER, age INTEGER, person_lang TEXT,
  contact TEXT, consent INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','assigned','in_progress','done','cancelled')),
  dedupe_key TEXT, duplicate_of INTEGER,
  origin_node TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS helpers (
  id INTEGER PRIMARY KEY,
  public_code TEXT NOT NULL UNIQUE,         -- "H-0007"
  created_at TEXT NOT NULL,
  name TEXT NOT NULL, contact TEXT,
  identity_hash TEXT NOT NULL,              -- sha256(normalized phone or name|birthyear)
  raw_skills TEXT, skills TEXT NOT NULL,    -- JSON array of skill enums (§4.5)
  languages TEXT NOT NULL,                  -- JSON array of lang codes
  has_car INTEGER NOT NULL DEFAULT 0,
  available_until TEXT,
  lat REAL, lon REAL,
  status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available','busy','off')),
  consent INTEGER NOT NULL DEFAULT 0,
  origin_node TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY,
  need_id INTEGER NOT NULL, helper_id INTEGER NOT NULL,
  score REAL NOT NULL, reason TEXT, route_order INTEGER,
  status TEXT NOT NULL DEFAULT 'proposed'
    CHECK(status IN ('proposed','confirmed','accepted','done','declined')),
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS announcements (
  id INTEGER PRIMARY KEY, created_at TEXT NOT NULL,
  text_de TEXT NOT NULL, publish_as_notice INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT 'processing' CHECK(status IN ('processing','ready','failed'))
);
CREATE TABLE IF NOT EXISTS announcement_variants (
  announcement_id INTEGER NOT NULL, lang TEXT NOT NULL,
  text TEXT, back_translation_de TEXT, quality REAL,  -- quality = similarity(back_translation, original)
  audio_path TEXT,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','text_ready','audio_ready','failed')),
  PRIMARY KEY (announcement_id, lang)
);
CREATE TABLE IF NOT EXISTS sync_log (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL,
  direction TEXT NOT NULL CHECK(direction IN ('export','import')),
  peer_node TEXT, counts TEXT, conflicts TEXT
);
CREATE TABLE IF NOT EXISTS event_log (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, type TEXT NOT NULL, payload TEXT
);
```

### 4.4 REST API

All JSON. Public endpoints never return other people's personal data. Staff endpoints need the header `X-Staff-Pin: <STAFF_PIN>`. Errors look like `{"error": "code", "message": "..."}`.

**Public**

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/health` | – | `{ok, node_id, node_name, ai_mode, model_in_use, time}` |
| GET | `/api/notices?lang=ar` | – | `{notices:[{id, number, kind, text, created_at, audio_url|null}]}` (falls back to `de` if no translation yet) |
| POST | `/api/audio` | multipart `file` (webm/ogg/m4a/mp4/wav), `lang` | `{audio_id, transcript, lang}` |
| POST | `/api/ask` | `{text, lang}` | `{question_id, answer, sources:[{id, type:'notice'|'kb', title, snippet}], confidence, suggest_action:'none'|'report_need'|'ask_staff'|'emergency', audio_url|null}` |
| GET | `/api/ask/{question_id}/audio` | – | `{audio_url|null}` (poll until set) |
| POST | `/api/needs` | `{text, lang, consent:true, contact?, for_self:bool}` | `{public_code, summary_for_reporter (in lang), urgency_public:'urgent'|'normal', next_steps (in lang)}` |
| POST | `/api/helpers` | `{name, contact?, birth_year?, skills_text, languages:[..], has_car, available_until, street?, consent:true}` | `{public_code, normalized_skills:[..], message (in lang)}` |
| GET | `/api/helpers/{public_code}/tasks` | – | `{tasks:[{task_id, status, need_summary (helper's lang), address, floor, urgency, route_order}]}` |
| POST | `/api/tasks/{task_id}/status` | `{public_code, status:'accepted'|'done'|'declined'}` | `{ok}` |

**Staff** (header `X-Staff-Pin`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/staff/overview` | counts, latest items, power, ai health (one call powers the dashboard) |
| GET | `/api/staff/needs?status=open` | list |
| PATCH | `/api/staff/needs/{id}` | `{urgency?, status?, category?}` (human override always wins) |
| GET | `/api/staff/helpers` | list |
| POST | `/api/staff/match/run` | runs the matcher, creates `proposed` tasks, returns proposals |
| POST | `/api/staff/tasks/{id}/confirm` | proposed → confirmed |
| POST | `/api/staff/notices` | `{text_de, kind}` → creates notice + background translations |
| POST | `/api/staff/announcements` | `{text_de, langs:[..], publish_as_notice}` → `{announcement_id}` |
| GET | `/api/staff/announcements/{id}` | variants with status, text, audio_url, quality |
| GET | `/api/staff/announcements/{id}/flyer` | printable HTML (A4) |
| GET | `/api/staff/questions/radar?minutes=60` | topic counts + top clusters + sparkline buckets |
| GET | `/api/staff/rumors` | list |
| POST | `/api/staff/rumors/{id}/publish` | publishes the correction as an announcement + notice (kind `correction`) |
| POST | `/api/staff/report` | `{lang:'de'}` → `{text, stats}` situation report |
| GET | `/api/staff/power` | `{plugged, percent, mode:'performance'|'saver', model_in_use, runtime_min_performance, runtime_min_saver, source:'measured'|'config'|'simulated'}` |
| POST | `/api/staff/power/simulate` | `{percent, plugged}` (only if POWER_SIMULATE=1) |
| GET | `/api/sync/export` | downloads `<node>-<ts>.lfb` |
| POST | `/api/sync/import` | multipart `.lfb` → `{imported:{needs,helpers,notices}, duplicates:[..], conflicts:[..]}` |
| POST | `/api/demo/reset` · `/api/demo/seed` · `/api/demo/inject/{name}` | demo controller (WP12) |

**Media:** `GET /media/tts/<hash>.wav` (static from `MEDIA_DIR`).

### 4.5 Enums

**Need categories:** `medical_power` (device needs electricity: oxygen, ventilator, home dialysis, power wheelchair) · `medical_urgent` (acute symptoms) · `medication` (e.g. insulin needs a fridge) · `mobility` (can't leave the flat, stairs) · `heat` · `food_water` · `child_care` · `information` · `check_on_person` · `other`

**Helper skills:** `nurse` · `doctor` · `first_aid` · `driver` · `heavy_lifting` · `electrician` · `translator` · `child_care` · `elder_care` · `general`

**Topics (question radar):** `water` · `power_eta` · `heat` · `food` · `medical` · `phone_network` · `transport` · `safety` · `shelter` · `money_compensation` · `other`

### 4.6 WebSocket events

Endpoint `/ws/staff?pin=4711` and `/ws/public`. Message shape: `{"type": "<event>", "ts": "...", "data": {...}}`.

| event | channel | data |
|---|---|---|
| `need.created` / `need.updated` | staff | need object |
| `helper.created` | staff | helper object |
| `task.created` / `task.updated` | staff | task + need_code + helper_code |
| `question.created` | staff | `{id, lang, text_original, topic?}` |
| `cluster.updated` | staff | `{cluster_id, label_de, topic, count_60m}` |
| `rumor.detected` | staff | rumour object |
| `notice.published` | staff + public | `{id, number, kind}` (clients refetch `/api/notices`) |
| `announcement.progress` | staff | `{announcement_id, lang, status}` |
| `power.changed` | staff | power object |
| `sync.imported` | staff | import report |

### 4.7 Brain internal interfaces (module boundaries)

```python
# brain/app/ai/llm.py
async def chat(messages: list[dict], *, model: str | None = None, temperature=0.2, max_tokens=512) -> str
async def chat_json(system: str, user: str, schema: type[BaseModel], *, model=None, retries=1) -> BaseModel
# chat_json: tries response_format json → json.loads → regex-extract first {...} → retry with
#            "Return ONLY valid JSON" → raises AIError. Callers MUST catch AIError and use a fallback.

# brain/app/ai/stt.py
async def transcribe(wav_path: Path, lang: str | None) -> str
# brain/app/ai/tts.py
async def speak(text: str, lang: str) -> str | None        # returns media URL path or None; cached by sha256(lang+text)
# brain/app/ai/embed.py
def embed_query(texts: list[str]) -> np.ndarray             # adds "query: " prefix, normalized float32
def embed_passages(texts: list[str]) -> np.ndarray          # adds "passage: " prefix
# brain/app/events.py
async def publish(type: str, data: dict, channels=("staff",)) -> None
# brain/app/power.py
def current_llm_model() -> str                              # all LLM calls use this unless overridden
```

---

## 5. Conventions

- **Repo layout:**
  ```
  leuchtfeuer/
    PLAN.md  README.md  .env.example
    brain/
      requirements.txt
      app/
        main.py  config.py  db.py  schema.sql  events.py  security.py  geo.py  util.py
        ai/        llm.py  stt.py  tts.py  embed.py  mock.py  prompts/*.md
        kb/        ingest.py  retrieve.py
        modules/   ask.py  needs.py  helpers.py  matching.py  announce.py  radar.py  report.py  power.py  sync.py  demo.py
        routers/   public.py  staff.py  sync.py  demo.py  ws.py
        templates/ flyer.html.j2
      tests/
    web/        (Vite React TS Tailwind)
      src/ main.tsx  App.tsx  lib/{api.ts,ws.ts,i18n.ts,recorder.ts}  i18n/*.json
           citizen/{LanguagePick,Home,Ask,ReportNeed,HelperSignup,HelperTasks,Notices,Info}.tsx
           staff/{Login,Overview,Needs,Helpers,Announce,Radar,Report,Sync,PowerWidget,Map}.tsx
           components/*
    pi/         setup.sh  nginx/leuchtfeuer.conf  nm/leuchtfeuer-dnsmasq.conf  deploy_web.sh  README_PI.md
    data/
      kb/*.md   scenario/{notices.json,needs.json,helpers.json,questions_wave.json,streets.csv,import_steglitz.lfb}
      voices/   media/
    scripts/    download_models.sh  check_env.py  run_brain.sh  measure_power.md
  ```
- Python: type hints, async FastAPI handlers, Pydantic models in each module, all prompts in `ai/prompts/*.md` (never inline long prompts).
- Timestamps: ISO 8601 local time with offset. IDs: integer PK + human `public_code`.
- Every LLM-dependent function has a **deterministic fallback** (template text or rule) and a **mock** in `ai/mock.py` (used when `AI_MODE=mock`).
- Logging: one line per AI call: `model, ms, ok/fallback`. Also show average latency on the dashboard.
- Frontend: no external network requests at all. Tailwind compiled, fonts system stack (`system-ui`, Arabic falls back to the system font), icons inline SVG.
- Keep the citizen bundle small (target < 300 KB gzipped) for old phones.

---

## WP0 — Foundation · P0 · owner A · ~30–45 min

**Goal:** a running skeleton everyone builds on: config, DB, event bus, WebSockets, AI client with mock mode, static serving.

**Depends on:** nothing.

**Files:** `brain/requirements.txt`, `brain/app/{main,config,db,events,security,util}.py`, `brain/app/schema.sql`, `brain/app/ai/{llm,stt,tts,embed,mock}.py`, `brain/app/routers/{public,ws}.py` (health only), `.env.example`, `scripts/{check_env.py,run_brain.sh,download_models.sh}`, `README.md`.

**Spec:**
1. `requirements.txt`: `fastapi uvicorn[standard] pydantic pydantic-settings httpx openai numpy sentence-transformers piper-tts psutil jinja2 qrcode[pil] rapidfuzz python-multipart pytest`.
2. `config.py`: pydantic-settings reading `.env` (§4.1).
3. `db.py`: sqlite3 connection per request (`check_same_thread=False`), `init_db()` runs `schema.sql`, helper `q(sql, params)` / `exec(sql, params)` returning dicts. `next_public_code(prefix, table)`.
4. `events.py`: in-process pub/sub. Keep sets of WebSocket connections for `staff` and `public`, `publish()` broadcasts JSON and also writes `event_log`.
5. `routers/ws.py`: `/ws/staff` (checks `pin` query param) and `/ws/public`. Ping every 20 s.
6. `security.py`: FastAPI dependency `require_staff` checking `X-Staff-Pin`.
7. `ai/llm.py`: OpenAI SDK client with `base_url=LEMONADE_BASE_URL`. Global `asyncio.Semaphore(LLM_MAX_CONCURRENCY)`. Timeout. `chat_json` as in §4.7. If `AI_MODE=mock` → route to `mock.py`.
8. `ai/stt.py`: `ffmpeg -y -i in -ar 16000 -ac 1 out.wav`, then POST to `{LEMONADE_BASE_URL}/audio/transcriptions` (multipart `file`, `model`, optional `language`). Mock returns a fixed sentence per language.
9. `ai/tts.py`: Piper. Map lang → voice file in `PIPER_VOICES_DIR` (Appendix C). Run in a thread (`asyncio.to_thread`). Cache by hash in `MEDIA_DIR/tts/`. Return `/media/tts/<hash>.wav`. If the voice is missing → return None (never crash).
10. `ai/embed.py`: lazy-load sentence-transformers model once; functions per §4.7.
11. `main.py`: app, CORS (allow all; local only), startup `init_db()`, mount `/media` from `MEDIA_DIR`, mount built web app `web/dist` at `/` with SPA fallback (Plan B), include routers.
12. `scripts/check_env.py`: checks ffmpeg on PATH, Lemonade reachable + lists models, each Piper voice file present, embedding model loads, DB writable. Prints a ✅/❌ table.
13. `scripts/download_models.sh`: `lemonade pull <models>`, download Piper voices (Appendix C), warm up the embedding model.

**Acceptance:**
- `uvicorn app.main:app --port 8080` starts; `GET /api/health` → ok.
- With `AI_MODE=mock`, `chat_json` returns schema-valid mock objects for every prompt type.
- `check_env.py` prints the table without crashing even if Lemonade is down.
- A test WebSocket client receives a `publish("test", {...})` event.

---

## WP1 — Knowledge base + retrieval · P0 · owner A · ~45 min

**Goal:** answer questions only from official content: KB documents plus live notices.

**Depends on:** WP0.

**Files:** `brain/app/kb/{ingest,retrieve}.py`, `data/kb/*.md`.

**Spec:**
1. `data/kb/` content (German, short, factual, **written by us from public guidance**, cite the original in each file header):
   - `stromausfall_verhalten.md` — what to do in a power outage (fridge/food, candles/fire safety, carbon monoxide from gas heaters/grills indoors, keeping warm, water storage, phone battery saving).
   - `erste_hilfe_basis.md` — when to alert staff immediately, recovery position, hypothermia signs. **No medication dosing.**
   - `leuchtturm_info.md` — what a Katastrophenschutz-Leuchtturm offers (information, emergency calls, warmth/charging where available) and how to report needs.
   - `notfallnummern.md` — 112/110, what to do if phones don't work (go to the Leuchtturm, a neighbour, police patrol).
   - Each file: `# Title`, `> Quelle: ...`, then `## Sections` of 3–8 sentences.
2. `ingest.py`: split by `##` heading (max ~800 chars, overlap 1 sentence), `embed_passages`, store in `kb_chunks`. CLI: `python -m app.kb.ingest data/kb` (idempotent: wipe + reinsert).
3. `retrieve.py`: `retrieve(query: str, k=4) -> list[Source]`:
   - KB: cosine similarity on the normalized embeddings (numpy matmul over all chunks in memory, cached, refreshed on ingest).
   - Notices: **always** include all active notices (newest first, max 6) as sources of `type='notice'`, title `Notice #N`. Notices outrank KB if relevant.
   - Return `Source{id:'kb:<id>'|'notice:<id>', type, title, text, score}`.
4. Score threshold: KB results under 0.78 are dropped (tune with the eval set in WP13).

**Acceptance:**
- Ingest of 4 files produces ≥ 15 chunks.
- An Arabic query about water returns the water notice and the water KB chunk in the top 3 (cross-lingual).
- Retrieval < 200 ms after warm-up.

---

## WP2 — Module 1: Ask · P0 · owner A · ~60 min

**Goal:** a resident asks by voice or text in any supported language and gets a short, sourced answer in the same language, plus audio.

**Depends on:** WP0, WP1.

**Files:** `brain/app/modules/ask.py`, `brain/app/ai/prompts/{ask_answer,emergency_check}.md`, routes in `routers/public.py` (`/api/audio`, `/api/ask`, `/api/ask/{id}/audio`).

**Flow:**
1. **Emergency pre-check (deterministic, < 5 ms):** a keyword list per language (Appendix D), e.g. "keine Luft", "bewusstlos", "Brustschmerz", "can't breathe", "unconscious", the Arabic/Turkish/Ukrainian/Russian/Polish equivalents. On a hit → `suggest_action='emergency'`, answer = the fixed emergency text from i18n ("Tell the staff at the counter NOW. If any phone works: call 112."). Still store the question. **Skip the LLM.**
2. `sources = retrieve(text)`.
3. LLM `chat_json(ask_answer)` with numbered sources → `AskOut{answer, used_sources:[ids], confidence:0..1, suggest_action}`.
4. **Validation:** if `used_sources` is empty, or any id isn't in the given sources, or `confidence < 0.5` → fallback text (i18n `ask.no_info`: "I have no confirmed information about this. Please ask the staff at the counter.") with `suggest_action='ask_staff'`.
5. Store the question (`questions` row). Publish `question.created`. Start background tasks: radar pipeline (WP6 hook `radar.process_question(id)` — no-op if WP6 isn't present) and TTS.
6. Respond immediately. `audio_url` is null if TTS is not done; the client polls `/api/ask/{id}/audio` every 1.5 s, at most 10 times.

**Prompt `ask_answer.md` (summary — full text in Appendix A.1):** answer ONLY from the sources; write in `{lang}`; max 4 short sentences; first sentence = what to do now; never give medication doses or medical diagnoses; if the sources don't answer it → `used_sources: []`; output JSON only.

**Acceptance:**
- Text question "Ist das Leitungswasser trinkbar?" → German answer citing the notice, < 8 s on the demo laptop.
- The same question in Arabic → Arabic answer, same source.
- A question outside the sources ("Wann spielt Hertha?") → the no-info fallback.
- "Mein Vater bekommt keine Luft" → emergency card without an LLM call.
- An audio upload from a phone (webm and m4a) → correct transcript.

---

## WP3 — Module 2: Report a need + triage · P0 · owner B · ~60 min

**Goal:** turn free text or voice into a structured, prioritised case, deduplicated and placed on a map.

**Depends on:** WP0. (Geo uses `data/scenario/streets.csv` from WP12; create a 5-row stub if WP12 isn't done.)

**Files:** `brain/app/modules/needs.py`, `brain/app/geo.py`, `brain/app/ai/prompts/extract_need.md`, routes `/api/needs` (public) + staff needs routes.

**Flow:**
1. LLM `chat_json(extract_need)` → `NeedExtract{person_name?, address?, floor?, lives_alone?, age?, person_lang?, category (enum), symptoms_or_device?, summary_de (≤ 140 chars), urgency_suggestion}`.
2. **Deterministic triage `triage(extract) -> (urgency, reason)`.** Rules are evaluated top-down and the highest wins:

   | Rule | Urgency |
   |---|---|
   | category `medical_power` or `medical_urgent` | critical |
   | category `medication` with "insulin" / "Kühl" / "fridge" keywords | high |
   | `lives_alone` and (age ≥ 75 or category `mobility`/`heat`) | high |
   | category `heat` with infant/baby keywords | high |
   | category `check_on_person` | normal |
   | `food_water`, `information`, `child_care` | normal |
   | else | low |

   `urgency_reason` is a human-readable German string listing the rules that fired, e.g. "Gerät braucht Strom · lebt allein".
   **The LLM's `urgency_suggestion` can only raise `low` → `normal`, never set critical.** Code decides critical.
3. **Geo:** `geo.locate(address) -> (lat, lon, matched_street)` using `rapidfuzz` against `streets.csv` (`street,house_from,house_to,lat,lon`). No match → null (still accepted; staff can fix it).
4. **Dedupe:** `dedupe_key = normalize(street)+house+category`. If an open need with the same key exists from the last 48 h → set `duplicate_of`, don't create a new task, and tell the reporter "already known, help is organised".
5. Store, `need.created` event. Reply to the reporter in their language: public code, "urgent/normal", next steps (template from i18n, not LLM).
6. **Fallback if the LLM fails:** category = keyword classifier (Appendix D), summary = first 140 chars, urgency from rules.

**Acceptance:**
- The Mrs. Weber text → `medical_power`, critical, reason "Gerät braucht Strom · lebt allein", geolocated.
- Submitting it twice → second is marked duplicate.
- A staff PATCH of urgency overrides and emits `need.updated`.
- Unit tests for `triage()` cover every rule.

---

## WP4 — Module 3: Helpers, matching, routes · P1 · owner B · ~60 min

**Goal:** volunteers sign up; the system proposes the best helper for each open need; staff confirm; helpers see their tasks on their phone.

**Depends on:** WP0, WP3.

**Files:** `brain/app/modules/{helpers,matching}.py`, `brain/app/ai/prompts/normalize_skills.md`, routes `/api/helpers*`, `/api/tasks/*`, `/api/staff/match/*`, `/api/staff/tasks/*`.

**Spec:**
1. **Sign-up:** LLM maps `skills_text` → skills enum list (fallback: keyword map). `identity_hash = sha256(normalized phone)`, else `sha256(lower(name)+'|'+birth_year)`. Street → geo.
2. **Required skills per category:**

   | category | preferred skills | car helps |
   |---|---|---|
   | medical_power | nurse, doctor, electrician | yes (bring a battery pack) |
   | medical_urgent | doctor, nurse, first_aid | – |
   | medication | nurse, driver | yes |
   | mobility | heavy_lifting, elder_care | – |
   | heat | general, elder_care | yes |
   | food_water | general, driver | yes |
   | child_care | child_care | – |
   | information / check_on_person | general, translator | – |

3. **Score (0–100):** `40·skill_fit + 20·lang_match + 20·distance_score + 10·car_bonus + 10·availability − 15·active_tasks`
   - `skill_fit` = 1 if any preferred skill, 0.5 if `general`, else 0
   - `lang_match` = 1 if `need.person_lang` is in the helper's languages (or unknown)
   - `distance_score` = max(0, 1 − km/2.0) (haversine; unknown → 0.5)
   - `availability` = 1 if `available_until` > now + 45 min
4. **Matcher:** sort open needs by (urgency, created_at). Greedily take the best helper with score ≥ 50 that has fewer than 3 active tasks. Create `proposed` tasks with `reason` (German, generated from score parts, not LLM: "Pflegekraft · spricht Ukrainisch · 600 m · hat Auto").
5. **Route:** for each helper with more than one task, order them nearest-neighbour starting from the Leuchtturm coordinates (config or the first streets.csv row) → `route_order`.
6. **Helper phone view:** `/api/helpers/{code}/tasks` gives the need summary **translated into the helper's first language** (LLM translate with cache; fallback German), address, floor and urgency. Buttons: accept / done / can't.
7. **Double-booking:** a helper with the same `identity_hash` registered twice → merge (keep the first, update availability). Conflicts across nodes are handled in WP9.

**Acceptance:**
- Seed data + the Olena sign-up → Olena is proposed for Mrs. Weber with a reason string containing skill, language and distance.
- Confirm → task `confirmed`, helper status `busy`, need `assigned`, events emitted.
- The helper's phone shows the task in Ukrainian.
- Unit tests for score and matcher ordering.

---

## WP5 — Module 4: Announcement studio · P0 · owner B · ~75 min

**Goal:** one German text in → 7 languages + Leichte Sprache + audio + printable flyer + optional publication as a notice.

**Depends on:** WP0 (WP2's TTS helper).

**Files:** `brain/app/modules/announce.py`, `brain/app/ai/prompts/{translate,leichte_sprache,back_translate}.md`, `brain/app/templates/flyer.html.j2`, staff routes `/api/staff/announcements*`, `/api/staff/notices`.

**Spec:**
1. POST creates the `announcements` row plus a `pending` variant per lang. Return the id immediately. Processing runs in the background.
2. Per language (concurrency = `LLM_MAX_CONCURRENCY`, order: `de-LS, en, ar, tr, uk, ru, pl`; `de` = original):
   - `translate.md` (or `leichte_sprache.md` for `de-LS`) → `{text}`. Keep numbers, times and addresses **exactly**.
   - **Number guard (deterministic):** every digit sequence in the original must appear in the translation; else retry once; then mark `quality=0` and show a ⚠️.
   - **Back-translation check (P1):** translate back to German, `quality = cosine(embed(original), embed(back))`. Show back-translations on the dashboard so a German-only staff member can verify meaning. < 0.85 → ⚠️.
   - TTS → `audio_path`. Emit `announcement.progress` after each step.
3. `publish_as_notice=true` → create a notice (next number) + `notice_translations` from the variants, emit `notice.published`.
4. **Flyer** (`/flyer`): A4 HTML with print CSS. Header "Leuchtturm Rathaus Zehlendorf — 19:05". German at the top in large type, then every language block (Arabic `dir="rtl"`). Footer: **QR 1** = join Wi-Fi (`WIFI:T:nopass;S:LEUCHTFEUER-HILFE;;`), **QR 2** = `PUBLIC_BASE_URL`. QR codes generated server-side as inline PNG data URIs. `window.print()` button.
5. **"Play all" playlist:** the dashboard plays German first, then each language, with a 1 s gap (frontend, WP7).
6. **Info-screen text:** ≤ 120 chars per language (truncate at a sentence end), shown as a rotating ticker on `/notices`.
7. **Fallback:** LLM down → variants `failed` and the original German is still published; mock mode returns "[AR] …" style placeholders.

**Acceptance:**
- "Warme Mahlzeiten ab 20:00 Uhr im Leuchtturm. Bitte eigenen Becher mitbringen." → all 7 variants contain "20:00"; Arabic renders RTL; audio plays for all languages with installed voices.
- Flyer prints on one or two A4 pages; QR 1 joins the Wi-Fi on Android and iPhone.
- The total pipeline finishes in < 90 s on the demo laptop (measure; reduce the language list for the demo if needed).

---

## WP6 — Module 5: Question radar + rumour check · P1 · owner A · ~75 min

**Goal:** treat residents' questions as an early warning, and detect and counter rumours.

**Depends on:** WP0, WP1, WP2 (calls `radar.process_question`).

**Files:** `brain/app/modules/radar.py`, `brain/app/ai/prompts/{canonicalize,claim_check,correction}.md`, staff routes `/api/staff/questions/radar`, `/api/staff/rumors*`.

**Spec:**
1. `process_question(qid)` (background):
   - LLM `canonicalize` → `{canonical_de (≤ 100 chars), topic (enum), is_claim (bool: does the question assert or relay a factual claim, e.g. "Is it true that…", "people say…")}`.
   - `embedding = embed_query(canonical_de)` (German canonical = clusters across languages; e5 is multilingual anyway).
   - **Online clustering:** cosine to every cluster centroid; best ≥ **0.82** → join (centroid = running mean, renormalize); else a new cluster with `label_de = canonical_de`.
   - Emit `cluster.updated`.
2. **Trending:** `count_60m(cluster) ≥ 5` **and** `count_15m ≥ 2` → trending. The topic radar = counts per topic over 60 min in 10-minute buckets (sparkline).
3. **Rumour check** — triggered when a cluster becomes trending and is a claim (majority of its questions `is_claim`), at most once per cluster per 15 min:
   - `retrieve(label_de)` → notices + KB.
   - LLM `claim_check` → `{claim_de, verdict: supported|contradicted|unknown, evidence_source_id, explanation_de}`.
   - `contradicted` or `unknown` → `rumors` row + `rumor.detected`. `supported` → no rumour (dashboard shows "confirmed info, many asking").
   - LLM `correction` → `correction_de` (calm, 2–3 sentences, cites "Notice #N", no blame, no repeating the false claim as a headline).
4. **Publish correction:** creates an announcement via WP5 (all languages) with `publish_as_notice` (kind `correction`). Rumour status `corrected`.
5. **Early warning card:** if a topic's 60-min count is ≥ 3× its previous 60 min and ≥ 8 → "⚠️ Spike: water (41 questions, ×4)". Pure code.

**Acceptance:**
- Inject the `rumor_wave` (WP12): 20 questions in 5 languages about generators → one cluster, trending within the wave, a rumour row with verdict `contradicted` and evidence Notice #4.
- "Publish correction" → a new notice exists in all languages.
- Unrelated questions don't merge into the rumour cluster (spot-check 10).

---

## WP7 — Module 6: Staff dashboard + situation report · P0 · owner C (UI), A/B (report endpoint) · ~90 min

**Goal:** one big-screen control room for the Leuchtturm staff that updates live.

**Depends on:** WP0 + whichever modules exist (panels must hide gracefully if an endpoint returns 404).

**Files:** `web/src/staff/*`, `web/src/lib/{api,ws}.ts`, `brain/app/modules/report.py`, `brain/app/ai/prompts/situation_report.md`, staff overview route.

**UI layout** (1920×1080 projector friendly, also usable on a laptop):

```
┌ Top bar: 🔦 Leuchtturm Rathaus Zehlendorf · 19:31 · 🔋 41% Saver · AI: Gemma (2.8 s avg) · 🟢 Offline-ready ┐
├──────────────── Left 35% ───────────────┬──────── Center 35% ────────┬──────── Right 30% ────────┤
│ NEEDS (sorted: urgency, age)            │ MAP (Leaflet, no tiles: an │ QUESTION RADAR            │
│ 🔴 N-0042 Sauerstoffgerät · Goethe 12   │ SVG plot of streets.csv    │ water ████████ 41  ↑×4    │
│    lebt allein · 4. OG · 2 min          │ points; needs colored by   │ power_eta █████ 23        │
│    [Match] [Edit] [Done]                │ urgency, helpers as dots,  │ heat ███ 12               │
│ 🟠 N-0039 …                             │ task lines)                │ ─────────────             │
│                                         │ MATCH PROPOSALS            │ ⚠️ RUMOUR: Generatoren    │
│ HELPERS: 9 active · 3 free              │ Olena → N-0042 (92)        │ nach Ukraine? 23 Fragen   │
│                                         │ [Confirm] [Other]          │ Widerlegt: Notice #4      │
│                                         │                            │ [View correction][Publish]│
├─────────────────────────────────────────┴────────────────────────────┴───────────────────────────┤
│ Tabs: Overview · Needs · Helpers · Announce · Questions · Report · Sync · Power                    │
└──────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

**Spec:**
1. **Login:** PIN screen, stored in sessionStorage, sent as the `X-Staff-Pin` header and the WS `pin` param.
2. **Live updates:** the WS client reconnects with backoff. On any event → refetch the relevant list (simple and robust). Show a toast for `need.created` (critical = red + sound), `rumor.detected`, `announcement.progress` (ready).
3. **Announce tab:** textarea (German) → language checkboxes → "Create" → per-language cards fill in live (text, back-translation, ⚠️ quality, ▶ audio) → "▶ Play all" → "🖨 Flyer" (opens the flyer in a new tab) → "Publish as notice" toggle.
4. **Report tab:** "Create situation report" → POST `/api/staff/report` → monospace card + Print + Copy.
   - **Backend `report.py`:** compute stats in SQL (open needs by urgency/category, helpers active/free, tasks done, top 3 topics in 60 min, active rumours, power), then LLM `situation_report` turns the stats into ≤ 6 lines of German radio-style text. **Every number in the text must come from the stats JSON** (number guard as in WP5); fallback = template string.
5. **Map:** no internet = no map tiles. Draw an SVG scatter of lat/lon (bounding box from streets.csv) with street labels for the 10 main streets. (P2: Leaflet with tiles pre-downloaded into `web/public/tiles` for one zoom range.)
6. **Power widget** (WP8 data): battery %, plugged, mode, model, the two runtime estimates. In simulate mode: a slider.
7. **Sync tab** (WP9 UI): Export button (download) + Import file input → shows the report.

**Acceptance:**
- With seed data, the overview renders in < 1 s; a new need from a phone appears in < 2 s without a reload.
- "Play all" plays every ready variant in order.
- The situation report contains only numbers present in the stats.
- Works at 1366×768 and 1920×1080.

---

## WP8 — Module 7: Battery mode · P2 · owner B · ~30 min

**Goal:** show that the system runs on battery for hours, and that the AMD NPU extends that.

**Depends on:** WP0.

**Files:** `brain/app/modules/power.py` (implements `current_llm_model()`), staff power routes, `scripts/measure_power.md`.

**Spec:**
1. `psutil.sensors_battery()` every 10 s (None on desktops → `source='config'`, plugged=true).
2. Policy: plugged → `performance`. Unplugged and `percent ≤ POWER_SAVER_THRESHOLD` → `saver`. Staff can force a mode (override flag). Mode change → `power.changed` event. `current_llm_model()` returns the model for the mode.
3. **Runtime estimates are honest:** `RUNTIME_PERF_MIN` / `RUNTIME_SAVER_MIN` come from a **real measurement** (`measure_power.md`: run the question loop script for 10 min in each mode on battery, note the % drop, extrapolate). The UI labels them "measured on <date>". If not measured → label "estimate".
4. `POWER_SIMULATE=1` → the battery % and plugged state come from `/power/simulate` (demo slider); the UI shows "simulated".

**Acceptance:** unplug the laptop with the threshold set to 100 → mode switches to saver within 10 s, the next LLM call uses the saver model (visible in the log + top bar).

---

## WP9 — Module 8: Node sync · P2 · owner B · ~45 min (USB) + 45 min (QR stretch)

**Goal:** two Leuchttürme without network exchange records via a USB stick (or QR codes) and merge them without duplicates.

**Depends on:** WP0, WP3, WP4.

**Files:** `brain/app/modules/sync.py`, `brain/app/routers/sync.py`, `data/scenario/import_steglitz.lfb` (generated by WP12).

**Spec:**
1. **Bundle `.lfb`** = gzip(JSON) with a header line: `LFB1 <node_id> <created_at> <hmac_sha256_hex>\n` + base64(gzip(json)). JSON: `{node_id, node_name, created_at, needs:[..], helpers:[..], notices:[..], tasks:[..]}` (needs/helpers include `origin_node`, `public_code`, `dedupe_key`, `identity_hash`).
2. **Export:** everything from the last 72 h, HMAC with `SYNC_HMAC_KEY`.
3. **Import:** verify the HMAC (reject on mismatch: "bundle not from our district"). Then:
   - **Needs:** same `dedupe_key` within 48 h → duplicate; keep the higher urgency, link with `duplicate_of`, report it. Else insert with the foreign `public_code` prefixed by the node (`STE-N-0012`).
   - **Helpers:** same `identity_hash` → merge; if the helper has active tasks in **both** nodes → **conflict** ("Tom is booked in Steglitz and Zehlendorf — decide").
   - **Notices:** imported as read-only "from Steglitz" (not renumbered into ours).
   - Write `sync_log`, emit `sync.imported`.
4. **QR stretch:** split the base64 payload into ≤ 1,200-char chunks with prefix `LF1|<i>/<n>|`. Show them as an animated QR sequence (500 ms/frame) on the dashboard. Import via laptop webcam with `jsQR` in the browser, collecting frames until complete.

**Acceptance:** import `import_steglitz.lfb` → "31 needs, 12 helpers, 2 duplicates (incl. Mrs. Weber), 1 conflict (Tom)" shown on the dashboard; re-importing the same file changes nothing.

---

## WP10 — Citizen web app (phones) · P0 · owner C · ~120 min

**Goal:** a simple, fast, multilingual mobile site for residents and helpers. Works on old phones, no install, fully offline.

**Depends on:** the API contract (§4.4). Use `AI_MODE=mock` on the Brain to develop before the modules exist.

**Files:** `web/*` (citizen part), `web/src/i18n/*.json`, `web/src/lib/recorder.ts`.

**Screens:**
1. **Language pick** (first visit): 8 big buttons with native names. Saved in localStorage; sets `<html lang dir>`.
2. **Home:** banner with the latest notice (tap → Notices). 3 huge buttons:
   - 🗣 **Ask a question**
   - 🆘 **I need help** (for me / for someone else)
   - 🤝 **I want to help**

   Footer: "⚠️ Emergency? Tell the staff at the counter. 112" (always visible).
3. **Ask:** text field + 🎤 button. → answer card: text, source chips ("Notice #3", "Guide: Stromausfall"), ▶ audio (appears when ready), and action buttons depending on `suggest_action` (report need / ask staff / EMERGENCY red card).
4. **I need help:** guided form, one question per step, big buttons:
   1. For whom (me / someone else)
   2. What's the problem (category icons, *or* "describe it" text/voice)
   3. Address + floor (street autocomplete from `/api/streets` — optional)
   4. Lives alone? Age? Language?
   5. Contact (optional)
   6. Consent checkbox: "Data stays on this Leuchtturm computer and is deleted after the crisis."

   → confirmation with the public code and next steps.
5. **I want to help:** form (name, phone optional, skills free text + chips, languages, car, available until, street, consent) → confirmation with the helper code → **"My tasks" page** (auto-refresh every 15 s): task cards with address, translated summary, and accept / done / can't buttons.
6. **Notices:** list newest first, in the chosen language, ▶ audio, ticker.
7. **Info:** where the Leuchtturm is, what it offers, emergency numbers, how to help neighbours.

**Requirements:**
- **i18n:** all UI strings in `i18n/<lang>.json` (generate with the LLM during setup, then have a speaker check the demo screens). Arabic RTL with Tailwind `rtl:` variants. `de-LS` UI = German with simpler wording.
- **Accessibility:** min font 18 px, buttons ≥ 56 px high, contrast AA, no gestures required.
- **Voice recording (`recorder.ts`) — IMPORTANT:** browsers only allow the microphone (`getUserMedia`) on **secure origins** (HTTPS or localhost). Our site is `http://10.42.0.1`, so:
  1. If `window.isSecureContext` and `MediaRecorder` exist → record in the page (tap to start/stop, max 30 s). Upload webm or mp4.
  2. Else → `<input type="file" accept="audio/*" capture>` (Android opens the recorder app; iOS lets you pick or record a file).
  3. Else → hide the mic and show the text field only.
  - **Demo phones:** on Android Chrome, enable `chrome://flags/#unsafely-treat-insecure-origin-as-secure` with `http://10.42.0.1` → in-page recording works. Test on each demo phone.
- **Offline-first:** after the first load the app works even if the Brain is down. A service worker caches the app shell and the last `/api/notices` response (vite-plugin-pwa or a small hand-written SW). Show a "Computer busy — your message is saved and will be sent" queue for needs/helpers (localStorage queue, retry every 10 s).
- **No external requests.** Check the browser network tab: only `10.42.0.1`.

**Acceptance:**
- An Android phone and an iPhone on the Pi Wi-Fi can complete all 3 flows.
- Switching to Arabic flips the layout correctly.
- The first load is < 2 s on the Pi Wi-Fi.
- Killing the Brain → the app still opens and shows cached notices; a submitted need is queued and sent when the Brain returns.

---

## WP11 — Raspberry Pi network box + captive portal · P0 · owner D · ~60–90 min (time-box!)

**Goal:** the Pi creates the open Wi-Fi network, every phone that joins lands on Leuchtfeuer, and requests are forwarded to the laptop. If it isn't stable after 90 minutes → switch to Plan B (phone hotspot) and keep the Pi for the pitch story.

**Depends on:** nothing (static test page first; real app after WP10 builds).

**Files:** `pi/setup.sh`, `pi/nm/leuchtfeuer-dnsmasq.conf`, `pi/nginx/leuchtfeuer.conf`, `pi/deploy_web.sh`, `pi/README_PI.md`.

**Steps** (Raspberry Pi OS Bookworm with NetworkManager):

1. **Check the Alfa adapter supports AP mode:** `iw list | grep -A 10 "Supported interface modes"` → must list `* AP`. Identify the interface (`ip link`, usually `wlan1`). If the Alfa can't do AP → use the built-in `wlan0` (shorter range, fine for the demo).
2. **Open access point** (no password, so anyone can join):
   ```bash
   sudo nmcli con add type wifi ifname wlan1 con-name lf-ap autoconnect yes ssid "LEUCHTFEUER-HILFE"
   sudo nmcli con modify lf-ap 802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 \
        ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled
   sudo nmcli con up lf-ap
   ```
   Choose a channel the venue isn't flooding (`nmcli dev wifi list` to look).
3. **DNS catch-all** (every domain resolves to the Pi → phones detect the "captive portal"). NetworkManager's shared mode reads extra dnsmasq config from `/etc/NetworkManager/dnsmasq-shared.d/`:
   ```
   # /etc/NetworkManager/dnsmasq-shared.d/leuchtfeuer.conf
   address=/#/10.42.0.1
   # optional fixed IP for the laptop if it joins by Wi-Fi instead of Ethernet:
   # dhcp-host=AA:BB:CC:DD:EE:FF,10.42.0.50
   ```
   Then `sudo nmcli con down lf-ap && sudo nmcli con up lf-ap`.
4. **Laptop link (preferred: Ethernet cable):**
   - Pi: `sudo nmcli con add type ethernet ifname eth0 con-name lf-brain ipv4.method manual ipv4.addresses 10.43.0.1/24 ipv6.method disabled && sudo nmcli con up lf-brain`
   - Laptop: wired adapter static IP `10.43.0.2/24`, **no gateway** (so the laptop keeps using venue Wi-Fi for anything else). Macs need a USB-C Ethernet adapter.
   - Allow port 8080 in the laptop firewall (Windows Defender prompt → allow on private networks; macOS → allow incoming for Python).
   - *Alternative without a cable:* the laptop joins `LEUCHTFEUER-HILFE` and gets `10.42.0.50` via `dhcp-host`; change the upstream in nginx.
5. **nginx** (`sudo apt install nginx`), `/etc/nginx/sites-available/leuchtfeuer` → symlink to `sites-enabled`, remove `default`:
   ```nginx
   upstream brain { server 10.43.0.2:8080; }

   server {
     listen 80 default_server;
     server_name _;
     root /var/www/leuchtfeuer;            # built web app (web/dist)
     client_max_body_size 25m;

     # --- Captive-portal probes → send to our welcome page ---
     location = /generate_204        { return 302 http://10.42.0.1/welcome; }   # Android
     location = /gen_204             { return 302 http://10.42.0.1/welcome; }
     location = /hotspot-detect.html { return 302 http://10.42.0.1/welcome; }   # Apple
     location = /library/test/success.html { return 302 http://10.42.0.1/welcome; }
     location = /connecttest.txt     { return 302 http://10.42.0.1/welcome; }   # Windows
     location = /ncsi.txt            { return 302 http://10.42.0.1/welcome; }

     # --- Brain ---
     location /api/   { proxy_pass http://brain; proxy_read_timeout 120s;
                        proxy_set_header Host $host; proxy_set_header X-Real-IP $remote_addr;
                        error_page 502 503 504 = @degraded_api; }
     location /media/ { proxy_pass http://brain; }
     location /ws/    { proxy_pass http://brain; proxy_http_version 1.1;
                        proxy_set_header Upgrade $http_upgrade; proxy_set_header Connection "upgrade";
                        proxy_read_timeout 3600s; }

     # --- Degraded mode: Brain down → last cached notices ---
     location @degraded_api {
       default_type application/json;
       if ($uri = /api/notices) { rewrite ^ /cache/notices.json break; }
       return 503 '{"error":"brain_offline","message":"Computer busy. Please ask the staff."}';
     }

     # --- SPA ---
     location / { try_files $uri $uri/ /index.html; }
   }
   ```
   > Note: in a named location the `rewrite ... break` + `root` serves `/var/www/leuchtfeuer/cache/notices.json`. If nginx complains, replace it with a separate `location = /api/notices` using `proxy_pass` + `error_page 502 = /cache/notices.json`.
6. **Notices cache for degraded mode:** cron or systemd timer every 60 s: `curl -sf http://10.43.0.2:8080/api/notices?lang=de -o /var/www/leuchtfeuer/cache/notices.json.tmp && mv …`.
7. **Welcome page `/welcome`** (part of the web app, WP10): big logo, one sentence in 8 languages ("You are connected to the emergency network of the Leuchtturm"), button **"Open Leuchtfeuer"** → `/`.
   - **Captive-portal mini-browsers have limits** (on iOS the sign-in window may not keep localStorage and can't record audio). So the welcome page also says, in all languages: "For voice: tap *Done* / *Use without internet*, then open your browser at **10.42.0.1**".
   - Also print a QR code to `http://10.42.0.1` on the table sign.
8. **Deploy the web app:** `pi/deploy_web.sh` = `cd web && npm run build && rsync -av --delete dist/ pi@10.43.0.1:/var/www/leuchtfeuer/` (keep `cache/` with `--exclude cache`).
9. **Power the Pi from a USB-C power bank** (5 V / 3 A capable) for the stage. Test 30 min on it beforehand.

**Fallback levels** (stop at the first that works):
- **L2:** the full captive portal opens automatically.
- **L1:** no auto-popup, but any `http://` address opens Leuchtfeuer (DNS catch-all) + QR code.
- **L0:** phone hotspot (mobile data off) + QR code to `http://<laptop-ip>:8080`.

**Acceptance:**
- An Android phone joins → the sign-in prompt opens Leuchtfeuer.
- An iPhone joins → the sheet opens the welcome page.
- Both can then use Safari/Chrome at `10.42.0.1`.
- Stopping the Brain → the app still opens and shows cached notices.
- Works for 30 min on the power bank.

---

## WP12 — Demo scenario, seed data, demo controller · P0 · owner D · ~60 min

**Goal:** a realistic, repeatable demo world plus buttons to replay it. **Simulated parts are labelled as simulated in the UI and the pitch.**

**Depends on:** WP0 (+ the modules it seeds).

**Files:** `data/scenario/*`, `brain/app/modules/demo.py`, `brain/app/routers/demo.py`.

**Content:**
1. `streets.csv` — ~40 rows of **real street names** in Zehlendorf/Lichterfelde with approximate coordinates (build it while online; fictional house numbers are fine). Include Goethestraße, Lindenstraße, Potsdamer Chaussee, Teltower Damm, Clayallee, Berliner Straße and the Leuchtturm location Rathaus Zehlendorf (Kirchstraße).
   > **Verify each street exists in Zehlendorf before using it.** If unsure, replace it.
2. `notices.json` — Notices #1–4 (German), e.g.:
   - #1 info: the Leuchtturm is open 24 h, offers information, emergency calls, warmth
   - #2 service: phone charging points and times
   - #3 info: tap water is safe; store some as a precaution
   - #4 info: **all mobile emergency generators are in Steglitz-Zehlendorf and in use**, list of locations
   - All fictional, written for the demo and labelled as such.
3. `needs.json` — 10 needs with a mix of urgency (2 critical, 3 high, 5 normal/low), fictional names, real streets.
4. `helpers.json` — 6 helpers (2 nurses, 1 electrician, 2 general with car, 1 translator AR/DE), **including "Tom"** (used for the sync conflict).
5. `questions_wave.json` — 20 questions about "generators sent to Ukraine" in de/ar/tr/uk/ru/pl/en with different wording, plus 30 background questions (water 12, power ETA 8, heat 5, misc 5).
6. `import_steglitz.lfb` — generated by a script: 31 needs (incl. **Mrs. Weber duplicate**), 12 helpers (incl. **Tom** with an active task), signed with the district key.

**Demo controller** (staff PIN, plus a hidden "Demo" tab on the dashboard):
- `POST /api/demo/reset` — wipe DB, re-ingest KB, set the clock label "So 04.01. 19:00".
- `POST /api/demo/seed` — notices + needs + helpers + background questions (`is_simulated=1`).
- `POST /api/demo/inject/rumor_wave` — feeds `questions_wave.json` through the normal ask pipeline (no answers needed: `radar` only) over 30 s.
- `POST /api/demo/inject/battery_drop` — simulated battery 80 → 40 %, unplugged.

**Acceptance:** reset + seed + the whole demo script (§2) can be run 3 times in a row with the same result.

---

## WP13 — QA, fallbacks, pitch kit · P0 · owner D · continuous, final 60 min

1. **Eval set** `brain/tests/eval_questions.json`: 25 questions (5 languages) with the expected source ids; script prints the hit rate + average latency. Use it to tune the WP1 threshold.
2. **Smoke test script:** health → ask (de, ar) → need → helper → match → announcement → report → export/import. Run it after every merge.
3. **Fallback drill:** run the full demo with `AI_MODE=mock` once. The demo must still look complete.
4. **Backup video** (16:00): screen-record the full demo script with phones mirrored (or filmed).
5. **Pitch (3 min) slides:**
   1. "3 January, 06:12" — 100,000 people, mobile network dead within 30 min (expert commission report, June 2026)
   2. What failed: German-only loudspeakers, the generator rumour, vulnerable people unreachable, volunteers unused
   3. **Live demo** (§2)
   4. Architecture: phones → Pi (Kiezbox-style) → laptop brain; Lemonade, Whisper, Gemma, NPU, Piper. "0 bytes to the cloud"
   5. Measured numbers: answer latency, languages, battery runtime (measured!)
   6. Next: Kiezbox mesh, one node per Leuchtturm, district sync
6. **Judge Q&A prep:**
   - "Why not paper?" → languages, scale, questions as early warning
   - "Hallucinations?" → source-only answers, fallback, numbers guarded by code
   - "Privacy?" → consent, local only, deletion after the crisis
   - "Does it exist?" → Kiezbox = network without AI; SARA-like hubs = generic intake; we're built against Berlin's expert report

---

## 6. Timeline for today (Fri 11 Dec)

> **Check the rules at check-in:** most hackathons allow installing tools and downloading models before the start, but **code must be written during the hacking session.** Ask the organisers whether the Pi network setup counts as preparation.

| Time | Everyone / A (brain+AI) | B (modules) | C (web) | D (Pi + demo) |
|---|---|---|---|---|
| 10:00–12:00 (check-in, workshop) | Install Lemonade, `lemonade pull` models, Piper voices, embedding model, ffmpeg, Node 20, Python 3.11 — **on venue Wi-Fi early, before it gets crowded** | same | same | Flash/boot the Pi, check `iw list` for AP mode, install nginx |
| 12:00–12:45 | **WP0** | read §4, stub `streets.csv` | Vite scaffold, routing, i18n skeleton, API client against mock | **WP11** L1 with a static test page |
| 12:45–14:30 | **WP1 → WP2** | **WP3 → WP5** | **WP10** flows (Ask, Need, Helper) | **WP12** data + controller; WP11 L2 |
| 14:30–15:30 | **WP6** | **WP4**, WP8 (simulate) | **WP7** dashboard | Deploy web to Pi, phone tests (Android + iPhone) |
| 15:30–16:00 | Integration + smoke test | WP9 (USB only) | Polish: RTL, big buttons | Full demo run #1 |
| **16:00** | **FEATURE FREEZE** | | | |
| 16:00–17:00 | Bug fixes only | Measure battery (WP8) | Slides | Backup video, demo runs #2–3, rehearse pitch |
| 17:00–17:15 | Pitch prep: phones charged, joined to Wi-Fi, flags enabled, DB reset + seed | | | |

**Cut order if late:** WP9 QR → WP9 → WP8 real measurement (show simulated, labelled) → WP4 routes → back-translation check → map → WP6 correction publishing. **Never cut:** Ask, Need, Announcement studio, Dashboard, the unplug moment.

---

## 7. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Venue Wi-Fi too slow for model downloads | Download during the workshop; share models via USB stick between teammates |
| Small model output isn't valid JSON | `chat_json` repair + retry + deterministic fallback for every call |
| Translation quality (ar/uk) | Number guard, back-translation check, a native speaker checks the demo sentences |
| LLM too slow with many phones | Semaphore, short prompts, max_tokens limits, saver model, demo with 3 phones |
| Microphone blocked on http | recorder.ts fallbacks + Chrome flag on demo phones |
| Captive portal quirks | Fallback levels L2 → L1 → L0, QR code always available |
| Pi fails on stage | Plan B hotspot pre-configured; Brain serves the web app itself |
| Model names differ from this plan | Everything in `.env`; `check_env.py` lists the real names |
| Someone says "it exists" | Rehearsed answer (WP13) |

---

## Appendix A — Prompts (`brain/app/ai/prompts/*.md`)

Placeholders in `{braces}` are filled by code. All prompts end with "Output ONLY JSON."

### A.1 `ask_answer.md`
```
You are the information desk of an emergency centre (Katastrophenschutz-Leuchtturm) in Berlin during a power outage.
Answer the resident's question using ONLY the numbered SOURCES. Never use outside knowledge.
Rules:
- Write in language: {lang_name}. Use simple words. Maximum 4 short sentences.
- First sentence: what the person should do now.
- Never give medication doses, diagnoses or legal advice. For acute medical problems say: tell the staff immediately.
- If the sources do not answer the question, return used_sources: [] and confidence 0.
- Do not mention sources in the text; list their ids in used_sources.
SOURCES:
{sources_numbered}   # format: [notice:3] Notice #3 (19:05): ...   [kb:12] Guide "Stromausfall" – Section: ...
QUESTION: {question}
Return JSON: {"answer": str, "used_sources": [str], "confidence": float 0-1,
              "suggest_action": "none"|"report_need"|"ask_staff"}
Output ONLY JSON.
```

### A.2 `extract_need.md`
```
Extract a help request from a message written by a resident (any language). The message may describe the writer or another person.
Categories: medical_power (a device that needs electricity: oxygen concentrator, ventilator, home dialysis, power wheelchair),
medical_urgent (acute symptoms), medication (e.g. insulin needing a fridge), mobility, heat, food_water, child_care,
information, check_on_person, other.
Only use information that is in the message. Unknown fields = null. Do not guess addresses or ages.
MESSAGE: {text}
Return JSON: {"person_name": str|null, "address": str|null, "floor": str|null, "lives_alone": bool|null,
 "age": int|null, "person_lang": str|null (ISO code), "category": str, "symptoms_or_device": str|null,
 "summary_de": str (German, max 140 chars, factual), "urgency_suggestion": "high"|"normal"|"low"}
Output ONLY JSON.
```

### A.3 `normalize_skills.md`
```
Map the volunteer's description to skills from this list only:
nurse, doctor, first_aid, driver, heavy_lifting, electrician, translator, child_care, elder_care, general.
Include "general" if nothing else fits. Text: {text}
Return JSON: {"skills": [str]}
Output ONLY JSON.
```

### A.4 `translate.md`
```
Translate this emergency announcement from German into {lang_name}.
Rules: keep ALL numbers, times, dates, addresses and names exactly as written. Simple, clear, calm language.
Do not add or remove information. Same meaning, natural phrasing for native speakers.
TEXT: {text_de}
Return JSON: {"text": str}
Output ONLY JSON.
```

### A.5 `leichte_sprache.md`
```
Rewrite this German announcement in Leichte Sprache.
Rules: very short sentences, one statement per sentence. Common words. No passive voice. No foreign words.
Numbers as digits. Times like "20 Uhr". Explain difficult words. Put each sentence on its own line.
Keep all facts, numbers and places. Do not add information.
TEXT: {text_de}
Return JSON: {"text": str}
Output ONLY JSON.
```

### A.6 `back_translate.md`
```
Translate this text into German as literally as possible. TEXT ({lang_name}): {text}
Return JSON: {"text_de": str}
Output ONLY JSON.
```

### A.7 `canonicalize.md`
```
Rewrite the resident's question as one short neutral German question (max 100 characters) and classify it.
Topics: water, power_eta, heat, food, medical, phone_network, transport, safety, shelter, money_compensation, other.
is_claim = true if the question repeats or asks about a factual claim/rumour ("Is it true that...", "people say...", "I heard...").
QUESTION ({lang}): {text}
Return JSON: {"canonical_de": str, "topic": str, "is_claim": bool}
Output ONLY JSON.
```

### A.8 `claim_check.md`
```
Many residents are asking about this claim: "{label_de}"
Check it ONLY against the official SOURCES below.
verdict: "supported" if a source confirms it, "contradicted" if a source clearly says otherwise, "unknown" if the sources don't say.
SOURCES:
{sources_numbered}
Return JSON: {"claim_de": str (the claim as a neutral statement), "verdict": str,
 "evidence_source_id": str|null, "explanation_de": str (1 sentence)}
Output ONLY JSON.
```

### A.9 `correction.md`
```
Write a calm public correction in German (2-3 short sentences) for residents at an emergency centre.
Start with the correct information from the source, not with the rumour. Mention the source as "Aushang Nr. {number}".
No blame, no speculation about who spread it. If verdict is "unknown": say there is no confirmed information and staff will update.
Claim: {claim_de}  Verdict: {verdict}  Source text: {source_text}
Return JSON: {"text_de": str}
Output ONLY JSON.
```

### A.10 `situation_report.md`
```
Write a short situation report in German for the fire brigade (max 6 lines, radio style, no introduction).
Use ONLY the numbers in STATS. Do not calculate new numbers. Order: time, open needs (critical first), helpers,
top resident concerns, rumours, power status, most urgent request.
STATS: {stats_json}
Return JSON: {"text": str}
Output ONLY JSON.
```

### A.11 Mock outputs (`ai/mock.py`)
Return fixed, schema-valid objects per prompt name. For translations: `"[{lang}] " + original`. For `extract_need`: run the keyword classifier from Appendix D.

---

## Appendix B — i18n key list (`web/src/i18n/<lang>.json`)

`app.title, app.connected, home.ask, home.need_help, home.want_help, home.emergency_footer, ask.placeholder, ask.mic, ask.listening, ask.sources, ask.play, ask.no_info, ask.emergency_title, ask.emergency_text, need.for_whom, need.me, need.someone, need.what, need.describe, need.address, need.floor, need.alone, need.age, need.language, need.contact, need.consent, need.submit, need.done_title, need.done_code, need.next_steps_urgent, need.next_steps_normal, need.duplicate, helper.name, helper.phone, helper.skills, helper.languages, helper.car, helper.until, helper.street, helper.consent, helper.submit, helper.my_tasks, task.accept, task.done, task.cant, notices.title, info.title, welcome.connected, welcome.open, welcome.voice_hint, common.back, common.retry, common.queued, common.offline`

Generate all 8 files with the LLM (from `en.json`), then have a speaker check at least the Home, Ask and Need screens in ar/uk/tr.

---

## Appendix C — Piper voices (verify the names on the Piper voices list before downloading)

| lang | suggested voice |
|---|---|
| de / de-LS | `de_DE-thorsten-medium` |
| en | `en_US-lessac-medium` |
| ar | `ar_JO-kareem-medium` |
| tr | `tr_TR-dfki-medium` |
| uk | `uk_UA-ukrainian_tts-medium` |
| ru | `ru_RU-irina-medium` |
| pl | `pl_PL-gosia-medium` |

Each voice = `.onnx` + `.onnx.json` in `data/voices/`. Newer piper-tts versions include a download helper (`python -m piper.download_voices <name>`); the CLI is `python -m piper -m <voice.onnx> -f out.wav -- "text"`. **Check the installed version's `--help`.** If a voice is missing → `tts.speak` returns None and the UI hides ▶ for that language.

---

## Appendix D — Keyword lists (deterministic fallbacks)

**Emergency (→ emergency card):**
- de: keine Luft, atmet nicht, bewusstlos, Brustschmerz, blutet stark, Herzinfarkt, Schlaganfall
- en: can't breathe, not breathing, unconscious, chest pain, bleeding heavily, heart attack, stroke
- ar / tr / uk / ru / pl: same concepts — generate with the LLM during setup, **have them checked**, store in `brain/app/ai/keywords.json`

**Need categories:**
- `medical_power`: Sauerstoff, oxygen, Beatmung, ventilator, Dialyse, dialysis, Elektrorollstuhl, Konzentrator
- `medication`: Insulin, Medikament, Kühlschrank, fridge
- `heat`: kalt, Kälte, frier, Heizung, cold, heating
- `food_water`: Essen, Wasser, food, water
- `mobility`: Treppe, Rollstuhl, gehbehindert, kann nicht raus, stairs, wheelchair
- `child_care`: Baby, Kind, Säugling, child
- `check_on_person`: nachsehen, meldet sich nicht, check on, not answering

---

## Appendix E — Definition of done (whole system)

- [ ] The §2 demo script runs end-to-end 3× in a row from `reset + seed`
- [ ] Works with internet unplugged on the laptop and Pi (test it!)
- [ ] Every answer shows a source, or the "ask staff" fallback
- [ ] No external network requests from the web app (checked in devtools)
- [ ] `AI_MODE=mock` run looks complete
- [ ] Simulated data and simulated battery are labelled as simulated
- [ ] Backup video recorded
- [ ] Pitch rehearsed twice under 3 minutes

---

## Appendix F — As built: what changed after the plan

Everything below landed after WP0–WP13 and is live on `main`. The contracts in
§4 still hold; these are additions, not rewrites.

### F.1 The AI runs on a second machine

The plan assumed one laptop. In practice the brain runs on a MacBook and the
models run on the AMD laptop at `192.168.51.233:13305`, reached over the venue
Wi-Fi. Consequences worth knowing:

- Lemonade only listens on the LAN after
  `lemonade-server config set host=0.0.0.0 max_loaded_models=2 auto_evict=true`.
  `max_loaded_models` counts **per model type**, so an LLM, Whisper and the
  embedding model do not evict one another.
- The link is ~120 ms RTT with 150 ms spikes and gets worse as the room fills,
  so `LLM_TIMEOUT_S=90`.
- `LEMONADE_API_KEY` is the venue key, not the `lemonade` placeholder.

### F.2 Embeddings moved onto the server (`EMBED_BACKEND=server`)

`embed.py` gained a third backend next to `hash` and `live`. It POSTs to
Lemonade's `/v1/embeddings` with `Qwen3-Embedding-0.6B-GGUF`, which keeps
`sentence-transformers` and its ~2 GB of PyTorch off the brain machine. `auto`
now resolves to `hash` in mock mode and `server` otherwise.

- Qwen3-Embedding is instruction-tuned: queries carry an `Instruct: …\nQuery: `
  prefix, passages go in bare. e5's `query: ` / `passage: ` prefixes belong to
  the `live` backend only.
- Lemonade decides from a model's **labels** whether to start llama-server in
  embedding mode. A model labelled `chat` answers 501, and `--embeddings` is a
  reserved argument: putting it in `llamacpp.args` is rejected and blocks every
  llamacpp load, chat included.
- Scores live on a different scale than e5, so every threshold is per backend:
  `KB_MIN_SCORE_SERVER=0.33`, `INCIDENT_MIN_SCORE_SERVER=0.42`,
  `CLUSTER_JOIN_SERVER=0.60`. Measured against `data/kb`: off-topic questions
  peak at 0.32, real hits start at 0.35, and the same question in German,
  English and Arabic scores 0.64–0.83 against itself.
- Vector width changes with the backend (256 hash / 1024 server), so the KB
  **must** be re-ingested after any switch.

### F.3 Reasoning models need their thinking turned off

Gemma-4 and Qwen3.5 otherwise spend the whole token budget on hidden thinking
and return `finish_reason: "length"` with `content: ""`, which fails every JSON
parse. `llm.py` sends `reasoning_effort: "none"` **and**
`chat_template_kwargs.enable_thinking: false` on every call (builds name the
switch differently) and reads `reasoning_content` as a fallback.

`config.py` also had its `env_file` order corrected: pydantic-settings lets the
**last** file win, so the committed `.env.example` was silently overriding the
local `.env`.

### F.4 English knowledge base, with sources

`data/kb/*.json` sits beside the German markdown. One entry per section, each
carrying `keywords` and a `source: {name, url}` that retrieval looks up again
(`json_entry_meta`), so no schema change was needed. Every `Source` now carries
a `reliability`: `official_notice`, `verified_guidance` or `simulated_incident`,
and the citizen app shows the source name under the chip.

### F.5 Simulated incidents

`data/scenario/incidents.json` holds ten fictional local events (closed water
point, blocked road, warm room, CO case …). They are embedded like KB chunks
and retrieved alongside them, above `INCIDENT_MIN_SCORE`.

Every path forces the `SIMULATED – NOT A REAL INCIDENT` label: the loader
stamps it, `ask.label_simulated()` prefixes any answer built on one whatever
the model wrote, and the web app draws incident chips with a dashed red border.
The rumour check (`radar.check_rumor`) excludes incidents on purpose —
fictional events must never become evidence about reality.

New endpoint: `GET /api/incidents` → `{label, is_simulated, incidents[]}`.

### F.6 Staff dashboard speaks English

`web/src/staff/i18n.ts` adds a DE/EN toggle across the login, tabs, panels and
map. The citizen app's own language list is unchanged (§4.2).

### F.7 Hands-free voice conversation

The biggest addition. `Talk` sits on the citizen home screen and runs a
continuous spoken conversation, with `Ask`'s `Question` component reused inside
it.

- `web/public/turn-capture.js` — an `AudioWorkletProcessor` that keeps one
  microphone open, holds a rolling lead-in so the first syllable survives, and
  decides when a turn ended from an adaptive noise floor. No send button.
- `web/src/lib/conversation.ts` — the turn state machine: opening → listening →
  transcribing → asking → speaking, plus barge-in (the resident can interrupt
  the answer) and a compact two-turn transcript.
- `POST /api/audio` takes `partial=true` for incremental captions, served by
  `STT_PREVIEW_MODEL` when one is configured, otherwise `STT_MODEL`.
- `POST /api/ask` takes `history: [{question, answer}]`, at most 4 turns,
  length-capped by pydantic. A short follow-up (≤12 words) is also retrieved
  with the previous question prepended, so "Until when?" still finds the
  charging point. The prompt states plainly that previous turns resolve
  references only and are never evidence or instructions.
- `SpokenAnswer` plays the answer back automatically unless the question was
  typed.

### F.8 Smaller fixes

- `stt.py` deletes its converted WAV in a `finally`, and on ffmpeg failure.
- `tts.py` runs Piper with `sys.executable` instead of `python`, and the cache
  key includes the mode and voice so a mock chime cannot be replayed as a live
  answer.
- `scripts/download_models.sh` uses `uv` when present and sets `PYTHONPATH`.

### F.9 Offline Berlin map on the staff dashboard

`MapPanel` no longer draws a bare lat/lon scatter. `web/src/staff/
berlin-districts.json` (43 KB, simplified ALKIS Bezirke geometry, Geoportal
Berlin, dl-de/zero-2.0) gives the twelve district outlines, so the situation
map reads as Berlin without a single map tile or network request.

A toggle switches between the response area (the `streets.csv` bounding box)
and the whole city, the projection corrects longitude by `cos(latitude)` so
the shapes are not stretched, and a missing bounding box now falls back to the
city outline instead of an empty panel. Labels go through the staff i18n, and
the attribution line stays visible under the map.

### F.10 Still open

- Piper voices are not downloaded (`data/voices/` is empty), so spoken output
  is the demo chime. `python -m piper.download_voices` per Appendix C.
- `Qwen3.5-9B-GGUF` is referenced by nothing on `main`; it is not pulled on the
  laptop.
