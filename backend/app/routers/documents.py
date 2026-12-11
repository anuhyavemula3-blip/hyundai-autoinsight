from __future__ import annotations

import hashlib
import os
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..models import Chunk, Document, DocumentFile, User, ensure_local_pdf
from ..rag import catalog
from ..rag.index import invalidate
from ..rag.ingest import process_document

router = APIRouter(prefix="/api", tags=["documents"])
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ingest")


SERVERLESS = bool(os.environ.get("VERCEL"))  # functions freeze after responding, so background threads never finish


def enqueue(doc_id: int) -> None:
    if SERVERLESS:
        process_document(doc_id)  # index inside the request; the PDF is small and the function allows 60 s
    else:
        _pool.submit(process_document, doc_id)


def doc_out(d: Document) -> dict:
    return {
        "id": d.id,
        "filename": d.filename,
        "title": d.title or Path(d.filename).stem,
        "model": d.model,
        "size_bytes": d.size_bytes,
        "pages": d.pages,
        "chunk_count": d.chunk_count,
        "status": d.status,
        "stage": d.stage,
        "progress": d.progress,
        "error": d.error,
        "variants": (d.meta or {}).get("variants", []),
        "uploaded_at": d.uploaded_at.isoformat(),
    }


def _clean_model(raw: str) -> str:
    raw = re.sub(r"\s+", " ", raw or "").strip()[:80]
    return catalog.canonical(raw) or raw


def _owned(db: Session, user: User, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if not doc or doc.user_id != user.id:
        raise HTTPException(404, "Document not found.")
    return doc


@router.get("/documents")
def list_documents(user: User = Depends(current_user), db: Session = Depends(get_db)):
    docs = db.scalars(select(Document).where(Document.user_id == user.id).order_by(Document.uploaded_at.desc())).all()
    return [doc_out(d) for d in docs]


@router.post("/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    model: str = Form(""),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    s = get_settings()
    name = os.path.basename(file.filename or "brochure.pdf")[:200] or "brochure.pdf"
    if not name.lower().endswith(".pdf"):
        raise HTTPException(415, "Only PDF brochures are supported.")

    limit = s.max_upload_mb * 1024 * 1024
    dest_dir = Path(s.upload_dir) / str(user.id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{uuid.uuid4().hex}.pdf"
    sha, size = hashlib.sha256(), 0
    try:
        with open(dest, "wb") as out:
            first = True
            while chunk := await file.read(1024 * 1024):
                if first and not chunk.startswith(b"%PDF-"):
                    raise HTTPException(415, "This file is not a valid PDF.")
                first = False
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"File is larger than {s.max_upload_mb} MB.")
                sha.update(chunk)
                out.write(chunk)
        if size == 0:
            raise HTTPException(422, "The file is empty.")
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise

    digest = sha.hexdigest()
    dup = db.scalar(select(Document).where(Document.user_id == user.id, Document.sha256 == digest))
    if dup:
        dest.unlink(missing_ok=True)
        raise HTTPException(409, f"You already uploaded this file as “{dup.filename}”.")

    doc = Document(
        user_id=user.id, filename=name, model=_clean_model(model), sha256=digest, size_bytes=size,
        storage_path=str(dest), status="queued", stage="Queued", progress=0, meta={},
        title=Path(name).stem.replace("_", " ").replace("-", " ").strip(),
    )
    db.add(doc)
    db.flush()
    db.add(DocumentFile(document_id=doc.id, data=dest.read_bytes()))
    db.commit()
    enqueue(doc.id)
    return doc_out(doc)


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return doc_out(_owned(db, user, doc_id))


class DocPatch(BaseModel):
    model: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=300)


@router.patch("/documents/{doc_id}")
def patch_document(doc_id: int, body: DocPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = _owned(db, user, doc_id)
    if body.title is not None:
        doc.title = body.title.strip()
    if body.model is not None:
        doc.model = _clean_model(body.model)
        for ch in db.scalars(select(Chunk).where(Chunk.document_id == doc.id)):
            ch.model = doc.model
    db.commit()
    invalidate(user.id)
    return doc_out(doc)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = _owned(db, user, doc_id)
    path = doc.storage_path
    db.delete(doc)
    db.commit()
    Path(path).unlink(missing_ok=True)
    invalidate(user.id)


@router.post("/documents/{doc_id}/reprocess")
def reprocess_document(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = _owned(db, user, doc_id)
    if doc.status == "processing":
        raise HTTPException(409, "This document is already being processed.")
    doc.status, doc.stage, doc.progress, doc.error = "queued", "Queued", 0, None
    db.commit()
    enqueue(doc.id)
    return doc_out(doc)


@router.get("/documents/{doc_id}/file")
def download_document(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    doc = _owned(db, user, doc_id)
    if not ensure_local_pdf(db, doc):
        raise HTTPException(410, "The stored file is no longer available. Upload it again.")
    return FileResponse(
        doc.storage_path, media_type="application/pdf", filename=doc.filename, content_disposition_type="inline"
    )


@router.get("/library")
def library_summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Vehicle models available to chat, used for suggestions and empty states."""
    rows = db.execute(
        select(Document.model, func.count(Document.id), func.coalesce(func.sum(Document.chunk_count), 0))
        .where(Document.user_id == user.id, Document.status == "ready")
        .group_by(Document.model)
    ).all()
    return {
        "models": [{"model": m or "Unlabelled", "documents": n, "passages": int(c)} for m, n, c in rows],
        "ready_documents": sum(n for _, n, _ in rows),
    }


def requeue_unfinished() -> None:
    """After a restart, resume anything that was interrupted mid-processing."""
    from ..db import session_factory

    with session_factory()() as db:
        for d in db.scalars(select(Document).where(Document.status.in_(["queued", "processing"]))):
            enqueue(d.id)
