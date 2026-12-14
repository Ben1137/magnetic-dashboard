"""python -m api  -> start the server.

Default: 127.0.0.1 only (this machine). Listening on the org network ([server] host = 0.0.0.0 or an address)
is allowed only when
  * [auth] mode is password or ldap (login required), and
  * [server] public_names lists the names users type (e.g. geophyse1, geophyse1.mapi.local), and
  * HTTPS is set up ([server] ssl_certfile + ssl_keyfile), because the login sends the org password;
    [server] allow_http = yes overrides this, with a warning, for a short test only.
"""
import os
import sys

import uvicorn

from core import auth as AU
from core.config import BASE, read_config

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def _path(p: str) -> str:
    return p if not p or os.path.isabs(p) else os.path.join(BASE, p)


def network_refusal(cp, mode: str, tls: bool) -> str | None:
    """Why listening beyond this machine is not allowed with these settings (None = allowed)."""
    host = cp.get("server", "host", fallback="127.0.0.1").strip()
    names = [n for n in cp.get("server", "public_names", fallback="").split(",") if n.strip()]
    allow_http = cp.get("server", "allow_http", fallback="no").strip().lower() in ("1", "yes", "true")
    if mode not in ("password", "ldap"):
        return (f"config.ini [server] host = {host} refused: network access needs a login. "
                "Set [auth] mode = ldap (org user) or password, or use host = 127.0.0.1.")
    if not names:
        return "config.ini [server] public_names is empty: list the names users type in the browser, e.g. geophyse1, geophyse1.mapi.local"
    if not tls and not allow_http:
        return ("Network access without HTTPS refused (the login sends the org password). "
                "Set [server] ssl_certfile / ssl_keyfile (server\\make_certificate.bat), or allow_http = yes for a short test.")
    return None


def main():
    cp = read_config()
    host = cp.get("server", "host", fallback="127.0.0.1").strip()
    port = cp.getint("server", "port", fallback=8501)
    cert = _path(cp.get("server", "ssl_certfile", fallback="").strip())
    key = _path(cp.get("server", "ssl_keyfile", fallback="").strip())
    tls = bool(cert and key)
    if tls and not (os.path.isfile(cert) and os.path.isfile(key)):
        sys.exit(f"config.ini [server] ssl_certfile / ssl_keyfile not found: {cert} / {key}")
    if host not in LOOPBACK:
        err = network_refusal(cp, AU.settings()["mode"], tls)
        if err:
            sys.exit(err)
        if not tls:
            print("WARNING: serving the org network over plain HTTP - passwords travel unencrypted.", file=sys.stderr)
        AU.secret()    # create the session key before the first login
    scheme = "https" if tls else "http"
    shown = "localhost" if host in LOOPBACK else host
    url = f"{scheme}://localhost:{port}"
    print(f"Magnetic declination dashboard: {scheme}://{shown}:{port}  (auth: {AU.settings()['mode']})")
    if os.environ.get("GEOMAG_OPEN_BROWSER") == "1":
        import threading
        import webbrowser
        threading.Timer(3.0, lambda: webbrowser.open(url)).start()
    uvicorn.run("api.main:app", host=host, port=port, log_level="info", proxy_headers=False,
                ssl_certfile=cert or None, ssl_keyfile=key or None)


if __name__ == "__main__":
    main()
