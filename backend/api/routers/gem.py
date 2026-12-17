"""Stage 7: GEM magnetometer (GSM-19) total-field files.

Amos' rule: during a declination measurement the total field may vary by single-digit nT;
~10 nT ≈ 1' of declination is the limit. A file is checked as a whole (range) and with a moving
window (default 10 min), and the declination readings taken on the same day are matched to the
window around their time, so a reading taken during a disturbance can be rejected.

ASSUMPTION: the exact export format of the unit is not known yet; core/gem.py parses it tolerantly.
GEM time + time_offset_h = the local time used in the hut files.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
import time
import uuid

import numpy as np
import pandas as pd
from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from api.deps import engine, records
from core import gem as G
from core.meas_loader import BGY
from geomag import engine as E

router = APIRouter(prefix="/api/gem", tags=["gem"])

MAX_FILE = 20 * 1024 * 1024
MAX_PLOT = 4000
_batches: dict[str, dict] = {}
_lock = threading.Lock()


def _H(date: str | None) -> float:
    """Horizontal intensity at BGY on the date (WMMHR inside its validity, else IGRF)."""
    y = 2026.0
    if date:
        d = pd.Timestamp(date)
        y = d.year + (d.dayofyear - 0.5) / (366 if d.is_leap_year else 365)
    m = "WMMHR" if E.MODEL_INFO["WMMHR"]["start"] <= y <= E.MODEL_INFO["WMMHR"]["end"] else "IGRF"
    return float(E.point(BGY["lat"], BGY["lon"], BGY["h_km"], y, m)["H"])


def _analyse(df: pd.DataFrame, tol_nT: float, window_min: float, min_quality: float | None, date: str | None) -> dict:
    H = _H(date)
    chk = G.check_disturbance(df, tol_nT=tol_nT, H=H, min_quality=min_quality)
    d = chk["data"].reset_index(drop=True)
    if len(d) < 2:
        raise HTTPException(422, "Fewer than 2 readings left after the quality filter")
    wr = G.rolling_range(d, window_min * 60)
    d["win_range_nT"] = wr
    iv = G.disturbed_intervals(d, wr, tol_nT)
    s = chk["summary"]
    s.update({"H_nT": H, "window_min": window_min, "max_window_range_nT": float(wr.max()),
              "max_window_range_arcmin": float(G.nT_to_arcmin(wr.max(), H)),
              "window_status": G.status_code(float(wr.max()), tol_nT),
              "start_s": float(d["time_s"].iloc[0]), "end_s": float(d["time_s"].iloc[-1]),
              "has_clock": "time" in d, "n_intervals": len(iv)})
    step = max(1, len(d) // MAX_PLOT)
    plot = d.iloc[::step]
    return {"summary": s, "intervals": iv, "data": d,
            "series": {"t": plot["time_s"].round(1).tolist(), "F": plot["F_nT"].round(3).tolist(), "win": plot["win_range_nT"].round(3).tolist()}}


def _hms(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec // 3600:02d}:{(sec // 60) % 60:02d}:{sec % 60:02d}"


def _match_readings(date: str | None, d: pd.DataFrame, tol_nT: float, window_min: float, offset_h: float, station: str) -> list[dict]:
    """Declination readings of `station` on `date`, each with the GEM window range around its time."""
    if not date:
        return []
    try:
        obs = pd.read_sql(text("""SELECT o.obs_id, o.obs_time, o.d_dd, o.file_id, o.reading_no, o.use_override
                                  FROM geomag.observation o JOIN geomag.station s USING (station_id)
                                  WHERE s.code = :st AND o.obs_time::date = :d AND o.removed_at IS NULL ORDER BY o.obs_time"""),
                          engine(), params={"st": station, "d": date})
    except Exception:
        return []
    if obs.empty:
        return []
    t = d["time_s"].values; F = d["F_nT"].values
    out = []
    for _, r in obs.iterrows():
        ts = pd.Timestamp(r["obs_time"])
        sec = ts.hour * 3600 + ts.minute * 60 + ts.second - offset_h * 3600   # local -> GEM clock
        m = (t >= sec - window_min * 30) & (t <= sec + window_min * 30)
        rng = float(np.ptp(F[m])) if m.sum() > 1 else None
        out.append({"obs_id": int(r["obs_id"]), "time": ts.strftime("%H:%M:%S"), "D_dd": float(r["d_dd"]), "file_id": r["file_id"],
                    "reading": None if pd.isna(r["reading_no"]) else int(r["reading_no"]),
                    "use_override": None if pd.isna(r["use_override"]) else bool(r["use_override"]),
                    "gem_range_nT": rng, "n_gem": int(m.sum()),
                    "status": "no_gem" if rng is None else G.status_code(rng, tol_nT)})
    return out


# --------------------------------------------------------------------------- check / commit
@router.post("/check")
async def check(files: list[UploadFile] = File(...), tol_nT: float = Form(10.0), window_min: float = Form(10.0),
                min_quality: float | None = Form(None), time_offset_h: float = Form(0.0), station: str = Form("BGY")):
    if not 1 <= tol_nT <= 200 or not 0.5 <= window_min <= 240:
        raise HTTPException(422, "tol_nT must be 1–200 and window_min 0.5–240")
    out, keep = [], []
    for f in files[:30]:
        data = await f.read()
        name = re.sub(r"[^\w\-. ]", "_", f.filename or "gem.txt")
        item = {"file": name}
        if len(data) > MAX_FILE:
            out.append({**item, "error": "File too large"}); continue
        try:
            df = G.parse_gem(data, name)
            date = G.detect_date(data, name)
            a = _analyse(df, tol_nT, window_min, min_quality, date)
        except HTTPException as ex:
            out.append({**item, "error": ex.detail}); continue
        except Exception as ex:
            out.append({**item, "error": str(ex)}); continue
        item.update({"idx": len(keep), "date": date, "summary": a["summary"], "series": a["series"],
                     "intervals": [{**i, "start": _hms(i["start_s"]), "end": _hms(i["end_s"])} for i in a["intervals"]],
                     "readings": _match_readings(date, a["data"], tol_nT, window_min, time_offset_h, station)})
        keep.append({"name": name, "df": df, "date": date})
        out.append(item)
    bid = uuid.uuid4().hex
    with _lock:
        now = time.time()
        for k in [k for k, v in _batches.items() if now - v["t"] > 7200]:
            _batches.pop(k)
        _batches[bid] = {"t": now, "files": keep, "params": dict(tol_nT=tol_nT, window_min=window_min, min_quality=min_quality,
                                                                  time_offset_h=time_offset_h, station=station)}
    return {"batch_id": bid, "files": out}


class CommitFile(BaseModel):
    idx: int
    date: dt.date
    point_id: int | None = None
    instrument: str | None = Field(None, max_length=80)
    note: str | None = Field(None, max_length=500)


class CommitReq(BaseModel):
    batch_id: str
    files: list[CommitFile] = Field(min_length=1, max_length=30)


@router.post("/commit")
def commit(body: CommitReq):
    with _lock:
        b = _batches.get(body.batch_id)
    if not b:
        raise HTTPException(404, "Check expired – check the files again")
    p = b["params"]
    eng = engine()
    ids = []
    with eng.begin() as c:
        sid = c.execute(text("SELECT station_id FROM geomag.station WHERE code=:c"), {"c": p["station"]}).scalar()
        for cf in body.files:
            if not 0 <= cf.idx < len(b["files"]):
                raise HTTPException(422, f"Bad file index {cf.idx}")
            f = b["files"][cf.idx]
            a = _analyse(f["df"], p["tol_nT"], p["window_min"], p["min_quality"], cf.date.isoformat())
            s, d = a["summary"], a["data"]
            dup = c.execute(text("SELECT session_id FROM geomag.gem_session WHERE source_file=:f AND session_date=:d"),
                            {"f": f["name"], "d": cf.date}).scalar()
            if dup:
                raise HTTPException(409, f"{f['name']} for {cf.date} is already saved (session {dup})")
            gid = c.execute(text("""INSERT INTO geomag.gem_session(station_id, point_id, session_date, instrument, source_file,
                                        f_median, f_range, f_std, tol_nt, status, note)
                                    VALUES (:st,:pt,:d,:ins,:f,:med,:rng,:std,:tol,:status,:note) RETURNING session_id"""),
                            dict(st=None if cf.point_id else sid, pt=cf.point_id, d=cf.date, ins=cf.instrument, f=f["name"],
                                 med=s["F_median"], rng=s["F_range"], std=s["F_std"], tol=p["tol_nT"],
                                 status=s["window_status"], note=cf.note)).scalar()
            rows = [dict(g=gid, s=i + 1, t=dt.timedelta(seconds=float(r.time_s)), f=float(r.F_nT),
                         q=None if "sq" not in d or pd.isna(r.sq) else int(r.sq)) for i, r in enumerate(d.itertuples())]
            c.execute(text("INSERT INTO geomag.gem_reading(session_id, seq, t, f_nt, sq) VALUES (:g,:s,:t,:f,:q)"), rows)
            ids.append(gid)
    return {"session_ids": ids, "params": p}


# --------------------------------------------------------------------------- saved sessions
@router.get("/sessions")
def sessions():
    try:
        df = pd.read_sql("""SELECT g.session_id, g.session_date, coalesce(s.code, 'P' || g.point_id) AS site, g.point_id, fp.name AS point_name,
                                   g.instrument, g.source_file, g.f_median, g.f_range, g.f_std, g.tol_nt, g.status, g.note,
                                   (SELECT count(*) FROM geomag.gem_reading r WHERE r.session_id = g.session_id) AS n
                            FROM geomag.gem_session g LEFT JOIN geomag.station s USING (station_id)
                            LEFT JOIN geomag.field_point fp ON fp.point_id = g.point_id
                            ORDER BY g.session_date DESC, g.session_id DESC""", engine())
    except Exception as ex:
        raise HTTPException(503, f"Database unavailable: {ex}")
    df["session_date"] = df["session_date"].astype(str)
    return records(df)


@router.get("/days")
def days():
    """One row per day: worst status of the day's GEM sessions (for the annual QC)."""
    s = pd.DataFrame(sessions())
    if s.empty:
        return []
    rank = {"ok": 0, "marginal": 1, "disturbed": 2}
    s["r"] = s["status"].map(rank).fillna(0)
    g = s.groupby("session_date").agg(status_r=("r", "max"), f_range=("f_range", "max"), sessions=("session_id", "count")).reset_index()
    inv = {v: k for k, v in rank.items()}
    g["status"] = g["status_r"].map(inv)
    return records(g.drop(columns="status_r"))


