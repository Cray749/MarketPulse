# Main (VPS/Docker) deployment path — not used by the free Streamlit Community
# Cloud deployment (see requirements.txt and Phase 12 addendum notes for that path).
# This image is for anyone who later moves off the free tier onto a real VPS with
# Ollama running locally in its own container (docker-compose.yml).

FROM python:3.11-slim AS base

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:${PATH}"

WORKDIR /app
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev || uv sync --no-dev

COPY src/ ./src/
COPY .streamlit/ ./.streamlit/
COPY migrations/ ./migrations/

# Deviation from the manual's literal Dockerfile: `COPY alembic.ini ./` is omitted.
# Phase 2.4's Alembic setup was never built in Phases 1-11 (see PROGRESS.md — no
# migrations/env.py, no alembic.ini) and this build doesn't add it now (see
# PROGRESS.md's Phase 12 entry for the reasoning: db/engine.py's init_db() calls
# Base.metadata.create_all(), which is what actually creates the schema on both
# the free deploy path and here). If you later add real Alembic migrations,
# uncomment the line below and add `alembic upgrade head` back into the
# `migrate` service in docker-compose.yml.
# COPY alembic.ini ./

# Non-root user — do not run the container as root in production
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8501
