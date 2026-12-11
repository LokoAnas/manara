"""SQLite access. One module-level connection, serialised by sqlite itself.

WAL + check_same_thread=False is enough for a single-laptop demo with a handful
of phones. Every helper returns plain dicts so modules never leak Row objects.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable, Sequence

from .config import settings

_conn: sqlite3.Connection | None = None
_lock = threading.RLock()

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


def connect() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            settings.db_file.parent.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(
                settings.db_file, check_same_thread=False, isolation_level=None
            )
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA foreign_keys=ON")
            _conn.execute("PRAGMA busy_timeout=5000")
        return _conn


def init_db() -> None:
    conn = connect()
    with _lock:
        conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))


def reset_db() -> None:
    """Drop every table and recreate the schema (demo controller)."""
    conn = connect()
    with _lock:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        for row in rows:
            conn.execute(f"DROP TABLE IF EXISTS {row['name']}")
    init_db()


def q(sql: str, params: Sequence[Any] | dict[str, Any] = ()) -> list[dict]:
    with _lock:
        cur = connect().execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def q1(sql: str, params: Sequence[Any] | dict[str, Any] = ()) -> dict | None:
    rows = q(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: Sequence[Any] | dict[str, Any] = ()) -> int:
    """Run a write. Returns lastrowid (insert) or rowcount (update/delete)."""
    with _lock:
        cur = connect().execute(sql, params)
        return cur.lastrowid if cur.lastrowid else cur.rowcount


def executemany(sql: str, rows: Iterable[Sequence[Any]]) -> None:
    with _lock:
        connect().executemany(sql, list(rows))


def insert(table: str, data: dict[str, Any]) -> int:
    cols = ", ".join(data)
    marks = ", ".join("?" for _ in data)
    return execute(
        f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(data.values())
    )


def update(table: str, row_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{k}=?" for k in data)
    execute(f"UPDATE {table} SET {sets} WHERE id=?", [*data.values(), row_id])


def next_public_code(prefix: str, table: str) -> str:
    """N-0042 / H-0007. Counts locally created rows only (imports keep theirs)."""
    row = q1(
        f"SELECT public_code FROM {table} WHERE public_code LIKE ? "
        f"ORDER BY CAST(SUBSTR(public_code, ?) AS INTEGER) DESC LIMIT 1",
        (f"{prefix}-%", len(prefix) + 2),
    )
    n = 0
    if row:
        try:
            n = int(row["public_code"].split("-")[-1])
        except ValueError:
            n = 0
    return f"{prefix}-{n + 1:04d}"
