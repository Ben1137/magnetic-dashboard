"""Cross-calibration with an INTERMAGNET reference observatory, Sq curve from its quiet days, and transfer
functions between observatories (BGY observatory / BGY hut / Amatzia / Eilat / Hermon)."""
from __future__ import annotations

import datetime as dt
import threading

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import QCParams, engine, load_data, processed, qc_params, records
from core import config as CFG
from core import crosscal as CC
from core import db as DB
from core.meas_loader import BGY

router = APIRouter(prefix="/api/crosscal", tags=["cross-calibration"])
CodeQ = Query(CC.DEFAULT_OBS, pattern="^[A-Za-z]{3}$")
_lock = threading.Lock()


def _timed(qc: QCParams, from_year: int) -> pd.DataFrame:
    _, obs, *_ = processed(qc)
    o = obs[(obs["year"] >= from_year) & (pd.to_datetime(obs["datetime"]).dt.time != dt.time(0, 0))]
    return o


@router.get("/observatories")
def observatories():
    try:
        with engine().connect() as c:
            from sqlalchemy import text
            have = {r[0]: (int(r[1]), int(r[2])) for r in c.execute(text(
                "SELECT code, count(*) FILTER (WHERE n_minutes > 0), count(*) FROM geomag.ref_obs_day GROUP BY code"))}
    except Exception:
        have = {}
    return {"default": CFG.read_config().get("internet", "reference_observatory", fallback=CC.DEFAULT_OBS).strip().upper() or CC.DEFAULT_OBS,
            "internet": CFG.internet_enabled(),
            "list": [{"code": k, "name": v[0], "lat": v[1], "lon": v[2], "days_ok": have.get(k, (0, 0))[0], "days_tried": have.get(k, (0, 0))[1]}
                     for k, v in CC.OBSERVATORIES.items()]}


def _fetch_days(code: str, days: list[dt.date]) -> tuple[int, list[str]]:
    """Download the given UTC days (consecutive days in one request)."""
    days = sorted(set(days))
    groups, cur = [], []
    for d in days:
        if cur and (d - cur[-1]).days == 1 and len(cur) < 31:
            cur.append(d)
        else:
            if cur:
                groups.append(cur)
            cur = [d]
    if cur:
        groups.append(cur)
    n, errors = 0, []
    for g in groups:
        try:
            df = CC.fetch_minutes(code, g[0], len(g), CFG.ca_file())
            n += DB.store_ref_minutes(engine(), code, df, g)
        except Exception as ex:
            errors.append(f"{code} {g[0]}..{g[-1]}: {ex}")
            DB.store_ref_minutes(engine(), code, pd.DataFrame(), g, str(ex)[:300])
    return n, errors


@router.post("/sync")
def sync(code: str = CodeQ, from_year: int = Query(2020, ge=1990), max_days: int = Query(60, ge=1, le=400), retry_failed: bool = False,
         qc: QCParams = Depends(qc_params)):
    """Download reference minutes for measuring days not fetched yet (each reading's UTC day, plus the day before
    for the night base). max_days per call keeps a request short; press again to continue."""
    if not CFG.internet_enabled():
        raise HTTPException(409, "Internet access is off ([internet] enabled = no in config.ini)")
    code = code.upper()
    if not _lock.acquire(blocking=False):
        raise HTTPException(409, "A download is already running")
    try:
        o = _timed(qc, from_year)
        need = sorted(set(pd.to_datetime(o["t_utc"]).dt.date))
        have = DB.ref_days(engine(), code)
        todo = [d for d in need if d not in have or (retry_failed and not have[d][0])]
        batch = todo[:max_days]
        n, errors = _fetch_days(code, batch)
        return {"code": code, "minutes": n, "days_fetched": len(batch), "days_left": len(todo) - len(batch), "errors": errors[:20]}
    finally:
        _lock.release()


@router.get("/reduce")
def reduce(code: str = CodeQ, scale: float | None = Query(None, ge=0, le=3, description="factor k on the reference variation; empty = 1"),
           window_min: int = Query(5, ge=0, le=60), base: str = Query("night", pattern="^(night|daymean)$"),
           from_year: int = Query(2020, ge=1990), qc: QCParams = Depends(qc_params)):
    """Every timed reading reduced with the reference observatory's variation at the reading time."""
    code = code.upper()
    o = _timed(qc, from_year)
    days = sorted(set(pd.to_datetime(o["t_utc"]).dt.date))
    ref = DB.read_ref_minutes(engine(), code, days)
    if ref.empty:
        return {"code": code, "n": 0, "rows": [], "stats": {}, "k_estimate": {"k": None}, "days_with_ref": 0, "days_needed": len(days)}
    rd = CC.reduce_readings(o[["obs_id", "datetime", "t_utc", "D_dd", "file_id", "use", "kp"]].copy(), ref, BGY["lon"], window_min, scale or 1.0, base)
    # residual from a rolling median (secular + season) to measure the improvement
    rd = rd.sort_values("datetime")
    med = rd.set_index("datetime")["D_dd"].rolling("90D", center=True, min_periods=3).median().values
    rd["resid_arcmin"] = (rd["D_dd"].values - med) * 60
    ke = CC.estimate_k(rd["resid_arcmin"].values, rd["dD_ref_arcmin"].values)
    # the estimate is only shown; the reduction uses k=1 unless Amos sets it
    ok = rd["dD_ref_arcmin"].notna()
    rd["date"] = pd.to_datetime(rd["datetime"]).dt.normalize()
    sp_before = rd[ok].groupby("date")["D_dd"].agg(lambda x: x.max() - x.min()) * 60
    sp_after = rd[ok].groupby("date")["D_reduced"].agg(lambda x: x.max() - x.min()) * 60
    med2 = rd.set_index("datetime")["D_reduced"].rolling("90D", center=True, min_periods=3).median().values
    rd["resid_reduced_arcmin"] = (rd["D_reduced"].values - med2) * 60
    rms = lambda a: float(np.sqrt(np.nanmean(np.square(a)))) if np.isfinite(a).any() else None  # noqa: E731
    stats = {"n_with_ref": int(ok.sum()), "resid_rms_before": rms(rd.loc[ok, "resid_arcmin"].values),
             "resid_rms_after": rms(rd.loc[ok, "resid_reduced_arcmin"].values),
             "daily_spread_mean_before": float(sp_before.mean()) if len(sp_before) else None,
             "daily_spread_mean_after": float(sp_after.mean()) if len(sp_after) else None,
             "dD_ref_mean": float(rd.loc[ok, "dD_ref_arcmin"].mean()) if ok.any() else None}
    return {"code": code, "n": int(len(rd)), "scale": scale or 1.0, "k_estimate": ke, "stats": stats,
            "days_with_ref": int(ref["t_utc"].dt.date.nunique()), "days_needed": len(days),
            "rows": records(rd.drop(columns=["date"]))}


