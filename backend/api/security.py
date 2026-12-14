"""Request gate (pure ASGI middleware).

mode = none : only requests from this machine (loopback) are answered at all.
otherwise   : every /api/* call except login/me needs a valid session cookie; viewers may only read;
              every state-changing call must come from the dashboard itself (custom header + same origin),
              which blocks cross-site request forgery on top of the SameSite=Strict cookie.
The page itself (index.html, JS, CSS) carries no data and is served to anyone who can reach the port,
so the login screen can load.
"""
from __future__ import annotations

import json
from http.cookies import SimpleCookie
from urllib.parse import urlsplit

from core import auth as AU

LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}
OPEN = {"/api/auth/login", "/api/auth/me", "/api/auth/logout"}
SAFE = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = b"x-geomag"


async def _send_json(send, status: int, body: dict):
    data = json.dumps(body, ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(data)).encode()),
                            (b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": data})


class AuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        client = (scope.get("client") or ("?", 0))[0]
        path = scope.get("path", "")
        method = scope.get("method", "GET")
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        s = AU.settings()
        scope.setdefault("state", {})

        if s["mode"] == "none":
            if client not in LOOPBACK:
                return await _send_json(send, 403, {"detail": "This dashboard is reachable only on its own server"})
            return await self.app(scope, receive, send)

        if not path.startswith("/api/"):
            return await self.app(scope, receive, send)

        if method not in SAFE:
            if headers.get(CSRF_HEADER) != b"1" or not _same_origin(headers):
                return await _send_json(send, 403, {"detail": "Request blocked (cross-site)"})

        user = None
        raw = headers.get(b"cookie")
        if raw:
            c = SimpleCookie()
            try:
                c.load(raw.decode("latin-1"))
            except Exception:
                c = {}
            if AU.COOKIE in c:
                user = AU.read_token(c[AU.COOKIE].value)
        scope["state"]["user"] = user

        if path in OPEN:
            return await self.app(scope, receive, send)
        if user is None:
            return await _send_json(send, 401, {"detail": {"code": "login", "he": "נדרשת כניסה למערכת", "en": "Please log in"}})
        if user["r"] != "editor" and method not in SAFE:
            return await _send_json(send, 403, {"detail": {"code": "viewer", "he": "למשתמש הזה יש הרשאת צפייה בלבד", "en": "This user may only view"}})
        if method not in SAFE:
            AU.audit(f"{method} {path}", user["u"], client)
        return await self.app(scope, receive, send)


def _same_origin(headers: dict) -> bool:
    """Origin (or Referer) must point at the host the request was sent to; a missing Origin is allowed
    only together with the custom header, which browsers never add cross-site without CORS."""
    host = headers.get(b"host", b"").decode("latin-1").lower()
    src = headers.get(b"origin") or headers.get(b"referer")
    if not src:
        return True
    try:
        return urlsplit(src.decode("latin-1")).netloc.lower() == host
    except Exception:
        return False
