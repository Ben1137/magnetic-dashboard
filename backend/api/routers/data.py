"""Measurements: readings, daily means, annual product, overview dashboard."""
from __future__ import annotations

import datetime as dt

import numpy as np
from fastapi import APIRouter, Depends

from api.deps import QCParams, processed, qc_params, records
from core import analysis as A
from core.meas_loader import BGY
from geomag import engine as E

router = APIRouter(prefix="/api", tags=["data"])

READING_COLS = ["obs_id", "use_override", "decision_note", "source_file", "datetime", "D_dd", "D_d", "D_m", "D_s", "observer", "file_id", "reading", "source_sheet",
                "excluded", "note", "day_spread", "z", "kp", "storm", "noaa_scale", "flag_reason", "flag_reason_en", "use"]


@router.get("/readings")
def readings(year: int | None = None, qc: QCParams = Depends(qc_params)):
    _, obs, *_ = processed(qc)
    if year:
        obs = obs[obs["year"] == year]
    cols = [c for c in READING_COLS if c in obs]
    return records(obs, cols)


@router.get("/daily")
def daily(qc: QCParams = Depends(qc_params)):
    _, _, d, *_ = processed(qc)
    return records(d, ["date", "year", "decimal_year", "D_dd", "n", "spread", "observer"])


@router.get("/annual")
def annual(qc: QCParams = Depends(qc_params)):
    md, _, _, a, _ = processed(qc)
    hist = A.merge_official_history(a, md.history)
    return {"annual": records(a), "with_history": records(hist)}


def _model_line(model: str, t0: float, t1: float):
    ms = A.model_series(BGY["lat"], BGY["lon"], BGY["h_km"], t0, t1, model, step=1 / 12)
    return [{"t": float(t), "D": float(v)} for t, v in zip(ms["decimal_year"], ms["D"]) if np.isfinite(v)]


@router.get("/overview")
def overview(qc: QCParams = Depends(qc_params)):
    md, obs, d, a, tol = processed(qc)
    if a.empty:
        return {"empty": True}
    last = a.iloc[-1]
    prev = a.iloc[-2] if len(a) > 1 else last
    today = E.point(BGY["lat"], BGY["lon"], BGY["h_km"], dt.date.today(), "WMMHR")
    t0, t1 = float(d["decimal_year"].min()), float(d["decimal_year"].max()) + 0.3
    return {
        "empty": False,
        "station": {"code": "BGY", "name": "בר גיורא", "lat": BGY["lat"], "lon": BGY["lon"]},
        "kpi": {
            "year": int(last["year"]), "D_mean": float(last["D_mean"]), "D_dms": last["D_dms"],
            "rate_arcmin": None if np.isnan(last["rate_prev_arcmin"]) else float(last["rate_prev_arcmin"]),
            "n_days": int(last["n_days"]),
            "prev_year": int(prev["year"]), "prev_D_mean": float(prev["D_mean"]),
            "prev_rate_arcmin": None if np.isnan(prev["rate_prev_arcmin"]) else float(prev["rate_prev_arcmin"]),
            "last_date": d["date"].max().strftime("%Y-%m-%d"), "last_daily_D": float(d.iloc[-1]["D_dd"]),
            "model_today": {"model": "WMMHR", "D": today["D"], "uD": today["uD"],
                            "delta_arcmin": (today["D"] - float(last["D_mean"])) * 60},
            "n_rejected": int((~obs["use"]).sum()), "n_readings": int(len(obs)),
        },
        "tolerances": tol,
        "readings": records(obs, ["datetime", "D_dd", "use", "flag_reason", "flag_reason_en"]),
        "daily": records(d, ["date", "D_dd", "n"]),
        "annual": records(a, ["year", "D_mean", "rate_prev_arcmin", "n_days"]),
        "models": {m: _model_line(m, t0, t1) for m in ("WMMHR", "IGRF")},
        "issues": md.issues,
    }
