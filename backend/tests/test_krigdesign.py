"""Fixed-variogram kriging: exactness, LOOCV z-scores, greedy new sites, re-survey ranking, API."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import krigdesign as KD  # noqa: E402


def sph(sill=4.0, rng=50.0, nug=1.0):
    def g(h):
        h = np.asarray(h, float)
        s = np.where(h < rng, 1.5 * h / rng - 0.5 * (h / rng) ** 3, 1.0)
        return np.where(h > 0, nug + sill * s, 0.0)
    return g


def test_exact_at_stations_and_variance_grows_with_distance():
    rs = np.random.default_rng(0)
    x, y = rs.uniform(0, 100, 30), rs.uniform(0, 100, 30)
    v = np.sin(x / 20) + rs.normal(0, 0.1, 30)
    ok = KD.FixedOK(x, y, sph())
    z, s = ok.predict(v, x[:3], y[:3])
    assert np.allclose(z, v[:3], atol=1e-8) and np.allclose(s, 0, atol=1e-6)
    _, s_far = ok.predict(v, [400.0], [400.0])
    _, s_mid = ok.predict(v, [50.0], [50.0])
    assert s_far[0] > s_mid[0] > 0
    # with noise semantics a new reading on top of a station is not known exactly
    _, s_noisy = ok.predict(v, x[:1], y[:1], exact=False)
    assert s_noisy[0] >= 1.0 - 1e-9                                   # ≥ √nugget


def test_loocv_calibrated_and_flags_bad_point():
    rs = np.random.default_rng(1)
    x, y = rs.uniform(0, 200, 80), rs.uniform(0, 200, 80)
    v = rs.normal(0, 1.0, 80)                                         # pure nugget field, sigma 1
    g = lambda h: np.where(np.asarray(h) > 0, 1.0, 0.0)  # noqa: E731
    v[5] += 8
    cv = KD.loocv(x, y, v, g)
    st = KD.loocv_stats(cv)
    assert abs(cv["z"].drop(5).mean()) < 0.4 and 0.6 < np.sqrt((cv["z"].drop(5) ** 2).mean()) < 1.6
    assert abs(cv.loc[5, "z"]) > 4 and st["n_outliers"] >= 1


def test_duplicates_ranking_and_greedy():
    x = np.array([0, 0, 50, 100, 100, 0.0]); y = np.array([0, 100, 50, 0, 100, 0.0])   # last = duplicate of first
    v = np.array([0, 0, 0, 0, 0, 5.0])
    cv = KD.loocv(x, y, v, sph())
    assert np.isfinite(cv["loo_sigma"]).all() and (cv["loo_sigma"] > 0).all()
    rk = KD.resurvey_ranking(cv, np.array([1, 1, 1, 20, 1, 1]), cv["loo_sigma"].values)
    assert "duplicate" in rk.loc[5, "reasons"] and "old" in rk.loc[3, "reasons"]
    gx, gy = np.meshgrid(np.arange(0, 101, 10.0), np.arange(0, 101, 10.0))
    inside = KD.inside_hull(x, y, gx.ravel(), gy.ravel())
    assert inside.all()
    new = KD.greedy_new_sites(x, y, sph(), gx.ravel(), gy.ravel(), k=3, min_sep_km=20)
    assert len(new) == 3 and new["mean_sigma_after_all"].iloc[0] < new["mean_sigma_before"].iloc[0]
    # the first pick is the emptiest place: midway on an edge, far from all five stations
    d = np.hypot(new["x_km"].iloc[0] - x, new["y_km"].iloc[0] - y).min()
    assert d >= 40


from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app)
h = c.get("/api/health").json()


@pytest.mark.skipif(not h.get("db_ok") or not h.get("points"), reason="no field points in the database")
def test_api_design():
    j = c.get("/api/map/krige/design", params={"n_new": 3, "epoch": 2026.5}).json()
    assert j["cv_stats"]["n"] > 10 and len(j["new_sites"]) == 3 and j["candidates"] > 0
    p = pd.DataFrame(j["points"])
    assert p["score"].is_monotonic_decreasing and {"z", "loo_sigma_arcmin", "reasons"} <= set(p.columns)
