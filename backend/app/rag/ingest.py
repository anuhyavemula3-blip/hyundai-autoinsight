"""PDF -> structured chunks -> embeddings -> database.

Brochures mix prose, spec tables and variant-by-feature matrices. Each is handled on its own:

* prose           -> section-aware chunks (~900 chars, one overlapping line)
* ruled tables    -> rows rewritten as "Feature — Variant: value; ..." so a row is self-contained text
* text matrices   -> lines like "Sunroof  – – ● ●" under a header of variant names are recovered the same way
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..db import session_factory
from ..models import Chunk, Document, ensure_local_pdf
from . import catalog
from .embeddings import get_embedder, to_blob

log = logging.getLogger("autoinsight.ingest")

TARGET_CHARS = 900
MAX_TABLE_CHARS = 1400

YES_MARKS = {"●", "•", "✓", "✔", "√", "■", "◉", "⬤", "yes", "y", "std", "standard", "available", "s"}
OPT_MARKS = {"○", "□", "◯", "optional", "opt"}
NO_MARKS = {"–", "-", "—", "✗", "✘", "×", "x", "no", "na", "n/a", "nil", "not available", "‑", "−"}
_PUA = re.compile(r"^[-]$")

SECTION_WORDS = {
    "safety", "comfort", "convenience", "comfort & convenience", "interior", "exterior", "technology",
    "infotainment", "engine", "performance", "specifications", "technical specifications", "dimensions",
    "features", "key features", "variants", "colours", "colors", "transmission", "connectivity",
    "driver assistance", "adas", "hyundai smartsense", "highlights", "design", "capacity", "wheels & tyres",
}


@dataclass
class Draft:
    page: int
    kind: str
    section: str
    text: str


@dataclass
class ParseResult:
    drafts: list[Draft] = field(default_factory=list)
    variants: list[str] = field(default_factory=list)
    pages: int = 0
    chars: int = 0
    first_pages_text: str = ""


def norm_mark(cell: str | None) -> str:
    c = (cell or "").replace("\n", " ").strip()
    k = c.casefold()
    if k in YES_MARKS or _PUA.match(c) or re.fullmatch(r"\(cid:\d+\)", k):
        return "Yes"
    if k in OPT_MARKS:
        return "Optional"
    if k in NO_MARKS or c == "":
        return "No" if c else ""
    return c


def _is_mark(tok: str) -> bool:
    k = tok.casefold()
    return k in YES_MARKS - {"s"} or k in OPT_MARKS or k in NO_MARKS - {"x"} or bool(_PUA.match(tok)) or k in {"s", "o"}


# ---------- tables -------------------------------------------------------------------------------------------------

_NOT_VARIANTS = {"mt", "at", "ivt", "dct", "amt", "imt", "dct/at", "-", "–", "yes", "no"}


def _valid_variant(v: str) -> bool:
    """Reject glyph garbage (private-use / lone surrogates / control chars) and transmission codes mistaken for trims."""
    v = (v or "").strip()
    if not v or (len(v) < 2 and not v.isupper()) or v.casefold() in _NOT_VARIANTS:
        return False
    if any(0xD800 <= ord(ch) <= 0xDFFF or 0xE000 <= ord(ch) <= 0xF8FF or ord(ch) < 32 or ord(ch) == 0xFFFD for ch in v):
        return False
    return any(ch.isalnum() for ch in v)


def _clean_cell(c: str | None) -> str:
    return re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip()


def _looks_like_variant_header(cols: list[str], body: list[list[str]]) -> bool:
    """Columns are variants if they use known trim names, or the body is mostly availability marks (●/–/Yes/No)."""
    cs = [c for c in cols if c]
    if len(cs) < 2 or any(len(c) > 22 or re.fullmatch(r"[\d.,\s]+", c) for c in cs):
        return False
    known = {v.casefold() for v in catalog.KNOWN_VARIANTS}
    if sum(1 for c in cs if c.casefold() in known) >= 2:
        return True
    cells = [c for r in body for c in r[1:] if c]
    if not cells:
        return False
    marks = sum(1 for c in cells if norm_mark(c) in ("Yes", "No", "Optional"))
    return marks / len(cells) >= 0.6


def table_to_chunks(rows: list[list[str | None]], page: int, section: str) -> tuple[list[Draft], list[str]]:
    grid = [[_clean_cell(c) for c in r] for r in rows if r and any(_clean_cell(c) for c in r)]
    if len(grid) < 2:
        return [], []
    width = max(len(r) for r in grid)
    grid = [r + [""] * (width - len(r)) for r in grid]
    header, body = grid[0], grid[1:]
    variants: list[str] = []
    lines: list[str] = []

    if width == 2:
        for k, v in grid:
            if k and v:
                lines.append(f"{k}: {v}")
            elif k or v:
                lines.append(k or v)
        title = "Specification table"
    else:
        cols = header[1:]
        is_matrix = _looks_like_variant_header(cols, body)
        qualifier = is_matrix and cols and not cols[0]  # unlabeled first column holds a sub-label ("6 seater", "Driver & passenger")
        if is_matrix:
            variants = [c for c in cols if c and _valid_variant(c)]
        last_label = ""
        for r in body:
            label = r[0] or last_label
            if r[0]:
                last_label = r[0]
            cells = r[1:]
            if not any(cells):
                if label:
                    lines.append(label)  # sub-heading row
                continue
            row_cols = cols
            if qualifier:
                if cells[0] and label:
                    label = f"{label} ({cells[0]})"
                cells, row_cols = cells[1:], cols[1:]
            parts = []
            for h, c in zip(row_cols, cells):
                if not c or (is_matrix and not _valid_variant(h)):
                    continue
                parts.append(f"{h or 'Value'}: {norm_mark(c) if is_matrix else c}")
            if parts and label:
                lines.append(f"{label} — " + "; ".join(parts))
            elif parts:
                lines.append("; ".join(parts))
        title = "Variant feature matrix" if is_matrix else "Specification table"
        if header[0]:
            title += f" ({header[0]})"
        title += f" — columns: {', '.join(c for c in cols if c and (not is_matrix or _valid_variant(c)))}"

    drafts: list[Draft] = []
    buf: list[str] = []
    size = 0
    for ln in lines:
        if size + len(ln) > MAX_TABLE_CHARS and buf:
            drafts.append(Draft(page, "table", section, title + "\n" + "\n".join(buf)))
            buf, size = [], 0
        buf.append(ln)
        size += len(ln) + 1
    if buf:
        drafts.append(Draft(page, "table", section, title + "\n" + "\n".join(buf)))
    return drafts, variants


# ---------- text matrices (variant columns rendered as plain text) -----------------------------------------------

_VARIANT_RX = re.compile(
    "|".join(re.escape(v) for v in sorted(catalog.KNOWN_VARIANTS, key=len, reverse=True) if len(v) > 2),
    re.I,
)


def _header_variants(line: str) -> list[str] | None:
    found = _VARIANT_RX.findall(line)
    if len(found) < 3:
        return None
    remainder = _VARIANT_RX.sub("", line).strip(" \t|/,-")
    return found if len(remainder) <= 12 else None


def parse_text_matrix(lines: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Returns (matrix_rows, variants, leftover_lines)."""
    rows: list[str] = []
    leftover: list[str] = []
    header: list[str] | None = None
    variants: list[str] = []
    misses = 0
    for ln in lines:
        hv = _header_variants(ln)
        if hv:
            header, misses = hv, 0
            variants.extend(v for v in hv if v not in variants)
            continue
        if header:
            toks = ln.split()
            marks: list[str] = []
            while toks and _is_mark(toks[-1]):
                marks.insert(0, toks.pop())
            label = " ".join(toks).strip(" :")
            if len(marks) == len(header) and len(label) >= 3:
                rows.append(f"{label} — " + "; ".join(f"{h}: {norm_mark(m) or m}" for h, m in zip(header, marks)))
                misses = 0
                continue
            misses += 1
            if misses >= 4:
                header = None
        leftover.append(ln)
    return rows, variants, leftover


