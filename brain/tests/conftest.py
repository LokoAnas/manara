import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# tests always run against a throwaway database in mock mode, on the hash
# backend, so a local .env pointing at the Lemonade laptop cannot drag the
# suite onto the network
os.environ["AI_MODE"] = "mock"
os.environ["EMBED_BACKEND"] = "hash"
os.environ["DB_PATH"] = str(Path(tempfile.mkdtemp(prefix="lf-test-")) / "test.db")

import pytest  # noqa: E402

from app import db  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    db.reset_db()
    yield
