"""python -m api  -> start the server.

Listens on 127.0.0.1 only. Any other host in config.ini is refused until the
organisational login (stage 8) exists, so the data can never be exposed without it.
"""
import sys

import uvicorn

from core.config import read_config

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def main():
    cp = read_config()
    host = cp.get("server", "host", fallback="127.0.0.1").strip()
    port = cp.getint("server", "port", fallback=8501)
    if host not in LOOPBACK:
        sys.exit(f"config.ini [server] host = {host}: refused. Network access requires the org login (stage 8). "
                 "Use host = 127.0.0.1.")
    uvicorn.run("api.main:app", host=host, port=port, log_level="info", proxy_headers=False)


if __name__ == "__main__":
    main()