@router.post("/sq-curve")
def build_sq_curve(code: str = CodeQ, years: int = Query(2, ge=1, le=6), per_month: int = Query(4, ge=2, le=10)):
    """Sq curve per month from the quietest days (lowest daily Kp sum) at the reference observatory -> geomag.sq_curve."""
    if not CFG.internet_enabled():
        raise HTTPException(409, "Internet access is off ([internet] enabled = no in config.ini)")
    code = code.upper()
    end = dt.date.today() - dt.timedelta(days=2)
    start = end - dt.timedelta(days=365 * years)
    kp = DB.read_kp(engine(), dt.datetime.combine(start, dt.time()), dt.datetime.combine(end, dt.time(23, 59)))
    if kp.empty:
        raise HTTPException(422, "No Kp values for the period – sync space weather first (Space weather page)")
    d = kp.assign(day=kp["t_utc"].dt.date).groupby("day")["Kp"].agg(["sum", "max", "count"]).reset_index()
    d = d[(d["count"] == 8) & (d["max"] <= 2.34)]
    d["ym"] = [x.strftime("%Y-%m") for x in d["day"]]
    quiet = d.sort_values("sum").groupby("ym").head(per_month)["day"].tolist()
    if not quiet:
        raise HTTPException(422, "No quiet days (Kp ≤ 2) found in the period")
    if not _lock.acquire(blocking=False):
        raise HTTPException(409, "A download is already running")
    try:
        have = DB.ref_days(engine(), code)
        n, errors = _fetch_days(code, [q for q in quiet if q not in have])
    finally:
        _lock.release()
    ref = DB.read_ref_minutes(engine(), code, quiet)
    if ref.empty:
        raise HTTPException(502, "No reference data could be downloaded: " + "; ".join(errors[:3]))
    lon = CC.OBSERVATORIES.get(code, (None, None, BGY["lon"]))[2]
    curve = CC.sq_curve_from_quiet_days(ref, lon)
    source = f"{code} quiet days {start:%Y-%m}..{end:%Y-%m}"
    DB.store_sq_curve(engine(), source, curve)
    return {"source": source, "quiet_days": len(quiet), "months": int(curve["month"].nunique()), "errors": errors[:10],
            "curve": records(curve)}


# --------------------------------------------------------------------------- transfer functions
def _series(qc: QCParams) -> dict[str, pd.Series]:
    snap = lambda e: round(float(e) * 2) / 2  # noqa: E731   align 2019.5 / 2020 / 2020.5 epochs
    out: dict[str, pd.Series] = {}
    h = DB.historic_all(engine())
    bgy = h[h["code"] == "BGY"]
    if not bgy.empty:
        out["BGY observatory"] = bgy.dropna(subset=["d_observatory"]).groupby(bgy["epoch"].map(snap))["d_observatory"].mean()
        hut = bgy.dropna(subset=["d_sukka"]).groupby(bgy["epoch"].map(snap))["d_sukka"].mean()
    else:
        hut = pd.Series(dtype=float)
    md = load_data()
    for code in sorted(set(md.obs["station"])) if not md.obs.empty else []:
        _, _, _, ann, _ = processed(qc, station=code, md=md)
        if ann.empty:
            continue
        s = pd.Series(ann["D_mean"].values, index=(ann["year"] + 0.5).astype(float))
        if code == "BGY":
            hut = pd.concat([hut[~hut.index.isin(s.index)], s]).sort_index()
        else:
            out[code] = s
    if len(hut):
        out["BGY hut"] = hut
    for code in ("AMATZIA", "EILAT", "HERMON"):
        x = h[h["code"] == code].dropna(subset=["d_observatory"])
        if not x.empty:
            s = x.groupby(x["epoch"].map(snap))["d_observatory"].mean()
            out[code] = pd.concat([out[code], s[~s.index.isin(out[code].index)]]).sort_index() if code in out else s
    return {k: v.astype(float) for k, v in out.items() if len(v)}


@router.get("/transfer")
def transfer(reference: str = Query("BGY hut", max_length=40), qc: QCParams = Depends(qc_params)):
    s = _series(qc)
    if reference not in s:
        reference = next(iter(s), reference)
    pairs = CC.transfer_matrix(s)
    merged, info = CC.merge_series(s, reference, pairs)
    return {"reference": reference, "series": {k: [{"epoch": float(e), "D": float(v)} for e, v in sv.items()] for k, sv in s.items()},
            "pairs": pairs, "shifts": info, "merged": records(merged),
            "unlinked": [k for k in s if k not in info]}
