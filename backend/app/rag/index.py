"""Per-user hybrid retriever: BM25 (with domain query expansion) + dense cosine, fused with Reciprocal Rank Fusion.

The index is rebuilt lazily from the database whenever a user's documents change, so the database stays the
single source of truth and the app can run on several workers/instances.
"""
from __future__ import annotations

import math
import threading
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Chunk, Document
from .embeddings import from_blob, get_embedder, to_blob
from .text import content_terms, expand_query, tokenize

RRF_K = 60


@dataclass
class Hit:
    chunk_id: int
    doc_id: int
    doc_title: str
    model: str
    page: int
    section: str
    kind: str
    text: str
    score: float = 0.0
    dense: float = 0.0
    bm25: float = 0.0


@dataclass
class SearchResult:
    hits: list[Hit]
    coverage: float  # share of the query's content terms present in the top hits
    best_dense: float


@dataclass
class _Entry:
    hit: Hit
    tf: Counter
    length: int


class UserIndex:
    def __init__(self, entries: list[_Entry], matrix: np.ndarray, embedder_name: str):
        self.entries = entries
        self.matrix = matrix
        self.embedder_name = embedder_name
        n = max(len(entries), 1)
        df: Counter = Counter()
        for e in entries:
            df.update(e.tf.keys())
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.avgdl = sum(e.length for e in entries) / n if entries else 1.0
        self.models = sorted({e.hit.model for e in entries if e.hit.model})

    # -- scoring ---------------------------------------------------------------------------------------------------
    def _bm25(self, q: dict[str, float], mask: np.ndarray, k1: float = 1.4, b: float = 0.75) -> np.ndarray:
        scores = np.zeros(len(self.entries), dtype=np.float32)
        for i, e in enumerate(self.entries):
            if not mask[i]:
                continue
            s = 0.0
            for t, w in q.items():
                f = e.tf.get(t)
                if f:
                    s += w * self.idf.get(t, 0.0) * f * (k1 + 1) / (f + k1 * (1 - b + b * e.length / self.avgdl))
            scores[i] = s
        return scores

    def search(self, query: str, top_k: int = 8, models: list[str] | None = None, kinds: set[str] | None = None) -> SearchResult:
        if not self.entries:
            return SearchResult([], 0.0, 0.0)
        wanted = {m.casefold() for m in models} if models else None
        mask = np.array(
            [
                (wanted is None or e.hit.model.casefold() in wanted) and (kinds is None or e.hit.kind in kinds)
                for e in self.entries
            ]
        )
        if not mask.any():
            return SearchResult([], 0.0, 0.0)

        bm = self._bm25(expand_query(query), mask)
        qv = get_embedder().embed_query(query)
        dense = self.matrix @ qv if self.matrix.shape[1] == qv.shape[0] else np.zeros(len(self.entries), dtype=np.float32)
        dense = np.where(mask, dense, -1.0)

        pool = min(40, int(mask.sum()))
        r_bm = [i for i in np.argsort(-bm)[:pool] if bm[i] > 0]
        r_de = list(np.argsort(-dense)[:pool])
        fused: dict[int, float] = {}
        for ranks, weight in ((r_bm, 1.0), (r_de, 0.9)):
            for rank, i in enumerate(ranks):
                fused[i] = fused.get(i, 0.0) + weight / (RRF_K + rank + 1)

        order = sorted(fused, key=fused.get, reverse=True)
        hits: list[Hit] = []
        per_page: Counter = Counter()
        for i in order:
            h = self.entries[i].hit
            if per_page[(h.doc_id, h.page)] >= 3:  # keep results spread across pages
                continue
            per_page[(h.doc_id, h.page)] += 1
            hits.append(
                Hit(**{**h.__dict__, "score": float(fused[i]), "dense": float(dense[i]), "bm25": float(bm[i])})
            )
            if len(hits) >= top_k:
                break

        terms = content_terms(query)
        if terms and hits:
            blob = " ".join(tokenize(" ".join(h.text for h in hits[:4])))
            present = sum(1 for t in terms if t in blob.split())
            coverage = present / len(terms)
        else:
            coverage = 0.0
        return SearchResult(hits, coverage, float(max((h.dense for h in hits), default=0.0)))


# ---------- cache --------------------------------------------------------------------------------------------------

_cache: dict[int, UserIndex] = {}
_lock = threading.Lock()


def invalidate(user_id: int) -> None:
    with _lock:
        _cache.pop(user_id, None)


def get_index(db: Session, user_id: int) -> UserIndex:
    with _lock:
        idx = _cache.get(user_id)
    if idx is not None and idx.embedder_name == get_embedder().name:
        return idx

    embedder = get_embedder()
    rows = db.execute(
        select(Chunk, Document.title, Document.filename)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.user_id == user_id, Document.status == "ready")
        .order_by(Chunk.document_id, Chunk.ordinal)
    ).all()

    entries: list[_Entry] = []
    vecs: list[np.ndarray | None] = []
    stale: list[int] = []
    for ch, title, fname in rows:
        hit = Hit(ch.id, ch.document_id, title or fname, ch.model, ch.page, ch.section, ch.kind, ch.text)
        blob = f"{ch.model} {ch.section} {ch.text}"
        toks = tokenize(blob)
        entries.append(_Entry(hit, Counter(toks), len(toks)))
        v = from_blob(ch.embedding) if ch.embedding else None
        if v is None or v.shape[0] != embedder.dim:
            stale.append(len(vecs))
            vecs.append(None)
        else:
            vecs.append(v)

    if stale:  # embedding backend changed since indexing: re-embed those chunks and persist
        chunk_by_id = {ch.id: ch for ch, _, _ in rows}
        texts = [f"{entries[i].hit.model} | {entries[i].hit.section} | {entries[i].hit.kind}\n{entries[i].hit.text}" for i in stale]
        new = embedder.embed_documents(texts)
        for j, i in enumerate(stale):
            vecs[i] = new[j]
            chunk_by_id[entries[i].hit.chunk_id].embedding = to_blob(new[j])
        db.commit()

    matrix = np.vstack(vecs).astype(np.float32) if vecs else np.zeros((0, embedder.dim), dtype=np.float32)
    idx = UserIndex(entries, matrix, embedder.name)
    with _lock:
        _cache[user_id] = idx
    return idx
