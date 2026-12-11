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
  confidence REAL, is_simulated INTEGER NOT NULL DEFAULT 0,
  audio_path TEXT                                -- contract addition: cached TTS url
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
  category TEXT NOT NULL,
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
  raw_skills TEXT, skills TEXT NOT NULL,    -- JSON array of skill enums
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
  text TEXT, back_translation_de TEXT, quality REAL,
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

CREATE INDEX IF NOT EXISTS idx_needs_status   ON needs(status, urgency);
CREATE INDEX IF NOT EXISTS idx_needs_dedupe   ON needs(dedupe_key, created_at);
CREATE INDEX IF NOT EXISTS idx_q_cluster      ON questions(cluster_id, created_at);
CREATE INDEX IF NOT EXISTS idx_q_topic        ON questions(topic, created_at);
CREATE INDEX IF NOT EXISTS idx_tasks_need     ON tasks(need_id, status);
CREATE INDEX IF NOT EXISTS idx_tasks_helper   ON tasks(helper_id, status);
