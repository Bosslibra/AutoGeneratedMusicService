import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="agms-test-")
os.environ["AGMS_DATA_DIR"] = _tmp
os.environ["AGMS_WORKER_ENABLED"] = "false"  # tests drive the worker explicitly
os.environ["AGMS_DEFAULT_PROVIDER"] = "demo"
os.environ["AGMS_QC_MIN_DURATION_S"] = "20"

import uuid  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def artist(client):
    r = client.post(
        "/api/artists",
        json={"name": f"Test {uuid.uuid4().hex[:6]}", "genres": ["ambient"], "processing_profile": "ambient", "weekly_cap": 100},
    )
    assert r.status_code == 201, r.text
    return r.json()
