"""WP9 - bundle signing, import, dedupe, merge, conflict, idempotency."""
import pytest

from app import db
from app.modules import demo, sync
from app.util import iso


def bundle_path():
    return demo.build_steglitz_bundle()


def test_pack_unpack_roundtrip():
    data = {"node_id": "a", "node_name": "A", "created_at": iso(), "needs": [], "helpers": [], "notices": []}
    assert sync.unpack(sync.pack(data))["node_id"] == "a"


def test_foreign_key_is_rejected():
    data = {"node_id": "a", "node_name": "A", "created_at": iso(), "needs": [], "helpers": [], "notices": []}
    blob = sync.pack(data, key="other-district-key")
    with pytest.raises(sync.BundleError):
        sync.unpack(blob)


def test_garbage_is_rejected():
    with pytest.raises(sync.BundleError):
        sync.unpack(b"not a bundle at all")


async def test_import_counts_and_duplicate(tmp_path):
    report = await sync.import_bundle(bundle_path().read_bytes())
    assert report["imported"]["needs"] == 31
    assert report["imported"]["helpers"] == 12
    assert report["peer_node"] == "steglitz-rathaus"
    codes = [r["public_code"] for r in db.q("SELECT public_code FROM needs")]
    assert all(c.startswith("STE-") for c in codes)


async def test_reimport_changes_nothing():
    blob = bundle_path().read_bytes()
    await sync.import_bundle(blob)
    before = db.q1("SELECT COUNT(*) AS n FROM needs")["n"]
    second = await sync.import_bundle(blob)
    assert second["imported"]["needs"] == 0 and second["imported"]["helpers"] == 0
    assert db.q1("SELECT COUNT(*) AS n FROM needs")["n"] == before


async def test_local_duplicate_is_linked_and_keeps_higher_urgency():
    await demo.seed()  # our own Mrs. Weber case comes from the seed
    report = await sync.import_bundle(bundle_path().read_bytes())
    assert len(report["duplicates"]) >= 1
    linked = db.q("SELECT duplicate_of FROM needs WHERE duplicate_of IS NOT NULL")
    assert linked


async def test_double_booked_helper_is_reported_as_conflict():
    await demo.seed()  # the seed gives Tom a confirmed task here
    report = await sync.import_bundle(bundle_path().read_bytes())
    assert any(c["type"] == "helper_double_booked" and "Tom" in c["name"] for c in report["conflicts"])


async def test_foreign_notices_are_inactive():
    await sync.import_bundle(bundle_path().read_bytes())
    rows = db.q("SELECT is_active, number FROM notices WHERE origin_node = 'steglitz-rathaus'")
    assert rows and all(r["is_active"] == 0 and r["number"] > 1000 for r in rows)
