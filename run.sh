#!/bin/bash
set -eu
if [[ -f .env ]]; then set -a; source .env; set +a; fi
export INGRESS_KEY="${INGRESS_KEY:-$(openssl rand -hex 32)}"
.venv/bin/uvicorn backend.main:app --port 8100 --workers "${API_WORKERS:-2}" --no-access-log --timeout-graceful-shutdown 15 &
api=$!
trap 'kill "$api" 2>/dev/null || true; wait || true' EXIT
NODE_ENV=production node web/server.cjs
