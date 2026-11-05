# ---- frontend build -------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- backend base (also used by compose.dev.yml with the code mounted) ----
FROM python:3.12-slim AS backend-base
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libsndfile1 curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV PYTHONUNBUFFERED=1 AGMS_DATA_DIR=/data

# ---- production image -----------------------------------------------------
FROM backend-base AS prod
COPY backend/ .
COPY --from=web /web/dist ./static
ENV AGMS_STATIC_DIR=/app/static
RUN useradd --uid 1000 --create-home app && mkdir -p /data && chown app:app /data
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://localhost:8000/api/health || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
