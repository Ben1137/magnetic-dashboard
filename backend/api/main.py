"""
FastAPI application.  Serves the JSON API under /api and the built React app (frontend/dist) at /.
Run:  python -m api          (host/port from config.ini [server], default 127.0.0.1:8501)
"""
from __future__ import annotations

import mimetypes
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

# Windows takes MIME types from the registry, which can map .js/.mjs to text/plain;
# browsers then refuse to run the scripts and the map worker (strict module MIME check).
for _ext in (".js", ".mjs"):
    mimetypes.add_type("text/javascript", _ext)
mimetypes.add_type("text/css", ".css")

from api import __version__
from api.routers import annual, auth, calc, compare, data, export, gem, maps, observations, raw, system
from api.security import AuthMiddleware
from core.config import read_config

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIST = os.environ.get("GEOMAG_FRONTEND_DIST", os.path.join(ROOT, "frontend", "dist"))

app = FastAPI(title="Magnetic declination system – Survey of Israel", version=__version__,
              docs_url="/api/docs", openapi_url="/api/openapi.json")
# Only answer requests addressed to this machine by a local name or by the names in [server] public_names
# (blocks DNS-rebinding from a web page). The Vite dev server proxies /api, so no CORS is needed.
# Login gate (api/security.py). Added first, so it runs inside the host check.
app.add_middleware(AuthMiddleware)
_names = [h.strip().lower() for h in read_config().get("server", "public_names", fallback="").split(",") if h.strip()]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver", *_names])
app.include_router(auth.router)
app.include_router(system.router)
app.include_router(data.router)
app.include_router(calc.router)
app.include_router(export.router)
app.include_router(raw.router)
app.include_router(observations.router)
app.include_router(annual.router)
app.include_router(compare.router)
app.include_router(compare.imp)
app.include_router(maps.router)
app.include_router(gem.router)

if os.path.isdir(DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Unknown API path")
        f = os.path.join(DIST, path)
        if path and os.path.isfile(f) and os.path.abspath(f).startswith(os.path.abspath(DIST)):
            return FileResponse(f)
        return FileResponse(os.path.join(DIST, "index.html"))
