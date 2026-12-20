#!/bin/bash
# Run at the repo root after setup.sh and tests/load/build.sh.
set -euo pipefail
umask 077
set -a; source .env; set +a
test "$DEMO" = 1
test -f .next/load-web/.next/BUILD_ID
db=rollcall_load_$(openssl rand -hex 6)
export DATABASE_URL="postgresql://rollcall:$APP_PASSWORD@127.0.0.1:55432/$db"
export SECRET=$(openssl rand -hex 32)
export INGRESS_KEY=$(openssl rand -hex 32)
export PYTHONPATH=$PWD
dir=.next/$db
mkdir "$dir"
echo "Logs in $dir"
docker exec rollcall-db createdb -U postgres "$db"
cleanup(){
 if [[ -n ${webpid:-} ]];then kill "$webpid" || true; fi
 if [[ -n ${apipid:-} ]];then kill "$apipid" || true; fi
 wait || true
 docker exec rollcall-db dropdb -U postgres "$db"
}
trap cleanup EXIT
sed '/^alter role /d;/^select .*create role/d' database/001.sql | docker exec -i rollcall-db psql -U postgres -d "$db" -v ON_ERROR_STOP=1 >"$dir/schema.log" 2>&1
docker exec -i rollcall-db psql -U postgres -d "$db" -v ON_ERROR_STOP=1 <database/002.sql >>"$dir/schema.log" 2>&1
docker exec -i rollcall-db psql -U postgres -d "$db" -v ON_ERROR_STOP=1 <database/004.sql >>"$dir/schema.log" 2>&1
docker exec -i rollcall-db psql -U postgres -d "$db" -v ON_ERROR_STOP=1 <database/005.sql >>"$dir/schema.log" 2>&1
docker exec -i rollcall-db psql -U postgres -d "$db" -v ON_ERROR_STOP=1 <database/006.sql >>"$dir/schema.log" 2>&1
.venv/bin/uvicorn backend.main:app --workers 2 --host 127.0.0.1 --port 8115 --no-access-log --timeout-graceful-shutdown 12 >"$dir/api.log" 2>&1 &
apipid=$!
NODE_ENV=production PORT=3115 BIND_HOST=127.0.0.1 NEXT_DIR=$PWD/.next/load-web API_ORIGIN=http://127.0.0.1:8115 node web/server.cjs >"$dir/web.log" 2>&1 &
webpid=$!
curl -fs --retry-connrefused --retry 20 --retry-delay 1 http://127.0.0.1:8115/api/config >/dev/null
kill -0 "$apipid" "$webpid"
.venv/bin/python -u tests/load/burst.py "$dir" "${1:-10000}" 2>"$dir/faculty.log" | tee "$dir/results.json"
