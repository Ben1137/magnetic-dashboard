"""Three-norths diagram data: true north, ITM grid north (convergence γ) and magnetic north (D) at a point."""
from __future__ import annotations

import datetime as dt

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import QCParams, processed, qc_params
from api.routers import maps as M
from core import norths as N
from core import spatial as S
from core.meas_loader import BGY
from geomag import engine as E

router = APIRouter(prefix="/api/norths", tags=["three norths"])
SourceQ = Query("kriging", pattern="^(kriging|bgy|model|manual)$")


def _model_D(lat: float, lon: float, epoch: float, model: str) -> float:
    return float(np.ravel(E.compute(lat, lon, 0.0, epoch, M._model_for(model, epoch))["D"])[0])


def _bgy_rate(qc: QCParams) -> tuple[float | None, int | None]:
    """Last measured annual change at Bar Giora [arcmin/yr] (difference of the last two annual means)."""
    try:
        _, _, _, ann, _ = processed(qc)
    except HTTPException:
        return None, None
    ann = ann.dropna(subset=["D_mean"]).sort_values("year")
    if len(ann) < 2:
        return None, None
    a, b = ann.iloc[-2], ann.iloc[-1]
    return float((b["D_mean"] - a["D_mean"]) * 60 / (b["year"] - a["year"])), int(b["year"])


def _bgy_measured(epoch: float, qc: QCParams) -> tuple[float | None, int | None]:
    try:
        _, _, _, ann, _ = processed(qc)
    except HTTPException:
        return None, None
    ann = ann.dropna(subset=["D_mean"])
    if ann.empty:
        return None, None
    row = ann.iloc[(ann["year"] + 0.5 - epoch).abs().argmin()]
    return float(row["D_mean"]), int(row["year"])


@router.get("/point")
def point(lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
          e: float | None = None, n: float | None = None, date: dt.date = Query(default_factory=dt.date.today),
          source: str = SourceQ, D: float | None = Query(None, ge=-30, le=30, description="declination for source=manual"),
          model: str = M.ModelQ, qc: QCParams = Depends(qc_params)):
    if lat is None or lon is None:
        if e is None or n is None:
            raise HTTPException(422, "Give lat/lon or ITM e/n")
        la, lo = S.itm_to_wgs(e, n)
        lat, lon = float(la), float(lo)
    if not N.in_itm_area(lat, lon):
        raise HTTPException(422, "The point is outside the ITM area (Israel)")
    ee, nn = S.wgs_to_itm(lat, lon)
    epoch = E.decimal_year(date)
    d_model = _model_D(lat, lon, epoch, model)
    sv_model = (_model_D(lat, lon, epoch + 0.5, model) - _model_D(lat, lon, epoch - 0.5, model)) * 60
    rate, rate_year = _bgy_rate(qc)
    out: dict = {"lat": lat, "lon": lon, "e": float(ee), "n": float(nn), "date": date.isoformat(), "epoch": epoch,
                 "model": M._model_for(model, epoch), "D_model": d_model, "sv_model_arcmin": sv_model, "sigma_arcmin": None,
                 "source": source, "note": None}
    d, used = None, source
    if source == "manual":
        if D is None:
            raise HTTPException(422, "Give D for source=manual")
        d = D
    elif source == "kriging":
        try:
            r = M._krige(epoch=min(max(epoch, 1900.0), 2030.0), reduce="bgy", model=model, variogram="spherical", step=0.05,
                         max_dist_km=35, detrend="model", qc=qc)   # the Map page defaults
            d = float(S.sample_grid(r["lon"], r["lat"], r["krig"], np.array([lon]), np.array([lat]))[0])
            s = float(S.sample_grid(r["lon"], r["lat"], r["sigma"], np.array([lon]), np.array([lat]))[0])
            if np.isfinite(d):
                out["sigma_arcmin"] = s * 60 if np.isfinite(s) else None
            else:
                d, used, out["note"] = None, "bgy", "far_from_points"
        except HTTPException as ex:
            used, out["note"] = "bgy", f"kriging_unavailable: {ex.detail}"
    if used == "bgy" and d is None:
        m, year = _bgy_measured(epoch, qc)
        if m is not None:
            # measured at Bar Giora + the model's spatial difference between the point and Bar Giora
            d = m + (d_model - _model_D(BGY["lat"], BGY["lon"], epoch, model))
            out["bgy_year"] = year
        else:
            used, out["note"] = "model", (out["note"] or "") + " no_bgy_measurements"
    if used == "model" or d is None:
        d, used = d_model, "model"
    annual = sv_model if used == "model" or rate is None else rate
    out.update(N.norths(lat, lon, d, annual))
    out.update({"source_used": used, "annual_change_source": "model" if annual is sv_model else f"BGY {rate_year}",
                "D_dms": E.fmt_dms(d, 0), "gamma_dms": E.fmt_dms(out["gamma"], 0), "gm_dms": E.fmt_dms(out["gm_angle"], 0),
                "D_minus_model_arcmin": (d - d_model) * 60})
    return out
