import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="autoinsight-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(Path(_tmp, "uploads"))
os.environ["EMBEDDING_BACKEND"] = "hashing"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""  # tests never call a live model, whatever is in .env
os.environ["FRONTEND_DIST"] = str(Path(_tmp, "nodist"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from tests.make_fixtures import build_all  # noqa: E402


@pytest.fixture(scope="session")
def pdfs(tmp_path_factory):
    return build_all(tmp_path_factory.mktemp("pdfs"))


@pytest.fixture(scope="session")
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def authed(client):
    r = client.post("/api/auth/register", json={"email": "tester@example.com", "password": "Passw0rdTest", "name": "Tester"})
    assert r.status_code == 201, r.text
    return client


def wait_ready(client, doc_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = client.get(f"/api/documents/{doc_id}").json()
        if d["status"] in ("ready", "failed"):
            return d
        time.sleep(0.3)
    raise AssertionError("document did not finish processing")


@pytest.fixture(scope="session")
def library(authed, pdfs):
    ids = {}
    for name, path in pdfs.items():
        with open(path, "rb") as fh:
            r = authed.post("/api/documents", files={"file": (path.name, fh, "application/pdf")})
        assert r.status_code == 201, r.text
        ids[name] = r.json()["id"]
    for i in ids.values():
        assert wait_ready(authed, i)["status"] == "ready"
    return ids
