"""Settings file (config.ini next to app.py) – written once on the server by setup_server.bat.

[database]
host = localhost
port = 5432
name = geomag
user = geomag_app
password = ...

[app]
meas_path = C:\\GeoMag\\Meas.xlsx      ; optional, only for importing / comparing
"""
import configparser
import os
from urllib.parse import quote_plus

# repo root (config.ini lives there, next to backend/ and frontend/)
BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONFIG_PATH = os.environ.get("GEOMAG_CONFIG", os.path.join(BASE, "config.ini"))


def read_config():
    cp = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
    if os.path.exists(CONFIG_PATH):
        cp.read(CONFIG_PATH, encoding="utf-8")
    return cp


def db_url() -> str | None:
    if os.environ.get("GEOMAG_DB_URL"):
        return os.environ["GEOMAG_DB_URL"]
    cp = read_config()
    if not cp.has_section("database"):
        return None
    d = cp["database"]
    return (f"postgresql+psycopg2://{quote_plus(d.get('user', 'geomag_app'))}:{quote_plus(d.get('password', ''))}"
            f"@{d.get('host', 'localhost')}:{d.get('port', '5432')}/{d.get('name', 'geomag')}")


def meas_path() -> str | None:
    p = os.environ.get("MEAS_PATH") or read_config().get("app", "meas_path", fallback=None)
    return p if p and os.path.exists(p) else None


def raw_folder() -> str | None:
    p = read_config().get("app", "raw_folder", fallback=None)
    return p if p and os.path.isdir(p) else None


def set_option(section: str, key: str, value: str | None):
    """Set (or with value=None remove) one key in config.ini by editing the text, so comments survive."""
    import re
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


def server_names() -> list[str]:
    """Names/addresses the dashboard answers to: local names, this server's name/FQDN/IPv4 addresses
    and anything extra in [server] public_names (blocks DNS-rebinding from a web page)."""
    import socket
    names = {"localhost", "127.0.0.1", "[::1]", "testserver"}
    try:
        host = socket.gethostname()
        names |= {host.lower(), socket.getfqdn().lower()}
        names |= set(socket.gethostbyname_ex(host)[2])
    except OSError:
        pass
    extra = read_config().get("server", "public_names", fallback="")
    names |= {n.strip().lower() for n in extra.split(",") if n.strip()}
    return sorted(n for n in names if n)


def obs_timezone() -> str:
    """Time zone of the times the observers write (default Israel local time, with summer time)."""
    return read_config().get("app", "obs_timezone", fallback="Asia/Jerusalem").strip() or "Asia/Jerusalem"


def ca_file() -> str | None:
    """Optional org root certificate for outgoing HTTPS (space weather, INTERMAGNET), if the firewall inspects HTTPS."""
    p = read_config().get("internet", "ca_file", fallback="").strip()
    if not p:
        p = os.path.join(BASE, "server", "certs", "org-ca.pem")
    return p if os.path.exists(p) else None


def internet_enabled() -> bool:
    if os.environ.get("GEOMAG_INTERNET") is not None:
        return os.environ["GEOMAG_INTERNET"].strip().lower() not in ("no", "false", "0", "off")
    return read_config().get("internet", "enabled", fallback="yes").strip().lower() not in ("no", "false", "0", "off")
