"""Stage 6: map of field points, QGIS layer import, point comparison, kriging grid and model − kriging delta.

Field points (QGISDATA_* sheets or a QGIS layer) carry a declination measured at some epoch (e.g. 2024.5).
To map them at another epoch they are reduced with the BGY secular change (D_point + ΔD_BGY), which is how
Amos derives point values from the observatory, or with the IGRF secular change at each point.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import threading
import time
import uuid
from urllib.parse import quote

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from api.deps import QCParams, engine, load_data, processed, qc_params, records
from core import config as CFG
from core import db as DB
from core import export as X
from core import spatial as S
from geomag import engine as E

router = APIRouter(prefix="/api/map", tags=["map"])

ISRAEL_BBOX = (34.2, 29.45, 35.95, 33.35)          # lon_min, lat_min, lon_max, lat_max
MAX_NODES = 12_000
ModelQ = Query("WMMHR", pattern="^(" + "|".join(E.MODEL_INFO) + ")$")
ReduceQ = Query("bgy", pattern="^(bgy|model|none)$")
VariogramQ = Query("spherical", pattern="^(spherical|exponential|gaussian|linear)$")


def _model_for(model: str, epoch: float) -> str:
    """Fall back to IGRF when the chosen model does not cover the epoch."""
    info = E.MODEL_INFO[model]
    return model if info["start"] <= epoch <= info["end"] else "IGRF"


# --------------------------------------------------------------------------- config
@router.get("/config")
def map_config():
    cp = CFG.read_config()
    tiles = cp.get("map", "tiles_url", fallback="https://tile.openstreetmap.org/{z}/{x}/{y}.png").strip()
    return {"tiles": tiles if tiles.lower() not in ("", "none", "off") else None,
            "attribution": cp.get("map", "attribution", fallback="© OpenStreetMap contributors"),
            "bbox": ISRAEL_BBOX, "models": list(E.MODEL_INFO)}


# --------------------------------------------------------------------------- field points
def _read_points() -> pd.DataFrame:
    """Every field point with its latest measurement (epoch, D, delta from BGY)."""
    try:
        p = pd.read_sql("""SELECT p.point_id, p.name, p.number, p.itm_e, p.itm_n, m.epoch, m.d_dd AS "D_meas",
                                  m.delta_from_bgy, coalesce(m.source, p.source) AS source
                           FROM geomag.field_point p JOIN LATERAL (
                               SELECT * FROM geomag.field_measurement fm WHERE fm.point_id = p.point_id AND fm.d_dd IS NOT NULL
                               ORDER BY epoch DESC, meas_id DESC LIMIT 1) m ON true
                           ORDER BY p.point_id""", engine())
    except HTTPException:
        raise
    except Exception as ex:
        raise HTTPException(503, f"Database unavailable: {ex}")
    if not p.empty:
        p["lat"], p["lon"] = S.itm_to_wgs(p["itm_e"].values, p["itm_n"].values)
    return p


def _bgy_annual(qc: QCParams) -> pd.Series:
    _, _, _, annual, _ = processed(qc)
    return annual.set_index("year")["D_mean"] if not annual.empty else pd.Series(dtype=float)


def _reduce(p: pd.DataFrame, epoch: float, how: str, qc: QCParams) -> tuple[pd.DataFrame, dict]:
    """Add D_epoch = point value carried to `epoch`."""
    p = p.copy()
    info = {"method": how, "epoch": epoch}
    if p.empty or how == "none":
        p["shift_arcmin"] = 0.0
    elif how == "bgy":
        ann = _bgy_annual(qc)
        tgt = ann.get(int(np.floor(epoch)))
        src = p["epoch"].map(lambda e: ann.get(int(np.floor(e))) if pd.notna(e) else np.nan)
        if tgt is None or src.isna().any():
            # no BGY annual mean for one of the years: fall back to the IGRF secular change for those points
            info["fallback"] = "IGRF"
        shift = (tgt - src) if tgt is not None else pd.Series(np.nan, index=p.index)
        miss = shift.isna()
        if miss.any():
            shift[miss] = _model_shift(p[miss], epoch)
        p["shift_arcmin"] = shift * 60
        info["bgy_target"] = None if tgt is None else float(tgt)
    else:
        p["shift_arcmin"] = _model_shift(p, epoch) * 60
    p["D_epoch"] = p["D_meas"] + p["shift_arcmin"] / 60
    return p, info


def _model_shift(p: pd.DataFrame, epoch: float) -> np.ndarray:
    out = np.zeros(len(p))
    for e0, idx in p.groupby(p["epoch"].fillna(epoch)).groups.items():
        sub = p.loc[idx]
        a = E.compute(sub["lat"].values, sub["lon"].values, 0.0, float(epoch), "IGRF")["D"]
        b = E.compute(sub["lat"].values, sub["lon"].values, 0.0, float(e0), "IGRF")["D"]
        out[p.index.get_indexer(idx)] = np.asarray(a) - np.asarray(b)
    return out


def _points_at(epoch: float, reduce: str, model: str, qc: QCParams):
    p, info = _reduce(_read_points(), epoch, reduce, qc)
    m = _model_for(model, epoch)
    if not p.empty:
        p["model_D"] = E.compute(p["lat"].values, p["lon"].values, 0.0, epoch, m)["D"]
        p["resid_arcmin"] = (p["D_epoch"] - p["model_D"]) * 60
    info["model"] = m
    return p, info


POINT_COLS = ["point_id", "name", "number", "lat", "lon", "itm_e", "itm_n", "epoch", "D_meas", "delta_from_bgy",
              "shift_arcmin", "D_epoch", "model_D", "resid_arcmin", "source"]


@router.get("/points")
def points(epoch: float = Query(2026.5, ge=1900, le=2030), reduce: str = ReduceQ, model: str = ModelQ,
           qc: QCParams = Depends(qc_params)):
    p, info = _points_at(epoch, reduce, model, qc)
    md = load_data()
    st = md.stations.assign(n=md.stations["code"].map(md.obs.groupby("station").size() if not md.obs.empty else {}).fillna(0))
    return {"info": info, "points": records(p, [c for c in POINT_COLS if c in p]),
            "stations": records(st, ["code", "lat", "lon", "itm_e", "itm_n", "n"])}


@router.get("/points/export")
def points_export(fmt: str = Query("geojson", pattern="^(geojson|csv|xlsx)$"), epoch: float = Query(2026.5, ge=1900, le=2030),
                  reduce: str = ReduceQ, model: str = ModelQ, qc: QCParams = Depends(qc_params)):
    p, info = _points_at(epoch, reduce, model, qc)
    p = p[[c for c in POINT_COLS if c in p]]
    tag = f"field_points_{epoch:g}"
    if fmt == "geojson":
        feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                  "properties": {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items() if k not in ("lat", "lon")}}
                 for r in json.loads(p.to_json(orient="records"))]
        body = json.dumps({"type": "FeatureCollection", "name": tag, "features": feats}, ensure_ascii=False).encode()
        return _file(body, f"{tag}.geojson", "application/geo+json")
    if fmt == "csv":
        return _file(p.to_csv(index=False).encode("utf-8-sig"), f"{tag}.csv", "text/csv")
    return _file(X.to_excel({"POINTS": p, "INFO": pd.DataFrame([info])}, rtl=False), f"{tag}.xlsx",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _file(data: bytes, name: str, mime: str) -> Response:
    return Response(data, media_type=mime, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


# --------------------------------------------------------------------------- compare two points
class Pt(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    value: float | None = None          # measured D [°] (optional)
    label: str | None = None


class CompareReq(BaseModel):
    a: Pt
    b: Pt
    model: str = "WMMHR"
    epoch: float = Field(2026.5, ge=1900, le=2030)


@router.post("/compare")
def compare(req: CompareReq):
    if req.model not in E.MODEL_INFO:
        raise HTTPException(422, "Unknown model")
    m = _model_for(req.model, req.epoch)
    az12, _, dist = S.GEOD.inv(req.a.lon, req.a.lat, req.b.lon, req.b.lat)
    ma = float(E.point(req.a.lat, req.a.lon, 0, req.epoch, m)["D"])
    mb = float(E.point(req.b.lat, req.b.lon, 0, req.epoch, m)["D"])
    out = {"model": m, "distance_km": dist / 1000, "azimuth_deg": az12 % 360,
           "model_a": ma, "model_b": mb, "model_diff_arcmin": (mb - ma) * 60,
           "value_a": req.a.value, "value_b": req.b.value}
    if req.a.value is not None and req.b.value is not None:
        out["value_diff_arcmin"] = (req.b.value - req.a.value) * 60
        out["gradient_arcmin_per_km"] = out["value_diff_arcmin"] / max(dist / 1000, 1e-6)
    for k, pt, md in (("a", req.a, ma), ("b", req.b, mb)):
        if pt.value is not None:
            out[f"resid_{k}_arcmin"] = (pt.value - md) * 60
    return out


# --------------------------------------------------------------------------- kriging
_cache: dict[str, dict] = {}
_cache_lock = threading.Lock()


def _axis(a: float, b: float, step: float) -> np.ndarray:
    return np.round(np.arange(a, b + step / 2, step), 6)


def _krige(epoch: float, reduce: str, model: str, variogram: str, step: float, max_dist_km: float, detrend: str, qc: QCParams) -> dict:
    """detrend='model' (default): remove the model, krige the residuals [arcmin], restore the model
    (remove-compute-restore). The model carries the regional gradient, so the variogram sees only the
    local anomaly field, gets a realistic nugget and does not overshoot between close, different points.
    detrend='none': krige the declination itself."""
    p, info = _points_at(epoch, reduce, model, qc)
    p = p[np.isfinite(p.get("D_epoch", pd.Series(dtype=float)))] if not p.empty else p
    if len(p) < 8:
        raise HTTPException(422, "Kriging needs at least 8 field points with a value")
    sig = hashlib.sha1(json.dumps([epoch, reduce, model, variogram, step, max_dist_km, detrend, qc.__dict__,
                                   p[["point_id", "D_epoch"]].round(8).values.tolist()], default=str).encode()).hexdigest()
    with _cache_lock:
        hit = _cache.get(sig)
    if hit:
        return hit
    lo0, la0, lo1, la1 = ISRAEL_BBOX
    glon, glat = _axis(lo0, lo1, step), _axis(la0, la1, step)
    if len(glon) * len(glat) > MAX_NODES:
        raise HTTPException(422, f"Grid too dense (max {MAX_NODES:,} nodes) – use a larger step")
    m = info["model"]
    zm = S.model_grid(glon, glat, epoch, m)
    if detrend == "model":
        zr, sr, ok = S.krige(p["lon"].values, p["lat"].values, p["resid_arcmin"].values, glon, glat, variogram=variogram)
        z, sigma = zm + zr / 60, sr / 60
        fit_values, fit_scale = p["resid_arcmin"].values, 1.0      # arcmin
    else:
        z, sigma, ok = S.krige(p["lon"].values, p["lat"].values, p["D_epoch"].values, glon, glat, variogram=variogram)
        fit_values, fit_scale = p["D_epoch"].values, 60.0          # degrees -> arcmin
    # mask nodes far from every point: kriging there is extrapolation, not data
    px, py = S.wgs_to_itm(p["lat"].values, p["lon"].values)
    GL, GT = np.meshgrid(glon, glat)
    gx, gy = S.wgs_to_itm(GT.ravel(), GL.ravel())
    from scipy.spatial import cKDTree
    dmin, _ = cKDTree(np.column_stack([px, py])).query(np.column_stack([gx, gy]))
    far = (dmin / 1000 > max_dist_km).reshape(GL.shape)
    z = np.where(far, np.nan, z); sigma = np.where(far, np.nan, sigma)
    delta = (zm - z) * 60
    at_pts = S.sample_grid(glon, glat, np.where(far, zm, z), p["lon"].values, p["lat"].values)
    p = p.assign(krig_D=at_pts, krig_minus_meas_arcmin=(at_pts - p["D_epoch"]) * 60)
    vp = [float(x) for x in np.atleast_1d(ok.variogram_model_parameters)]
    res = {"sig": sig, "info": info, "epoch": epoch, "variogram": variogram, "variogram_params": vp, "detrend": detrend,
           "variogram_units": "arcmin²" if detrend == "model" else "deg²",
           "lon": glon, "lat": glat, "krig": z, "sigma": sigma, "model": zm, "delta": delta, "points": p, "far": far,
           "step": step, "max_dist_km": max_dist_km, "ok": ok, "fit_values": fit_values, "fit_scale": fit_scale}
    with _cache_lock:
        if len(_cache) > 12:
            _cache.pop(next(iter(_cache)))
        _cache[sig] = res
    return res


def _grid_json(Z: np.ndarray, nd=6):
    return [[None if not np.isfinite(v) else round(float(v), nd) for v in row] for row in Z]


def _stats(a: np.ndarray) -> dict:
    a = a[np.isfinite(a)]
    if not a.size:
        return {"n": 0}
    return {"n": int(a.size), "mean": float(a.mean()), "min": float(a.min()), "max": float(a.max()), "rms": float(np.sqrt((a ** 2).mean()))}


def _official(res: dict) -> list[dict]:
    """Compare with the GRID_KRIG grid from MEAS: official node value vs this kriging and the model."""
    g = load_data().grid
    if g is None or g.empty:
        return []
    cols = [c for c in g.columns if c not in ("node", "lon", "lat")]
    year = int(np.floor(res["epoch"]))
    col = next((c for c in cols if str(year) in c), cols[-1])
    k = S.sample_grid(res["lon"], res["lat"], res["krig"], g["lon"].values, g["lat"].values)
    zm = E.compute(g["lat"].values, g["lon"].values, 0.0, res["epoch"], res["info"]["model"])["D"]
    return records(pd.DataFrame({"node": g["node"], "lon": g["lon"], "lat": g["lat"], "column": col, "official": g[col],
                                 "krig": k, "model": zm, "krig_minus_official_arcmin": (k - g[col]) * 60,
                                 "model_minus_official_arcmin": (zm - g[col]) * 60}))


KrigeParams = dict


def krige_params(epoch: float = Query(2026.5, ge=1900, le=2030), reduce: str = ReduceQ, model: str = ModelQ,
                 variogram: str = VariogramQ, step: float = Query(0.05, ge=0.01, le=0.5),
                 max_dist_km: float = Query(35, ge=5, le=500),
                 detrend: str = Query("model", pattern="^(model|none)$")) -> KrigeParams:
    return dict(epoch=epoch, reduce=reduce, model=model, variogram=variogram, step=step, max_dist_km=max_dist_km, detrend=detrend)


@router.get("/krige")
def krige(kp: KrigeParams = Depends(krige_params), qc: QCParams = Depends(qc_params)):
    r = _krige(**kp, qc=qc)
    p = r["points"]
    return {"info": r["info"], "variogram": r["variogram"], "variogram_params": r["variogram_params"],
            "variogram_units": r["variogram_units"], "detrend": r["detrend"],
            "lon": r["lon"].tolist(), "lat": r["lat"].tolist(),
            "krig": _grid_json(r["krig"]), "sigma_arcmin": _grid_json(r["sigma"] * 60, 3),
            "model": _grid_json(r["model"]), "delta_arcmin": _grid_json(r["delta"], 3),
            "stats": {"krig": _stats(r["krig"]), "model": _stats(r["model"]), "delta_arcmin": _stats(r["delta"]),
                      "sigma_arcmin": _stats(r["sigma"] * 60), "krig_minus_meas_arcmin": _stats(p["krig_minus_meas_arcmin"].values)},
            "points": records(p, [c for c in POINT_COLS + ["krig_D", "krig_minus_meas_arcmin"] if c in p]),
            "official": _official(r)}


@router.get("/krige/cv")
def krige_cv(kp: KrigeParams = Depends(krige_params), qc: QCParams = Depends(qc_params)):
    """Leave-one-out cross validation of the kriging (takes a few seconds)."""
    p, _ = _points_at(kp["epoch"], kp["reduce"], kp["model"], qc)
    p = p[np.isfinite(p["D_epoch"])]
    if kp["detrend"] == "model":
        cv = S.krige_cross_validation(p["lon"].values, p["lat"].values, p["resid_arcmin"].values, variogram=kp["variogram"])
        cv["measured"] = p["D_epoch"].values[:len(cv)]
        cv["loo_error_arcmin"] = cv["loo_error"]
    else:
        cv = S.krige_cross_validation(p["lon"].values, p["lat"].values, p["D_epoch"].values, variogram=kp["variogram"])
        cv["loo_error_arcmin"] = cv["loo_error"] * 60
    cv.insert(0, "name", p["name"].values[:len(cv)])
    return {"stats": _stats(cv["loo_error_arcmin"].values), "rows": records(cv.drop(columns=["loo_error"]))}


@router.get("/krige/design")
def krige_design(kp: KrigeParams = Depends(krige_params), qc: QCParams = Depends(qc_params),
                 n_new: int = Query(10, ge=0, le=40), min_sep_km: float = Query(8, ge=1, le=100),
                 z_limit: float = Query(2.5, ge=1, le=6), old_years: float = Query(10, ge=1, le=60)):
    """Kriging variance map, LOOCV with the fitted variogram, re-survey ranking of the stations and new sites."""
    from core import krigdesign as KD
    r = _krige(**kp, qc=qc)
    p = r["points"].reset_index(drop=True)
    ok_rows = np.isfinite(r["fit_values"])
    p, v = p[ok_rows].reset_index(drop=True), np.asarray(r["fit_values"], float)[ok_rows]
    sc = r["fit_scale"]
    x, y = (np.asarray(a) / 1000 for a in S.wgs_to_itm(p["lat"].values, p["lon"].values))
    gamma = KD.variogram_function(r["ok"])
    cv = KD.loocv(x, y, v, gamma)
    cv["loo_error"] *= sc
    cv["loo_sigma"] *= sc
    years = kp["epoch"] - p["epoch"].astype(float)
    rank = KD.resurvey_ranking(cv, years.values, cv["loo_sigma"].values, z_limit, old_years)
    pts = pd.DataFrame({"point_id": p["point_id"], "name": p["name"], "lon": p["lon"], "lat": p["lat"], "itm_e": p["itm_e"], "itm_n": p["itm_n"],
                        "epoch": p["epoch"], "years_since": years, "D_epoch": p["D_epoch"], "loo_error_arcmin": cv["loo_error"],
                        "loo_sigma_arcmin": cv["loo_sigma"], "z": cv["z"], "score": rank["score"],
                        "nearest_station": p["name"].values[cv["nearest_idx"].astype(int)], "nearest_km": cv["nearest_km"],
                        "reasons": [",".join(x) for x in rank["reasons"]]}).sort_values("score", ascending=False)
    # candidate nodes: inside the stations' convex hull and within max_dist of a station
    GL, GT = np.meshgrid(r["lon"], r["lat"])
    gx, gy = (np.asarray(a) / 1000 for a in S.wgs_to_itm(GT.ravel(), GL.ravel()))
    cand = (~r["far"].ravel()) & KD.inside_hull(x, y, gx, gy)
    new = KD.greedy_new_sites(x, y, gamma, gx[cand], gy[cand], n_new, min_sep_km) if n_new and cand.any() else pd.DataFrame()
    if not new.empty:
        for c in ("sigma_before", "max_sigma_before", "mean_sigma_before", "mean_sigma_after_all", "max_sigma_after_all"):
            new[c] = new[c] * sc
        la, lo = S.itm_to_wgs(new["x_km"].values * 1000, new["y_km"].values * 1000)
        new["lat"], new["lon"] = la, lo
        new["itm_e"], new["itm_n"] = (new["x_km"] * 1000).round(), (new["y_km"] * 1000).round()
        new["nearest_station"] = p["name"].values[new["nearest_idx"].astype(int)]
        new = new.drop(columns=["x_km", "y_km", "nearest_idx"])
    sig = r["sigma"] * 60
    return {"info": r["info"], "variogram": r["variogram"], "variogram_params": r["variogram_params"], "variogram_units": r["variogram_units"],
            "lon": r["lon"].tolist(), "lat": r["lat"].tolist(), "sigma_arcmin": _grid_json(sig, 3),
            "sigma_stats": _stats(sig), "candidates": int(cand.sum()),
            "cv_stats": KD.loocv_stats(cv), "points": records(pts), "new_sites": records(new) if not new.empty else []}


def _grid_frame(r: dict) -> pd.DataFrame:
    return S.grid_to_frame(r["lon"], r["lat"], D_krig=r["krig"], sigma_arcmin=r["sigma"] * 60, D_model=r["model"],
                           model_minus_krig_arcmin=r["delta"])


@router.get("/krige/export")
def krige_export(fmt: str = Query("xlsx", pattern="^(xlsx|tif|csv)$"), layer: str = Query("krig", pattern="^(krig|model|delta|sigma)$"),
                 kp: KrigeParams = Depends(krige_params), qc: QCParams = Depends(qc_params)):
    r = _krige(**kp, qc=qc)
    tag = f"grid_{kp['epoch']:g}"
    if fmt == "tif":
        Z = {"krig": r["krig"], "model": r["model"], "delta": r["delta"], "sigma": r["sigma"] * 60}[layer]
        data, ext = S.grid_to_geotiff(r["lon"], r["lat"], Z)
        return _file(data, f"{tag}_{layer}.{ext}", "image/tiff" if ext == "tif" else "text/plain")
    g = _grid_frame(r)
    if fmt == "csv":
        return _file(g.to_csv(index=False).encode("utf-8-sig"), f"{tag}.csv", "text/csv")
    params = pd.DataFrame([{**r["info"], "detrend": r["detrend"], "variogram": r["variogram"],
                            "variogram_params (sill, range km, nugget)": str(r["variogram_params"]), "variogram_units": r["variogram_units"],
                            "step_deg": r["step"], "max_dist_km": r["max_dist_km"], "nodes": int(np.isfinite(r["krig"]).sum())}])
    sheets = {"GRID": g, "POINTS": r["points"][[c for c in POINT_COLS + ["krig_D", "krig_minus_meas_arcmin"] if c in r["points"]]],
              "PARAMS": params}
    off = _official(r)
    if off:
        sheets["VS_GRID_KRIG"] = pd.DataFrame(off)
    return _file(X.to_excel(sheets, rtl=False), f"{tag}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/krige/save")
def krige_save(kp: KrigeParams = Depends(krige_params), qc: QCParams = Depends(qc_params)):
    """Store the kriging, model and delta grids in PostgreSQL (geomag.grid_run / grid_node) for QGIS."""
    r = _krige(**kp, qc=qc)
    g = _grid_frame(r)
    params = {**kp, "variogram_params": r["variogram_params"], "reduce_info": r["info"]}
    eng = engine()
    ids = {
        "kriging": DB.save_grid(eng, g, "D_krig", kp["epoch"], "kriging", variogram=kp["variogram"], params=params, sigma_col="sigma_arcmin"),
        "model": DB.save_grid(eng, g, "D_model", kp["epoch"], "model", model_name=r["info"]["model"], params=params),
        "delta": DB.save_grid(eng, g, "model_minus_krig_arcmin", kp["epoch"], "delta", model_name=r["info"]["model"], params=params),
    }
    return {"run_ids": ids, "nodes": len(g)}


@router.get("/grids")
def saved_grids():
    try:
        return records(pd.read_sql("""SELECT r.run_id, r.created_at, r.epoch, r.kind, r.model_name, r.variogram, r.note,
                                             count(n.node) AS nodes
                                      FROM geomag.grid_run r LEFT JOIN geomag.grid_node n USING (run_id)
                                      GROUP BY r.run_id ORDER BY r.run_id DESC LIMIT 200""", engine()))
    except Exception as ex:
        raise HTTPException(503, f"Database unavailable: {ex}")


# --------------------------------------------------------------------------- QGIS layer import
_layers: dict[str, dict] = {}
_layers_lock = threading.Lock()


@router.post("/layer/check")
async def layer_check(file: UploadFile = File(...), layer: str | None = Form(None)):
    """GeoPackage / zipped Shapefile / GeoJSON / KML / CSV or Excel (E,N or lon,lat columns), any CRS."""
    data = await file.read()
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(413, "File too large")
    name = re.sub(r"[^\w\-. ]", "_", file.filename or "layer")
    try:
        gdf, layers = S.read_layer(name, data, layer or None)
    except Exception as ex:
        raise HTTPException(422, f"Cannot read the layer: {ex}")
    df = pd.DataFrame(gdf.drop(columns="geometry"))
    if df.empty:
        raise HTTPException(422, "The layer has no points")
    lid = uuid.uuid4().hex
    with _layers_lock:
        now = time.time()
        for k in [k for k, v in _layers.items() if now - v["t"] > 3600]:
            _layers.pop(k)
        _layers[lid] = {"t": now, "df": df, "name": name}
    text_cols = [c for c in df.columns if c not in ("lat", "lon", "itm_e", "itm_n") and not pd.api.types.is_numeric_dtype(df[c])]
    guess = lambda opts, pool: next((c for c in pool if c.lower() in opts), None)
    num = S.numeric_fields(df)
    return {"layer_id": lid, "file": name, "layers": layers, "n": len(df),
            "fields": [c for c in df.columns if c not in ("lat", "lon", "itm_e", "itm_n")], "numeric_fields": num,
            "guess": {"name": guess({"name", "point", "שם", "site"}, text_cols + list(df.columns)),
                      "number": guess({"number", "no", "num", "id", "fid", "מספר"}, list(df.columns)),
                      "value": guess({"d_dd", "decl", "declination", "dd", "d", "דקלינציה"}, num),
                      "delta": guess({"delta", "delta_from_bgy", "dlt"}, num)},
            "bbox": [float(df["lon"].min()), float(df["lat"].min()), float(df["lon"].max()), float(df["lat"].max())],
            "preview": records(df.head(500))}


class LayerCommit(BaseModel):
    layer_id: str
    name_field: str
    number_field: str | None = None
    value_field: str
    value_kind: str = Field("D_dd", pattern="^(D_dd|delta)$")   # D_dd = declination [°]; delta = [°] from the BGY annual mean
    epoch: float = Field(ge=1900, le=2030)
    source: str = Field("QGIS layer", max_length=80)


@router.post("/layer/commit")
def layer_commit(body: LayerCommit, qc: QCParams = Depends(qc_params)):
    with _layers_lock:
        L = _layers.get(body.layer_id)
    if not L:
        raise HTTPException(404, "Layer expired – check the file again")
    df = L["df"]
    for f in (body.name_field, body.value_field, body.number_field):
        if f and f not in df:
            raise HTTPException(422, f"No field {f}")
    v = pd.to_numeric(df[body.value_field], errors="coerce")
    out = pd.DataFrame({"name": df[body.name_field].astype(str).str.strip(),
                        "number": pd.to_numeric(df[body.number_field], errors="coerce") if body.number_field else np.arange(1, len(df) + 1),
                        "itm_e": df["itm_e"].round(2), "itm_n": df["itm_n"].round(2)})
    if body.value_kind == "D_dd":
        out["D_dd"] = v
        bgy = _bgy_annual(qc).get(int(np.floor(body.epoch)))
        out["delta_from_bgy"] = v - bgy if bgy is not None else np.nan
    else:
        bgy = _bgy_annual(qc).get(int(np.floor(body.epoch)))
        if bgy is None:
            raise HTTPException(422, f"No BGY annual mean for {int(body.epoch)} – cannot turn delta into declination")
        out["delta_from_bgy"] = v
        out["D_dd"] = bgy + v
    bad = out["D_dd"].isna() | ~out["D_dd"].between(0, 15)
    n = DB.upsert_points(engine(), out[~bad], epoch=body.epoch, source=body.source[:80])
    with _layers_lock:
        _layers.pop(body.layer_id, None)
    return {"saved": int(n), "skipped": int(bad.sum())}
