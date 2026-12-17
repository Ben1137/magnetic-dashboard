"""Raw hut files (bgyDDMMYY.inN.xlsx): check, store, folder sync, stored-file list.

Flow in the UI: upload files (or scan the configured raw folder) -> the server parses and checks them
and keeps the batch in memory -> Amos reviews warnings, fixes a date if needed, picks files -> commit.
"""
from __future__ import annotations

import datetime as dt
import io
import os
import threading
import time
import uuid
from urllib.parse import quote

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import text

from api.deps import QCParams, engine, processed, qc_params
from core import config as CFG
from core import db as DB
from core import raw_import as R
from core import sync as SY
from geomag import engine as E

router = APIRouter(prefix="/api/raw", tags=["raw files"])

MAX_UPLOAD = 50 * 1024 * 1024
BATCH_TTL = 2 * 3600
_batches: dict[str, dict] = {}
_lock = threading.Lock()


def _existing_obs():
    try:
        return DB.read_observations(engine())
    except Exception:
        return None


def _put_batch(parsed: pd.DataFrame, files: dict[str, bytes], source: str) -> str:
    bid = uuid.uuid4().hex
    with _lock:
        now = time.time()
        for k in [k for k, v in _batches.items() if now - v["t"] > BATCH_TTL]:
            _batches.pop(k)
        _batches[bid] = {"t": now, "parsed": parsed, "files": files, "source": source}
    return bid


def _get_batch(bid: str) -> dict:
    with _lock:
        b = _batches.get(bid)
    if not b:
        raise HTTPException(404, "Batch expired or unknown – check the files again")
    return b


def _n(v):
    """NaN / NaT -> None for JSON."""
    try:
        return None if v is None or pd.isna(v) else v
    except (TypeError, ValueError):
        return v


def _t(v):
    return v.strftime("%H:%M:%S") if isinstance(v, dt.time) else None


def _rows(df: pd.DataFrame) -> list[dict]:
    out = []
    for i, r in df.iterrows():
        err = r.get("error") if isinstance(r.get("error"), str) else None
        d = r.get("date")
        ok = err is None and d is not None and not pd.isna(d)
        out.append({
            "idx": int(i), "file": r.get("file"), "folder": _n(r.get("folder")) or "", "file_id": _n(r.get("file_id")),
            "reading": None if pd.isna(r.get("reading")) else int(r["reading"]),
            "date": d.isoformat() if ok else None, "date_source": _n(r.get("date_source")),
            "t_first": _t(r.get("t_first")), "t_last": _t(r.get("t_last")),
            "D_dd": None if err else float(r["D_dd"]), "D_dms": None if err else E.fmt_dms(float(r["D_dd"]), 1),
            "dev_arcmin": float(r["dev_arcmin"]) if ok and pd.notna(r.get("dev_arcmin")) else None,
            "use": bool(r.get("use")) if ok else False,
            "status": _n(r.get("status")), "warnings": list(r.get("warnings") or []),
            "blocking": bool(r.get("blocking")), "error": err,
            "readings": None if err else {k: float(r[k]) for k in ("mark_1", "mark_2", "mag_1", "mag_2", "mag_3", "mag_4", "C_mark_azimuth")},
        })
    return out


def _daily(df: pd.DataFrame) -> list[dict]:
    ok = df[df["date"].notna()] if "date" in df else df.iloc[0:0]
    if ok.empty:
        return []
    g = R.daily_summary(ok)
    return [{"date": r["date"].isoformat(), "n_files": int(r["n_files"]),
             "n_used": None if pd.isna(r["n_used"]) else int(r["n_used"]),
             "D_mean": None if pd.isna(r["D_mean"]) else float(r["D_mean"]), "D_dms": r["D_dms"],
             "spread_arcmin": None if pd.isna(r["spread_arcmin"]) else float(r["spread_arcmin"])} for _, r in g.iterrows()]


def _checked(parsed: pd.DataFrame) -> pd.DataFrame:
    if parsed.empty:
        return parsed
    return R.assign_dates(parsed, _existing_obs())


def _response(bid: str, df: pd.DataFrame, source: str, extra: dict | None = None):
    return {"batch_id": bid, "source": source, "files": _rows(df), "daily": _daily(df), **(extra or {})}


# --------------------------------------------------------------------------- check
@router.post("/check")
async def check_upload(files: list[UploadFile] = File(...)):
    """Parse and check uploaded .in files (or a .zip of Amos' year/date folders). Nothing is saved."""
    items, total = [], 0
    for f in files:
        data = await f.read()
        total += len(data)
        if total > MAX_UPLOAD:
            raise HTTPException(413, "Upload too large (max 50 MB)")
        items.append((os.path.basename(f.filename or "file.xlsx"), data))
    parsed = R.read_uploads(items)
    if parsed.empty:
        raise HTTPException(422, "No bgyDDMMYY.inN.xlsx files found in the upload")
    filebytes = {}
    for name, data in items:
        if name.lower().endswith(".zip"):
            import zipfile
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for zi in z.infolist():
                    if not zi.is_dir():
                        filebytes[os.path.basename(zi.filename)] = z.read(zi)
        else:
            filebytes[name] = data
    bid = _put_batch(parsed, filebytes, "upload")
    return _response(bid, _checked(parsed), "upload")


