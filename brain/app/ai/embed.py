"""Embeddings with two interchangeable backends.

* ``hash``  - no download, pure numpy + hashlib. Token and char-3-gram hashing
              into 256 dims. Deterministic, fast, good enough for retrieval and
              clustering **within one language**. NOT cross-lingual.
* ``server`` - Lemonade's ``/v1/embeddings`` (Qwen3-Embedding-0.6B, 1024 dims).
              Cross-lingual, nothing to install locally, but it needs the laptop
              on the network. Queries carry the Qwen3 instruction prefix,
              passages go in raw.
* ``live``  - sentence-transformers ``intfloat/multilingual-e5-small`` with the
              required ``query: `` / ``passage: `` prefixes. Cross-lingual, but
              pulls ~2 GB of PyTorch onto this machine.

Backend selection: ``EMBED_BACKEND`` (auto -> hash in mock, server otherwise).
Both return L2-normalized float32 arrays, so cosine similarity is a dot product.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re

import httpx
import numpy as np

from ..config import settings
from ..util import normalize_text

log = logging.getLogger("leuchtfeuer.embed")

HASH_DIM = 256
_TOKEN_RE = re.compile(r"[a-z0-9Ѐ-ӿ؀-ۿ]+")

# Function words carry no topic signal and swamp a bag-of-hashes vector, so the
# hash backend drops them. (The e5 backend does not need this.)
STOPWORDS = {
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "einer",
    "und", "oder", "aber", "ist", "sind", "war", "waren", "sein", "ich", "du", "er",
    "sie", "es", "wir", "ihr", "man", "mich", "mir", "dich", "dir", "sich", "nicht",
    "kein", "keine", "auch", "noch", "nur", "schon", "mit", "ohne", "fur", "von",
    "vom", "zum", "zur", "im", "in", "an", "am", "auf", "aus", "bei", "nach",
    "uber", "unter", "vor", "durch", "gegen", "wie", "was", "wer", "wo", "wann",
    "warum", "welche", "welcher", "dass", "denn", "wenn", "als",
    "wird", "werden", "wurde", "haben", "hat", "hatte", "habe", "kann", "konnen",
    "muss", "mussen", "soll", "sollen", "darf", "durfen", "will", "wollen", "mehr",
    "sehr", "etwa", "bitte", "ihre", "ihren", "ihrem", "seine", "seinen",
    "the", "and", "of", "to", "on", "for", "is", "are", "was", "were",
    "be", "been", "do", "does", "did", "you", "he", "she", "it", "we", "they",
    "but", "not", "no", "can", "could", "should", "would", "will",
    "my", "your", "our", "this", "that", "these", "those", "with", "from", "at",
    "by", "as", "if", "how", "what", "when", "where", "why", "which",
}

_st_model = None  # lazily loaded sentence-transformers model


# --------------------------------------------------------------------------- #
# hash backend
# --------------------------------------------------------------------------- #
def _bucket(token: str) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % HASH_DIM, 1.0 if (value >> 8) & 1 else -1.0


def _hash_vector(text: str) -> np.ndarray:
    vec = np.zeros(HASH_DIM, dtype=np.float32)
    normalized = normalize_text(text)
    tokens = [t for t in _TOKEN_RE.findall(normalized) if t not in STOPWORDS and len(t) > 2]
    seen: dict[str, int] = {}
    for token in tokens:
        # sub-linear term frequency: a word repeated 5x must not dominate
        seen[token] = seen.get(token, 0) + 1
        weight = 1.0 / math.sqrt(seen[token])
        idx, sign = _bucket(token)
        vec[idx] += sign * 3.0 * weight  # whole words weigh more than fragments
        padded = f" {token} "
        for i in range(len(padded) - 2):  # char 3-grams -> fuzzy robustness
            idx3, sign3 = _bucket(padded[i : i + 3])
            vec[idx3] += sign3 * 0.7 * weight
    norm = float(np.linalg.norm(vec))
    if norm < 1e-8:
        return vec
    return vec / norm


def _hash_batch(texts: list[str]) -> np.ndarray:
    if not texts:
        return np.zeros((0, HASH_DIM), dtype=np.float32)
    return np.vstack([_hash_vector(t) for t in texts]).astype(np.float32)


# --------------------------------------------------------------------------- #
# live backend
# --------------------------------------------------------------------------- #
def _load_live():
    global _st_model
    if _st_model is None:
        from sentence_transformers import SentenceTransformer  # heavy, lazy

        log.info("loading embedding model %s", settings.embed_model)
        _st_model = SentenceTransformer(settings.embed_model)
    return _st_model


def _live_batch(texts: list[str], prefix: str) -> np.ndarray:
    model = _load_live()
    vectors = model.encode(
        [prefix + t for t in texts],
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    return vectors.astype(np.float32)


# --------------------------------------------------------------------------- #
# server backend (Lemonade /v1/embeddings)
# --------------------------------------------------------------------------- #
# Qwen3-Embedding is instruction-tuned: the query side wants a task line, the
# passage side goes in bare. Getting this wrong costs a few points of recall.
QWEN_TASK = (
    "Instruct: Given a question from a resident at a neighbourhood help point, "
    "retrieve the passage that answers it\nQuery: "
)


class EmbedError(RuntimeError):
    """The embedding server could not be reached or refused the request."""


def _server_batch(texts: list[str], prefix: str) -> np.ndarray:
    if not texts:
        return np.zeros((0, settings.embed_server_dim), dtype=np.float32)
    url = settings.lemonade_base_url.rstrip("/") + "/embeddings"
    try:
        response = httpx.post(
            url,
            headers={"Authorization": f"Bearer {settings.lemonade_api_key}"},
            json={"model": settings.embed_server_model, "input": [prefix + t for t in texts]},
            timeout=settings.llm_timeout_s,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        raise EmbedError(f"embedding request failed: {exc}") from exc
    try:
        rows = sorted(payload["data"], key=lambda d: d.get("index", 0))
        vectors = np.asarray([r["embedding"] for r in rows], dtype=np.float32)
    except Exception as exc:
        raise EmbedError(f"unexpected embedding response: {exc}") from exc
    if vectors.shape[0] != len(texts):
        raise EmbedError(f"asked for {len(texts)} vectors, got {vectors.shape[0]}")
    # The server already returns unit vectors, but normalizing again is cheap
    # and keeps cosine() a plain dot product whatever the model does.
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms < 1e-8] = 1.0
    return (vectors / norms).astype(np.float32)


# --------------------------------------------------------------------------- #
# public API (§4.7)
# --------------------------------------------------------------------------- #
def backend() -> str:
    return settings.embed_backend_resolved


def dim() -> int:
    current = backend()
    if current == "hash":
        return HASH_DIM
    if current == "server":
        return settings.embed_server_dim
    return 384


def embed_query(texts: list[str]) -> np.ndarray:
    current = backend()
    if current == "hash":
        return _hash_batch(texts)
    if current == "server":
        return _server_batch(texts, QWEN_TASK)
    return _live_batch(texts, "query: ")


def embed_passages(texts: list[str]) -> np.ndarray:
    current = backend()
    if current == "hash":
        return _hash_batch(texts)
    if current == "server":
        return _server_batch(texts, "")
    return _live_batch(texts, "passage: ")


def embed_one(text: str, *, as_query: bool = True) -> np.ndarray:
    fn = embed_query if as_query else embed_passages
    return fn([text])[0]


def to_blob(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def from_blob(blob: bytes | None) -> np.ndarray | None:
    if not blob:
        return None
    return np.frombuffer(blob, dtype=np.float32)


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Both sides are already normalized, so this is a dot product."""
    if a is None or b is None or a.shape != b.shape:
        return 0.0
    return float(np.dot(a, b))


def warmup() -> bool:
    try:
        embed_query(["test"])
        return True
    except Exception as exc:
        log.warning("embedding warmup failed: %s", exc)
        return False