def _load_session(sid: int):
    eng = engine()
    with eng.connect() as c:
        row = c.execute(text("""SELECT g.*, s.code FROM geomag.gem_session g LEFT JOIN geomag.station s USING (station_id)
                                WHERE session_id=:i"""), {"i": sid}).mappings().first()
    if not row:
        raise HTTPException(404, "No such session")
    rd = pd.read_sql(text("SELECT seq, extract(epoch FROM t) AS time_s, f_nt AS \"F_nT\", sq FROM geomag.gem_reading WHERE session_id=:i ORDER BY seq"),
                     eng, params={"i": sid})
    if rd["sq"].isna().all():
        rd = rd.drop(columns="sq")
    rd["time_s"] = rd["time_s"].astype(float)
    rd["time"] = pd.to_timedelta(rd["time_s"], unit="s")
    return dict(row), rd


@router.get("/sessions/{sid}")
def session_detail(sid: int, window_min: float = Query(10, ge=0.5, le=240), time_offset_h: float = Query(0, ge=-12, le=12)):
    row, rd = _load_session(sid)
    date = str(row["session_date"]) if row["session_date"] else None
    tol = float(row["tol_nt"] or 10)
    a = _analyse(rd, tol, window_min, None, date)
    return {"session": {k: (str(v) if isinstance(v, (dt.date, dt.datetime)) else v) for k, v in row.items()},
            "summary": a["summary"], "series": a["series"],
            "intervals": [{**i, "start": _hms(i["start_s"]), "end": _hms(i["end_s"])} for i in a["intervals"]],
            "readings": _match_readings(date, a["data"], tol, window_min, time_offset_h, row["code"] or "BGY")}