# ---------- prose --------------------------------------------------------------------------------------------------

def _is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 60 or s.endswith((".", ",", ";")):
        return False
    if s.casefold() in SECTION_WORDS:
        return True
    letters = re.sub(r"[^A-Za-z]", "", s)
    return len(letters) >= 4 and s.upper() == s and len(s.split()) <= 6 and not re.search(r"\d{3,}", s)


def chunk_lines(lines: list[str], page: int, section: str) -> tuple[list[Draft], str]:
    drafts: list[Draft] = []
    buf: list[str] = []
    size = 0

    def flush(keep_overlap: bool = False) -> None:
        nonlocal buf, size
        text = "\n".join(buf).strip()
        if len(text) >= 25:
            drafts.append(Draft(page, "text", section, text))
        tail = buf[-1] if (keep_overlap and buf and len(buf[-1]) < 200) else ""
        buf, size = ([tail] if tail else []), len(tail)

    for raw in lines:
        ln = re.sub(r"^[•●▪■◦\-–]\s+", "- ", raw.strip())
        if not ln:
            continue
        if _is_heading(ln):
            flush()
            section = ln.title()
            continue
        buf.append(ln)
        size += len(ln) + 1
        if size >= TARGET_CHARS:
            flush(keep_overlap=True)
    flush()
    return drafts, section


