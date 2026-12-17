"""Space weather: Kp/ap sync (GFZ Potsdam + NOAA SWPC), Kp of every reading, storm flags, 3-day forecast."""
from __future__ import annotations

import datetime as dt
import threading

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from api.deps import QCParams, engine, processed, qc_params, records
from core import analysis as A
from core import config as CFG
from core import db as DB
from core import spaceweather as SW

router = APIRouter(prefix="/api/spaceweather", tags=["space weather"])
_sync_lock = threading.Lock()
FORECAST_MAX_AGE_H = 3


def _tol():
    try:
        return A.tolerances_from_sheet(pd.read_sql("SELECT key AS parameter, vmin AS min, vmax AS max FROM geomag.setting", engine()))
    except Exception:
        return dict(A.DEFAULT_TOL)


@router.get("/status")
def status():
    with engine().connect() as c:
        r = c.execute(text("""SELECT count(*), min(t_utc), max(t_utc), max(fetched_at),
                                     count(*) FILTER (WHERE status='def'), max(t_utc) FILTER (WHERE status='def')
                              FROM geomag.space_weather_kp""")).first()
        f = c.execute(text("SELECT max(fetched_at), max(t_utc) FROM geomag.kp_forecast")).first()
    tol = _tol()
    return {"n": int(r[0]), "first": str(r[1]) if r[1] else None, "last": str(r[2]) if r[2] else None,
            "fetched_at": str(r[3])[:19] if r[3] else None, "n_definitive": int(r[4]), "last_definitive": str(r[5]) if r[5] else None,
            "forecast_fetched_at": str(f[0])[:19] if f[0] else None, "forecast_until": str(f[1]) if f[1] else None,
            "internet": CFG.internet_enabled(), "timezone": CFG.obs_timezone(),
            "kp_warn": tol["KP_WARN"], "kp_severe": tol["KP_SEVERE"]}


@router.post("/sync")
def sync():
    if not CFG.internet_enabled():
        raise HTTPException(409, "Internet access is off ([internet] enabled = no in config.ini)")
    if not _sync_lock.acquire(blocking=False):
        raise HTTPException(409, "A sync is already running")
    try:
        log: list[str] = []
        res = SW.sync(engine(), CFG.ca_file(), log=log.append)
        return {**res, "log": log}
    finally:
        _sync_lock.release()


def _refresh_forecast_if_old():
    if not CFG.internet_enabled():
        return None
    with engine().connect() as c:
        last = c.execute(text("SELECT max(fetched_at) FROM geomag.kp_forecast")).scalar()
    if last is not None and (dt.datetime.now(dt.timezone.utc) - last).total_seconds() < FORECAST_MAX_AGE_H * 3600:
        return None
    try:
        DB.store_forecast(engine(), SW.fetch_forecast(CFG.ca_file()))
        return None
    except Exception as ex:
        return str(ex)


@router.get("/forecast")
def forecast():
    """Kp for the last days + NOAA 3-day forecast, and per local day a go / caution / no-go advice for field work."""
    err = _refresh_forecast_if_old()
    since = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - dt.timedelta(days=3)
    fc = DB.read_forecast(engine(), since)
    tol = _tol()
    days = SW.forecast_days(fc, CFG.obs_timezone(), tol["KP_WARN"], tol["KP_SEVERE"])
    today = dt.date.today().isoformat()
    fetched = None if fc.empty else str(pd.to_datetime(fc["fetched_at"], utc=True).max())[:19]
    return {"series": records(fc.drop(columns=["fetched_at"])), "days": days, "upcoming": [d for d in days if d["date"] >= today],
            "fetched_at": fetched, "error": err, "kp_warn": tol["KP_WARN"], "kp_severe": tol["KP_SEVERE"]}


@router.get("/kp")
def kp_series(start: dt.date = Query(...), end: dt.date = Query(...), qc: QCParams = Depends(qc_params)):
    """3-hourly Kp between two dates, with the readings taken in that period."""
    if (end - start).days > 3700:
        raise HTTPException(422, "Range too long (max ~10 years)")
    k = DB.read_kp(engine(), dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time(23, 59)))
    _, obs, *_ = processed(qc)
    o = obs[(obs["date"] >= pd.Timestamp(start)) & (obs["date"] <= pd.Timestamp(end))]
    return {"kp": records(k), "readings": records(o, [c for c in READING_KP_COLS if c in o])}


READING_KP_COLS = ["obs_id", "datetime", "t_utc", "D_dd", "file_id", "observer", "kp", "ap", "kp_day_max", "kp_source", "storm",
                   "noaa_scale", "use", "use_override", "flag_reason", "flag_reason_en"]


@router.get("/readings")
def readings_with_kp(year: int | None = None, qc: QCParams = Depends(qc_params)):
    """Every reading with the Kp at its time. `suggest_exclude` = severe-storm readings still used and not decided by hand."""
    _, obs, *_ = processed(qc)
    if year:
        obs = obs[obs["year"] == year]
    has = obs["kp"].notna()
    sev = obs[(obs["storm"] == "severe")]
    sug = sev[sev["use"] & sev["use_override"].isna()] if "use_override" in sev else sev[sev["use"]]
    return {"summary": {"n": int(len(obs)), "with_kp": int(has.sum()), "warn": int((obs["storm"] == "warn").sum()),
                        "severe": int(len(sev)), "suggest_exclude": int(len(sug))},
            "rows": records(obs, [c for c in READING_KP_COLS if c in obs]),
            "suggest_exclude": [int(i) for i in sug["obs_id"]]}
