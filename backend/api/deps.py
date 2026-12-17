"""Shared dependencies: DB engine, data loading, QC parameters."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd
from fastapi import HTTPException, Query

from core import analysis as A
from core import config as CFG
from core import db as DB
from core import spaceweather as SW


@lru_cache(maxsize=1)
def engine():
    url = CFG.db_url()
    if not url:
        raise HTTPException(503, "Database connection is not configured (config.ini)")
    return DB.engine_from(url)


@dataclass
class QCParams:
    method: str = "mad"
    k: float = 3.5
    window_days: int = 120
    daily_delta: float | None = None
    kp_max: float | None = None          # exclude readings taken at Kp >= kp_max (None/0 = off)


def qc_params(method: str = Query("mad", pattern="^(mad|trend|none)$"),
              k: float = Query(3.5, ge=1, le=10),
              window_days: int = Query(120, ge=15, le=730),
              daily_delta: float | None = Query(None, ge=0, le=1),
              kp_max: float | None = Query(None, ge=0, le=9, description="storm filter: exclude readings at Kp >= this (0 = off)")) -> QCParams:
    return QCParams(method, k, window_days, daily_delta, kp_max or None)


def load_data():
    try:
        return DB.read_all(engine())
    except HTTPException:
        raise
    except Exception as ex:  # DB down, wrong password ...
        raise HTTPException(503, f"Database unavailable: {ex}")


def processed(qc: QCParams, station: str = "BGY", md=None):
    """MeasData + readings of one station with QC flags + daily means + annual product."""
    md = md if md is not None else load_data()
    tol = A.tolerances_from_sheet(md.tolerances)
    dd = qc.daily_delta if qc.daily_delta is not None else tol["DAILY_DELTA"]
    src = md.obs[md.obs["station"] == station] if "station" in md.obs else md.obs
    obs = A.flag_outliers(src, method=qc.method, k=qc.k, window_days=qc.window_days, daily_delta=dd)
    obs = SW.attach_kp(obs, getattr(md, "kp", None), CFG.obs_timezone(), tol["KP_WARN"], tol["KP_SEVERE"])
    if qc.kp_max:
        storm = obs["kp"].ge(qc.kp_max)
        obs.loc[storm, "use"] = False
        for col, word in (("flag_reason", "סערה גיאומגנטית"), ("flag_reason_en", "Geomagnetic storm")):
            obs.loc[storm, col] = [f"{(r + '; ') if r else ''}{word} Kp={k:.1f}" for r, k in zip(obs.loc[storm, col], obs.loc[storm, "kp"])]
    if "use_override" in obs:
        ov = obs["use_override"].notna()
        obs.loc[ov, "use"] = obs.loc[ov, "use_override"].astype(bool)
        manual_reject = ov & ~obs["use"]
        note = obs["decision_note"].fillna("").astype(str).str.strip() if "decision_note" in obs else pd.Series("", index=obs.index)
        for col, word in (("flag_reason", "נפסל ידנית"), ("flag_reason_en", "Rejected manually")):
            qc_why = obs[col].fillna("").astype(str)
            txt = word + note.map(lambda n: f": {n}" if n else "") + qc_why.map(lambda q: f" ({q})" if q else "")
            obs.loc[manual_reject, col] = txt[manual_reject]
    daily = A.daily_means(obs)
    annual = A.annual_product(daily, station=station)
    return md, obs, daily, annual, dict(tol, DAILY_DELTA=dd)


def records(df: pd.DataFrame, cols=None):
    """DataFrame -> JSON-safe list of dicts (NaN -> None, timestamps -> ISO)."""
    d = df[cols] if cols else df
    d = d.copy()
    for c in d.columns:
        if pd.api.types.is_datetime64_any_dtype(d[c]):
            d[c] = d[c].dt.strftime("%Y-%m-%dT%H:%M:%S")
    d = d.astype(object).where(pd.notna(d), None)
    return d.to_dict(orient="records")
