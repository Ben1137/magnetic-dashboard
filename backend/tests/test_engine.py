"""Validate the local engine against NOAA's official Python packages (pip install wmm-calculator wmmhr ppigrf)."""
import datetime, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from geomag import engine as E

LAT, LON, H = 31.729167, 35.072222, 0.67


def test_wmm():
    from wmm import wmm_calc
    w = wmm_calc(); w.setup_env(np.array([LAT]), np.array([LON]), np.array([H]), unit="km", msl=False); w.setup_time(2026, 12, 14)
    ref = w.get_all(); r = E.point(LAT, LON, H, "2026-12-14", "WMM", "ellipsoid")
    assert abs(ref["x"][0] - r["X"]) < 0.01 and abs(ref["dec"][0] - r["D"]) < 1e-5


def test_wmmhr():
    from wmmhr import wmmhr_calc
    w = wmmhr_calc(); w.setup_env(np.array([LAT]), np.array([LON]), np.array([H]), unit="km", msl=False); w.setup_time(2026, 12, 14)
    ref = w.get_all(); r = E.point(LAT, LON, H, "2026-12-14", "WMMHR", "ellipsoid")
    assert abs(ref["z"][0] - r["Z"]) < 0.01 and abs(ref["dec"][0] - r["D"]) < 1e-5


def test_igrf():
    import ppigrf
    Be, Bn, Bu = ppigrf.igrf(LON, LAT, H, datetime.datetime(2026, 12, 14))
    r = E.point(LAT, LON, H, "2026-12-14", "IGRF", "ellipsoid")
    assert abs(float(np.ravel(Bn)[0]) - r["X"]) < 1 and abs(float(np.ravel(Be)[0]) - r["Y"]) < 1


def test_noaa_published_bgy():
    # NOAA web calculator, WMM-2025, 31.12.2024 (sheet BGY_WMM_VALUES): 4° 56' E changing by 0° 1' E/yr
    r = E.point(LAT, LON, 0, "2024-12-31", "WMM")
    assert E.fmt_dm(r["D"]) == "4° 56' E" and round(r["dD"]) == 1