@router.delete("/sessions/{sid}")
def delete_session(sid: int):
    with engine().begin() as c:
        n = c.execute(text("DELETE FROM geomag.gem_session WHERE session_id=:i"), {"i": sid}).rowcount
    if not n:
        raise HTTPException(404, "No such session")
    return {"deleted": sid}


@router.get("/sessions/{sid}/export")
def session_export(sid: int):
    row, rd = _load_session(sid)
    rd["time"] = rd["time_s"].map(_hms)
    from core import export as X
    data = X.to_excel({"GEM": rd, "SESSION": pd.DataFrame([{k: str(v) for k, v in row.items()}])}, rtl=False)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename=gem_session_{sid}.xlsx"})


@router.get("/sample")
def sample(disturbed: bool = False):
    """Synthetic GSM-19 style file, to try the screen before a real file exists."""
    body = G.sample_file(disturbed=disturbed, n=1080, start_h=7.5).replace("/Gem Systems GSM-19 demo file (synthetic)",
                                                     f"/Gem Systems GSM-19 demo file (synthetic) {dt.date.today().isoformat()}")
    return Response(body, media_type="text/plain",
                    headers={"Content-Disposition": f"attachment; filename=gem_demo{'_disturbed' if disturbed else ''}.txt"})


# --------------------------------------------------------------------------- 5-point site check
class SiteReading(BaseModel):
    values: list[float | None] = Field(default_factory=list, max_length=20)
    t: str | None = None


