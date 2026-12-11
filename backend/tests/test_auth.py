from fastapi.testclient import TestClient


def test_protected_routes_require_login(client):
    fresh = TestClient(client.app)
    for path in ["/api/documents", "/api/conversations", "/api/library", "/api/auth/me"]:
        assert fresh.get(path).status_code == 401


def test_register_login_logout_flow(client):
    c = TestClient(client.app)
    assert c.post("/api/auth/register", json={"email": "a@example.com", "password": "short"}).status_code == 422
    assert c.post("/api/auth/register", json={"email": "a@example.com", "password": "alllettersnodigits"}).status_code == 422
    r = c.post("/api/auth/register", json={"email": "A@Example.com", "password": "Passw0rdTest"})
    assert r.status_code == 201 and r.json()["email"] == "a@example.com"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert c.get("/api/auth/me").status_code == 200
    assert c.post("/api/auth/register", json={"email": "a@example.com", "password": "Passw0rdTest"}).status_code == 409
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").status_code == 401
    assert c.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong-pass1"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "a@example.com", "password": "Passw0rdTest"}).status_code == 200
    assert c.get("/api/auth/me").status_code == 200


def test_login_rate_limited(client):
    c = TestClient(client.app)
    codes = [c.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope1"}).status_code for _ in range(10)]
    assert codes[0] == 401 and codes[-1] == 429


def test_users_cannot_see_each_others_documents(client, pdfs):
    a, b = TestClient(client.app), TestClient(client.app)
    a.post("/api/auth/register", json={"email": "owner@example.com", "password": "Passw0rdTest"})
    b.post("/api/auth/register", json={"email": "intruder@example.com", "password": "Passw0rdTest"})
    p = pdfs["aura"]
    with open(p, "rb") as fh:
        doc = a.post("/api/documents", files={"file": (p.name, fh, "application/pdf")}).json()
    assert b.get(f"/api/documents/{doc['id']}").status_code == 404
    assert b.get(f"/api/documents/{doc['id']}/file").status_code == 404
    assert b.delete(f"/api/documents/{doc['id']}").status_code == 404
    assert b.get("/api/documents").json() == []
