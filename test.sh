#!/bin/bash
set -eu
set -a; source .env; set +a
export DATABASE_URL="postgresql://rollcall:$APP_PASSWORD@127.0.0.1:55432/rollcall_test"
export SECRET=$(openssl rand -hex 32)
docker exec rollcall-db dropdb --if-exists -U postgres rollcall_test
docker exec rollcall-db createdb -U postgres rollcall_test
docker exec -i rollcall-db psql -U postgres -d rollcall_test -v ON_ERROR_STOP=1 -v password="$APP_PASSWORD" <database/001.sql >/dev/null
docker exec -i rollcall-db psql -U postgres -d rollcall_test -v ON_ERROR_STOP=1 <database/002.sql
docker exec -i rollcall-db psql -U postgres -d rollcall_test -v ON_ERROR_STOP=1 <database/004.sql
docker exec -i rollcall-db psql -U postgres -d rollcall_test -v ON_ERROR_STOP=1 <database/005.sql
docker exec -i rollcall-db psql -U postgres -d rollcall_test -v ON_ERROR_STOP=1 <database/006.sql
.venv/bin/python -m backend.seed
.venv/bin/python -m pytest -q tests/test_recovery.py
.venv/bin/uvicorn backend.main:app --port 8120 --no-access-log &
api=$!
trap 'kill "$api" || true' EXIT
curl -fsS --retry-connrefused --retry 20 --retry-delay 1 http://127.0.0.1:8120/api/config >/dev/null
kill -0 "$api"
.venv/bin/python -m pytest -q --ignore=tests/test_recovery.py
