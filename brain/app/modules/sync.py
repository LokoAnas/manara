"""WP9 - node sync via a signed .lfb bundle on a USB stick.

Format:  LFB1 <node_id> <created_at> <hmac_sha256_hex>\n  +  base64(gzip(json))
The HMAC covers the base64 payload and is keyed with SYNC_HMAC_KEY, so a
bundle from outside the district is rejected.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import json
import logging

from .. import db
from ..config import settings
from ..events import publish
from ..util import hours_ago, iso

log = logging.getLogger("leuchtfeuer.sync")

HEADER = "LFB1"
EXPORT_WINDOW_HOURS = 72
DEDUPE_WINDOW_HOURS = 48
URGENCY_RANK = {"critical": 3, "high": 2, "normal": 1, "low": 0}


class BundleError(ValueError):
    pass


def _sign(payload_b64: str, key: str | None = None) -> str:
    secret = (key or settings.sync_hmac_key).encode()
    return hmac.new(secret, payload_b64.encode(), hashlib.sha256).hexdigest()


def pack(data: dict, key: str | None = None) -> bytes:
    payload = base64.b64encode(gzip.compress(json.dumps(data, ensure_ascii=False).encode())).decode()
    header = f"{HEADER} {data['node_id']} {data['created_at']} {_sign(payload, key)}\n"
    return (header + payload).encode()


def unpack(blob: bytes, key: str | None = None) -> dict:
    try:
        text = blob.decode()
        header, payload = text.split("\n", 1)
        marker, node_id, created_at, signature = header.split(" ")
    except Exception as exc:
        raise BundleError("Datei ist kein Leuchtfeuer-Bundle.") from exc
    if marker != HEADER:
        raise BundleError("Unbekanntes Bundle-Format.")
    if not hmac.compare_digest(signature, _sign(payload.strip(), key)):
        raise BundleError("Bundle stammt nicht aus unserem Bezirk (Signatur ungültig).")
    data = json.loads(gzip.decompress(base64.b64decode(payload.strip())).decode())
    data.setdefault("node_id", node_id)
    data.setdefault("created_at", created_at)
    return data


# --------------------------------------------------------------------------- #
# export
# --------------------------------------------------------------------------- #
def export_data(hours: int = EXPORT_WINDOW_HOURS) -> dict:
    since = hours_ago(hours)
    return {
        "node_id": settings.node_id,
        "node_name": settings.node_name,
        "created_at": iso(),
        "needs": db.q("SELECT * FROM needs WHERE created_at >= ?", (since,)),
        "helpers": db.q("SELECT * FROM helpers WHERE created_at >= ?", (since,)),
        "notices": db.q("SELECT * FROM notices WHERE created_at >= ?", (since,)),
        "tasks": db.q("SELECT * FROM tasks WHERE created_at >= ?", (since,)),
    }


def export_bundle(hours: int = EXPORT_WINDOW_HOURS) -> tuple[str, bytes]:
    data = export_data(hours)
    blob = pack(data)
    db.insert(
        "sync_log",
        {
            "ts": iso(), "direction": "export", "peer_node": None,
            "counts": json.dumps({k: len(data[k]) for k in ("needs", "helpers", "notices", "tasks")}),
            "conflicts": "[]",
        },
    )
    filename = f"{settings.node_id}-{iso().replace(':', '').replace('-', '')}.lfb"
    return filename, blob


# --------------------------------------------------------------------------- #
# import
# --------------------------------------------------------------------------- #
def _node_prefix(node_id: str) -> str:
    return (node_id or "ext").split("-")[0][:3].upper()


async def import_bundle(blob: bytes) -> dict:
    data = unpack(blob)
    peer = data.get("node_id", "unknown")
    prefix = _node_prefix(peer)
    report = {
        "peer_node": peer,
        "peer_name": data.get("node_name", peer),
        "imported": {"needs": 0, "helpers": 0, "notices": 0},
        "duplicates": [],
        "conflicts": [],
        "skipped": 0,
    }

    helper_id_map: dict[int, int] = {}

    for helper in data.get("helpers", []):
        code = f"{prefix}-{helper['public_code']}"
        existing_same_node = db.q1("SELECT * FROM helpers WHERE public_code = ?", (code,))
        if existing_same_node:
            helper_id_map[helper["id"]] = existing_same_node["id"]
            report["skipped"] += 1
            continue
        local = db.q1("SELECT * FROM helpers WHERE identity_hash = ?", (helper["identity_hash"],))
        if local:
            helper_id_map[helper["id"]] = local["id"]
            foreign_busy = helper.get("status") == "busy"
            local_busy = db.q1(
                "SELECT COUNT(*) AS n FROM tasks WHERE helper_id = ? AND status IN ('confirmed','accepted')",
                (local["id"],),
            )["n"] > 0
            if foreign_busy and local_busy:
                report["conflicts"].append(
                    {
                        "type": "helper_double_booked", "name": local["name"],
                        "local_code": local["public_code"], "peer_code": helper["public_code"],
                        "message": f"{local['name']} ist in {report['peer_name']} und hier eingeteilt – bitte entscheiden.",
                    }
                )
            continue
        new_id = db.insert(
            "helpers",
            {
                **{k: helper[k] for k in (
                    "created_at", "name", "contact", "identity_hash", "raw_skills", "skills",
                    "languages", "has_car", "available_until", "lat", "lon", "status", "consent",
                ) if k in helper},
                "public_code": code,
                "origin_node": peer,
            },
        )
        helper_id_map[helper["id"]] = new_id
        report["imported"]["helpers"] += 1

    for need in data.get("needs", []):
        code = f"{prefix}-{need['public_code']}"
        if db.q1("SELECT id FROM needs WHERE public_code = ?", (code,)):
            report["skipped"] += 1
            continue
        duplicate = None
        if need.get("dedupe_key"):
            duplicate = db.q1(
                "SELECT * FROM needs WHERE dedupe_key = ? AND created_at >= ? AND duplicate_of IS NULL "
                "ORDER BY id LIMIT 1",
                (need["dedupe_key"], hours_ago(DEDUPE_WINDOW_HOURS)),
            )
        new_id = db.insert(
            "needs",
            {
                **{k: need[k] for k in (
                    "created_at", "updated_at", "reporter_lang", "raw_text", "summary_de",
                    "category", "urgency", "urgency_reason", "person_name", "address", "floor",
                    "lat", "lon", "lives_alone", "age", "person_lang", "contact", "consent",
                    "status", "dedupe_key",
                ) if k in need},
                "public_code": code,
                "source": "import",
                "origin_node": peer,
                "duplicate_of": duplicate["id"] if duplicate else None,
            },
        )
        report["imported"]["needs"] += 1
        if duplicate:
            # keep the higher urgency on the surviving case
            if URGENCY_RANK.get(need.get("urgency", "low"), 0) > URGENCY_RANK.get(duplicate["urgency"], 0):
                db.update("needs", duplicate["id"], {"urgency": need["urgency"], "updated_at": iso()})
            report["duplicates"].append(
                {
                    "local_code": duplicate["public_code"], "peer_code": need["public_code"],
                    "summary_de": duplicate["summary_de"], "address": duplicate.get("address"),
                }
            )

    for notice in data.get("notices", []):
        exists = db.q1(
            "SELECT id FROM notices WHERE origin_node = ? AND number = ?", (peer, notice["number"])
        )
        if exists:
            report["skipped"] += 1
            continue
        db.insert(
            "notices",
            {
                "number": 1000 + int(notice["number"]),  # keep foreign numbering apart from ours
                "kind": notice["kind"], "text_de": notice["text_de"],
                "created_at": notice["created_at"], "is_active": 0,  # read-only, not shown to citizens
                "origin_node": peer,
            },
        )
        report["imported"]["notices"] += 1

    db.insert(
        "sync_log",
        {
            "ts": iso(), "direction": "import", "peer_node": peer,
            "counts": json.dumps(report["imported"]),
            "conflicts": json.dumps(report["conflicts"], ensure_ascii=False),
        },
    )
    await publish("sync.imported", report)
    return report


def history(limit: int = 10) -> list[dict]:
    return db.q("SELECT * FROM sync_log ORDER BY id DESC LIMIT ?", (limit,))
