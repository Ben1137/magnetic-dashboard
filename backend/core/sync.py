"""Folder sync: import every new raw .in file from Amos' measurement folders into the database.
Folder layout: <raw_folder>\\<year>\\<seq>_<DDMM>\\bgyDDMMYY.inN.xlsx   (any depth works).
Files already stored (same name+folder in raw_set) are skipped; a file whose reading duplicates
another or whose name does not match its folder is still stored, with the warning, and is NOT
added as a new observation until Amos confirms it in the dashboard."""
from __future__ import annotations

import os

import pandas as pd
from sqlalchemy import text

from core import db as DB
from core import raw_import as R


def scan(folder: str):
    out = []
    for dp, _, fs in os.walk(folder):
        for f in fs:
            if f.lower().endswith((".xlsx", ".xlsm")) and not f.startswith("~$") and R.NAME_RE.search(f):
                out.append(os.path.join(dp, f))
    return sorted(out)


def sync_folder(eng, folder: str, observer=None, log=print) -> dict:
    files = scan(folder)
    with eng.connect() as c:
        done = {(r[0], r[1] or "") for r in c.execute(text("SELECT file_name, folder FROM geomag.raw_set"))}
    todo = []
    for p in files:
        rel = os.path.relpath(os.path.dirname(p), folder)
        if (os.path.basename(p), rel) not in done:
            todo.append((p, rel))
    if not todo:
        log(f"{len(files)} files in folder, nothing new")
        return dict(files=len(files), new_files=0, new_readings=0, held=0)
    rows = []
    for p, rel in todo:
        try:
            r = R.parse_raw_file(open(p, "rb").read(), p, rel)
            r["folder"] = rel
            rows.append(r)
        except Exception as ex:
            log(f"  ! {p}: {ex}")
    raw = R.assign_dates(pd.DataFrame(rows), DB.read_observations(eng))
    blocking = ("לא תואם לתיקייה", "קריאות זהות", "קיים ב-MEAS בשם", "לא ניתן לקבוע תאריך")
    held = raw["warnings_text"].fillna("").apply(lambda w: any(b in w for b in blocking)) | raw["status"].astype(str).str.startswith("קיים ב-MEAS בשם")
    filebytes = {r["file"]: open(p, "rb").read() for (p, _), (_, r) in zip(todo, raw.iterrows())}
    n = DB.insert_raw_sets(eng, raw[~held], filebytes, observer)
    for _, r in raw.iterrows():
        tag = "HOLD" if held.loc[_] else "ok  "
        log(f"  {tag} {r['folder']}\\{r['file']}  {r['D_dd']:.5f}  {r['warnings_text']}")
    return dict(files=len(files), new_files=int((~held).sum()), new_readings=n, held=int(held.sum()), held_files=raw[held]["file"].tolist())
