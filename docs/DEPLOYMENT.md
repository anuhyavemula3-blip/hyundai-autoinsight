# Deployment guide

The app is one container: FastAPI serves both `/api` and the built React app. It needs a **persistent volume** for the SQLite file and uploaded PDFs (or use Postgres plus a volume for uploads).

## Option A: Render Free + free Postgres (recommended, $0)
Render's free web service has an **ephemeral disk**, so everything that must persist lives in Postgres: users, sessions, chats, indexed passages and the uploaded PDF files (stored in the `document_files` table).

1. Create a free Postgres: **Neon** (simplest) or **Supabase** (use the *Session pooler* string, port 5432; the direct host is IPv6-only and Render cannot reach it; avoid the transaction pooler on 6543). The string looks like `postgresql://user:pass@host/db?sslmode=require`.
2. Render: **New → Blueprint**, pick the repo. `render.yaml` creates the free web service.
3. Enter the secret env vars when asked: `DATABASE_URL`, `GEMINI_API_KEY`, `DEMO_EMAIL`, `DEMO_PASSWORD`. Tables are created automatically on first start.
4. Check `https://<service>.onrender.com/api/health`, then load the brochures with `python scripts/seed_reviewer.py <url> --ask` (see the README).

Free-tier behaviour: the service sleeps after ~15 minutes idle and takes about a minute to wake; the database free tier stays within a few hundred MB (the four brochures use roughly 25 MB). If the Gemini free quota is exhausted, the app fails over to other free Gemini models and finally to the grounded extractive mode, and the answer says so.

Paid alternative with a persistent disk: change `plan` to `starter`, add a `disk` mounted at `/app/backend/data`, and drop `DATABASE_URL`.

## Option B: Fly.io
```bash
fly launch --no-deploy            # accept the Dockerfile
fly volumes create data --size 1
# in fly.toml:  [mounts] source="data" destination="/app/backend/data"   and   internal_port = 8000
fly secrets set DEMO_EMAIL=demo@example.com DEMO_PASSWORD='…' ANTHROPIC_API_KEY=…
fly deploy
```

## Option C: any Docker host
```bash
cp .env.example .env     # edit
docker compose up -d --build
```
Put it behind HTTPS (Caddy, nginx, a cloud load balancer). The app marks the session cookie `Secure` automatically when the request arrives over HTTPS (it honours `X-Forwarded-Proto`).

## Production checklist
- [ ] HTTPS in front; cookie is `Secure`
- [ ] Persistent volume mounted at `/app/backend/data`
- [ ] `ALLOW_SIGNUP` set deliberately (`false` for a closed deployment with a seeded account)
- [ ] `DEMO_PASSWORD` changed from the example
- [ ] Exactly **one** worker (default)
- [ ] `GEMINI_API_KEY` set as a secret in the host dashboard (never committed); optional `ANTHROPIC_API_KEY`; optional: build with `--build-arg WITH_FASTEMBED=1` for semantic embeddings (larger image, ~130 MB model download on first run)
- [ ] Health check: `GET /api/health`

## Making sure reviewers can open everything
Repo public (or reviewers invited); app URL opens the sign-in screen without VPN/IP limits; the demo account works; the demo video link is viewable without a login. Open all three links in a private window before submitting.
