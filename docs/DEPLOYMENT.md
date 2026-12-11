# Deployment guide

The app is one container: FastAPI serves both `/api` and the built React app. It needs a **persistent volume** for the SQLite file and uploaded PDFs (or use Postgres plus a volume for uploads).

## Option A: Render (Docker, with persistent disk)
1. Push this repo to GitHub.
2. In Render: **New → Blueprint**, pick the repo. `render.yaml` provisions the web service and a 2 GB disk at `/app/backend/data`.
3. Set env vars: `DEMO_EMAIL`, `DEMO_PASSWORD` (so reviewers can sign in at once) and `GEMINI_API_KEY` (optional `ANTHROPIC_API_KEY`). Without any key the app still answers in grounded extractive mode.
4. Open the service URL, sign in, and upload the four brochures so the demo has content.

Persistent disks require a paid instance. On a free instance the disk is ephemeral: the SQLite database and uploads reset on every restart, so use a free hosted Postgres for `DATABASE_URL` and re-upload brochures after restarts (or use option B).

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
