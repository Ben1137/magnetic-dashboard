"""The five NOAA magnetic calculators (computed locally from the official coefficients) + coordinates.

Declination · Historic declination · Magnetic field · Component grid · Correct my compass.
Everything here works without the database; measured BGY values are added when the DB is available.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from pyproj import Proj

from api.deps import QCParams, load_data, processed
from core import spatial as S
from core.meas_loader import BGY
from geomag import engine as E

router = APIRouter(prefix="/api/calc", tags=["calculators"])

MODELS = tuple(E.MODEL_INFO)
ModelQ = Query("WMMHR", pattern="^(" + "|".join(MODELS) + ")$")
AltRefQ = Query("msl", pattern="^(msl|ellipsoid)$")
COMPONENTS = ("D", "I", "F", "H", "X", "Y", "Z", "dD", "dI", "dF", "dH", "dX", "dY", "dZ")
MAX_GRID_NODES = 40_000
MAX_GRID_NODES_HR = 10_000      # WMMHR is degree 133: ~0.5 ms per node
MAX_STEPS = 5_000
_ITM_PROJ = Proj("EPSG:2039")


def _f(v):
    v = float(np.ravel(v)[0]) if isinstance(v, np.ndarray) else v
    return None if isinstance(v, float) and not math.isfinite(v) else v


def _validity(model: str, t: float) -> dict:
    info = E.MODEL_INFO[model]
    ok = info["start"] <= t <= info["end"]
    return {"model": model, "label": info["label"], "start": info["start"], "end": info["end"], "in_validity": ok}


def _check_latlon(lat: float, lon: float):
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(422, "lat must be in [-90, 90] and lon in [-180, 180]")


def _convergence(lat: float, lon: float) -> float | None:
    """ITM grid convergence γ (degrees): grid azimuth = true azimuth − γ. Only meaningful in/near Israel."""
    if not (28 < lat < 35 and 32 < lon < 38):
        return None
    return float(-_ITM_PROJ.get_factors(lon, lat).meridian_convergence)


def _bgy_measured():
    """Annual BGY means from the DB (default QC), or None if the DB is unavailable."""
    try:
        _, _, _, annual, _ = processed(QCParams())
        return annual
    except HTTPException:
        return None


# --------------------------------------------------------------------------- reference data
@router.get("/models")
def models():
    return [{"key": k, **{f: v for f, v in i.items() if f in ("label", "start", "end")}} for k, i in E.MODEL_INFO.items()]


@router.get("/places")
def places():
    """Known locations for the location picker: BGY, stations and field points (when the DB is up)."""
    out = [{"group": "תחנות", "name": "בר גיורא (BGY)", "lat": BGY["lat"], "lon": BGY["lon"], "h_km": BGY["h_km"]}]
    try:
        md = load_data()
    except HTTPException:
        return out
    for _, r in md.stations.iterrows():
        if r["code"] != "BGY":
            out.append({"group": "תחנות", "name": f"מצפה {r['code']}", "lat": float(r["lat"]), "lon": float(r["lon"]),
                        "h_km": float(r["h_km"]) if r["h_km"] == r["h_km"] and r["h_km"] is not None else 0.0})
    pts = md.points.dropna(subset=["itm_e", "itm_n"])
    if not pts.empty:
        lat, lon = S.itm_to_wgs(pts["itm_e"].values, pts["itm_n"].values)
        for (_, r), la, lo in zip(pts.iterrows(), lat, lon):
            num = "" if r["number"] is None or r["number"] != r["number"] else f" #{r['number']}"
            out.append({"group": "נקודות שדה", "name": f"{r['name'] or 'נקודה'}{num}", "lat": float(la), "lon": float(lo), "h_km": 0.0})
    return out


@router.get("/coords")
def coords(lat: float | None = None, lon: float | None = None, e: float | None = None, n: float | None = None):
    """WGS84 <-> ITM, plus grid convergence. Give lat+lon or e+n."""
    if lat is not None and lon is not None:
        _check_latlon(lat, lon)
        e_, n_ = S.wgs_to_itm(lat, lon)
        e, n = float(e_), float(n_)
    elif e is not None and n is not None:
        la, lo = S.itm_to_wgs(e, n)
        lat, lon = float(la), float(lo)
    else:
        raise HTTPException(422, "Give lat+lon or e+n")
    return {"lat": lat, "lon": lon, "lat_dms": E.fmt_dms(lat, 3), "lon_dms": E.fmt_dms(lon, 3),
            "e": e, "n": n, "convergence": _convergence(lat, lon)}


# --------------------------------------------------------------------------- 1. declination
@router.get("/declination")
def declination(lat: float, lon: float, date: dt.date = Query(default_factory=dt.date.today),
                alt_km: float = Query(0.0, ge=-1, le=600), alt_ref: str = AltRefQ, model: str = ModelQ):
    _check_latlon(lat, lon)
    r = E.point(lat, lon, alt_km, date, model, alt_ref)
    t = r["decimal_year"]
    out = {
        "date": date.isoformat(), "decimal_year": t, "lat": lat, "lon": lon, "alt_km": alt_km, "alt_ref": alt_ref,
        "validity": _validity(model, t),
        "D": r["D"], "D_dm": E.fmt_dm(r["D"]), "D_dms": E.fmt_dms(r["D"]), "dD": r["dD"], "uD": r["uD"],
        "summary": f"{E.fmt_dm(r['D'])} ± {E.fmt_dm(r['uD'])[:-2]}, changing by {abs(r['dD']):.1f}' "
                   f"{'E' if r['dD'] >= 0 else 'W'} per year",
        "bgy_correction": None,
    }
    # Empirical correction near Israel: model minus measured annual mean at BGY in the same year.
    if abs(lat - BGY["lat"]) < 1.5 and abs(lon - BGY["lon"]) < 1.5:
        annual = _bgy_measured()
        if annual is not None and not annual.empty:
            yr = date.year if date.year in set(annual["year"]) else int(annual["year"].max())
            m_used = model if E.MODEL_INFO[model]["start"] <= yr + 0.5 <= E.MODEL_INFO[model]["end"] else "IGRF"
            pb = E.point(BGY["lat"], BGY["lon"], BGY["h_km"], yr + 0.5, m_used)
            meas = float(annual.loc[annual["year"] == yr, "D_mean"].iloc[0])
            off = pb["D"] - meas
            out["bgy_correction"] = {"year": yr, "model": m_used, "bgy_model": pb["D"], "bgy_measured": meas,
                                     "offset_arcmin": off * 60, "D_corrected": r["D"] - off,
                                     "D_corrected_dm": E.fmt_dm(r["D"] - off)}
    return out


# --------------------------------------------------------------------------- 2. historic declination
@router.get("/historic")
def historic(lat: float, lon: float, start_year: int = Query(1950, ge=1900, le=2030),
             end_year: int = Query(2026, ge=1900, le=2030), alt_km: float = Query(0.0, ge=-1, le=600),
             alt_ref: str = AltRefQ):
    """Yearly declination (1 Jan) from IGRF-14, 1900-2030, anywhere. NOAA's own page covers the USA only."""
    _check_latlon(lat, lon)
    if end_year < start_year:
        raise HTTPException(422, "end_year must be >= start_year")
    yrs = np.arange(start_year, end_year + 1, dtype=float)
    a = E.time_series(lat, lon, alt_km, yrs, "IGRF", alt_ref)
    b = E.time_series(lat, lon, alt_km, np.minimum(yrs + 0.5, 2030.0), "IGRF", alt_ref)
    dt_ = np.minimum(yrs + 0.5, 2030.0) - yrs
    rate = np.where(dt_ > 0, (b["D"].values - a["D"].values) * 60 / np.where(dt_ > 0, dt_, 1), np.nan)
    rows = [{"year": int(y), "D": _f(d), "D_dm": E.fmt_dm(d), "rate_arcmin": _f(float(r))}
            for y, d, r in zip(yrs, a["D"].values, rate)]
    measured = None
    if abs(lat - BGY["lat"]) < 0.3 and abs(lon - BGY["lon"]) < 0.3:
        annual = _bgy_measured()
        if annual is not None:
            md = load_data()
            measured = {
                "sukka": [{"year": int(y), "D": float(v)} for y, v in zip(annual["year"], annual["D_mean"])],
                "observatory": [{"year": float(y), "D": float(v)} for y, v in
                                zip(md.history["year"], md.history["obs_observatory"]) if v == v and v is not None],
            }
    return {"model": "IGRF", "label": E.MODEL_INFO["IGRF"]["label"], "rows": rows, "measured": measured}


