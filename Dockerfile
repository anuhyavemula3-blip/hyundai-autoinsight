# ---- build the React app ----
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- API + static frontend ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/backend
COPY backend/requirements.txt ./
ARG WITH_FASTEMBED=0
RUN pip install -r requirements.txt && if [ "$WITH_FASTEMBED" = "1" ]; then pip install fastembed; fi
COPY backend/app ./app
COPY --from=web /web/dist /app/frontend/dist
RUN useradd -m app && mkdir -p /app/backend/data && chown -R app /app
USER app
VOLUME ["/app/backend/data"]
EXPOSE 8000
# One worker on purpose: the retrieval index is cached in-process (see docs/ARCHITECTURE.md).
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
