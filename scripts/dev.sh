#!/usr/bin/env bash
# Run API (reload), worker and web dev server on the host against the Compose database.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
export DATABASE_URL="postgresql://eventflow_app:${EVENTFLOW_APP_PASSWORD}@127.0.0.1:${EVENTFLOW_DB_PORT:-5433}/eventflow"
export COOKIE_SECURE=false
trap 'kill 0' EXIT INT TERM
uv run uvicorn --factory eventflow_api.main:create_app --reload --port "${EVENTFLOW_API_PORT:-8000}" &
uv run eventflow-worker &
(cd apps/web && API_INTERNAL_URL="http://localhost:${EVENTFLOW_API_PORT:-8000}" \
  NEXT_PUBLIC_WS_BASE="ws://localhost:${EVENTFLOW_API_PORT:-8000}" npm run dev) &
wait
