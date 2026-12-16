"""python -m api  -> start the server.

[server] host = 127.0.0.1 (default): reachable only from the server itself.
[server] host = 0.0.0.0 (set by server\\open_to_org_network.bat): reachable from the org network on [server] port.
There is no login: anyone who can reach the port can view and change data.
"""
import os

import uvicorn

from core.config import read_config

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def main():
    cp = read_config()
    host = cp.get("server", "host", fallback="127.0.0.1").strip()
    port = cp.getint("server", "port", fallback=8501)
    url = f"http://localhost:{port}"
    if host in LOOPBACK:
        print(f"Magnetic declination dashboard: {url}  (this server only)")
    else:
        import socket
        print(f"Magnetic declination dashboard: http://{socket.gethostname().lower()}:{port}  (org network, no login)")
    if os.environ.get("GEOMAG_OPEN_BROWSER") == "1":
        import threading
        import webbrowser
        threading.Timer(3.0, lambda: webbrowser.open(url)).start()
    uvicorn.run("api.main:app", host=host, port=port, log_level="info", proxy_headers=False)


if __name__ == "__main__":
    main()
