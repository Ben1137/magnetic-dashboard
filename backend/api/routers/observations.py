"""Manual observation entry and per-reading include/exclude decisions."""
from __future__ import annotations

import datetime as dt

import pandas as pd
from fastapi import APIRouter, HTTPException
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


class UseOverride(BaseModel):
    use: bool | None = Field(description="true = always use, false = always exclude, null = automatic (QC)")


@router.patch("/{obs_id}")
def set_use(obs_id: int, body: UseOverride):
    with engine().connect() as c:
        if not c.execute(text("SELECT 1 FROM geomag.observation WHERE obs_id=:i"), {"i": obs_id}).first():
            raise HTTPException(404, "Observation not found")
    DB.set_use_override(engine(), obs_id, body.use)
    return {"obs_id": obs_id, "use_override": body.use}


@router.delete("/{obs_id}")
def delete(obs_id: int):
    """Only manual entries can be deleted (imported data stays; exclude it instead)."""
    with engine().begin() as c:
        src = c.execute(text("SELECT source_file FROM geomag.observation WHERE obs_id=:i"), {"i": obs_id}).scalar()
        if src is None:
            raise HTTPException(404, "Observation not found")
        if src != "manual entry":
            raise HTTPException(409, "Only manual entries can be deleted; exclude imported readings instead")
        c.execute(text("DELETE FROM geomag.observation WHERE obs_id=:i"), {"i": obs_id})
    return {"deleted": obs_id}
