FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install build tools, git, dan Node.js + ESLint + TypeScript untuk Static Analysis Engine
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    nodejs \
    npm \
    && npm install -g eslint typescript \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install --prefer-binary -e . semgrep ruff

COPY . .

# Jalankan sebagai non-root user untuk keamanan container production
RUN useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 7860 8000

CMD ["sh", "-c", "alembic upgrade head && arq app.workers.settings.WorkerSettings & uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