# --------------------------------------------------------------------------- 3. magnetic field
@router.get("/field")
def field(lat: float, lon: float, start: dt.date = Query(default_factory=dt.date.today),
          end: dt.date | None = None, step_years: float = Query(1.0, gt=0, le=100),
          alt_km: float = Query(0.0, ge=-1, le=600), alt_ref: str = AltRefQ, model: str = ModelQ):
    """All seven components over a date range, plus annual change and uncertainty at the start date."""
    _check_latlon(lat, lon)
    t0 = E.decimal_year(start)
    t1 = E.decimal_year(end) if end else t0
    if t1 < t0:
        raise HTTPException(422, "end must be on or after start")
    n = int(math.floor((t1 - t0) / step_years + 1e-9)) + 1
    if n > MAX_STEPS:
        raise HTTPException(422, f"Too many steps ({n}); max {MAX_STEPS}")
    tl = t0 + np.arange(n) * step_years
    ser = E.time_series(lat, lon, alt_km, tl, model, alt_ref)
    rows = [{k: _f(float(r[k])) for k in ("decimal_year", "D", "I", "H", "X", "Y", "Z", "F")} for _, r in ser.iterrows()]
    p = E.point(lat, lon, alt_km, start, model, alt_ref)
    return {
        "validity": _validity(model, t0), "end_validity": _validity(model, t1)["in_validity"],
        "rows": rows,
        "change": {k: p["d" + k] for k in ("D", "I", "H", "X", "Y", "Z", "F")},
        "uncertainty": {k: p["u" + k] for k in ("D", "I", "H", "X", "Y", "Z", "F")},
    }


