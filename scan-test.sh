#!/bin/bash
set -eu
set -a; source .env; set +a
export DATABASE_URL="postgresql://rollcall:$APP_PASSWORD@127.0.0.1:55432/rollcall_camera"
export SECRET=$(openssl rand -hex 32)
docker exec rollcall-db dropdb --if-exists -U postgres rollcall_camera
docker exec rollcall-db createdb -U postgres rollcall_camera
docker exec -i rollcall-db psql -U postgres -d rollcall_camera -v ON_ERROR_STOP=1 -v password="$APP_PASSWORD" <database/001.sql >/dev/null
docker exec -i rollcall-db psql -U postgres -d rollcall_camera -v ON_ERROR_STOP=1 <database/002.sql
docker exec -i rollcall-db psql -U postgres -d rollcall_camera -v ON_ERROR_STOP=1 <database/004.sql
docker exec -i rollcall-db psql -U postgres -d rollcall_camera -v ON_ERROR_STOP=1 <database/005.sql
docker exec -i rollcall-db psql -U postgres -d rollcall_camera -v ON_ERROR_STOP=1 <database/006.sql
.venv/bin/python -m backend.seed
.venv/bin/uvicorn backend.main:app --port 8101 --no-access-log &
api=$!
trap 'kill $api' EXIT
sleep 2
node web/scan-test.mjs
