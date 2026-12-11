"""Embedding backends.

* ``fastembed``  – BAAI/bge-small-en-v1.5 via ONNX on CPU. Real dense semantic vectors. Used when installed.
* ``hashing``    – dependency-free fallback: signed feature hashing of word + character n-grams with domain
                   synonym expansion. Lexically fuzzy rather than truly semantic, which is why retrieval is
                   always *hybrid* (BM25 + dense): each covers the other's blind spots.
"""
from __future__ import annotations

import hashlib
import logging
import threading
from typing import Protocol

import numpy as np

from ..config import get_settings
from .text import SYNONYM_GROUPS, tokenize

log = logging.getLogger("autoinsight.embed")


class Embedder(Protocol):
    name: str
    dim: int

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


def _h(token: str, dim: int) -> tuple[int, float]:
    d = hashlib.blake2b(token.encode(), digest_size=8).digest()
    v = int.from_bytes(d, "little")
    return v % dim, 1.0 if (v >> 63) & 1 else -1.0


class HashingEmbedder:
    name = "hashing-1024"
    dim = 1024

    def __init__(self) -> None:
        self._syn: dict[str, list[str]] = {}
        for g in SYNONYM_GROUPS:
            for t in g:
                self._syn.setdefault(t, []).extend(sorted(g - {t}))

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        toks = tokenize(text)
        counts: dict[str, float] = {}
        for t in toks:
            counts[f"w:{t}"] = counts.get(f"w:{t}", 0) + 1
            for s in self._syn.get(t, ())[:6]:
                counts[f"w:{s}"] = counts.get(f"w:{s}", 0) + 0.25
            padded = f"^{t}$"
            for n in (3, 4):
                for i in range(len(padded) - n + 1):
                    k = f"c:{padded[i:i + n]}"
                    counts[k] = counts.get(k, 0) + 0.3
        for a, b in zip(toks, toks[1:]):
            counts[f"b:{a}_{b}"] = counts.get(f"b:{a}_{b}", 0) + 0.6
        for k, c in counts.items():
            i, sign = _h(k, self.dim)
            v[i] += sign * (1.0 + np.log(c)) if c >= 1 else sign * c
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return np.vstack([self._vec(t) for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._vec(text)


class FastEmbedder:
    dim = 384

    def __init__(self, model_name: str):
        from fastembed import TextEmbedding  # type: ignore

        self.name = f"fastembed:{model_name}"
        self._m = TextEmbedding(model_name=model_name)
        self.dim = len(next(iter(self._m.embed(["probe"]))))

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        arr = np.array(list(self._m.embed(texts)), dtype=np.float32)
        return arr / np.clip(np.linalg.norm(arr, axis=1, keepdims=True), 1e-9, None)

    def embed_query(self, text: str) -> np.ndarray:
        v = np.array(next(iter(self._m.query_embed([text]))), dtype=np.float32)
        return v / max(float(np.linalg.norm(v)), 1e-9)


_lock = threading.Lock()
_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    global _embedder
    with _lock:
        if _embedder is not None:
            return _embedder
        s = get_settings()
        backend = s.embedding_backend.lower()
        if backend in ("auto", "fastembed"):
            try:
                _embedder = FastEmbedder(s.fastembed_model)
                log.info("Embeddings: %s", _embedder.name)
                return _embedder
            except Exception as e:  # not installed, model download blocked, ...
                if backend == "fastembed":
                    raise
                log.warning("fastembed unavailable (%s); using hashing embedder", e)
        _embedder = HashingEmbedder()
        return _embedder


def reset_embedder() -> None:
    global _embedder
    _embedder = None


def to_blob(v: np.ndarray) -> bytes:
    return np.asarray(v, dtype=np.float32).tobytes()


def from_blob(b: bytes) -> np.ndarray:
    return np.frombuffer(b, dtype=np.float32)
