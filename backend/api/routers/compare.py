"""Comparisons and trends: trend + seasonal fit, model vs measured, period comparison, history vs current,
other stations (closed observatories) — plus import of extra tables / MEAS workbooks into the DB."""
from __future__ import annotations

import datetime as dt
import io
import os
import threading
import time
import uuid

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel

from api.deps import QCParams, engine, load_data, processed, qc_params, records
from core import analysis as A
from core import db as DB
from core import meas_loader as M
from core.meas_loader import BGY
from geomag import engine as E

router = APIRouter(prefix="/api/compare", tags=["comparisons"])
imp = APIRouter(prefix="/api/import", tags=["import"])


def _dates(tt):
    return [(pd.Timestamp(int(t), 1, 1) + pd.Timedelta(days=(t % 1) * (366 if int(t) % 4 == 0 else 365))).strftime("%Y-%m-%d") for t in tt]


# --------------------------------------------------------------------------- trend + seasonality
@router.get("/trend")
def trend(degree: int = Query(2, ge=1, le=3), harmonics: int = Query(1, ge=0, le=3), from_year: int = Query(2020, ge=1900),
          forecast_years: float = Query(0.5, ge=0, le=3), qc: QCParams = Depends(qc_params)):
    """D(t) = polynomial(t) + Σ seasonal harmonics, least squares on daily means (the 'Mathematical Modelling' sheet approach)."""
    _, _, daily, _, _ = processed(qc)
    d = daily[daily["year"] >= from_year]
    tr = A.fit_trend(d, degree, harmonics)
    if tr is None:
        raise HTTPException(422, "Not enough daily means for this fit")
    tt = np.linspace(d["decimal_year"].min(), d["decimal_year"].max() + forecast_years, 600)
    t_end = float(d["decimal_year"].max())
    return {
        "rate_end_arcmin": tr["rate_end"], "seasonal_amp_arcmin": tr["seasonal_amp_arcmin"], "rms_arcmin": tr["rms_arcmin"],
        "n": int(len(d)), "t_end": t_end,
        "forecast": [{"date": dd, "D": float(v), "t": float(t)} for dd, v, t in zip(_dates(tt), tr["predict"](tt), tt) if t > t_end] if forecast_years else [],
        "fit": [{"date": dd, "D": float(v)} for dd, v, t in zip(_dates(tt), tr["predict"](tt), tt) if t <= t_end],
        "daily": [{"date": r["date"].strftime("%Y-%m-%d"), "D": float(r["D_dd"]), "resid_arcmin": float(e * 60)}
                  for (_, r), e in zip(d.iterrows(), tr["resid"])],
    }


# --------------------------------------------------------------------------- model vs measured
@router.get("/model-vs-measured")
def model_vs_measured(qc: QCParams = Depends(qc_params)):
    _, _, daily, _, _ = processed(qc)
    out = daily.copy()
    models = []
    for m in ("WMMHR", "WMM", "IGRF", "WMM2020"):
        info = E.MODEL_INFO[m]
        sel = (out["decimal_year"] >= info["start"]) & (out["decimal_year"] <= info["end"])
        if not sel.any():
            continue
        ts = E.time_series(BGY["lat"], BGY["lon"], BGY["h_km"], out.loc[sel, "decimal_year"].values, m)
        out.loc[sel, f"model_{m}"] = ts["D"].values
        out[f"delta_{m}"] = (out.get(f"model_{m}") - out["D_dd"]) * 60
        models.append(m)
    yearly = out.groupby("year")[[f"delta_{m}" for m in models]].mean().reset_index()
    return {"models": models,
            "daily": records(out, ["date", "D_dd"] + [c for m in models for c in (f"model_{m}", f"delta_{m}")]),
            "yearly": records(yearly)}


# --------------------------------------------------------------------------- period A vs B
@router.get("/periods")
def periods(a_start: dt.date, a_end: dt.date, b_start: dt.date, b_end: dt.date, qc: QCParams = Depends(qc_params)):
    from scipy import stats
    _, _, daily, _, _ = processed(qc)
    sel = lambda s, e: daily[daily["date"].between(pd.Timestamp(s), pd.Timestamp(e))]
    pa, pb = sel(a_start, a_end), sel(b_start, b_end)
    if len(pa) < 2 or len(pb) < 2:
        raise HTTPException(422, "Each period needs at least 2 daily means")
    t, p = stats.ttest_ind(pb["D_dd"], pa["D_dd"], equal_var=False)
    mid = lambda s, e: pd.Timestamp(s) + (pd.Timestamp(e) - pd.Timestamp(s)) / 2
    years = (mid(b_start, b_end) - mid(a_start, a_end)).days / 365.25
    diff = (pb["D_dd"].mean() - pa["D_dd"].mean()) * 60
    st = lambda g: {"n": int(len(g)), "mean": float(g["D_dd"].mean()), "std_arcmin": float(g["D_dd"].std() * 60),
                    "values": [{"date": r["date"].strftime("%Y-%m-%d"), "D": float(r["D_dd"])} for _, r in g.iterrows()]}
    return {"a": st(pa), "b": st(pb), "diff_arcmin": float(diff), "rate_arcmin_per_year": float(diff / years) if years else None,
            "years_between": years, "t": float(t), "p": float(p)}


# --------------------------------------------------------------------------- history vs current
@router.get("/history")
def history(qc: QCParams = Depends(qc_params)):
    md, _, _, annual, _ = processed(qc)
    h = md.history
    ms = A.model_series(BGY["lat"], BGY["lon"], BGY["h_km"], 1980, 2030, "IGRF", 0.5)
    return {
        "history": records(h, [c for c in ("year", "obs_observatory", "obs_sukka", "model_igrf") if c in h]),
        "annual": records(annual, ["year", "D_mean", "rate_prev_arcmin"]),
        "igrf": [{"t": float(t), "D": float(v)} for t, v in zip(ms["decimal_year"], ms["D"])],
        "combined": records(A.merge_official_history(annual, md.history).assign(
            source=lambda x: x["source"].map(lambda s: "history" if "1984" in str(s) else "measured"))),
    }


