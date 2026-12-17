"""Sq diurnal + seasonal Fourier model: fit, normalization of every reading to a reference hour, hour effect."""
from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import QCParams, engine, processed, qc_params, records
from core import db as DB
from core import sqmodel as SQ
from core.meas_loader import BGY

router = APIRouter(prefix="/api/sq", tags=["Sq model"])

NORM_COLS = ["obs_id", "datetime", "t_utc", "file_id", "D_dd", "lt_solar", "sq_at_reading_arcmin", "sq_correction_arcmin",
             "sq_correction_se_arcmin", "D_norm", "resid_arcmin", "partial_diurnal_arcmin", "kp"]


@router.get("/curves")
def curves():
    """Sq curve tables stored in the DB (from a reference observatory)."""
    return DB.sq_curve_sources(engine())


@router.get("/fit")
def fit(degree: int = Query(1, ge=1, le=2), seasonal: int = Query(2, ge=0, le=3), diurnal: int = Query(1, ge=1, le=4),
        modulation: bool = False, ridge: str = Query("auto", pattern=r"^(auto|\d+(\.\d+)?)$"),
        ref_hour: float = Query(2.0, ge=0, lt=24), from_year: int = Query(2020, ge=1900, le=2100),
        curve: str | None = Query(None, max_length=200, description="use a stored Sq curve instead of fitting the diurnal part"),
        qc: QCParams = Depends(qc_params)):
    _, obs, *_ = processed(qc)
    o = obs[obs["use"] & (obs["year"] >= from_year)]
    o = o[pd.to_datetime(o["datetime"]).dt.time != pd.Timestamp("00:00").time()]     # readings need a time of day
    cv = None
    if curve:
        cv = DB.read_sq_curve(engine(), curve)
        if cv.empty:
            raise HTTPException(404, f"No Sq curve named {curve!r}")
    try:
        r = SQ.fit(o, BGY["lon"], degree=degree, seasonal=seasonal, diurnal=diurnal, modulation=modulation,
                   ridge=ridge if ridge == "auto" else float(ridge), ref_hour_local=ref_hour, tz_offset_h=2.0, curve=cv)
    except ValueError as ex:
        raise HTTPException(422, str(ex))
    rd = r.pop("readings")
    rd["date"] = pd.to_datetime(rd["datetime"]).dt.normalize()
    rd["year"] = pd.to_datetime(rd["datetime"]).dt.year
    daily = rd.groupby("date").agg(D=("D_dd", "mean"), D_norm=("D_norm", "mean"), corr=("sq_correction_arcmin", "mean"), n=("D_dd", "size")).reset_index()
    daily["year"] = daily["date"].dt.year
    ann = daily.groupby("year").agg(D_mean=("D", "mean"), D_norm_mean=("D_norm", "mean"), n_days=("D", "size"),
                                    mean_corr_arcmin=("corr", "mean")).reset_index()
    ann["diff_arcmin"] = (ann["D_norm_mean"] - ann["D_mean"]) * 60
    ann["rate_arcmin"] = ann["D_mean"].diff() * 60
    ann["rate_norm_arcmin"] = ann["D_norm_mean"].diff() * 60
    he = SQ.hour_effect(o, BGY["lon"])
    return {**r, "readings": records(rd, [c for c in NORM_COLS if c in rd]), "daily": records(daily), "annual": records(ann),
            "hour_effect": records(he), "ref_hour_local": ref_hour}
