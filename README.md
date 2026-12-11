# Hyundai AutoInsight

An AI automotive consultant that answers questions about Hyundai vehicles **only from brochures you upload**. It lists features, compares models and variants in tables, recommends a model from a customer's needs, cites the brochure page for every claim, and says so plainly when the brochures don't cover something.

> Independent project. Not affiliated with or endorsed by Hyundai Motor.

| | |
|---|---|
| **Repository** | https://github.com/anuhyavemula3-blip/hyundai-autoinsight |
| **Live app** | https://hyundai-autoinsight.vercel.app (frontend and backend both on Vercel; the first request after a quiet period can be slower while the function wakes) |
| **Demo video** | _add your video URL here_ (script: [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)) |
| **Reviewer login** | the account set by `DEMO_EMAIL` / `DEMO_PASSWORD` on the deployment (share it with reviewers privately; it is never stored in Git), or create an account on the sign-in screen. The four brochures are pre-loaded by `scripts/seed_reviewer.py` |

## What it does (mapped to the brief)

| Requirement | Where it lives |
|---|---|
| **1. Authentication** | Email + password. scrypt-hashed passwords, server-side sessions in an `HttpOnly`, `SameSite=Lax` cookie, login rate-limiting, every API route except register/login/health requires a session. [`routers/auth.py`](backend/app/routers/auth.py), [`security.py`](backend/app/security.py) |
| **2. Document management** | Upload (drag-and-drop, multi-file), list with name / vehicle model / upload date / processing status, view the PDF, edit the model, reprocess, delete. Brochures are parsed and indexed automatically in the background with a visible progress state. [`routers/documents.py`](backend/app/routers/documents.py), [`rag/ingest.py`](backend/app/rag/ingest.py) |
| **3. AI chat** | Persistent conversations, follow-ups that keep the vehicle in context, cited answers. [`routers/chat.py`](backend/app/routers/chat.py), [`pages/Chat.tsx`](frontend/src/pages/Chat.tsx) |
| **4. Agent capabilities** | Alcazar feature lists · Alcazar vs Creta · Alcazar variant-vs-variant · i20 vs Aura recommendation · engine / safety / comfort / technology / performance comparison · requirement-based recommendations. Refuses and says so when a brochure doesn't support an answer. [`agent/`](backend/app/agent) |
| **5. Deliverables** | Responsive web app (desktop, tablet, phone) · FastAPI backend · SQLite/Postgres via SQLAlchemy · real hybrid RAG · 20 automated tests · Docker + Render blueprint |

## Quick start

**Needs:** Python 3.11+ and Node 20+. No API key required.

```bash
# 1. backend
cd backend
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example ../.env      # optional: add ANTHROPIC_API_KEY, demo account

# 2. frontend (build once, the API serves it)
cd ../frontend && npm install && npm run build

# 3. run
cd ../backend && uvicorn app.main:app --port 8000
```

Open <http://localhost:8000>, create an account, go to **Library**, upload brochure PDFs, then ask questions in **Assistant**.