# --------------------------------------------------------------------------- 4. component grid
@router.get("/grid")
def grid(south: float = Query(29.5, ge=-90, le=90), north: float = Query(33.5, ge=-90, le=90),
         west: float = Query(34.0, ge=-180, le=180), east: float = Query(36.0, ge=-180, le=180),
         lat_step: float = Query(0.25, gt=0, le=30), lon_step: float = Query(0.25, gt=0, le=30),
         alt_km: float = Query(0.0, ge=-1, le=600), date: dt.date = Query(default_factory=dt.date.today),
         model: str = ModelQ, component: str = Query("D", pattern="^(" + "|".join(COMPONENTS) + ")$")):
    if north < south or east < west:
        raise HTTPException(422, "north must be >= south and east >= west")
    glat = np.arange(south, north + 1e-9, lat_step)
    glon = np.arange(west, east + 1e-9, lon_step)
    nodes = glat.size * glon.size
    limit = MAX_GRID_NODES_HR if model == "WMMHR" else MAX_GRID_NODES
    if nodes > limit:
        raise HTTPException(422, f"Grid too large ({nodes:,} nodes); max {limit:,} for {model}")
    Z = S.model_grid(glon, glat, date, model, component, alt_km)
    t = E.decimal_year(date)
    return {"validity": _validity(model, t), "component": component, "date": date.isoformat(), "alt_km": alt_km,
            "lat": glat.round(6).tolist(), "lon": glon.round(6).tolist(),
            "z": [[_f(float(v)) for v in row] for row in Z]}


# --------------------------------------------------------------------------- 5. correct my compass
@router.get("/compass")
def compass(bearing: float = Query(..., ge=0, le=360), lat: float = BGY["lat"], lon: float = BGY["lon"],
            date: dt.date = Query(default_factory=dt.date.today), alt_km: float = Query(0.0, ge=-1, le=600),
            alt_ref: str = AltRefQ, model: str = ModelQ):
    """True bearing = compass (magnetic) bearing + declination (east positive). Also ITM grid bearing."""
    _check_latlon(lat, lon)
    r = E.point(lat, lon, alt_km, date, model, alt_ref)
    true_b = (bearing + r["D"]) % 360
    conv = _convergence(lat, lon)
    out = {"bearing": bearing, "validity": _validity(model, r["decimal_year"]),
           "D": r["D"], "D_dm": E.fmt_dm(r["D"]), "uD": r["uD"],
           "true_bearing": true_b, "true_bearing_dms": E.fmt_dms(true_b, 0),
           "convergence": conv, "grid_bearing": None if conv is None else (true_b - conv) % 360,
           "measured": None}
    if abs(lat - BGY["lat"]) < 1.5 and abs(lon - BGY["lon"]) < 1.5:
        annual = _bgy_measured()
        if annual is not None and not annual.empty:
            last = annual.iloc[-1]
            tb = (bearing + float(last["D_mean"])) % 360
            out["measured"] = {"year": int(last["year"]), "D": float(last["D_mean"]), "true_bearing": tb,
                               "grid_bearing": None if conv is None else (tb - conv) % 360}
    return out
