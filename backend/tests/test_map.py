"""Stage 6: field points, epoch reduction, point comparison, kriging, exports, QGIS layer import. Needs a loaded DB."""
import io
import json
import os
import sys

import openpyxl
import pytest
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api.deps import engine  # noqa: E402
from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
pytestmark = pytest.mark.skipif(not c.get("/api/health").json().get("points"), reason="no field points in the database")
P = {"epoch": 2025.5, "step": 0.1}


def test_points_reduction():
    none = c.get("/api/map/points", params={"epoch": 2025.5, "reduce": "none"}).json()
    bgy = c.get("/api/map/points", params={"epoch": 2025.5, "reduce": "bgy"}).json()
    assert len(none["points"]) == len(bgy["points"]) > 50
    a, b = none["points"][0], bgy["points"][0]
    assert a["D_epoch"] == a["D_meas"] and abs(b["D_epoch"] - b["D_meas"] - b["shift_arcmin"] / 60) < 1e-12
    # with the BGY method every point measured at the same epoch moves by the same amount
    same = {round(p["shift_arcmin"], 9) for p in bgy["points"] if p["epoch"] == b["epoch"]}
    assert len(same) == 1
    assert any(s["code"] == "BGY" for s in bgy["stations"])


def test_compare_two_points():
    r = c.post("/api/map/compare", json={"a": {"lat": 31.73, "lon": 35.07, "value": 4.7}, "b": {"lat": 29.56, "lon": 34.95}, "model": "WMMHR", "epoch": 2026.5}).json()
    assert 240 < r["distance_km"] < 245 and 180 < r["azimuth_deg"] < 190
    assert "resid_a_arcmin" in r and "value_diff_arcmin" not in r
    assert c.post("/api/map/compare", json={"a": {"lat": 0, "lon": 0}, "b": {"lat": 1, "lon": 1}, "model": "XX"}).status_code == 422


def test_krige_grid_and_delta():
    r = c.get("/api/map/krige", params=P).json()
    assert len(r["krig"]) == len(r["lat"]) and len(r["krig"][0]) == len(r["lon"])
    for i, row in enumerate(r["krig"]):
        for j, v in enumerate(row):
            if v is not None:
                assert abs((r["model"][i][j] - v) * 60 - r["delta_arcmin"][i][j]) < 1e-2
    s = r["stats"]
    assert 4 < s["krig"]["mean"] < 6 and s["delta_arcmin"]["rms"] < 30
    assert abs(s["krig_minus_meas_arcmin"]["mean"]) < 3   # unbiased at the points
    assert c.get("/api/map/krige", params={**P, "step": 0.01, "max_dist_km": 500}).status_code == 422  # too dense


def test_krige_exports():
    x = c.get("/api/map/krige/export", params={**P, "fmt": "xlsx"})
    wb = openpyxl.load_workbook(io.BytesIO(x.content), read_only=True)
    assert {"GRID", "POINTS", "PARAMS"} <= set(wb.sheetnames)
    t = c.get("/api/map/krige/export", params={**P, "fmt": "tif", "layer": "delta"})
    assert t.status_code == 200 and len(t.content) > 500
    g = c.get("/api/map/points/export", params={"fmt": "geojson", "epoch": 2025.5}).json()
    assert g["type"] == "FeatureCollection" and g["features"][0]["geometry"]["type"] == "Point"


def test_layer_import_roundtrip():
    gj = {"type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::2039"}},
          "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [200000, 600000]}, "properties": {"name": "pytest_A", "no": 901, "dlt": 0.05}},
                       {"type": "Feature", "geometry": {"type": "Point", "coordinates": [210000, 700000]}, "properties": {"name": "pytest_B", "no": 902, "dlt": 0.2}}]}
    try:
        r = c.post("/api/map/layer/check", files={"file": ("t.geojson", json.dumps(gj).encode(), "application/geo+json")})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["n"] == 2 and j["guess"]["name"] == "name" and j["guess"]["delta"] == "dlt"
        assert 34.9 < j["preview"][0]["lon"] < 35.1
        s = c.post("/api/map/layer/commit", json={"layer_id": j["layer_id"], "name_field": "name", "number_field": "no",
                                                   "value_field": "dlt", "value_kind": "delta", "epoch": 2025.5, "source": "pytest"})
        assert s.status_code == 200, s.text
        assert s.json()["saved"] == 2
        pts = {p["name"]: p for p in c.get("/api/map/points", params={"epoch": 2025.5, "reduce": "none"}).json()["points"]}
        assert abs(pts["pytest_B"]["D_meas"] - pts["pytest_A"]["D_meas"] - 0.15) < 1e-9
    finally:
        with engine().begin() as cn:
            cn.execute(text("DELETE FROM geomag.field_measurement WHERE point_id IN (SELECT point_id FROM geomag.field_point WHERE name LIKE 'pytest_%')"))
            cn.execute(text("DELETE FROM geomag.field_point WHERE name LIKE 'pytest_%'"))