# ---------- PDF ----------------------------------------------------------------------------------------------------

def _norm_line(ln: str) -> str:
    return re.sub(r"\d+", "#", ln.strip().casefold())


def parse_pdf(path: str | Path, on_page=None) -> ParseResult:
    res = ParseResult()
    section = ""
    seen_variants: list[str] = []
    pages_data: list[tuple[str, list]] = []

    with pdfplumber.open(str(path)) as pdf:
        res.pages = len(pdf.pages)
        for i, page in enumerate(pdf.pages, start=1):
            try:
                tables = page.find_tables()
            except Exception:
                tables = []
            text_page = page
            for t in tables:
                try:
                    text_page = text_page.outside_bbox(t.bbox)
                except Exception:
                    pass
            try:
                text = text_page.extract_text(x_tolerance=2, y_tolerance=3) or ""
            except Exception:
                text = ""
            rows = []
            for t in tables:
                try:
                    rows.append(t.extract())
                except Exception:
                    continue
            pages_data.append((text, rows))
            if on_page:
                on_page(i, res.pages)

    # Running headers/footers (same line, digits aside, on many pages) are noise for retrieval.
    boiler: set[str] = set()
    if len(pages_data) >= 3:
        counts: dict[str, int] = {}
        for text, _ in pages_data:
            for k in {_norm_line(ln) for ln in text.splitlines() if 0 < len(ln.strip()) < 100}:
                counts[k] = counts.get(k, 0) + 1
        boiler = {k for k, c in counts.items() if c >= max(3, int(0.4 * len(pages_data)))}

    for i, (text, table_rows) in enumerate(pages_data, start=1):
        lines = [ln for ln in text.splitlines() if _norm_line(ln) not in boiler]
        res.chars += sum(len(ln.strip()) for ln in lines)
        if i <= 3:
            res.first_pages_text += "\n".join(lines) + "\n"

        matrix_rows, mvars, lines = parse_text_matrix(lines)
        seen_variants += [v for v in mvars if v not in seen_variants]
        if matrix_rows:
            buf: list[str] = []
            size = 0
            title = f"Variant feature matrix — columns: {', '.join(mvars)}"
            for r in matrix_rows:
                if size + len(r) > MAX_TABLE_CHARS and buf:
                    res.drafts.append(Draft(i, "table", section or "Features", title + "\n" + "\n".join(buf)))
                    buf, size = [], 0
                buf.append(r)
                size += len(r) + 1
            if buf:
                res.drafts.append(Draft(i, "table", section or "Features", title + "\n" + "\n".join(buf)))

        drafts, section = chunk_lines(lines, i, section)
        res.drafts += drafts

        for rows in table_rows:
            d, v = table_to_chunks(rows, i, section or "Specifications")
            res.drafts += d
            seen_variants += [x for x in v if x not in seen_variants]
    res.variants = [v for v in seen_variants if _valid_variant(v)]
    return res


