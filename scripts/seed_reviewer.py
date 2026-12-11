"""Upload the brochures to a deployed AutoInsight and wait until they are indexed.

    REVIEWER_EMAIL=... REVIEWER_PASSWORD=... python scripts/seed_reviewer.py https://your-app.onrender.com [brochures_dir] [--ask]

Standard library only. Safe to re-run: files already uploaded are skipped. --ask sends one test question.
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    base = args[0].rstrip("/")
    folder = Path(args[1] if len(args) > 1 else Path(__file__).resolve().parent.parent / "brochures")
    email, password = os.environ.get("REVIEWER_EMAIL"), os.environ.get("REVIEWER_PASSWORD")
    if not email or not password:
        print("Set REVIEWER_EMAIL and REVIEWER_PASSWORD in the environment.")
        return 2

    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(path: str, data: bytes | None = None, headers: dict | None = None, timeout: int = 120):
        req = urllib.request.Request(base + path, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
        try:
            with op.open(req, timeout=timeout) as r:
                body = r.read()
                return r.status, (json.loads(body) if body[:1] in b"{[" else body)
        except urllib.error.HTTPError as e:
            body = e.read()
            try:
                return e.code, json.loads(body)
            except ValueError:
                return e.code, body

    def jpost(path: str, obj: dict):
        return call(path, json.dumps(obj).encode(), {"Content-Type": "application/json"})

    print("Waiting for the service (free instances take up to ~1 minute to wake)...")
    for _ in range(40):
        try:
            if call("/api/health", timeout=30)[0] == 200:
                break
        except Exception:
            pass
        time.sleep(5)
    else:
        print("Service did not respond.")
        return 1

    code, _ = jpost("/api/auth/login", {"email": email, "password": password})
    if code != 200:
        code, body = jpost("/api/auth/register", {"email": email, "password": password, "name": "Demo reviewer"})
        if code not in (200, 201):
            print("Could not sign in or register:", code, body)
            return 1
    print("Signed in as", email)

    for pdf in sorted(folder.glob("*.pdf")):
        boundary = uuid.uuid4().hex
        parts = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{pdf.name}"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode() + pdf.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        code, body = call("/api/documents", parts, {"Content-Type": f"multipart/form-data; boundary={boundary}"}, timeout=300)
        print(f"  {pdf.name}: {'uploaded' if code == 201 else 'skipped (already there)' if code == 409 else f'error {code} {body}'}")

    for _ in range(120):
        _, docs = call("/api/documents")
        pending = [d for d in docs if d["status"] in ("queued", "processing")]
        if not pending:
            break
        print("  indexing:", ", ".join(f'{d["filename"]} {d["progress"]}%' for d in pending))
        time.sleep(8)
    _, docs = call("/api/documents")
    for d in docs:
        print(f'  {d["filename"]}: {d["status"]}, {d["pages"]} pages, {d["chunk_count"]} passages, model={d["model"] or "-"}')
    ok = bool(docs) and all(d["status"] == "ready" for d in docs)

    if "--ask" in sys.argv and ok:
        _, conv = jpost("/api/conversations", {})
        code, res = jpost(f'/api/conversations/{conv["id"]}/messages', {"content": "What are the key features of Hyundai Alcazar?"})
        m = res.get("assistant_message", {}) if isinstance(res, dict) else {}
        print("Chat test:", code, "mode =", m.get("mode"), "support =", m.get("support"), "sources =", len(m.get("sources", [])))
        print((m.get("content") or "")[:300])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
