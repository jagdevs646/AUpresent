#!/bin/bash
set -eu
if [ ! -e .env ]; then
  umask 077
  echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)
APP_PASSWORD=$(openssl rand -hex 24)
SECRET=$(openssl rand -hex 32)
DEMO=1" > .env
fi
set -a; source .env; set +a
docker start rollcall-db >/dev/null 2>&1 || docker run -d --name rollcall-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD postgres:17-alpine
until docker exec rollcall-db pg_isready -U postgres; do sleep 1; done
docker exec -i rollcall-db psql -U postgres -v ON_ERROR_STOP=1 -v password="$APP_PASSWORD" < database/001.sql
docker exec -i rollcall-db psql -U postgres -v ON_ERROR_STOP=1 <database/002.sql
docker exec -i rollcall-db psql -U postgres -v ON_ERROR_STOP=1 <database/004.sql
docker exec -i rollcall-db psql -U postgres -v ON_ERROR_STOP=1 <database/005.sql
docker exec -i rollcall-db psql -U postgres -v ON_ERROR_STOP=1 <database/006.sql
bash ops/cache.sh
.venv/bin/python -m backend.seed