# ---------- pipeline -----------------------------------------------------------------------------------------------

def _set(db: Session, doc: Document, **kw) -> None:
    for k, v in kw.items():
        setattr(doc, k, v)
    db.commit()


def process_document(doc_id: int) -> None:
    """Runs in a background thread. Safe to call again (reprocess)."""
    from .index import invalidate  # local import: index imports models

    db = session_factory()()
    doc = db.get(Document, doc_id)
    if not doc:
        db.close()
        return
    try:
        _set(db, doc, status="processing", stage="Reading pages", progress=3, error=None)
        db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
        db.commit()

        def on_page(i: int, n: int) -> None:
            if i % 2 == 0 or i == n:
                _set(db, doc, progress=3 + int(55 * i / max(n, 1)), stage=f"Reading page {i} of {n}")

        if not ensure_local_pdf(db, doc):
            raise ValueError("The stored PDF is missing. Upload it again.")
        parsed = parse_pdf(doc.storage_path, on_page)
        if parsed.chars < 200 or not parsed.drafts:
            raise ValueError(
                "No selectable text found in this PDF. It looks like a scanned or image-only file, "
                "and OCR is not enabled. Upload a text-based brochure."
            )

        model = doc.model or catalog.detect_model(doc.filename, parsed.first_pages_text)
        _set(db, doc, stage="Building index", progress=62, pages=parsed.pages, model=model)

        embedder = get_embedder()
        texts = [f"{model} | {d.section} | {d.kind}\n{d.text}" for d in parsed.drafts]
        vecs = []
        for s in range(0, len(texts), 48):
            vecs.append(embedder.embed_documents(texts[s : s + 48]))
            _set(db, doc, stage="Embedding passages", progress=62 + int(33 * min(s + 48, len(texts)) / len(texts)))
        import numpy as np

        mat = np.vstack(vecs) if vecs else np.zeros((0, embedder.dim), dtype=np.float32)

        db.add_all(
            Chunk(
                document_id=doc.id, user_id=doc.user_id, ordinal=n, page=d.page, kind=d.kind,
                section=d.section, model=model, text=d.text, embedding=to_blob(mat[n]),
            )
            for n, d in enumerate(parsed.drafts)
        )
        meta = dict(doc.meta or {})
        meta.update(variants=parsed.variants, embedder=embedder.name, tables=sum(d.kind == "table" for d in parsed.drafts))
        _set(
            db, doc, chunk_count=len(parsed.drafts), meta=meta, status="ready", stage="Indexed", progress=100,
            title=doc.title or Path(doc.filename).stem.replace("_", " ").replace("-", " ").strip(),
        )
        log.info("Indexed doc %s: %d chunks, %d pages", doc.id, len(parsed.drafts), parsed.pages)
    except Exception as e:  # noqa: BLE001 - surfaced to the user as a readable failure
        log.exception("Ingest failed for doc %s", doc_id)
        db.rollback()
        doc = db.get(Document, doc_id)
        if doc:
            msg = str(e) if isinstance(e, ValueError) else f"Could not process this PDF ({type(e).__name__}). Try re-exporting it, or upload another copy."
            _set(db, doc, status="failed", stage="Failed", error=msg)
    finally:
        uid = doc.user_id if doc else None
        db.close()
        if uid is not None:
            invalidate(uid)
