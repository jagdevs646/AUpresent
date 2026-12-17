"""Vercel ASGI entrypoint. Environment variables are server-side only."""

import os
import certifi

from fastapi.responses import JSONResponse

os.environ["ROLLCALL_FUNCTION"] = "1"
os.environ["DEMO"] = "0"
# Both psycopg and asyncpg must verify the Neon certificate and hostname.
os.environ.setdefault("PGSSLROOTCERT", certifi.where())
if not os.getenv("DATABASE_URL") or not os.getenv("SECRET"):
    raise RuntimeError("Missing server configuration")

from backend.main import app


@app.middleware("http")
async def public_api(request, call_next):
    # Some runtimes retain the original path, others expose the rewrite target.
    if request.scope["path"] in ("/api/index", "/api", "/api/index.py", "/"):
        path = "/api/" + request.query_params.get("__route", "").lstrip("/")
        request.scope.update(path=path, raw_path=path.encode())
    if not request.scope["path"].startswith("/api/"):
        return JSONResponse({"detail": "Unknown endpoint"}, 404)
    return await call_next(request)
