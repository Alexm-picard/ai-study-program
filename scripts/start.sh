#!/usr/bin/env bash
# Container entrypoint: start the API server.
#
# Migrations are handled by the Render pre-deploy job (see infrastructure/render.yaml).
# Running migrations here risks a race condition when scaling to multiple instances.
#
# Environment variables:
#   DATABASE_URL  — required for SQLAlchemy
#   PORT          — optional, defaults to 8000

set -euo pipefail

PORT="${PORT:-8000}"

echo "[start.sh] Starting uvicorn on port ${PORT}..."
exec uvicorn api.main:app \
    --host 0.0.0.0 \
    --port "${PORT}" \
    --workers 1 \
    --log-level warning
