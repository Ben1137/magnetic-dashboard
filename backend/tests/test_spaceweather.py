"""Kp/ap parsing, Kp of each reading (local -> UTC, summer time), storm flags, forecast advice, storm filter."""
import datetime as dt
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import spaceweather as SW  # noqa: E402

GFZ = {"meta": {"source": "GFZ Potsdam"},
       "datetime": ["2026-01-19T18:00:00Z", "2026-01-19T21:00:00Z", "2026-01-20T00:00:00Z", "2026-01-20T03:00:00Z", "2026-01-20T06:00:00Z"],
       "Kp": [6.333, 8.333, 8.667, 7.0, 5.333], "status": ["def", "def", "def", "def", "pre"]}
SWPC_OLD = [["time_tag", "kp", "observed", "noaa_scale"], ["2026-12-17 00:00:00", "2.33", "observed", None],
            ["2026-12-18 03:00:00", "5.67", "predicted", "G2"]]
SWPC_NEW = [{"time_tag": "2026-12-17T00:00:00", "kp": 2.33, "observed": "observed", "noaa_scale": None},
            {"time_tag": "2026-12-18T03:00:00", "kp": 5.67, "observed": "predicted", "noaa_scale": None}]


def test_parse_gfz():
    df = SW.parse_gfz(GFZ)
    assert len(df) == 5 and df["t_utc"].iloc[0] == pd.Timestamp("2026-01-19 18:00")
    assert df["status"].tolist()[-1] == "pre" and abs(df["Kp"].max() - 8.667) < 1e-9


@pytest.mark.parametrize("js", [SWPC_OLD, SWPC_NEW])
def test_parse_swpc_both_layouts(js):
    f = SW.parse_swpc_forecast(js)
    assert f["Kp"].tolist() == [2.33, 5.67] and f["kind"].tolist() == ["observed", "predicted"]
    assert [x if isinstance(x, str) else None for x in f["noaa_scale"]] == [None, "G2"]
    k = SW.parse_swpc_kp([{"time_tag": "2026-02-19T00:00:00", "Kp": 3.33, "a_running": 18}])
    assert k["Kp"].iloc[0] == 3.33


def test_noaa_scale_and_ap():
    assert [SW.noaa_scale(k) for k in (4.33, 4.67, 5.67, 6.67, 8.0, 9.0)] == [None, "G1", "G2", "G3", "G4", "G5"]
    assert SW.kp_to_ap(4.0) == 27 and SW.kp_to_ap(9.0) == 400


def test_attach_kp_uses_utc_interval_and_summer_time():
    kp = SW.parse_gfz(GFZ).assign(ap=np.nan)
    obs = pd.DataFrame({"datetime": pd.to_datetime(["2026-01-20 07:30", "2026-01-20 05:10", "2026-01-20 00:00", "2026-01-25 08:00"])})
    o = SW.attach_kp(obs, kp, "Asia/Jerusalem")
    # winter: UTC+2 -> 05:30 UTC is in the 03-06 slot (Kp 7.0); 03:10 UTC also 03-06
    assert o["kp"].iloc[0] == 7.0 and o["kp"].iloc[1] == 7.0
    assert o["storm"].iloc[0] == "severe" and o["noaa_scale"].iloc[0] == "G3"
    # reading without a time -> the day's maximum (UTC day 2026-01-19 22:00 local -> local midnight = 22:00 UTC on the 19th)
    assert o["kp_source"].iloc[2] == "day max" and o["kp"].iloc[2] == pytest.approx(8.333)
    assert np.isnan(o["kp"].iloc[3]) and o["storm"].iloc[3] == ""
    # summer: UTC+3
    s = SW.to_utc(pd.Series(pd.to_datetime(["2026-07-01 09:00"])), "Asia/Jerusalem")
    assert s.iloc[0] == pd.Timestamp("2026-07-01 06:00")


def test_forecast_days_advice():
    t0 = pd.Timestamp("2026-12-17 00:00")
    fc = pd.DataFrame({"t_utc": [t0 + pd.Timedelta(hours=3 * i) for i in range(24)],
                       "Kp": [2] * 8 + [4.33] * 8 + [6.67] * 8, "kind": ["observed"] * 8 + ["predicted"] * 16})
    d = {x["date"]: x for x in SW.forecast_days(fc, "UTC")}
    assert d["2026-12-17"]["advice"] == "go" and d["2026-12-18"]["advice"] == "caution"
    assert d["2026-12-19"]["advice"] == "no_go" and d["2026-12-19"]["noaa_scale"] == "G3"


# ------------------------------------------------------------------ API (needs a loaded DB)
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402

c = TestClient(app, headers={"X-GeoMag": "1"})
h = c.get("/api/health").json()
needs_db = pytest.mark.skipif(not h.get("db_ok") or not h.get("readings") or h.get("schema_missing"), reason="no loaded database")


@pytest.fixture()
def storm_kp():
    """Kp 8 around the first BGY reading of 2026, removed afterwards."""
    from sqlalchemy import text
    from api.deps import engine
    from core import db as DB
    first = pd.Timestamp(c.get("/api/readings", params={"year": 2026}).json()[0]["datetime"])
    utc = SW.to_utc(pd.Series([first])).iloc[0].floor("3h")
    df = pd.DataFrame({"t_utc": [utc - pd.Timedelta(hours=3), utc, utc + pd.Timedelta(hours=3)], "Kp": [5.0, 8.0, 6.0],
                       "ap": [48, 207, 80], "status": "test", "source": "PYTEST"})
    with engine().begin() as cn:
        old = pd.read_sql(text("SELECT * FROM geomag.space_weather_kp WHERE t_utc = ANY(:t)"), cn,
                          params={"t": [x.to_pydatetime() for x in df["t_utc"]]})
        cn.execute(text("DELETE FROM geomag.space_weather_kp WHERE t_utc = ANY(:t)"), {"t": [x.to_pydatetime() for x in df["t_utc"]]})
    DB.store_kp(engine(), df)
    yield first
    with engine().begin() as cn:
        cn.execute(text("DELETE FROM geomag.space_weather_kp WHERE source='PYTEST'"))
    if not old.empty:
        DB.store_kp(engine(), old.rename(columns={"kp": "Kp"}))


@needs_db
def test_readings_get_kp_and_storm_filter(storm_kp):
    j = c.get("/api/spaceweather/readings", params={"year": 2026}).json()
    row = next(r for r in j["rows"] if r["datetime"] == storm_kp.strftime("%Y-%m-%dT%H:%M:%S"))
    assert row["kp"] == 8.0 and row["storm"] == "severe" and row["noaa_scale"] == "G4"
    assert j["summary"]["severe"] >= 1
    # storm filter: readings at Kp >= 6 are left out of the mean
    f = c.get("/api/readings", params={"year": 2026, "kp_max": 6}).json()
    r2 = next(r for r in f if r["datetime"] == row["datetime"])
    assert r2["use"] is False and "Kp=8.0" in r2["flag_reason_en"]
    st = c.get("/api/spaceweather/status").json()
    assert st["n"] >= 3 and st["kp_severe"] == 6


@needs_db
def test_forecast_endpoint_without_internet_is_ok():
    j = c.get("/api/spaceweather/forecast").json()
    assert {"series", "days", "upcoming", "kp_warn"} <= set(j)
