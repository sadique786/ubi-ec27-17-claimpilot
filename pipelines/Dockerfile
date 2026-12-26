# ClaimPilot pipeline runner (one-shot CLI). Build context: repository root.
# Holds only core/, pipelines/ and the corpus documents: the pipeline cannot import the
# backend or ai packages.
FROM python:3.12.16-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY core ./core
COPY pipelines ./pipelines
COPY corpus ./corpus

# /data holds the Bronze and Silver layers. Created here and owned by the runtime user,
# so a named Docker volume mounted there is writable on Linux as well as macOS.
RUN useradd --system --uid 10001 --no-create-home claimpilot \
    && mkdir /data && chown claimpilot /data
USER claimpilot

ENTRYPOINT ["python", "-m", "pipelines"]
CMD ["--help"]
