"""Stage 5: trend fit, model vs measured, periods, history, stations, table import. Needs a loaded DB."""
import os
import sys

import pytest
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api.deps import engine  # noqa: E402
from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
pytestmark = pytest.mark.skipif(not c.get("/api/health").json().get("readings"), reason="no loaded database")


def test_trend_fit_and_forecast():
    r = c.get("/api/compare/trend", params={"degree": 1, "harmonics": 1, "from_year": 2020, "forecast_years": 0.5}).json()
    assert r["n"] > 20 and r["fit"] and r["forecast"]
    assert all(f["t"] > r["t_end"] for f in r["forecast"])
    assert abs(r["rate_end_arcmin"]) < 10 and r["rms_arcmin"] < 5
    assert c.get("/api/compare/trend", params={"from_year": 2100}).status_code == 422


def test_model_vs_measured_offset():
    r = c.get("/api/compare/model-vs-measured").json()
    assert "IGRF" in r["models"]
    # BGY reads ~0.2-0.3° less than the global models (known local offset)
    ig = [y["delta_IGRF"] for y in r["yearly"] if y.get("delta_IGRF") is not None]
    assert ig and all(5 < v < 25 for v in ig)


def test_periods():
    r = c.get("/api/compare/periods", params={"a_start": "2024-01-01", "a_end": "2024-12-31",
                                              "b_start": "2025-01-01", "b_end": "2025-12-31"}).json()
    assert r["a"]["n"] >= 2 and r["b"]["n"] >= 2 and 0 <= r["p"] <= 1
    assert abs(r["diff_arcmin"] - (r["b"]["mean"] - r["a"]["mean"]) * 60) < 1e-9
    bad = c.get("/api/compare/periods", params={"a_start": "1950-01-01", "a_end": "1950-02-01",
                                                "b_start": "2025-01-01", "b_end": "2025-12-31"})
    assert bad.status_code == 422


def test_history_and_stations():
    h = c.get("/api/compare/history").json()
    assert h["history"] and h["annual"] and h["igrf"] and h["combined"]
    st = {s["code"]: s for s in c.get("/api/compare/stations").json()}
    assert st["BGY"]["n_readings"] > 0 and st["BGY"]["annual"]
    assert all(abs(a.get("minus_bgy_arcmin") or 0) < 1e-9 for a in st["BGY"]["annual"])


def test_table_import_check_commit():
    name = "pytest_import.csv"
    csv = "date,time,D,M,S,observer\n1971-03-01,09:00,3,1,10,Py\n1971-09-01,09:00,3,2,20,Py\n"
    try:
        r = c.post("/api/import/table/check", files={"file": (name, csv.encode(), "text/csv")}, data={"station": "EILAT"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["summary"][0]["station"] == "EILAT" and j["summary"][0]["new"] == 2
        assert c.post("/api/import/table/commit", json={"import_id": j["import_id"]}).json()["inserted"] == 2
        assert c.post("/api/import/table/commit", json={"import_id": j["import_id"]}).status_code == 404
        again = c.post("/api/import/table/check", files={"file": (name, csv.encode(), "text/csv")}, data={"station": "EILAT"}).json()
        assert again["summary"][0]["new"] == 0
        assert c.get("/api/overview").status_code == 200
    finally:
        with engine().begin() as cn:
            cn.execute(text("DELETE FROM geomag.observation WHERE source_file = :f"), {"f": name})
