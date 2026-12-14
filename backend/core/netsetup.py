"""Interactive helper behind server\\open_to_org_network.bat / close_to_network.bat.

  python -m core.netsetup open    -> asks what is missing (login type, AD server, users, server names),
                                     creates an HTTPS certificate if there is none, sets host = 0.0.0.0
  python -m core.netsetup close   -> host = 127.0.0.1 (this server only); login settings are kept
  python -m core.netsetup status
Edits config.ini in place (comments are kept).
"""
from __future__ import annotations

import os
import socket
import sys

from core import auth as AU
from core.auth import USER_RX, _set_option
from core.config import BASE, CONFIG_PATH, read_config


def _ask(q: str, default: str = "") -> str:
    v = input(f"{q}{f' [{default}]' if default else ''}: ").strip()
    return v or default


def _users(q: str, default: str) -> str:
    while True:
        v = _ask(q, default)
        bad = [u for u in (x.strip() for x in v.split(",")) if u and not USER_RX.match(u)]
        if not bad:
            return ", ".join(x.strip().lower() for x in v.split(",") if x.strip())
        print(f"  invalid user names: {bad}")


def status():
    cp = read_config()
    s = AU.settings()
    print(f"config:        {CONFIG_PATH}")
    print(f"host:          {cp.get('server', 'host', fallback='127.0.0.1')}:{cp.get('server', 'port', fallback='8501')}")
    print(f"public_names:  {cp.get('server', 'public_names', fallback='')}")
    print(f"https:         {cp.get('server', 'ssl_certfile', fallback='') or 'no'}")
    print(f"login:         {s['mode']}  {s['server'] if s['mode'] == 'ldap' else ''}")
    print(f"editors:       {', '.join(s['allowed']) or '-'}")
    print(f"viewers:       {', '.join(s['viewers']) or '-'}")
    if s["mode"] == "password":
        print(f"local users:   {', '.join(s['users']) or '-'}")


def open_():
    if not os.path.exists(CONFIG_PATH):
        sys.exit("config.ini not found - run install_server.bat first")
    s = AU.settings()
    if s["mode"] == "none":
        print("Network access needs a login. 1 = org (Active Directory) user   2 = local dashboard users")
        m = _ask("choice", "1")
        if m == "1":
            _set_option("auth", "mode", "ldap")
            _set_option("auth", "ldap_server", _ask("AD server (from IT), e.g. ldaps://dc01.mapi.local", s["server"] or "ldaps://"))
            _set_option("auth", "ldap_domain", _ask("NetBIOS domain, e.g. MAPI", s["domain"]))
        else:
            _set_option("auth", "mode", "password")
            print("Add users afterwards with:  .venv\\Scripts\\python -m core.auth add <name>")
        s = AU.settings()
    if s["mode"] == "ldap" and not s["server"].lower().startswith("ldaps://"):
        print("WARNING: ldap_server is not ldaps:// - passwords to the AD would not be encrypted; logins will be refused "
              "unless [auth] ldap_allow_plain = yes.")
    _set_option("auth", "allowed_users", _users("Users who may change data (comma separated)", ", ".join(s["allowed"]) or "amos, ben"))
    _set_option("auth", "viewer_users", _users("Users who may only view (comma separated, may be empty)", ", ".join(s["viewers"])))
    cp = read_config()
    host = socket.gethostname().lower()
    names = _ask("Names users will type in the browser (comma separated)", cp.get("server", "public_names", fallback="") or host)
    _set_option("server", "public_names", ", ".join(n.strip().lower() for n in names.split(",") if n.strip()))
    cert = cp.get("server", "ssl_certfile", fallback="").strip()
    if not cert or not os.path.isfile(cert if os.path.isabs(cert) else os.path.join(BASE, cert)):
        from core import tls
        crt, key = tls.make([n.strip() for n in names.split(",") if n.strip()])
        _set_option("server", "ssl_certfile", os.path.relpath(crt, BASE))
        _set_option("server", "ssl_keyfile", os.path.relpath(key, BASE))
        print(f"self-signed HTTPS certificate created: {crt}\n  (better: ask IT for a certificate from the org CA and replace geomag.crt / geomag.key)")
    _set_option("server", "host", "0.0.0.0")
    AU.secret()
    print("\nDone. Restart run_dashboard.bat. Users open:  https://" + names.split(",")[0].strip() + ":" + cp.get("server", "port", fallback="8501"))


def close():
    _set_option("server", "host", "127.0.0.1")
    print("host = 127.0.0.1 - the dashboard is reachable only from this server (restart run_dashboard.bat).")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    {"open": open_, "close": close, "status": status}.get(cmd, status)()
