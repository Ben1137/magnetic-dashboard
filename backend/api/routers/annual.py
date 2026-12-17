"""Annual product (mean declination + rate), per-year AVG table, publish, MEAS-format export and annual report."""
from __future__ import annotations

import datetime as dt

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from api.deps import QCParams, engine, processed, qc_params, records
from core import analysis as A
from core import db as DB
from core import export as X
from core import report as RP
from core.meas_loader import BGY
from geomag import engine as E

router = APIRouter(prefix="/api/annual", tags=["annual product"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

ANNUAL_COLS = ["year", "D_mean", "D_dms", "D_dm", "D_median", "D_std", "D_min", "D_max", "n_days", "n_readings", "sem_arcmin",
               "rate_prev_arcmin", "rate_fit_arcmin", "rate_3y_arcmin", "first", "last", "coverage_ok"]


def _published(eng) -> dict[int, dict]:
    try:
        df = pd.read_sql("""SELECT a.year, a.d_mean, a.rate_arcmin_yr, a.published, a.published_on, a.approved_by, a.note
                            FROM geomag.annual_product a JOIN geomag.station s USING (station_id) WHERE s.code='BGY'""", eng)
    except Exception:
        return {}
    return {int(r["year"]): {"D_mean": r["d_mean"], "rate_arcmin": r["rate_arcmin_yr"], "published": bool(r["published"]),
                             "published_on": None if r["published_on"] is None else str(r["published_on"]),
                             "approved_by": r["approved_by"], "note": r["note"]} for _, r in df.iterrows()}


def _qc_text(qc: QCParams, tol: dict) -> str:
    m = {"mad": f"rolling median ± {qc.k}·MAD, window {qc.window_days} d", "trend": f"trend residual ± {qc.k}σ", "none": "none"}[qc.method]
    return f"{m}; daily spread ≤ {tol['DAILY_DELTA'] * 60:.1f}'"


def _model_rows(year: int, d_mean: float) -> list[dict]:
    mid = year + 0.5
    out = []
    for m in ("WMMHR", "WMM", "IGRF", "WMM2020"):
        info = E.MODEL_INFO[m]
        if info["start"] <= mid <= info["end"]:
            p = E.point(BGY["lat"], BGY["lon"], BGY["h_km"], mid, m)
            out.append(dict(model=m, D=p["D"], delta=p["D"] - d_mean, uD=p["uD"]))
    return out


@router.get("/product")
def product(qc: QCParams = Depends(qc_params)):
    md, obs, daily, annual, tol = processed(qc)
    if annual.empty:
        return {"annual": [], "with_history": [], "published": {}}
    hist = A.merge_official_history(annual, md.history)
    a = annual.copy()
    a["first"] = a["first"].astype(str)
    a["last"] = a["last"].astype(str)
    pub = _published(engine())
    hist = hist.copy()
    hist["source"] = hist["source"].map(lambda s: "history" if "1984" in str(s) else "measured")
    return {"annual": records(a, [c for c in ANNUAL_COLS if c in a]), "with_history": records(hist),
            "published": {str(k): v for k, v in pub.items()}, "tolerances": tol}


@router.get("/year/{year}")
def year_detail(year: int, qc: QCParams = Depends(qc_params)):
    """Everything for one year: AVG-style readings with QC, daily means, stats and model comparison."""
    md, obs, daily, annual, tol = processed(qc)
    if year not in set(annual["year"]):
        raise HTTPException(404, f"No measurements in {year}")
    r = annual[annual["year"] == year].iloc[0]
    o = obs[obs["year"] == year].copy()
    o["date"] = o["date"].dt.strftime("%Y-%m-%d")
    o["julian_day"] = pd.to_datetime(o["date"]).dt.dayofyear
    d = daily[daily["year"] == year].copy()
    trend = A.fit_trend(daily[daily["year"].between(year - 2, year)], 1, 1)
    return {
        "year": year,
        "stats": {k: (None if pd.isna(r[k]) else (float(r[k]) if not isinstance(r[k], str) else r[k]))
                  for k in ("D_mean", "D_dms", "D_dm", "D_std", "sem_arcmin", "n_days", "n_readings", "rate_prev_arcmin", "rate_fit_arcmin", "rate_3y_arcmin")},
        "readings": records(o, ["obs_id", "datetime", "date", "julian_day", "file_id", "D_d", "D_m", "D_s", "D_dd", "observer", "note",
                                "day_spread", "z", "use", "use_override", "flag_reason", "flag_reason_en"]),
        "daily": records(d, ["date", "D_dd", "n", "spread", "observer"]),
        "models": [{**m, "delta_arcmin": m["delta"] * 60} for m in _model_rows(year, float(r["D_mean"]))],
        "trend": None if trend is None else {"rate_end_arcmin": trend["rate_end"], "seasonal_amp_arcmin": trend["seasonal_amp_arcmin"][0],
                                             "rms_arcmin": trend["rms_arcmin"]},
        "published": _published(engine()).get(year),
    }


class PublishRequest(BaseModel):
    approved_by: str = Field(min_length=1, max_length=80)
    note: str | None = None
    published: bool = True


@router.post("/year/{year}/publish")
def publish(year: int, body: PublishRequest, qc: QCParams = Depends(qc_params)):
    """Freeze the annual value (with the current QC) into geomag.annual_product."""
    _, _, _, annual, _ = processed(qc)
    if year not in set(annual["year"]):
        raise HTTPException(404, f"No measurements in {year}")
    r = annual[annual["year"] == year].iloc[0]
    with engine().begin() as c:
        sid = c.execute(text("SELECT station_id FROM geomag.station WHERE code='BGY'")).scalar()
        c.execute(text("""INSERT INTO geomag.annual_product(station_id, year, d_mean, d_std, n_days, n_readings, rate_arcmin_yr,
                                                            published, published_on, approved_by, note)
                          VALUES (:s,:y,:m,:sd,:nd,:nr,:rate,:p,:on,:by,:note)
                          ON CONFLICT (station_id, year) DO UPDATE SET d_mean=EXCLUDED.d_mean, d_std=EXCLUDED.d_std,
                              n_days=EXCLUDED.n_days, n_readings=EXCLUDED.n_readings, rate_arcmin_yr=EXCLUDED.rate_arcmin_yr,
                              published=EXCLUDED.published, published_on=EXCLUDED.published_on,
                              approved_by=EXCLUDED.approved_by, note=EXCLUDED.note"""),
                  dict(s=sid, y=year, m=float(r["D_mean"]), sd=None if pd.isna(r["D_std"]) else float(r["D_std"]),
                       nd=int(r["n_days"]), nr=int(r["n_readings"]),
                       rate=None if pd.isna(r["rate_prev_arcmin"]) else float(r["rate_prev_arcmin"]),
                       p=body.published, on=dt.date.today() if body.published else None, by=body.approved_by, note=body.note))
    return {"year": year, "D_mean": float(r["D_mean"]), "published": body.published}


# --------------------------------------------------------------------------- exports
def _avg_sheet(o: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    """Amos' AVGyyyy layout: FILE | DATE | JULIAN DAY | D | M | S | DD | AVG per day | Observer | Notes | Time | used."""
    o = o.sort_values("datetime")
    dm = daily.set_index(daily["date"].dt.date)["D_dd"]
    return pd.DataFrame({
        "FILE": o["file_id"], "DATE": o["date"].dt.date, "JULIAN DAY": o["date"].dt.dayofyear,
        "D": o["D_d"], "M": o["D_m"], "S": o["D_s"], "DD": o["D_dd"].round(6),
        "AVG per day": o["date"].dt.date.map(dm).round(6),
        "Observer": o["observer"], "Notes": o["note"], "Time": o["datetime"].dt.strftime("%H:%M"),
        "Used": o["use"], "QC reason": o["flag_reason"],
        "Decision": o["use_override"].map(lambda u: "" if pd.isna(u) else ("use" if u else "exclude")) if "use_override" in o else "",
        "Decision note": o["decision_note"] if "decision_note" in o else "",
    })


@router.get("/export/meas.xlsx")
def export_meas(qc: QCParams = Depends(qc_params), from_year: int = Query(2020, ge=1900)):
    """A fresh MEAS-style workbook from the database: one AVGyyyy sheet per year + ANNUAL, DAILY, ALL_READINGS, HISTORY, QC."""
    md, obs, daily, annual, _ = processed(qc)
    sheets = {}
    a = annual.drop(columns=["first", "last"], errors="ignore")
    sheets["ANNUAL"] = a
    sheets["ANNUAL_WITH_HISTORY"] = A.merge_official_history(annual, md.history)
    for y in sorted(obs["year"].unique(), reverse=True):
        if y >= from_year:
            sheets[f"AVG{y}"] = _avg_sheet(obs[obs["year"] == y], daily[daily["year"] == y])
    sheets["DAILY"] = daily
    sheets["ALL_READINGS"] = obs.drop(columns=["resid", "flag_reason_en"], errors="ignore")
    sheets["HISTORY_1984_2019"] = md.history
    sheets["QC_FLAGGED"] = obs[~obs["use"]].drop(columns=["resid", "flag_reason_en"], errors="ignore")
    try:   # readings Amos removed from the DB + every decision, so the workbook keeps the full audit trail
        eng = engine()
        sheets["REMOVED"] = pd.read_sql("""SELECT obs_id, obs_time, d_dd, file_id, source_file, removed_at::timestamp AS removed_at, decision_note
                                           FROM geomag.observation WHERE removed_at IS NOT NULL ORDER BY obs_time""", eng)
        lg = DB.decision_log(eng, None, 100_000)
        lg["at"] = pd.to_datetime(lg["at"], utc=True).dt.tz_convert(None)
        sheets["DECISION_LOG"] = lg
    except Exception:
        pass
    data = X.to_excel(sheets, charts={"DAILY": ("decimal_year", ["D_dd"], "BGY daily mean declination"),
                                      "ANNUAL": ("year", ["D_mean"], "BGY annual mean declination")})
    fn = f"MEAS_from_DB_{dt.date.today():%Y%m%d}.xlsx"
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{fn}"'})


@router.get("/report/{year}", response_class=HTMLResponse)
def report(year: int, lang: str = Query("he", pattern="^(he|en)$"), notes: str = Query("", max_length=4000),
           qc: QCParams = Depends(qc_params)):
    md, obs, daily, annual, tol = processed(qc)
    if year not in set(annual["year"]):
        raise HTTPException(404, f"No measurements in {year}")
    r = annual[annual["year"] == year].iloc[0]
    hist = A.merge_official_history(annual, md.history)
    return RP.build(year, lang, annual, daily, obs, hist, _model_rows(year, float(r["D_mean"])), _qc_text(qc, tol), notes,
                    published=_published(engine()).get(year))
