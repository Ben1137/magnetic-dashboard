"""Sq Fourier model: recovers a known secular + seasonal + diurnal signal and normalizes to the reference hour."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import sqmodel as SQ  # noqa: E402

LON = 35.0722


def _synthetic(n=400, noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    days = pd.to_datetime("2020-01-01") + pd.to_timedelta(np.sort(rng.uniform(0, 4 * 365, n)), unit="D")
    hours = rng.uniform(0, 24, n)                      # full LT coverage -> diurnal well determined
    t_utc = days.normalize() + pd.to_timedelta(hours, unit="h")
    t = SQ.decimal_year(pd.Series(t_utc)); lt = SQ.solar_lt(pd.Series(t_utc), LON)
    d = (270 + 2.0 * (t - 2022)) + 1.5 * np.cos(2 * np.pi * t) + 4.0 * np.sin(2 * np.pi * lt / 24) + rng.normal(0, noise, n)
    return pd.DataFrame({"t_utc": t_utc, "D_dd": d / 60, "datetime": t_utc}), t, lt


def test_recovers_known_model():
    o, t, lt = _synthetic()
    r = SQ.fit(o, LON, degree=1, seasonal=1, diurnal=1, ridge=0.0)
    c = {x["name"]: x["value"] for x in r["coef"]}
    assert abs(c["a1"] - 2.0) < 1e-6 and abs(c["season_c1"] - 1.5) < 1e-6
    assert abs(c["diurnal_s1"] - 4.0) < 1e-6 and abs(c["diurnal_c1"]) < 1e-6
    assert r["rms_arcmin"] < 1e-6 and r["lt_span_h"] > 20 and "lt_coverage" not in r["warnings"]


def test_normalization_to_reference_hour():
    o, t, lt = _synthetic()
    r = SQ.fit(o, LON, degree=1, seasonal=1, diurnal=1, ridge=0.0, ref_hour_local=2.0, tz_offset_h=2.0)
    ref_lt = (2.0 - 2.0 + LON / 15) % 24
    rd = r["readings"]
    expect = (270 + 2.0 * (t - 2022)) + 1.5 * np.cos(2 * np.pi * t) + 4.0 * np.sin(2 * np.pi * ref_lt / 24)
    assert np.allclose(rd["D_norm"].values * 60, expect, atol=1e-6)
    assert abs(r["ref_lt_solar"] - ref_lt) < 1e-9


def test_narrow_window_is_flagged_and_ridge_auto_runs():
    o, *_ = _synthetic(noise=0.5)
    lt = SQ.solar_lt(o["t_utc"], LON)
    narrow = o[(lt > 5) & (lt < 9)]
    r = SQ.fit(narrow, LON, degree=1, seasonal=1, diurnal=2, ridge="auto")
    assert "lt_coverage" in r["warnings"] and r["ridge"] >= 0
    assert (r["readings"]["sq_correction_se_arcmin"] >= 0).all()


def test_curve_mode_uses_stored_curve():
    o, t, lt = _synthetic()
    grid = np.arange(0, 24, 0.5)
    curve = pd.DataFrame([{"month": m, "lt_hour": h, "dD_arcmin": 4.0 * np.sin(2 * np.pi * h / 24)} for m in range(1, 13) for h in grid])
    r = SQ.fit(o, LON, degree=1, seasonal=1, curve=curve)
    assert r["mode"] == "curve" and r["rms_arcmin"] < 0.05


def test_too_few_readings():
    o, *_ = _synthetic(n=5)
    with pytest.raises(ValueError):
        SQ.fit(o, LON)


def test_hour_effect_bins():
    o, *_ = _synthetic()
    h = SQ.hour_effect(o, LON)
    assert {"local_hour", "mean_resid_arcmin", "n"} <= set(h.columns) and h["n"].sum() > 0


from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
h = c.get("/api/health").json()


@pytest.mark.skipif(not h.get("db_ok") or not h.get("readings") or h.get("schema_missing"), reason="no loaded database")
def test_fit_endpoint_on_bgy():
    j = c.get("/api/sq/fit").json()
    assert j["mode"] == "fit" and j["n"] > 50
    assert 0 < j["diurnal_amp_summer_arcmin"] < 15          # Amos: 5'-15' peak-to-peak within a day
    assert j["annual"] and j["hour_effect"] and all("D_norm" in r for r in j["readings"][:3])
    assert c.get("/api/sq/fit", params={"curve": "nope"}).status_code == 404
