# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
COPY src/ src/

RUN pip install -e ".[ai]"

RUN groupadd -r finoffer && useradd -r -g finoffer -d /app finoffer \
    && chown -R finoffer:finoffer /app

USER finoffer

# ── App server ────────────────────────────────────────────────────────────────
FROM base AS app

EXPOSE 8000
CMD ["uvicorn", "finoffer.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--no-access-log"]

# ── Worker ────────────────────────────────────────────────────────────────────
FROM base AS worker

CMD ["python", "-m", "finoffer.worker"]
