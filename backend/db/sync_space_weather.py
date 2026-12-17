"""Download Kp/ap (GFZ Potsdam) and the NOAA 3-day Kp forecast into the DB. Called by run_dashboard.bat;
safe to run any time (only missing or provisional days are fetched). No internet -> prints the error, exits 0."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import config as CFG  # noqa: E402
from core import db  # noqa: E402
from core import spaceweather as SW  # noqa: E402

if __name__ == "__main__":
    if not CFG.internet_enabled():
        print("space weather: [internet] enabled = no – skipped"); sys.exit(0)
    try:
        res = SW.sync(db.engine_from(), CFG.ca_file())
        print("space weather:", res)
    except Exception as ex:
        print("space weather sync failed:", ex)
