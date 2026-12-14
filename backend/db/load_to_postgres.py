"""
Command-line loader: MEAS workbook (and any later Excel/CSV files) -> PostgreSQL geomag schema.

Usage (Windows CMD / Linux):
  (connection is read from config.ini, or env GEOMAG_DB_URL, or --url)
  python db/load_to_postgres.py --init  "C:\\GeoMag\\Meas.xlsx"
  python db/load_to_postgres.py  new_obs_2027.xlsx  other.csv

--init  creates the schema/tables (safe to repeat).
Re-loading the same file is safe: duplicate readings are skipped.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import db  # noqa: E402
from core.meas_loader import load_workbook  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--url", default=None, help="SQLAlchemy URL (default: env GEOMAG_DB_URL)")
    ap.add_argument("--init", action="store_true", help="create schema first")
    ap.add_argument("--points-epoch", type=float, default=2024.5)
    a = ap.parse_args()
    eng = db.engine_from(a.url)
    if a.init:
        db.init_schema(eng); print("schema ready")
    for f in a.files:
        md = load_workbook(f, os.path.basename(f))
        res = db.import_meas_workbook(eng, md, os.path.basename(f), a.points_epoch)
        print(f"{f}: {len(md.obs)} readings parsed -> {res}")
        for i in md.issues:
            print("  ! ", i)


if __name__ == "__main__":
    main()