class SiteCheckReq(BaseModel):
    readings: dict[str, SiteReading]
    distance_m: float = Field(5.0, gt=0, le=200)
    tol_nT: float = Field(10.0, gt=0, le=1000)
    date: dt.date | None = None
    site: str | None = Field(None, max_length=120)
    point_id: int | None = None
    station: str | None = Field(None, max_length=20)
    itm_e: float | None = None
    itm_n: float | None = None
    operator: str | None = Field(None, max_length=80)
    instrument: str | None = Field(None, max_length=80)
    note: str | None = Field(None, max_length=1000)


def _site_eval(body: SiteCheckReq) -> dict:
    from core import sitecheck as SC
    bad = set(body.readings) - set(SC.POSITIONS)
    if bad:
        raise HTTPException(422, f"Unknown positions: {sorted(bad)}")
    try:
        r = SC.evaluate({k: v.model_dump() for k, v in body.readings.items()}, body.distance_m, body.tol_nT,
                        _H(body.date.isoformat() if body.date else None))
    except ValueError as ex:
        raise HTTPException(422, f"Bad time value: {ex}")
    return r


@router.post("/sitecheck/evaluate")
def sitecheck_evaluate(body: SiteCheckReq):
    """Evaluate without saving (the wizard calls this after every reading)."""
    return _site_eval(body)


@router.post("/sitecheck")
def sitecheck_save(body: SiteCheckReq, request: Request):
    import json
    r = _site_eval(body)
    if not r["complete"]:
        raise HTTPException(422, f"Missing readings: {', '.join(r['missing'])}")
    times = [p["t"] for p in r["points"].values() if p.get("t") is not None]
    check_time = dt.datetime.fromtimestamp(min(times), dt.timezone.utc) if times else None
    try:
        with engine().begin() as c:
            sid = c.execute(text("SELECT station_id FROM geomag.station WHERE code=:c"), {"c": body.station}).scalar() if body.station else None
            cid = c.execute(text("""INSERT INTO geomag.site_check(check_time, site, station_id, point_id, itm_e, itm_n, distance_m, tol_nt, operator,
                                        instrument, status, max_df_nt, gradient_nt_m, drift_nt, readings, result, note, client)
                                    VALUES (:t,:site,:st,:pt,:e,:n,:d,:tol,:op,:ins,:status,:mx,:g,:dr,CAST(:rd AS jsonb),CAST(:res AS jsonb),:note,:cl)
                                    RETURNING check_id"""),
                            dict(t=check_time, site=body.site, st=sid, pt=body.point_id, e=body.itm_e, n=body.itm_n, d=body.distance_m, tol=body.tol_nT,
                                 op=body.operator, ins=body.instrument, status=r["status"], mx=r["max_dF_nT"], g=r["gradient_nT_m"]["total"],
                                 dr=r["drift_total_nT"], rd=json.dumps({k: v.model_dump() for k, v in body.readings.items()}),
                                 res=json.dumps({k: r[k] for k in ("rows", "gradient_nT_m", "range_nT", "dD_arcmin_max", "unstable", "worst")}, default=float),
                                 note=body.note, cl=request.client.host if request.client else None)).scalar()
    except HTTPException:
        raise
    except Exception as ex:
        raise HTTPException(503, f"Database unavailable: {ex}")
    return {"check_id": cid, **r}


@router.get("/sitecheck")
def sitecheck_list():
    try:
        df = pd.read_sql("""SELECT k.check_id, k.created_at, k.check_time, coalesce(k.site, s.code, fp.name) AS site, k.point_id, k.itm_e, k.itm_n,
                                   k.distance_m, k.tol_nt, k.operator, k.instrument, k.status, k.max_df_nt, k.gradient_nt_m, k.drift_nt, k.note
                            FROM geomag.site_check k LEFT JOIN geomag.station s USING (station_id)
                            LEFT JOIN geomag.field_point fp ON fp.point_id = k.point_id
                            ORDER BY k.check_id DESC LIMIT 500""", engine())
    except Exception as ex:
        raise HTTPException(503, f"Database unavailable: {ex}")
    for col in ("created_at", "check_time"):
        df[col] = df[col].astype(str).replace({"NaT": None, "None": None})
    return records(df)


@router.get("/sitecheck/{cid}")
def sitecheck_get(cid: int):
    with engine().connect() as c:
        row = c.execute(text("SELECT * FROM geomag.site_check WHERE check_id=:i"), {"i": cid}).mappings().first()
    if not row:
        raise HTTPException(404, "Not found")
    out = dict(row)
    for k in ("created_at", "check_time"):
        out[k] = out[k].isoformat() if out[k] else None
    return out


@router.delete("/sitecheck/{cid}")
def sitecheck_delete(cid: int):
    with engine().begin() as c:
        n = c.execute(text("DELETE FROM geomag.site_check WHERE check_id=:i"), {"i": cid}).rowcount
    if not n:
        raise HTTPException(404, "Not found")
    return {"deleted": cid}
