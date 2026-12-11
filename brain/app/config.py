"""Central configuration. Everything comes from .env (see .env.example)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # pydantic-settings: the LAST file wins, so .env must come second —
        # otherwise the committed .env.example silently overrides local settings.
        env_file=(REPO_ROOT / ".env.example", REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # node identity
    node_id: str = "zehlendorf-rathaus"
    node_name: str = "Leuchtturm Rathaus Zehlendorf"
    brain_host: str = "0.0.0.0"
    brain_port: int = 8080
    public_base_url: str = "http://10.42.0.1"
    staff_pin: str = "4711"
    db_path: str = "./data/leuchtfeuer.db"
    media_dir: str = "./data/media"

    # ai
    ai_mode: str = "mock"  # live | mock
    lemonade_base_url: str = "http://localhost:13305/api/v1"
    lemonade_api_key: str = "lemonade"
    # Defaults name models that are actually pulled on the laptop; Qwen3.5-9B
    # is not one of them.
    llm_model_performance: str = "Gemma-4-E2B-it-GGUF"
    llm_model_saver: str = "Qwen3-1.7B-GGUF"
    stt_preview_model: str = ""  # optional faster model for partial captions
    stt_model: str = "Whisper-Large-v3-Turbo"
    embed_model: str = "intfloat/multilingual-e5-small"
    piper_voices_dir: str = "./data/voices"
    llm_timeout_s: int = 60
    llm_max_concurrency: int = 2

    # embeddings (contract addition)
    embed_backend: str = "auto"  # auto | hash | server | live
    embed_server_model: str = "Qwen3-Embedding-0.6B-GGUF"
    embed_server_dim: int = 1024
    kb_min_score_hash: float = 0.12
    kb_min_score_live: float = 0.78
    kb_min_score_server: float = 0.33
    incident_min_score_hash: float = 0.3
    incident_min_score_live: float = 0.8
    incident_min_score_server: float = 0.42
    cluster_join_hash: float = 0.55
    cluster_join_live: float = 0.82
    cluster_join_server: float = 0.60

    # languages / power / sync
    langs: str = "de,de-LS,en,ar,tr,uk,ru,pl"
    power_simulate: int = 1
    power_saver_threshold: int = 50
    runtime_perf_min: int = 170
    runtime_saver_min: int = 380
    runtime_measured_on: str = ""
    sync_hmac_key: str = "change-me-district-key"

    leuchtturm_lat: float = 52.4336
    leuchtturm_lon: float = 13.2590

    # ---------------- derived ----------------
    @property
    def lang_list(self) -> list[str]:
        return [x.strip() for x in self.langs.split(",") if x.strip()]

    @property
    def is_mock(self) -> bool:
        return self.ai_mode.lower() == "mock"

    @property
    def embed_backend_resolved(self) -> str:
        """hash = numpy only, server = Lemonade /embeddings, live = local
        sentence-transformers. Each one scores on a different scale, so the
        thresholds below follow the backend."""
        if self.embed_backend != "auto":
            return self.embed_backend
        return "hash" if self.is_mock else "server"

    @property
    def kb_min_score(self) -> float:
        return {
            "hash": self.kb_min_score_hash,
            "server": self.kb_min_score_server,
        }.get(self.embed_backend_resolved, self.kb_min_score_live)

    @property
    def incident_min_score(self) -> float:
        """Simulated incidents need a closer match than KB text."""
        return {
            "hash": self.incident_min_score_hash,
            "server": self.incident_min_score_server,
        }.get(self.embed_backend_resolved, self.incident_min_score_live)

    @property
    def cluster_join_threshold(self) -> float:
        return {
            "hash": self.cluster_join_hash,
            "server": self.cluster_join_server,
        }.get(self.embed_backend_resolved, self.cluster_join_live)

    def path(self, raw: str) -> Path:
        p = Path(raw)
        return p if p.is_absolute() else (REPO_ROOT / p).resolve()

    @property
    def db_file(self) -> Path:
        return self.path(self.db_path)

    @property
    def media_path(self) -> Path:
        return self.path(self.media_dir)

    @property
    def voices_path(self) -> Path:
        return self.path(self.piper_voices_dir)

    @property
    def data_path(self) -> Path:
        return REPO_ROOT / "data"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
