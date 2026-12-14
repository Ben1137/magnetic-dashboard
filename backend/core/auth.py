"""
Login gate for the dashboard (config.ini, section [auth]).

  mode = none       no login. The server then answers only on 127.0.0.1 (this machine).
  mode = password   local users:  python -m core.auth add amos     (PBKDF2 hash stored in config.ini [users])
  mode = ldap       Survey of Israel Active Directory user + password
                    ldap_server   = ldaps://dc01.mapi.local      ; ASSUMPTION - get the real name from IT
                    ldap_domain   = MAPI                          ; NetBIOS domain -> binds as MAPI\\user (NTLM)
                    allowed_users = amos, ben                     ; may view and change data
                    viewer_users  = omer                          ; may only view and download
In ldap mode at least one of the lists must be set: an empty list never means "every domain user".
Passwords are never stored for LDAP users; the bind only verifies them.

Sessions are HMAC-signed cookies (secret in [auth] secret, created on first use), valid `session_hours`.
Failed logins are rate limited per user and per client address.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

from core.config import BASE, CONFIG_PATH, read_config

ITER = 200_000
COOKIE = "geomag_session"
USER_RX = re.compile(r"^[A-Za-z0-9._\-]{1,64}$")
MAX_FAILS, FAIL_WINDOW, LOCK_SECONDS = 5, 600, 600


# ----------------------------------------------------------------------------- password hashes
def _hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITER)
    return f"pbkdf2${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def _verify_hash(password: str, stored: str) -> bool:
    try:
        _, s, h = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(s), ITER)
        return hmac.compare_digest(dk, base64.b64decode(h))
    except Exception:
        return False


_DUMMY = _hash("not-a-real-password")


# ----------------------------------------------------------------------------- settings
def _list(v: str) -> list[str]:
    return [u.strip().lower() for u in (v or "").split(",") if u.strip()]


_settings_cache: tuple[float, dict] | None = None


def settings() -> dict:
    """Read [auth] from config.ini; cached until the file changes (it is read on every request)."""
    global _settings_cache
    try:
        mt = os.path.getmtime(CONFIG_PATH)
    except OSError:
        mt = -1.0
    if _settings_cache and _settings_cache[0] == mt:
        return _settings_cache[1]
    v = _read_settings()
    _settings_cache = (mt, v)
    return v


def _read_settings() -> dict:
    cp = read_config()
    a = cp["auth"] if cp.has_section("auth") else {}
    return dict(mode=a.get("mode", "none").strip().lower(), server=a.get("ldap_server", "").strip(),
                domain=a.get("ldap_domain", "").strip(), allowed=_list(a.get("allowed_users", "")),
                viewers=_list(a.get("viewer_users", "")), session_hours=float(a.get("session_hours", "10") or 10),
                allow_plain_ldap=a.get("ldap_allow_plain", "no").strip().lower() in ("1", "yes", "true"),
                users=dict(cp["users"]) if cp.has_section("users") else {})


def _set_option(section: str, key: str, value: str | None):
    """Set (or with value=None remove) one key in config.ini by editing the text, so comments survive."""
    lines = open(CONFIG_PATH, encoding="utf-8").read().splitlines() if os.path.exists(CONFIG_PATH) else []
    hdr = re.compile(r"^\s*\[(.+?)\]\s*$")
    keyrx = re.compile(rf"^\s*{re.escape(key)}\s*[=:]", re.I)
    start = next((i for i, l in enumerate(lines) if (m := hdr.match(l)) and m.group(1).strip().lower() == section.lower()), None)
    if start is None:
        if value is not None:
            lines += ["", f"[{section}]", f"{key} = {value}"]
    else:
        end = next((i for i in range(start + 1, len(lines)) if hdr.match(lines[i])), len(lines))
        hit = next((i for i in range(start + 1, end) if keyrx.match(lines[i])), None)
        if hit is not None:
            if value is None:
                lines.pop(hit)
            else:
                lines[hit] = f"{key} = {value}"
        elif value is not None:
            lines.insert(start + 1, f"{key} = {value}")
    with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


_secret_cache: bytes | None = None
_secret_lock = threading.Lock()


def secret() -> bytes:
    """Signing key for session cookies; created once and kept in config.ini so restarts keep sessions."""
    global _secret_cache
    with _secret_lock:
        if _secret_cache:
            return _secret_cache
        env = os.environ.get("GEOMAG_SESSION_SECRET")
        s = env or read_config().get("auth", "secret", fallback="").strip()
        if not s:
            s = secrets.token_urlsafe(48)
            try:
                _set_option("auth", "secret", s)
            except OSError:
                pass            # read-only config: sessions then end when the server restarts
        _secret_cache = s.encode()
        return _secret_cache


# ----------------------------------------------------------------------------- roles + verification
def role_of(user: str, s: dict | None = None) -> str | None:
    s = s or settings()
    u = user.lower()
    if u in s["allowed"]:
        return "editor"
    if u in s["viewers"]:
        return "viewer"
    if s["mode"] == "password" and u in s["users"] and not s["allowed"]:
        return "editor"          # local users are editors unless an explicit list says otherwise
    return None


_fails: dict[str, list[float]] = {}
_fails_lock = threading.Lock()


def _locked(keys: list[str]) -> bool:
    now = time.time()
    with _fails_lock:
        for k in keys:
            v = [t for t in _fails.get(k, []) if now - t < max(FAIL_WINDOW, LOCK_SECONDS)]
            _fails[k] = v
            if len([t for t in v if now - t < FAIL_WINDOW]) >= MAX_FAILS:
                return True
    return False


def _fail(keys: list[str]):
    with _fails_lock:
        for k in keys:
            _fails.setdefault(k, []).append(time.time())


def _clear(keys: list[str]):
    with _fails_lock:
        for k in keys:
            _fails.pop(k, None)


def check(user: str, password: str, client: str = "?") -> tuple[bool, str, str | None]:
    """-> (ok, error code, role). Error codes: missing, bad_user, locked, denied, bad_password, ldap_config, ldap_down."""
    s = settings()
    user = (user or "").strip()
    if "\\" in user:
        user = user.split("\\", 1)[1]
    if "@" in user:
        user = user.split("@", 1)[0]
    if not user or not password:
        return False, "missing", None
    if not USER_RX.match(user):
        return False, "bad_user", None
    keys = [f"u:{user.lower()}", f"c:{client}"]
    if _locked(keys):
        audit("login_locked", user, client)
        return False, "locked", None
    role = role_of(user, s)
    if s["mode"] == "password":
        h = s["users"].get(user.lower())
        ok = _verify_hash(password, h or _DUMMY) and bool(h)
    elif s["mode"] == "ldap":
        if not s["allowed"] and not s["viewers"]:
            return False, "ldap_config", None
        if not s["server"].lower().startswith("ldaps://") and not s["allow_plain_ldap"]:
            return False, "ldap_config", None
        try:
            ok = _ldap_bind(s, user, password)
        except Exception as ex:
            audit("login_ldap_error", user, client, str(ex)[:200])
            return False, "ldap_down", None
    else:
        return True, "", "editor"
    if not ok:
        _fail(keys)
        audit("login_failed", user, client)
        return False, "bad_password", None
    if role is None:
        audit("login_denied", user, client)
        return False, "denied", None
    _clear(keys)
    audit("login", user, client, role)
    return True, "", role


def _ldap_bind(s: dict, user: str, password: str) -> bool:
    from ldap3 import NTLM, SIMPLE, Connection, Server
    srv = Server(s["server"], connect_timeout=5)
    if s["domain"]:
        conn = Connection(srv, user=f"{s['domain']}\\{user}", password=password, authentication=NTLM, receive_timeout=10)
    else:
        conn = Connection(srv, user=user, password=password, authentication=SIMPLE, receive_timeout=10)
    try:
        return bool(conn.bind())
    finally:
        try:
            conn.unbind()
        except Exception:
            pass


# ----------------------------------------------------------------------------- session tokens
_revoked: dict[str, float] = {}


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_token(user: str, role: str, hours: float | None = None) -> str:
    now = int(time.time())
    body = {"u": user.lower(), "r": role, "iat": now, "exp": now + int((hours or settings()["session_hours"]) * 3600),
            "sid": secrets.token_urlsafe(12)}
    p = _b64(json.dumps(body, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret(), p.encode(), hashlib.sha256).digest())
    return f"{p}.{sig}"


def read_token(tok: str | None) -> dict | None:
    """Valid, unexpired, not revoked token -> payload with the user's *current* role (lists may change)."""
    if not tok or "." not in tok or len(tok) > 1024:
        return None
    p, sig = tok.rsplit(".", 1)
    good = _b64(hmac.new(secret(), p.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, good):
        return None
    try:
        body = json.loads(_unb64(p))
    except Exception:
        return None
    if body.get("exp", 0) < time.time() or body.get("sid") in _revoked:
        return None
    s = settings()
    if s["mode"] == "none":
        return None
    role = role_of(body["u"], s)
    if role is None:
        return None
    body["r"] = role
    return body


def revoke(payload: dict):
    now = time.time()
    for k in [k for k, v in _revoked.items() if v < now]:
        _revoked.pop(k)
    _revoked[payload["sid"]] = payload["exp"]


# ----------------------------------------------------------------------------- audit log
_audit = logging.getLogger("geomag.audit")


def _audit_setup():
    if _audit.handlers:
        return
    d = os.path.join(BASE, "logs")
    try:
        os.makedirs(d, exist_ok=True)
        h = RotatingFileHandler(os.path.join(d, "audit.log"), maxBytes=5_000_000, backupCount=10, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s\t%(message)s"))
        _audit.addHandler(h)
        _audit.setLevel(logging.INFO)
        _audit.propagate = False
    except OSError:
        pass


def audit(event: str, user: str | None, client: str, detail: str = ""):
    _audit_setup()
    _audit.info("\t".join([event, user or "-", client or "-", detail.replace("\t", " ").replace("\n", " ")]))


# ----------------------------------------------------------------------------- CLI
def add_user(name: str, password: str):
    _set_option("users", name.lower(), _hash(password))
    if settings()["mode"] == "none":
        _set_option("auth", "mode", "password")


def remove_user(name: str) -> bool:
    if name.lower() not in settings()["users"]:
        return False
    _set_option("users", name.lower(), None)
    return True


if __name__ == "__main__":
    import getpass
    if len(sys.argv) == 3 and sys.argv[1] == "add":
        if not USER_RX.match(sys.argv[2]):
            sys.exit("user name: letters, digits, . _ - only")
        p1 = getpass.getpass("password: "); p2 = getpass.getpass("again: ")
        if p1 != p2 or len(p1) < 10:
            sys.exit("passwords differ or shorter than 10 characters")
        add_user(sys.argv[2], p1)
        print(f"user {sys.argv[2]} saved in {CONFIG_PATH}; auth mode = password (unless already ldap)")
    elif len(sys.argv) == 3 and sys.argv[1] == "remove":
        print("removed" if remove_user(sys.argv[2]) else "no such user")
    elif len(sys.argv) == 3 and sys.argv[1] == "test-ldap":
        p = getpass.getpass("password: ")
        print(check(sys.argv[2], p, "cli"))
    else:
        print("usage: python -m core.auth add <user> | remove <user> | test-ldap <user>")
