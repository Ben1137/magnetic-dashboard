"""Helper behind server\\open_to_org_network.bat / close_to_network.bat (no login, plain HTTP).

  python -m core.netsetup open [port]  -> host = 0.0.0.0, port, writes GeoMag.url (shortcut for Amos)
  python -m core.netsetup close        -> host = 127.0.0.1 (this server only)
  python -m core.netsetup status
Edits config.ini in place (comments are kept).
"""
from __future__ import annotations

import os
import socket
import sys

from core.config import BASE, CONFIG_PATH, read_config, set_option


def status():
    cp = read_config()
    print(f"config:  {CONFIG_PATH}")
    print(f"host:    {cp.get('server', 'host', fallback='127.0.0.1')}")
    print(f"port:    {cp.get('server', 'port', fallback='8501')}")


def open_(port: str | None = None):
    if not os.path.exists(CONFIG_PATH):
        sys.exit("config.ini not found - run install_server.bat first")
    cp = read_config()
    port = port or cp.get("server", "port", fallback="8501")
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        sys.exit(f"invalid port: {port}")
    set_option("server", "host", "0.0.0.0")
    set_option("server", "port", port)
    name = socket.getfqdn().lower() or socket.gethostname().lower()
    url = f"http://{name}:{port}/"
    shortcut = os.path.join(BASE, "GeoMag.url")
    with open(shortcut, "w", encoding="ascii") as fh:
        fh.write(f"[InternetShortcut]\r\nURL={url}\r\n")
    print(f"host = 0.0.0.0, port = {port}")
    print(f"Dashboard address for Amos: {url}")
    print(f"Desktop shortcut for Amos:  {shortcut}  (copy it to his desktop)")


def close():
    set_option("server", "host", "127.0.0.1")
    print("host = 127.0.0.1 - the dashboard is reachable only from this server (restart run_dashboard.bat).")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "open":
        open_(sys.argv[2] if len(sys.argv) > 2 else None)
    elif cmd == "close":
        close()
    else:
        status()