# --------------------------------------------------------------------------- other stations
@router.get("/stations")
def stations(qc: QCParams = Depends(qc_params)):
    """Annual means of every station with data, its IGRF value and offsets (station − model, station − BGY)."""
    md = load_data()
    counts = md.obs.groupby("station").size().to_dict() if not md.obs.empty else {}
    out, bgy_annual = [], None
    for _, s in md.stations.iterrows():
        code = s["code"]
        item = {"code": code, "lat": float(s["lat"]), "lon": float(s["lon"]), "h_km": float(s["h_km"] or 0) if s["h_km"] == s["h_km"] else 0.0,
                "n_readings": int(counts.get(code, 0)), "annual": []}
        if item["n_readings"]:
            _, _, _, ann, _ = processed(qc, station=code, md=md)
            if not ann.empty:
                ig = E.time_series(item["lat"], item["lon"], item["h_km"], (ann["year"] + 0.5).values, "IGRF")["D"].values
                ann = ann.assign(igrf=ig, station_minus_igrf_arcmin=(ann["D_mean"] - ig) * 60)
                if code == "BGY":
                    bgy_annual = ann.set_index("year")["D_mean"]
                item["annual"] = ann
        out.append(item)
    for it in out:
        if isinstance(it["annual"], pd.DataFrame):
            a = it["annual"]
            if bgy_annual is not None:
                a = a.assign(minus_bgy_arcmin=(a["D_mean"] - a["year"].map(bgy_annual)) * 60)
            it["annual"] = records(a, [c for c in ("year", "D_mean", "n_days", "igrf", "station_minus_igrf_arcmin", "minus_bgy_arcmin") if c in a])
    return out


# --------------------------------------------------------------------------- import extra tables / MEAS workbooks
_pending: dict[str, dict] = {}
_lock = threading.Lock()


def _read_any(name: str, data: bytes) -> list[tuple[str, pd.DataFrame]]:
    if name.lower().endswith(".csv"):
        for enc in ("utf-8-sig", "cp1255", "latin-1"):
            try:
                return [("csv", pd.read_csv(io.BytesIO(data), encoding=enc))]
            except UnicodeDecodeError:
                continue
    xl = pd.read_excel(io.BytesIO(data), sheet_name=None)
    return list(xl.items())


@imp.post("/table/check")
async def table_check(file: UploadFile = File(...), station: str = Form("BGY")):
    """Any table with a date column and a declination column (decimal, or D/M/S columns); optional time, observer,
    station, note columns. Readings without a station column go to `station`."""
    data = await file.read()
    if len(data) > 30 * 1024 * 1024:
        raise HTTPException(413, "File too large")
    name = os.path.basename(file.filename or "table.xlsx")
    try:
        sheets = _read_any(name, data)
    except Exception as ex:
        raise HTTPException(422, f"Cannot read the file: {ex}")
    rows, issues = [], []
    for sheet, df in sheets:
        got = M._parse_generic_table(df, name, sheet, issues)
        for r in got:
            if r["station"] == "BGY" and station != "BGY":
                r["station"] = station.upper()
        rows += got
    if not rows:
        raise HTTPException(422, "No date + declination columns found (expected headers like date/תאריך and D_dd/declination or D, M, S)")
    obs = pd.DataFrame(rows, columns=M.OBS_COLUMNS)
    existing = DB.read_observations(engine())
    key = lambda d: d["station"].astype(str) + "|" + pd.to_datetime(d["datetime"]).dt.strftime("%Y-%m-%d %H:%M") + "|" + d["D_dd"].round(5).astype(str)
    obs["exists"] = key(obs).isin(set(key(existing))) if not existing.empty else False
    pid = uuid.uuid4().hex
    with _lock:
        now = time.time()
        for k in [k for k, v in _pending.items() if now - v["t"] > 3600]:
            _pending.pop(k)
        _pending[pid] = {"t": now, "obs": obs, "name": name}
    summ = obs.groupby("station").agg(n=("D_dd", "size"), new=("exists", lambda x: int((~x).sum())),
                                      first=("datetime", "min"), last=("datetime", "max")).reset_index()
    return {"import_id": pid, "file": name, "issues": issues, "summary": records(summ),
            "preview": records(obs.head(50), ["station", "datetime", "D_dd", "observer", "note", "exists"])}


class CommitImport(BaseModel):
    import_id: str


@imp.post("/table/commit")
def table_commit(body: CommitImport):
    with _lock:
        p = _pending.pop(body.import_id, None)
    if not p:
        raise HTTPException(404, "Import expired – check the file again")
    new = p["obs"][~p["obs"]["exists"]].drop(columns=["exists"])
    n = DB.upsert_observations(engine(), new, p["name"])
    return {"inserted": n}


@imp.post("/meas")
async def import_meas(file: UploadFile = File(...)):
    """A whole MEAS workbook (initial migration or an older copy). Safe to repeat: duplicates are skipped."""
    data = await file.read()
    name = os.path.basename(file.filename or "Meas.xlsx")
    try:
        md = M.load_workbook(io.BytesIO(data), name)
    except Exception as ex:
        raise HTTPException(422, f"Cannot read the workbook: {ex}")
    res = DB.import_meas_workbook(engine(), md, name)
    return {"result": {k: int(v) for k, v in res.items()}, "issues": md.issues}
