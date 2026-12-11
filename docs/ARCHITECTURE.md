# Architecture

```
 React (Vite, TS)  ──/api──►  FastAPI  ──►  SQLAlchemy ──► SQLite | Postgres
   Library · Assistant           │                         users, sessions, documents,
                                 │                         chunks(+embedding), conversations, messages
                                 ├─ ingest (thread pool): pdfplumber → chunker → embedder → chunks
                                 ├─ retrieval: BM25 (+domain query expansion) ⊕ dense cosine → RRF
                                 └─ agent: Claude tool loop  |  offline grounded planner
```

## Data model
| Table | Purpose |
|---|---|
| `users`, `auth_sessions` | Accounts; sessions store only a SHA-256 of the cookie token, so a DB leak can't replay sessions |
| `documents` | filename, title, **vehicle model**, size, pages, **status** (`queued → processing → ready / failed`), stage, progress %, error, extracted variant names, upload date, storage path, content hash (per-user unique, blocks duplicates) |
| `chunks` | One retrievable passage: page, section, kind (`text`/`table`), model label, text, float32 embedding |
| `conversations`, `messages` | Chat history; assistant messages keep `sources`, the retrieval `trace`, a `support` level and the answer `mode` |

Everything is owner-scoped (`user_id`); other users' documents return 404, not 403.

## Ingestion (`rag/ingest.py`)
Brochures are three different shapes of content, so each gets its own path:

1. **Prose** → split on headings (`SAFETY`, `COMFORT & CONVENIENCE`, …) and packed to ~900 chars with a one-line overlap. Each chunk remembers its page and section.
2. **Ruled tables** (`pdfplumber.find_tables`) → text outside the table bbox is extracted separately so nothing is duplicated; each row is rewritten as a self-contained line: `Sunroof — Executive: No; Prestige: No; Platinum: Yes; Signature: Yes`. Column headers are classified as *variants* (known trim names, or a body made of ●/–/Yes/No marks) or plain spec columns (`Max power — 1.5 Turbo GDi Petrol: 160 PS …`).
3. **Text-only variant grids** (header line of trim names followed by `Feature ● ● – –`) → recovered into the same row format.

Also: repeated headers/footers are stripped, the vehicle model is detected from filename + first pages (user can override/edit), image-only PDFs fail with an explicit "no selectable text, OCR not enabled" message, and interrupted jobs are re-queued at startup.

**Why row-rewriting matters:** a feature matrix chunked as raw text loses which column a tick belongs to. Making each row self-describing is what lets the assistant answer "which Alcazar variants have a sunroof?" correctly.

## Retrieval (`rag/index.py`)
Hybrid by design:
- **BM25** over stemmed tokens, with *query expansion from automotive synonym groups* (mileage ↔ fuel efficiency ↔ kmpl, power ↔ PS/bhp, ADAS ↔ lane/collision…). Exact tokens like `T-GDi`, `SX(O)`, `253 Nm` are where lexical search beats embeddings.
- **Dense** cosine over `bge-small-en-v1.5` (fastembed) when installed; otherwise a dependency-free signed feature-hashing embedder (word + char n-grams + synonym expansion). It is lexically fuzzy, not truly semantic. That is the reason fusion exists, and the embedder is swappable behind one interface.
- **Reciprocal Rank Fusion** (k=60) merges the two rankings without score calibration; results are capped at 3 per page for diversity, and can be filtered by vehicle model (used for per-vehicle comparison retrieval).
- Index is built lazily from the DB per user and invalidated on any document change.

## Agent (`agent/`)
**LLM mode (`llm.py`)** — a Claude tool-use loop with two tools, `search_brochures(query, models?, top_k?)` and `list_library()`. The model plans, searches each vehicle separately for comparisons, re-queries when results are thin, then answers in Markdown with `[S#]` citations. Everything it can know arrives as numbered passages in tool results.

**Offline mode (`extractive.py`)** — a deterministic pipeline: classify intent (`features | compare | variants | recommend | lookup`), resolve vehicles (including from earlier turns), pick aspects, retrieve per vehicle, then fill tables from retrieved lines using attribute patterns (`facts.py`). It contains *patterns only, no vehicle data*.

### Anti-hallucination controls
1. Facts come exclusively from retrieved passages; the LLM has no other tool and the system prompt forbids outside knowledge, estimates and unit conversion.
2. Every claim carries a citation; citations not in the retrieved set are stripped server-side; sources shown to the user are only those actually cited, each linking to the PDF page.
3. Empty evidence is explicit: offline cells read *"Not stated in the uploaded brochures"*; unsupported questions return a refusal with no sources.
4. Vehicles with no uploaded brochure are called out by name rather than answered from memory.
5. Each answer carries a visible support level (*Backed / Partly covered / Not found*) and a "How this was answered" retrieval trace.
6. Lookup questions require query-term coverage in retrieved text (model names excluded), which is why "What is the Alcazar's price?" is refused when no brochure states one.
7. Tested: price, heads-up display and 0–100 questions must return `support: none` with no sources.

## Security
scrypt (N=2¹⁵) password hashing with constant-time verification and a dummy hash for unknown emails; password policy; per-IP+email login throttling; `HttpOnly`/`SameSite=Lax`/`Secure`-when-HTTPS cookie; server-side sessions revocable on logout; upload validation by extension **and** `%PDF-` magic bytes with streaming size cap; PDFs served with a restrictive CSP and `nosniff`; Markdown from the model is sanitised with DOMPurify; SQL via ORM only.

## Trade-offs and what I'd do next
- **Single worker**: the per-user index lives in process memory. A version counter in the DB would allow safe horizontal scaling; pgvector would remove the in-memory matrix entirely for large corpora.
- **Rule-based offline recommender** counts documented evidence, so it is honest but not a judgement of fit. Claude mode is the better path for nuanced advice.
- **No OCR.** Adding Tesseract or a vision model for scanned brochures is the natural extension.
- **Cross-encoder reranking** and **streaming responses** would improve quality and perceived latency.
