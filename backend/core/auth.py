"""
Login gate for the dashboard (config.ini, section [auth]).

  mode = none       no login (default while the dashboard listens on 127.0.0.1 only)
  mode = password   local users:  python -m core.auth add amos      (stores a PBKDF2 hash in config.ini)
  mode = ldap       Survey of Israel Active Directory user + password
                    ldap_server = ldaps://dc01.mapi.local      ; ASSUMPTION - get the real name from IT
                    ldap_domain = MAPI                          ; NetBIOS domain -> binds as MAPI\\user
                    allowed_users = amos, ben                   ; optional whitelist (empty = any domain user)
Passwords are never stored for LDAP; the bind is only used to verify them.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import sys

from core.config import CONFIG_PATH, read_config

ITER = 200_000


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


def settings():
    cp = read_config()
    a = cp["auth"] if cp.has_section("auth") else {}
    allowed = [u.strip().lower() for u in a.get("allowed_users", "").split(",") if u.strip()]
    return dict(mode=a.get("mode", "none").strip().lower(), server=a.get("ldap_server", ""),
                domain=a.get("ldap_domain", ""), allowed=allowed,
                users=dict(cp["users"]) if cp.has_section("users") else {})


def check(user: str, password: str) -> tuple[bool, str]:
    s = settings()
    user = (user or "").strip()
    if not user or not password:
        return False, "חסר שם משתמש או סיסמה"
    if s["allowed"] and user.lower() not in s["allowed"]:
        return False, "המשתמש אינו מורשה למערכת"
    if s["mode"] == "password":
        h = s["users"].get(user.lower())
        return (True, "") if h and _verify_hash(password, h) else (False, "שם משתמש או סיסמה שגויים")
    if s["mode"] == "ldap":
        try:
            from ldap3 import NTLM, SIMPLE, Connection, Server
            srv = Server(s["server"], connect_timeout=5)
            who = f"{s['domain']}\\{user}" if s["domain"] and "\\" not in user and "@" not in user else user
            conn = Connection(srv, user=who, password=password, authentication=NTLM if "\\" in who else SIMPLE)
            ok = conn.bind()
            conn.unbind()
            return (True, "") if ok else (False, "שם משתמש או סיסמה ארגוניים שגויים")
        except Exception as ex:
            return False, f"אין חיבור לשרת הזדהות: {ex}"
    return True, ""


def add_user(name: str, password: str):
    import configparser
    cp = configparser.ConfigParser()
    cp.read(CONFIG_PATH, encoding="utf-8")
    if not cp.has_section("users"):
        cp.add_section("users")
    cp["users"][name.lower()] = _hash(password)
    if not cp.has_section("auth"):
        cp.add_section("auth")
    cp["auth"]["mode"] = cp["auth"].get("mode", "password") if cp["auth"].get("mode", "none") != "none" else "password"
    with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
        cp.write(fh)


if __name__ == "__main__":
    import getpass
    if len(sys.argv) == 3 and sys.argv[1] == "add":
        p1 = getpass.getpass("password: "); p2 = getpass.getpass("again: ")
        if p1 != p2 or len(p1) < 8:
            sys.exit("passwords differ or shorter than 8 characters")
        add_user(sys.argv[2], p1)
        print(f"user {sys.argv[2]} saved in {CONFIG_PATH}; auth mode = password")
    else:
        print("usage: python -m core.auth add <user>")
