"""API smoke tests. Need a PostgreSQL loaded with MEAS (config.ini or GEOMAG_DB_URL); skipped otherwise."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

client = TestClient(app, headers={"X-GeoMag": "1"})
health = client.get("/api/health").json()
needs_db = pytest.mark.skipif(not health.get("db_ok") or not health.get("readings"), reason="no loaded database")


def test_health_shape():
    assert {"version", "db_configured", "db_ok"} <= set(health)


def test_unknown_api_path_is_404():
    assert client.get("/api/does-not-exist").status_code == 404


def test_foreign_host_rejected():
    assert client.get("/api/health", headers={"host": "evil.example.com"}).status_code == 400


@needs_db
def test_overview():
    o = client.get("/api/overview").json()
    assert not o["empty"]
    assert 4.3 < o["kpi"]["D_mean"] < 5.0
    years = [a["year"] for a in o["annual"]]
    assert years == sorted(years) and 2020 in years
    assert o["models"]["WMMHR"] and o["models"]["IGRF"]


@needs_db
def test_annual_without_qc_matches_meas_sheets():
    # MEAS AVG sheets: 2021 = 4.5986, 2023 = 4.6659, 2024 = 4.6816 (no outlier filter)
    a = {r["year"]: r["D_mean"] for r in client.get("/api/annual", params={"method": "none"}).json()["annual"]}
    for y, v in {2021: 4.5986, 2023: 4.6659, 2024: 4.6816}.items():
        assert abs(a[y] - v) < 5e-4, (y, a[y])


@needs_db
def test_qc_filter_changes_rejections():
    n_none = client.get("/api/overview", params={"method": "none"}).json()["kpi"]["n_rejected"]
    n_mad = client.get("/api/overview", params={"method": "mad", "k": 3.5}).json()["kpi"]["n_rejected"]
    assert n_mad >= n_none


def test_bad_qc_param_is_422():
    assert client.get("/api/overview", params={"method": "bogus"}).status_code == 422


def test_write_guard_without_login():
    bare = TestClient(app)
    assert bare.get("/api/auth/me").status_code == 404          # login removed
    assert bare.post("/api/raw/sync").status_code == 403         # no X-GeoMag header
    assert bare.post("/api/raw/sync", headers={"X-GeoMag": "1", "Origin": "http://evil.example.com"}).status_code == 403
