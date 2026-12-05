# ClaimPilot backend image (FastAPI). Also used by the one-shot migrate job.
# Build context: repository root (one uv project, ADR-002).
FROM python:3.12.16-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app

# Dependencies first, from the lock file only, so code changes do not reinstall them.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# Application code. ai/ and pipelines/ are included because the backend imports them
# in-process (ADR-006, ADR-010).
COPY core ./core
COPY pipelines ./pipelines
COPY ai ./ai
COPY backend ./backend

# Run as an unprivileged user, never root.
RUN useradd --system --uid 10001 --no-create-home claimpilot
USER claimpilot

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

CMD ["uvicorn", "backend.app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
