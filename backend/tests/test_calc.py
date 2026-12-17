"""Calculator + export endpoints. They need no database."""
import io
import os
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
BGY = dict(lat=31.729166, lon=35.072222)


def test_declination_matches_noaa_bgy():
    # NOAA (WMM-2025) for BGY on 2024-12-31: 4° 56' E, changing 1.0' E/yr
    r = c.get("/api/calc/declination", params={**BGY, "date": "2024-12-31", "model": "WMM"}).json()
    assert r["D_dm"] == "4° 56' E"
    assert abs(r["dD"] - 1.0) < 0.1
    assert r["validity"]["in_validity"] is False   # 2024-12-31 is before WMM-2025 epoch


def test_historic_years_and_rate():
    r = c.get("/api/calc/historic", params={**BGY, "start_year": 1990, "end_year": 2000}).json()
    assert [x["year"] for x in r["rows"]] == list(range(1990, 2001))
    assert all(x["D"] is not None and x["rate_arcmin"] is not None for x in r["rows"])


def test_field_components_consistent():
    r = c.get("/api/calc/field", params={**BGY, "start": "2026-01-01", "end": "2028-01-01", "step_years": 1}).json()
    assert len(r["rows"]) == 3
    row = r["rows"][0]
    assert abs((row["X"] ** 2 + row["Y"] ** 2) ** 0.5 - row["H"]) < 1e-6
    assert set(r["change"]) == {"D", "I", "H", "X", "Y", "Z", "F"}


def test_grid_shape_and_limit():
    r = c.get("/api/calc/grid", params={"south": 30, "north": 31, "west": 34, "east": 35, "lat_step": 0.5, "lon_step": 0.25, "model": "WMM"}).json()
    assert len(r["lat"]) == 3 and len(r["lon"]) == 5 and len(r["z"]) == 3 and len(r["z"][0]) == 5
    big = c.get("/api/calc/grid", params={"lat_step": 0.01, "lon_step": 0.01, "model": "WMMHR"})
    assert big.status_code == 422


def test_compass_and_convergence():
    r = c.get("/api/calc/compass", params={**BGY, "bearing": 359, "date": "2026-06-01"}).json()
    assert abs(r["true_bearing"] - (359 + r["D"]) % 360) < 1e-9
    assert -0.2 < r["convergence"] < 0    # Bar Giora is west of the ITM central meridian
    assert abs(r["grid_bearing"] - (r["true_bearing"] - r["convergence"]) % 360) < 1e-9


def test_coords_roundtrip():
    a = c.get("/api/calc/coords", params={"e": 208600, "n": 625800}).json()
    b = c.get("/api/calc/coords", params={"lat": a["lat"], "lon": a["lon"]}).json()
    assert abs(b["e"] - 208600) < 0.01 and abs(b["n"] - 625800) < 0.01


def test_bad_input_422():
    assert c.get("/api/calc/declination", params={"lat": 95, "lon": 0}).status_code == 422
    assert c.get("/api/calc/declination", params={**BGY, "model": "XYZ"}).status_code == 422


def test_excel_export():
    body = {"filename": "דקלינציה", "sheets": [{"name": "a/b:c", "rows": [{"x": 1, "y": "ש"}, {"x": 2, "y": None}]}]}
    r = c.post("/api/export/excel", json=body)
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb[wb.sheetnames[0]]
    assert [c.value for c in ws[1]] == ["x", "y"] and ws["B2"].value == "ש"
