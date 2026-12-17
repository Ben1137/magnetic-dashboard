"""Three norths: ITM grid convergence sign, grid-magnetic angle, API sources."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import norths as N  # noqa: E402


@pytest.mark.parametrize("lat,lon", [(31.7291, 35.0722), (33.0, 35.8), (29.55, 34.95), (32.08, 34.78), (31.5, 35.2045)])
def test_convergence_is_true_azimuth_of_grid_north(lat, lon):
    g = N.convergence(lat, lon)
    # a step due north has grid azimuth −γ  (grid bearing = true bearing − γ)
    assert N.grid_azimuth_of_true_north(lat, lon) == pytest.approx(-g, abs=2e-4)
    # textbook approximation γ ≈ Δλ·sinφ: negative west of the central meridian 35.2045°
    import math
    assert g == pytest.approx((lon - N.ITM_LON0) * math.sin(math.radians(lat)), abs=5e-3)


def test_bgy_convergence_and_gm():
    r = N.norths(31.7291, 35.0722, 4.68, 0.2)
    assert -0.08 < r["gamma"] < -0.06
    assert r["gm_angle"] == pytest.approx(4.68 - r["gamma"])
    assert r["grid_az"]["magnetic"] == pytest.approx(r["gm_angle"]) and r["grid_az"]["true"] == pytest.approx(-r["gamma"])
    assert N.convergence(40.0, 29.0) is None


from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app)


def test_api_manual_and_model():
    r = c.get("/api/norths/point", params={"e": 208600, "n": 625800, "source": "manual", "D": 4.5, "date": "2026-06-01"})
    assert r.status_code == 200
    j = r.json()
    assert j["source_used"] == "manual" and j["D"] == 4.5 and j["gm_angle"] == pytest.approx(4.5 - j["gamma"])
    assert abs(j["lat"] - 31.729) < 0.01
    m = c.get("/api/norths/point", params={"lat": 31.7291, "lon": 35.0722, "source": "model", "date": "2026-06-01"}).json()
    assert m["D"] == pytest.approx(m["D_model"]) and m["annual_change_source"] == "model"
    assert c.get("/api/norths/point", params={"lat": 40, "lon": 29}).status_code == 422
    assert c.get("/api/norths/point", params={"source": "model"}).status_code == 422
    assert c.get("/api/norths/point", params={"lat": 31.7, "lon": 35.0, "source": "manual"}).status_code == 422


def test_api_kriging_falls_back_cleanly():
    j = c.get("/api/norths/point", params={"lat": 31.7291, "lon": 35.0722, "source": "kriging"}).json()
    assert j["source_used"] in ("kriging", "bgy", "model") and 3.5 < j["D"] < 6
