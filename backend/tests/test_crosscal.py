"""INTERMAGNET IAGA-2002 parsing, reference reduction, Sq curve from quiet days, transfer functions."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import crosscal as CC  # noqa: E402

HEADER = """ Format                 IAGA-2002                                    |
 Source of Data         Kandilli Observatory                         |
 Station Name           Iznik                                        |
 IAGA Code              IZN                                          |
 Geodetic Latitude      40.430                                       |
 Geodetic Longitude     29.720                                       |
 Reported               XYZF                                         |
 Data Interval Type     1-minute                                     |
 Data Type              adjusted                                     |
DATE       TIME         DOY     IZNX      IZNY      IZNZ      IZNF   |
"""


def _iaga(minutes=3, y_missing=False):
    rows = []
    for i in range(minutes):
        x, y = 25000.0, 25000.0 * np.tan(np.radians(5.0 + i / 600))
        rows.append(f"2026-01-20 00:{i:02d}:00.000 020     {x:9.2f} {99999.0 if (y_missing and i == 1) else y:9.2f}  39000.00  46000.00")
    return HEADER + "\n".join(rows) + "\n"


def test_parse_iaga2002_xyz():
    df, head = CC.parse_iaga2002(_iaga(3))
    assert head["code"] == "IZN" and len(df) == 3
    assert df["D_deg"].iloc[0] == pytest.approx(5.0, abs=1e-4) and df["D_deg"].iloc[2] == pytest.approx(5.0 + 2 / 600, abs=1e-4)
    assert df["t_utc"].iloc[1] == pd.Timestamp("2026-01-20 00:01")


def test_parse_iaga2002_missing_and_hdz():
    df, _ = CC.parse_iaga2002(_iaga(3, y_missing=True))
    assert np.isnan(df["D_deg"].iloc[1])
    hdz = HEADER.replace("IZNX      IZNY", "IZNH      IZND") + "2026-01-20 00:00:00.000 020     30000.00    300.00  39000.00  46000.00\n"
    d2, _ = CC.parse_iaga2002(hdz)
    assert d2["D_deg"].iloc[0] == pytest.approx(5.0)          # D column is in minutes of arc
    with pytest.raises(ValueError):
        CC.parse_iaga2002("no data here")


def _ref_day(day="2026-01-20", lon_ref=29.72, bump=0.0):
    t = pd.date_range(day, periods=1440, freq="min")
    lt = (t.hour + t.minute / 60 + lon_ref / 15) % 24
    d = 5.0 + (3.0 * np.sin(2 * np.pi * (lt - 6) / 24)) / 60 + bump / 60
    return pd.DataFrame({"t_utc": t, "D_deg": d})


def test_reduce_removes_reference_variation():
    lon = 35.0722
    ref = _ref_day()
    base = CC.night_base(ref, lon)
    assert len(base) >= 1
    rd_t = pd.to_datetime(["2026-01-20 04:00", "2026-01-20 07:00"])
    var = np.interp(rd_t.astype("int64"), ref["t_utc"].astype("int64"), ref["D_deg"])
    nb = base.iloc[0]
    true = 4.7
    readings = pd.DataFrame({"obs_id": [1, 2], "t_utc": rd_t, "D_dd": true + (var - nb)})
    o = CC.reduce_readings(readings, ref, lon, window_min=0)
    assert np.allclose(o["D_reduced"], true, atol=1e-9)
    k = CC.estimate_k(np.array([1.0, 2.0, -1.0, 0.5, 3.0]), np.array([0.5, 1.0, -0.5, 0.25, 1.5]))
    assert k["k"] == pytest.approx(2.0) and k["r"] == pytest.approx(1.0)


def test_sq_curve_from_quiet_days():
    ref = pd.concat([_ref_day(d) for d in ("2026-01-19", "2026-01-20", "2026-01-21")])   # complete local days
    c = CC.sq_curve_from_quiet_days(ref, 29.72, step_h=1.0)
    assert set(c["month"]) == {1} and len(c) == 24
    peak = c.loc[c["dD_arcmin"].idxmax(), "lt_hour"]
    assert abs(peak - 12.5) <= 1.0 and c["dD_arcmin"].max() == pytest.approx(3.0, abs=0.15)


def test_pair_offset_robust_and_merge_chain():
    e = np.arange(1985.5, 2000.5)
    obs = pd.Series(2.5 + 0.02 * (e - 1985), index=e)
    ama = obs + 16 / 60
    ama[1992.5] += 30 / 60                       # one bad year must not move the transfer
    hut = (obs + 0.65 / 60)[e >= 1995]
    p = CC.pair_offset(obs, ama)
    assert p["offset_arcmin"] == pytest.approx(16.0, abs=1e-6) and 1992.5 in p["outlier_epochs"]
    assert CC.pair_offset(obs, pd.Series([1.0], index=[1900.0])) is None
    pairs = CC.transfer_matrix({"BGY observatory": obs, "AMATZIA": ama, "BGY hut": hut})
    merged, info = CC.merge_series({"BGY observatory": obs, "AMATZIA": ama, "BGY hut": hut}, "BGY hut", pairs)
    assert info["AMATZIA"]["shift_arcmin"] == pytest.approx(-15.35, abs=1e-6)
    m = merged[(merged["series"] == "AMATZIA") & (merged["epoch"] == 1986.5)]["D_at_reference"].iloc[0]
    assert m == pytest.approx(obs[1986.5] + 0.65 / 60)


# ------------------------------------------------------------------ API
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
h = c.get("/api/health").json()


@pytest.mark.skipif(not h.get("db_ok") or not h.get("readings") or h.get("schema_missing"), reason="no loaded database")
def test_api_transfer_and_reduce_without_data():
    j = c.get("/api/crosscal/transfer").json()
    assert "BGY hut" in j["series"] and j["reference"] == "BGY hut"
    if "AMATZIA" in j["series"]:                  # needs the MEAS re-import that reads the Amatzia column
        p = next(p for p in j["pairs"] if {p["a"], p["b"]} == {"BGY observatory", "AMATZIA"})
        assert 15 < abs(p["offset_arcmin"]) < 17
    r = c.get("/api/crosscal/reduce", params={"code": "QQQ"}).json()
    assert r["n"] == 0 and r["days_needed"] > 0
    assert c.get("/api/crosscal/observatories").json()["list"][0]["code"] == "IZN"
