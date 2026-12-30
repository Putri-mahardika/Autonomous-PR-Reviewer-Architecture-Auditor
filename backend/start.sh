#!/usr/bin/env bash
set -eu
alembic upgrade head

arq app.workers.settings.WorkerSettings &
worker=$!
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}" &
api=$!

shutdown() {
    kill -TERM "$api" "$worker" 2>/dev/null || true
    wait "$api" || true
    wait "$worker" || true
}
trap 'shutdown; exit 0' TERM INT
# Jika salah satu proses berhenti, minta platform memulai ulang container.
wait -n "$api" "$worker" || true
shutdown
exit 1
