"""Write guard (pure ASGI middleware). There is no login: who can reach the dashboard is decided only by
[server] host (127.0.0.1 = this server only) and the firewall port opened by open_to_org_network.bat.

Every state-changing /api call must come from the dashboard page itself (custom header + same origin),
so a random web page open in someone's browser cannot change data behind their back.
"""
from __future__ import annotations

import json
from urllib.parse import urlsplit

SAFE = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = b"x-geomag"


async def _send_json(send, status: int, body: dict):
    data = json.dumps(body, ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(data)).encode()),
                            (b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": data})


class WriteGuardMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path", "").startswith("/api/") and scope.get("method", "GET") not in SAFE:
            headers = {k.lower(): v for k, v in scope.get("headers", [])}
            if headers.get(CSRF_HEADER) != b"1" or not _same_origin(headers):
                return await _send_json(send, 403, {"detail": "Request blocked (cross-site)"})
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
