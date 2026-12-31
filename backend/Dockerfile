# syntax=docker/dockerfile:1
# Backend image (PRO-46, NFR-018, NFR-020). Build from backend/:
#   docker build -t gotcha-api backend
#   docker run --env-file backend/.env -p 8000:8000 gotcha-api
# Python 3.12 per DEC-021. Configuration comes only from the environment at run time:
# no .env or secrets are copied into the image (see .dockerignore).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000

WORKDIR /app

# Dependencies first, so code changes reuse this layer.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Unprivileged user with a fixed numeric id (works with runAsNonRoot checks).
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

COPY --chown=app:app app ./app

USER 10001:10001

EXPOSE 8000

# Liveness only: "/" does not touch the database. /api/health reports DB status for monitoring.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/', timeout=4)"

# Hosts such as Render and Cloud Run set PORT; exec keeps uvicorn as PID 1 for clean shutdown.
# --no-access-log: uvicorn's access log prints query strings; the app logs paths only, masked (NFR-003).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT}\" --no-access-log"]
