"""Manual observation entry and per-reading include/exclude decisions."""
from __future__ import annotations

import datetime as dt

import pandas as pd
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from api.deps import engine
from core import db as DB
from core.meas_loader import _row_obs
from geomag import engine as E

router = APIRouter(prefix="/api/observations", tags=["observations"])


class NewObservation(BaseModel):
    date: dt.date
    time: dt.time = dt.time(0, 0)
    D: str = Field(description="decimal degrees or D M S, e.g. 4.6745 or 4 40 28.2")
    observer: str | None = None
    file_id: str | None = None
    reading: int | None = Field(None, ge=1, le=20)
    note: str | None = None
    station: str = "BGY"


@router.post("")
def add(o: NewObservation):
    try:
        dd = E.parse_angle(o.D)
    except ValueError:
        raise HTTPException(422, f"Cannot read the angle {o.D!r}")
    if not 0 < dd < 15:
        raise HTTPException(422, f"Declination {dd:.4f}° is outside the plausible range for Israel (0–15°)")
    ts = pd.Timestamp(dt.datetime.combine(o.date, o.time))
    row = _row_obs(o.station, ts, dd, observer=(o.observer or None), file_id=(o.file_id or "").strip().lower() or None,
                   reading=o.reading, note=o.note or None, src_file="manual entry", sheet="dashboard", row=0)
    n = DB.upsert_observations(engine(), pd.DataFrame([row]), "manual entry")
    if n == 0:
        raise HTTPException(409, "This reading already exists")
    return {"inserted": n, "D_dd": dd, "D_dms": E.fmt_dms(dd)}


def _s(v):
    """NaN/None -> None (pandas reads NULL text as NaN)."""
    return None if v is None or (isinstance(v, float) and v != v) else v


def _client(request: Request) -> str | None:
    return request.client.host if request.client else None


class UseOverride(BaseModel):
    use: bool | None = Field(description="true = always use, false = always exclude, null = automatic (QC)")
    reason: str | None = Field(None, max_length=500)


@router.patch("/{obs_id}")
def set_use(obs_id: int, body: UseOverride, request: Request):
    if not DB.set_use_override(engine(), obs_id, body.use, body.reason, _client(request)):
        raise HTTPException(404, "Observation not found")
    return {"obs_id": obs_id, "use_override": body.use}


class BulkDecision(BaseModel):
    obs_ids: list[int] = Field(min_length=1, max_length=2000)
    action: str = Field(pattern="^(auto|use|exclude|remove|restore)$",
                        description="auto/use/exclude = use decision; remove = take out of the DB (restorable); restore = bring back")
    reason: str | None = Field(None, max_length=500)


@router.post("/decide")
def decide(body: BulkDecision, request: Request):
    """One decision for several readings (e.g. every file of a storm day, or a file chosen in Stored files)."""
    if body.action in ("remove", "restore"):
        n = DB.set_removed(engine(), body.obs_ids, body.action == "remove", body.reason, _client(request))
    else:
        use = {"auto": None, "use": True, "exclude": False}[body.action]
        n = DB.set_use_many(engine(), body.obs_ids, use, body.reason, _client(request))
    return {"changed": n, "action": body.action}


@router.get("/removed")
def removed():
    """Readings removed from the database (hidden from all calculations) – they can be restored."""
    df = pd.read_sql(text("""SELECT o.obs_id, o.obs_time, o.d_dd, o.file_id, o.source_file, o.removed_at, o.decision_note
                             FROM geomag.observation o WHERE o.removed_at IS NOT NULL ORDER BY o.removed_at DESC"""), engine())
    return [{"obs_id": int(r.obs_id), "datetime": pd.Timestamp(r.obs_time).strftime("%Y-%m-%dT%H:%M:%S"), "D_dd": float(r.d_dd),
             "D_dms": E.fmt_dms(float(r.d_dd), 1), "file_id": _s(r.file_id) or "", "source_file": _s(r.source_file),
             "removed_at": str(r.removed_at)[:19], "reason": _s(r.decision_note)} for r in df.itertuples()]


@router.get("/log")
def log(obs_id: int | None = None, limit: int = 200):
    """Decision log: every include / exclude / remove / restore, and changes taken over from a re-imported MEAS."""
    df = DB.decision_log(engine(), obs_id, min(int(limit), 2000))
    return [{"log_id": int(r.log_id), "obs_id": None if pd.isna(r.obs_id) else int(r.obs_id), "action": r.action,
             "old": _s(r.old_value), "new": _s(r.new_value), "reason": _s(r.reason), "client": _s(r.client), "at": str(r.at)[:19],
             "file_id": _s(r.file_id), "date": None if r.obs_date is None or pd.isna(r.obs_date) else str(r.obs_date),
             "D_dd": None if pd.isna(r.d_dd) else float(r.d_dd)} for r in df.itertuples()]


@router.delete("/{obs_id}")
def delete(obs_id: int):
    """Only manual entries can be deleted for good; imported readings are removed with /decide (action=remove),
    which hides them everywhere but keeps them restorable."""
    with engine().begin() as c:
        src = c.execute(text("SELECT source_file FROM geomag.observation WHERE obs_id=:i"), {"i": obs_id}).scalar()
        if src is None:
            raise HTTPException(404, "Observation not found")
        if src != "manual entry":
            raise HTTPException(409, "Only manual entries can be deleted; exclude imported readings instead")
        c.execute(text("DELETE FROM geomag.observation WHERE obs_id=:i"), {"i": obs_id})
    return {"deleted": obs_id}
