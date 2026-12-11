from tests.conftest import wait_ready


def test_upload_validation(authed):
    assert authed.post("/api/documents", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415
    assert authed.post("/api/documents", files={"file": ("fake.pdf", b"not a pdf at all", "application/pdf")}).status_code == 415
    assert authed.post("/api/documents", files={"file": ("empty.pdf", b"", "application/pdf")}).status_code in (415, 422)


def test_processing_metadata(authed, library):
    docs = {d["id"]: d for d in authed.get("/api/documents").json()}
    alc = docs[library["alcazar"]]
    assert alc["status"] == "ready" and alc["model"] == "Alcazar"
    assert alc["pages"] >= 3 and alc["chunk_count"] >= 5 and alc["uploaded_at"]
    assert {"Executive", "Prestige", "Platinum", "Signature"} <= set(alc["variants"])
    assert docs[library["i20"]]["model"] == "i20"  # not confused with "i20 N Line"
    lib = authed.get("/api/library").json()
    assert {m["model"] for m in lib["models"]} >= {"Alcazar", "Creta", "i20", "Aura"}


def test_duplicate_upload_rejected(authed, pdfs, library):
    with open(pdfs["alcazar"], "rb") as fh:
        r = authed.post("/api/documents", files={"file": ("again.pdf", fh, "application/pdf")})
    assert r.status_code == 409


def test_image_only_pdf_fails_with_clear_message(authed, tmp_path):
    from reportlab.pdfgen import canvas

    p = tmp_path / "blank.pdf"
    c = canvas.Canvas(str(p)); c.rect(50, 50, 200, 200, fill=1); c.save()
    with open(p, "rb") as fh:
        d = authed.post("/api/documents", files={"file": ("blank.pdf", fh, "application/pdf")}).json()
    d = wait_ready(authed, d["id"])
    assert d["status"] == "failed" and "OCR" in d["error"]


def test_edit_model_and_delete(authed, pdfs, tmp_path):
    import shutil
    p = tmp_path / "Mystery.pdf"
    shutil.copy(pdfs["aura"], p)
    p.write_bytes(p.read_bytes() + b"\n% variation\n")
    with open(p, "rb") as fh:
        d = authed.post("/api/documents", files={"file": ("Mystery.pdf", fh, "application/pdf")}, data={"model": "i20 n line"}).json()
    assert d["model"] == "i20 N Line"
    d = wait_ready(authed, d["id"])
    r = authed.patch(f"/api/documents/{d['id']}", json={"model": "Verna"})
    assert r.json()["model"] == "Verna"
    assert authed.get(f"/api/documents/{d['id']}/file").headers["content-type"] == "application/pdf"
    assert authed.delete(f"/api/documents/{d['id']}").status_code == 204
    assert authed.get(f"/api/documents/{d['id']}").status_code == 404


def test_pdf_survives_loss_of_local_disk(authed, library):
    """On hosts with an ephemeral disk the PDF is restored from the database copy."""
    import os

    from app.db import session_factory
    from app.models import Document

    doc_id = next(iter(library.values()))
    with session_factory()() as db:
        path = db.get(Document, doc_id).storage_path
    os.remove(path)
    r = authed.get(f"/api/documents/{doc_id}/file")
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    assert os.path.exists(path)


def test_pdf_served_when_recorded_path_is_unusable(authed, library, tmp_path):
    """A document uploaded on another host records a path that does not exist here; the DB copy is still served."""
    from app.db import session_factory
    from app.models import Document

    doc_id = next(iter(library.values()))
    with session_factory()() as db:
        d = db.get(Document, doc_id)
        blocker = tmp_path / "blocker"
        blocker.write_text("a file, so nothing can be created beneath it")
        d.storage_path = str(blocker / "x.pdf")
        db.commit()
    r = authed.get(f"/api/documents/{doc_id}/file")
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
