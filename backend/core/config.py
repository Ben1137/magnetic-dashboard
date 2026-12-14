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