@router.post("/scan-folder")
def scan_folder():
    """Like the .bat sync, but only checks: lists the files in the raw folder that are not in the DB yet."""
    folder = CFG.raw_folder()
    if not folder or not os.path.isdir(folder):
        raise HTTPException(422, f"raw_folder is not set or not found: {folder!r} (config.ini [app] raw_folder)")
    with engine().connect() as c:
        done = {(r[0], r[1] or "") for r in c.execute(text("SELECT file_name, folder FROM geomag.raw_set"))}
    all_files = SY.scan(folder)
    rows, filebytes = [], {}
    for p in all_files:
        rel = os.path.relpath(os.path.dirname(p), folder)
        if (os.path.basename(p), rel) in done:
            continue
        data = open(p, "rb").read()
        filebytes[os.path.basename(p)] = data
        try:
            r = R.parse_raw_file(data, p, rel)
            r["folder"] = rel
        except Exception as ex:
            r = dict(file=os.path.basename(p), folder=rel, error=str(ex))
        rows.append(r)
    parsed = pd.DataFrame(rows)
    bid = _put_batch(parsed, filebytes, "folder")
    df = _checked(parsed) if not parsed.empty else parsed
    return _response(bid, df, "folder", {"folder": folder, "files_in_folder": len(all_files)})


# --------------------------------------------------------------------------- commit
class CommitRequest(BaseModel):
    batch_id: str
    include: list[int]
    date_override: dict[int, dt.date] = {}
    observer: str | None = None


@router.post("/commit")
def commit(req: CommitRequest):
    """Store the chosen files: one observation per set (with exclusion flag) + the raw set and original file."""
    b = _get_batch(req.batch_id)
    df = _checked(b["parsed"])
    for i, d in req.date_override.items():
        if i in df.index:
            df.at[i, "date"] = d
            df.at[i, "date_source"] = "manual"
    # recompute the day-median rule after date fixes
    ok = df["date"].notna()
    df["day_median"] = df[ok].groupby("date")["D_dd"].transform("median")
    df["dev_arcmin"] = (df["D_dd"] - df["day_median"]) * 60
    df["use"] = ok & (df["dev_arcmin"].abs() <= 1.5)
    sel = df.loc[[i for i in req.include if i in df.index]]
    sel = sel[sel["date"].notna()]
    if "error" in sel:
        sel = sel[~sel["error"].apply(lambda e: isinstance(e, str))]
    if sel.empty:
        raise HTTPException(422, "Nothing to save (no selected file with a date)")
    n = DB.insert_raw_sets(engine(), sel, b["files"], req.observer or None)
    with _lock:
        _batches.pop(req.batch_id, None)
    return {"saved_files": int(len(sel)), "new_readings": int(n)}


# --------------------------------------------------------------------------- folder sync (same as the .bat)
@router.post("/sync")
def sync():
    folder = CFG.raw_folder()
    if not folder or not os.path.isdir(folder):
        raise HTTPException(422, f"raw_folder is not set or not found: {folder!r} (config.ini [app] raw_folder)")
    log: list[str] = []
    res = SY.sync_folder(engine(), folder, log=log.append)
    return {**res, "log": log}


# --------------------------------------------------------------------------- stored files
@router.get("/stored")
def stored(limit: int = 500, qc: QCParams = Depends(qc_params)):
    """Stored raw files with the decision on the reading each one produced:
    in_mean (after QC + manual decision), use_override (manual decision) and removed."""
    q = """SELECT r.raw_id, r.obs_id, r.file_name, r.folder, r.file_id, r.set_date, r.date_source, r.t_first, r.t_last, r.d_dd,
                  r.d_independent, r.warnings, r.imported_at, r.file_bytes IS NOT NULL AS has_file,
                  o.use_override, o.removed_at IS NOT NULL AS removed, o.decision_note
           FROM geomag.raw_set r LEFT JOIN geomag.observation o USING (obs_id)
           ORDER BY r.set_date DESC NULLS LAST, r.file_id LIMIT :n"""
    df = pd.read_sql(text(q), engine(), params={"n": int(min(limit, 5000))})
    try:
        _, obs, *_ = processed(qc)
        used = dict(zip(obs["obs_id"], obs["use"]))
        why = dict(zip(obs["obs_id"], obs["flag_reason"]))
        why_en = dict(zip(obs["obs_id"], obs["flag_reason_en"]))
    except Exception:
        used, why, why_en = {}, {}, {}
    out = []
    for _, r in df.iterrows():
        out.append({"raw_id": int(r["raw_id"]), "obs_id": None if pd.isna(r["obs_id"]) else int(r["obs_id"]),
                    "file_name": r["file_name"], "folder": _n(r["folder"]), "file_id": _n(r["file_id"]),
                    "set_date": r["set_date"].isoformat() if r["set_date"] is not None and not pd.isna(r["set_date"]) else None,
                    "date_source": _n(r["date_source"]), "t_first": _t(r["t_first"]), "D_dd": _n(float(r["d_dd"])),
                    "warnings": _n(r["warnings"]) or "", "imported_at": str(r["imported_at"])[:19], "has_file": bool(r["has_file"]),
                    "use_override": None if pd.isna(r["use_override"]) else bool(r["use_override"]),
                    "removed": bool(r["removed"]) if pd.notna(r["removed"]) else False,
                    "decision_note": _n(r["decision_note"]),
                    "in_mean": None if pd.isna(r["obs_id"]) or int(r["obs_id"]) not in used else bool(used[int(r["obs_id"])]),
                    "flag_reason": why.get(int(r["obs_id"]), "") if pd.notna(r["obs_id"]) else "",
                    "flag_reason_en": why_en.get(int(r["obs_id"]), "") if pd.notna(r["obs_id"]) else ""})
    return out


@router.get("/stored/{raw_id}/file")
def stored_file(raw_id: int):
    with engine().connect() as c:
        row = c.execute(text("SELECT file_name, file_bytes FROM geomag.raw_set WHERE raw_id=:i"), {"i": raw_id}).first()
    if not row or row[1] is None:
        raise HTTPException(404, "File not stored")
    return Response(bytes(row[1]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(row[0])}"})