Hot-reload development: run `uvicorn app.main:app --reload` in `backend/` and `npm run dev` in `frontend/` (Vite proxies `/api` to port 8000, open <http://localhost:5173>).

**Docker:** `cp .env.example .env && docker compose up --build` then open <http://localhost:8000>.

### Which brochures to upload
The official PDFs from Hyundai India's website: **Alcazar, Creta, i20, Aura** (and any others). They are not bundled in this repo. The assistant is only as good as what you give it, and it won't answer from memory.

> `backend/tests/fixtures` holds **synthetic** brochures generated for automated tests, each page stamped "TEST FIXTURE – NOT OFFICIAL HYUNDAI DATA". Don't treat them as real specifications.

## Free production deployment (Vercel + Postgres)

The whole app runs on Vercel's free Hobby plan: the Vite frontend is a static site and the FastAPI backend is a second service under `/api` (see [vercel.json](vercel.json)). Serverless storage is ephemeral, so accounts, chats, indexed passages **and the uploaded PDFs** live in a free external Postgres (PDFs are stored in the database, so no second storage service is needed). Indexing runs inside the upload request on Vercel.

1. Create a free Postgres at [Neon](https://neon.tech) (or a Supabase project, using its **Session pooler** connection string, port 5432). Copy the connection string.
2. Vercel → **Add New → Project** → import this repo (it reads `vercel.json`). Under **Environment Variables** add: `DATABASE_URL`, `GEMINI_API_KEY` (from [Google AI Studio](https://aistudio.google.com/apikey)), `DEMO_EMAIL`, `DEMO_PASSWORD`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_FALLBACK_MODELS=gemini-3.6-flash,gemini-3.8-flash`, `EMBEDDING_BACKEND=hashing`, `ALLOW_SIGNUP=true`. Nothing secret is committed.
3. When it is live, load the brochures (the PDFs stay on your machine, in `brochures/`):
   ```bash
   REVIEWER_EMAIL=<DEMO_EMAIL> REVIEWER_PASSWORD=<DEMO_PASSWORD> python scripts/seed_reviewer.py https://<your-project>.vercel.app --ask
   ```
4. Put the live URL in the table above. Limits: requests up to about 4.5 MB (brochures here are 1.4-2.8 MB); a Docker/Render alternative is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Two answer modes

| | **With `ANTHROPIC_API_KEY`** | **Without a key** |
|---|---|---|
| Who writes the answer | Claude, in a tool-use loop that can only learn facts through `search_brochures` | A deterministic planner assembles tables from retrieved brochure lines |
| Strength | Natural prose, nuanced recommendations, follow-ups | Fully offline, zero cost, every cell is verbatim brochure text |
| Guardrails | System prompt forbids outside facts; hallucinated citations are stripped; a `SUPPORT:` self-rating is surfaced | Cells with no evidence read "Not stated in the uploaded brochures" |
| UI | Badge: "Claude + brochure retrieval" | Badge: "Assembled from brochure text" |

If the API call fails, the app falls back to the offline mode instead of erroring, and the "How this was answered" panel says so.

## Configuration

See [`.env.example`](.env.example). Key settings: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `EMBEDDING_BACKEND` (`auto` | `fastembed` | `hashing`), `DATABASE_URL`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `ALLOW_SIGNUP`, `DEMO_EMAIL`, `DEMO_PASSWORD`.

For real semantic embeddings install the optional extra: `pip install fastembed` (downloads `BAAI/bge-small-en-v1.5`, ~130 MB, on first use). Existing documents are re-embedded automatically when the backend changes.

## Tests

```bash
cd backend && pip install -r requirements-dev.txt && python -m pytest -q     # 20 tests
cd frontend && npm run build                                                  # type-check + bundle
```

The suite covers: auth and per-user isolation, upload validation, duplicate and image-only PDFs, table and text-matrix variant parsing, the five assignment scenarios, refusal of unsupported questions (price, heads-up display, 0–100 time), missing-brochure callouts, follow-up context, and the Claude tool loop with a scripted client (citation sanitising, API-failure fallback).

## Documentation
- [Architecture and RAG design](docs/ARCHITECTURE.md): data model, ingestion, retrieval, agent, anti-hallucination controls, security, trade-offs
- [Deployment guide](docs/DEPLOYMENT.md)
- [Demo video script](docs/DEMO_SCRIPT.md)
- [`PRODUCT.md`](PRODUCT.md) and [`DESIGN.md`](DESIGN.md): users, tone and design system (built with the [Impeccable](https://github.com/pbakaus/impeccable) design guidance)

## Known limitations
- **Scanned / image-only PDFs** are rejected with a clear message; OCR is not included.
- **Brochures with graphics-only variant grids** (feature tick-marks drawn as images) can't be read; text-based tables and text matrices are.
- Prices and on-road costs are usually absent from brochures, so the assistant says it can't answer them.
- The retrieval index is cached per process: run **one** uvicorn worker (the default in Docker), or add a shared invalidation signal before scaling out.
- Uploads are stored on local disk; on hosts with ephemeral disks, attach a volume (see deployment guide).
