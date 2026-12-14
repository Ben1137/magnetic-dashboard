"""
Import Amos' raw BGY measurement files  (bgyDDMMYY.inN.xlsx, one file per set, 3 sets per day).

File layout (sheet 1 'גיליון1', confirmed on 6 files from 10/11/2026 and 30/11/2026):
  A3:A6  time of each magnet reading
  D/C/B rows 3-6   magnet readings 1st..4th   (deg / min / sec)   -> 'קריאה'
  H/G/F rows 3,5   azimuth-mark readings 1st, 2nd (deg / min / sec) -> 'מטרה'
  M4/L4/K4         C = true azimuth of the mark ('A2 אמיתי', 118°13'58")
Sheet 2 holds Amos' formulas; result cell 'C-(A-B)' = declination.

Amos' formula (reproduced exactly):
  A  = mean(mark readings) mod 10         B = mean(4 magnet readings) mod 10
  AB = A-B  (or 10+A-B if A<B)           Cm = C mod 10
  D  = Cm-AB (or 10+Cm-AB if Cm<AB)
The mod-10 trick removes the 180° face changes; valid while D is between 0° and 10°.
We also compute D independently (circular means) and report any disagreement.

The file contains only times, not the date -> the date comes from the file / folder
name, and we run consistency checks to catch a wrong name (see check_batch).
"""
from __future__ import annotations

import datetime as dt
import io
import os
import re
import zipfile

import numpy as np
import pandas as pd

NAME_RE = re.compile(r"(?P<pfx>[a-z]{3})(?P<a>\d{2})(?P<b>\d{2})(?P<c>\d{2})\.?in(?P<n>\d+)", re.I)

# Every check result is a coded, bilingual message: {"code", "he", "en"}.
# `warnings_text` (stored in the DB, printed in logs) is the Hebrew text joined by " | ".
BLOCKING = {"folder_mismatch", "identical", "renamed_twin", "no_date", "error"}   # sync holds these files


def W(code: str, he: str, en: str) -> dict:
    return {"code": code, "he": he, "en": en}


FOLDER_RE = re.compile(r"(?:^|[/\\])(?P<seq>\d{2})_(?P<x>\d{2})_?(?P<y>\d{2})(?:[/\\]|$)")


def _dms(d, m, s):
    if d is None:
        return None
    return float(d) + float(m or 0) / 60 + float(s or 0) / 3600


def _circmean_mod(vals, period):
    a = np.asarray(vals, float) * 2 * np.pi / period
    return (np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) / 360 * period) % period


def amos_formula(mark, magnet, C):
    A = np.mean(mark) % 10
    B = np.mean(magnet) % 10
    AB = A - B if A - B > 0 else 10 + A - B
    Cm = C % 10
    return Cm - AB if Cm - AB > 0 else 10 + Cm - AB


def independent(mark, magnet, C):
    """Circular means with 180° period (face left / face right), no mod-10 assumption.
    The magnet reading is taken perpendicular to its axis, so D is defined modulo 90°."""
    A = _circmean_mod(mark, 180.0)
    B = _circmean_mod(magnet, 180.0)
    D = (C - (A - B)) % 90.0
    return D if D < 45 else D - 90


def parse_raw_file(data: bytes, filename: str, folder: str = "") -> dict:
    import openpyxl
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    ws = wb.worksheets[0]
    v = lambda c: ws[c].value
    magnet = [_dms(v(f"D{r}"), v(f"C{r}"), v(f"B{r}")) for r in range(3, 7)]
    mark = [_dms(v(f"H{r}"), v(f"G{r}"), v(f"F{r}")) for r in (3, 5)]
    times = [v(f"A{r}") for r in range(3, 7)]
    C = _dms(v("M4"), v("L4"), v("K4"))
    if None in magnet or None in mark or C is None:
        raise ValueError("מבנה קובץ לא מוכר (חסרות קריאות בגיליון 1)")
    D = amos_formula(mark, magnet, C)
    D_ind = independent(mark, magnet, C)
    cached = None
    if len(wb.worksheets) > 1:
        w2 = wb.worksheets[1]
        g3, g4 = w2["G3"].value, w2["G4"].value
        if isinstance(g3, (int, float)) and isinstance(g4, (int, float)):
            cached = (w2["G5"].value if g4 - g3 > 0 else w2["G6"].value)
    # face consistency: readings 1&4 and 2&3 should agree; 1 vs 2 differ by ~180
    face_diff = [abs(((magnet[0] - magnet[3]) + 90) % 180 - 90) * 60, abs(((magnet[1] - magnet[2]) + 90) % 180 - 90) * 60]
    tl = [t for t in times if isinstance(t, dt.time)]
    m = NAME_RE.search(os.path.basename(filename))
    return dict(
        file=os.path.basename(filename), folder=folder,
        file_id=(f"{m['pfx'].lower()}{m['a']}{m['b']}{m['c']}in{m['n']}" if m else os.path.splitext(os.path.basename(filename))[0]),
        reading=int(m["n"]) if m else None, name_parts=(m["a"], m["b"], m["c"]) if m else None,
        D_dd=D, D_independent=D_ind, D_excel_cached=cached, C_mark_azimuth=C,
        A_mark_mean=float(np.mean(mark)), B_magnet_mean=float(np.mean(magnet)),
        mark_1=mark[0], mark_2=mark[1], mag_1=magnet[0], mag_2=magnet[1], mag_3=magnet[2], mag_4=magnet[3],
        face_pair_diff_arcmin=max(face_diff),
        t_first=min(tl) if tl else None, t_last=max(tl) if tl else None,
        mark_pair_diff_arcmin=abs(((mark[0] - mark[1]) + 90) % 180 - 90) * 60,
    )


def _date_candidates(parts):
    a, b, c = parts
    out = []
    for d_, m_, y_, fmt in ((a, b, c, "DDMMYY"), (c, b, a, "YYMMDD")):
        try:
            out.append((dt.date(2000 + int(y_), int(m_), int(d_)), fmt))
        except ValueError:
            pass
    return out


def _folder_date(folder: str, year_hint: int | None):
    """Amos' folders: '<seq>_<DDMM>' (e.g. 03_1202) or '<seq>_<DD>_<MM>' (12_30_11), under a year folder."""
    if not folder:
        return None
    yr = re.search(r"(20\d{2})", folder)
    year = int(yr.group(1)) if yr else year_hint
    m = re.search(r"(\d{2})_(\d{2})_?(\d{2})(?!.*\d{2}_\d{2})", folder.replace("\\", "/"))
    if not m or not year:
        return None
    try:
        return dt.date(year, int(m.group(3)), int(m.group(2)))
    except ValueError:
        return None


def read_uploads(files: list[tuple[str, bytes]]) -> pd.DataFrame:
    """files: (name, bytes); a .zip of Amos' year/date folders is expanded."""
    rows = []
    for name, data in files:
        if name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for zi in z.infolist():
                    if zi.is_dir() or not zi.filename.lower().endswith((".xlsx", ".xls", ".xlsm")) or "/~$" in zi.filename:
                        continue
                    if not NAME_RE.search(os.path.basename(zi.filename)):
                        continue
                    try:
                        rows.append(parse_raw_file(z.read(zi), zi.filename, os.path.dirname(zi.filename)))
                    except Exception as ex:
                        rows.append(dict(file=os.path.basename(zi.filename), folder=os.path.dirname(zi.filename), error=str(ex)))
        else:
            # browsers sometimes prefix the original name with an upload id ('8982e67b-bgy101126.in1.xlsx')
            try:
                rows.append(parse_raw_file(data, name))
            except Exception as ex:
                rows.append(dict(file=name, error=str(ex)))
    return pd.DataFrame(rows)


def assign_dates(df: pd.DataFrame, existing_obs: pd.DataFrame | None = None, today: dt.date | None = None,
                 outlier_arcmin: float = 1.5) -> pd.DataFrame:
    """Pick a date for every file and attach warnings."""
    today = today or dt.date.today()
    df = df.copy()
    dates, fmts, warns = [], [], []
    for _, r in df.iterrows():
        w = []
        if isinstance(r.get("error"), str):
            dates.append(None); fmts.append(None); warns.append([W("error", "שגיאה: " + r["error"], "Error: " + r["error"])]); continue
        cands = _date_candidates(r["name_parts"]) if r.get("name_parts") else []
        cands = [c for c in cands if dt.date(2000, 1, 1) <= c[0] <= today + dt.timedelta(days=1)]
        fd = _folder_date(r.get("folder", ""), cands[0][0].year if cands else None)
        pick = None
        if fd and cands:
            match = [c for c in cands if c[0] == fd]
            pick = match[0] if match else None
            if not match:
                w.append(W("folder_mismatch", f"שם הקובץ ({'/'.join(r['name_parts'])}) לא תואם לתיקייה ({fd:%d/%m/%Y})",
                             f"File name ({'/'.join(r['name_parts'])}) does not match its folder ({fd:%d/%m/%Y})"))
                pick = (fd, "folder")
        elif cands:
            ddmm = [c for c in cands if c[1] == "DDMMYY"]
            pick = ddmm[0] if ddmm else cands[0]
            recent = [c for c in cands if c[0] >= today - dt.timedelta(days=730)]
            if len(recent) > 1:
                w.append(W("ambiguous_name", f"שם קובץ דו-משמעי: {cands[0][0]:%d/%m/%Y} או {cands[1][0]:%d/%m/%Y} – נבחר {pick[0]:%d/%m/%Y} ({pick[1]})",
                           f"Ambiguous file name: {cands[0][0]:%d/%m/%Y} or {cands[1][0]:%d/%m/%Y} – chose {pick[0]:%d/%m/%Y} ({pick[1]})"))
            if pick[1] != "DDMMYY":
                w.append(W("yymmdd", "שם הקובץ בפורמט YYMMDD ולא DDMMYY", "File name is YYMMDD, not DDMMYY"))
        elif fd:
            pick = (fd, "folder")
        else:
            w.append(W("no_date", "לא ניתן לקבוע תאריך משם הקובץ", "Cannot determine the date from the file name"))
        dates.append(pick[0] if pick else None); fmts.append(pick[1] if pick else None); warns.append(w)
    df["date"] = dates; df["date_source"] = fmts; df["warnings"] = warns
    return check_batch(df, existing_obs, outlier_arcmin)


def check_batch(df: pd.DataFrame, existing_obs: pd.DataFrame | None = None, outlier_arcmin=1.5) -> pd.DataFrame:
    """Consistency checks that catch a wrong file name (the file itself has only times):
      * set numbers in1/in2/in3 must follow the measurement times
      * all sets of the same day should be within ~1 h
      * identical readings appearing under two names = the same file sent twice
      * the date already exists in MEAS with different values
      * a reading > outlier_arcmin from the median of its day is excluded from the daily mean (Amos: 1.5')
      * Amos' formula vs independent computation vs the value cached in the Excel file"""
    df = df.copy()
    ok = df["date"].notna()
    # daily median rule
    df["day_median"] = df.groupby("date")["D_dd"].transform("median")
    df["dev_arcmin"] = (df["D_dd"] - df["day_median"]) * 60
    df["use"] = ok & (df["dev_arcmin"].abs() <= outlier_arcmin)
    for i, r in df[ok].iterrows():
        w = list(r["warnings"])
        if abs(r["dev_arcmin"]) > outlier_arcmin:
            w.append(W("outlier", f"חריג {r['dev_arcmin']:+.1f}' מחציון היום – לא נכלל בממוצע (מומלץ מערכה נוספת)",
                      f"{r['dev_arcmin']:+.1f}' from the day median – excluded from the mean (another set recommended)"))
        if r.get("D_excel_cached") is not None and abs(r["D_excel_cached"] - r["D_dd"]) > 1e-6:
            w.append(W("cached_diff", f"התוצאה השמורה בקובץ ({r['D_excel_cached']:.5f}) שונה מהחישוב ({r['D_dd']:.5f})",
                      f"Value saved in the file ({r['D_excel_cached']:.5f}) differs from the computation ({r['D_dd']:.5f})"))
        if abs(r["D_independent"] - r["D_dd"]) * 60 > 0.05:
            w.append(W("independent_diff", f"חישוב עצמאי נותן {r['D_independent']:.5f}° – בדוק קריאות",
                      f"Independent computation gives {r['D_independent']:.5f}° – check the readings"))
        if r["face_pair_diff_arcmin"] > 5.0:
            w.append(W("face_diff", f"הפרש בין קריאות 1/4 או 2/3 של המגנט {r['face_pair_diff_arcmin']:.1f}'",
                      f"Magnet readings 1/4 or 2/3 differ by {r['face_pair_diff_arcmin']:.1f}'"))
        if r["mark_pair_diff_arcmin"] > 1.0:
            w.append(W("mark_diff", f"הפרש בין שתי קריאות המטרה {r['mark_pair_diff_arcmin']:.1f}'",
                      f"The two mark readings differ by {r['mark_pair_diff_arcmin']:.1f}'"))
        df.at[i, "warnings"] = w
    for d, g in df[ok].groupby("date"):
        g = g.sort_values("reading")
        t = [x for x in g["t_first"] if x is not None]
        if t != sorted(t):
            for i in g.index:
                df.at[i, "warnings"] = df.at[i, "warnings"] + [W("order", "מספרי המערכות (in1/in2/in3) לא לפי סדר שעות המדידה",
                                                                  "Set numbers (in1/in2/in3) are not in time order")]
        if len(t) > 1:
            span = (dt.datetime.combine(d, max(t)) - dt.datetime.combine(d, min(t))).total_seconds() / 3600
            if span > 1.5:
                for i in g.index:
                    df.at[i, "warnings"] = df.at[i, "warnings"] + [W("span", f"המערכות של אותו יום פרושות על {span:.1f} שעות – ייתכן ששם קובץ שגוי",
                                                                      f"Sets of the same day span {span:.1f} hours – a file name may be wrong")]
        if g["reading"].duplicated().any():
            for i in g.index:
                df.at[i, "warnings"] = df.at[i, "warnings"] + [W("dup_reading_no", "אותו מספר מערכה מופיע פעמיים באותו תאריך",
                                                                  "The same set number appears twice on this date")]
    # duplicates of raw readings across files
    sig = df[ok][["mag_1", "mag_2", "mag_3", "mag_4", "mark_1", "mark_2"]].round(6).astype(str).agg("|".join, axis=1)
    for s_, g in df[ok].groupby(sig):
        if len(g) > 1:
            for i in g.index:
                others = ", ".join(df.loc[j, "file"] for j in g.index if j != i)
                df.at[i, "warnings"] = df.at[i, "warnings"] + [W("identical", f"קריאות זהות לקובץ {others} – אותו קובץ נשלח בשם אחר?",
                                                              f"Readings identical to {others} – same file sent under another name?")]
    # against existing MEAS readings
    df["status"] = None
    df["status_text"] = None
    if existing_obs is not None and not existing_obs.empty:
        ex = existing_obs.copy(); ex["d"] = pd.to_datetime(ex["date"]).dt.date
        for i, r in df[ok].iterrows():
            same = ex[ex["file_id"].astype("string").str.lower().str.replace(".", "", regex=False) == r["file_id"]]
            near = ex[(ex["d"] == r["date"])]
            twin = near[(near["D_dd"] - r["D_dd"]).abs() * 60 < 0.02]
            if not same.empty:
                diff = (same["D_dd"].iloc[0] - r["D_dd"]) * 60
                df.at[i, "status"] = "exists" if abs(diff) < 0.02 else "exists_diff"
                df.at[i, "status_text"] = "קיים ב-MEAS" + ("" if abs(diff) < 0.02 else f" (ערך שונה ב-{diff:+.2f}')")
            elif not twin.empty:
                df.at[i, "status"] = "renamed_twin"
                df.at[i, "status_text"] = f"קיים ב-MEAS בשם {twin['file_id'].iloc[0]}"
                df.at[i, "warnings"] = df.at[i, "warnings"] + [W("renamed_twin", f"ב-MEAS הקריאה רשומה כ-{twin['file_id'].iloc[0]} ולא {r['file_id']}",
                                                                 f"MEAS has this reading as {twin['file_id'].iloc[0]}, not {r['file_id']}")]
            else:
                df.at[i, "status"] = "new" if near.empty else "new_set"
                df.at[i, "status_text"] = "חדש" if near.empty else "תאריך קיים ב-MEAS (מערכה חדשה)"
            # compare to recent trend: last 60 days median
            rec = ex[(pd.to_datetime(ex["date"]) < pd.Timestamp(r["date"])) &
                     (pd.to_datetime(ex["date"]) > pd.Timestamp(r["date"]) - pd.Timedelta(days=90))]
            if len(rec) >= 3 and abs(r["D_dd"] - rec["D_dd"].median()) * 60 > 4:
                dev = (r['D_dd'] - rec['D_dd'].median()) * 60
                df.at[i, "warnings"] = df.at[i, "warnings"] + [W("far_from_trend", f"רחוק {dev:+.1f}' מחציון 90 הימים הקודמים",
                                                                 f"{dev:+.1f}' from the median of the previous 90 days")]
    else:
        df["status"] = "new"
        df["status_text"] = "חדש"
    df["warnings_text"] = df["warnings"].apply(lambda w: " | ".join(x["he"] for x in w))
    df["blocking"] = df["warnings"].apply(lambda w: any(x["code"] in BLOCKING for x in w)) | (df["status"] == "renamed_twin")
    return df


def to_obs(df: pd.DataFrame, observer=None) -> pd.DataFrame:
    """Convert checked raw files to the dashboard observation schema."""
    from core.meas_loader import OBS_COLUMNS, _row_obs
    rows = []
    for _, r in df[df["date"].notna()].iterrows():
        t = r["t_first"] or dt.time(0, 0)
        ts = pd.Timestamp(dt.datetime.combine(r["date"], t))
        note = None if r["use"] else f"Excluded: {r['dev_arcmin']:+.1f}' from day median"
        rows.append(_row_obs("BGY", ts, float(r["D_dd"]), observer=observer, file_id=r["file_id"], reading=r["reading"],
                             excluded=not bool(r["use"]), note=note, src_file=r["file"], sheet="raw .in", row=0))
    return pd.DataFrame(rows, columns=OBS_COLUMNS)


def daily_summary(df: pd.DataFrame) -> pd.DataFrame:
    from geomag.engine import fmt_dms
    g = df[df["use"]].groupby("date").agg(n_used=("D_dd", "size"), D_mean=("D_dd", "mean"),
                                         spread_arcmin=("D_dd", lambda x: (x.max() - x.min()) * 60)).reset_index()
    tot = df[df["date"].notna()].groupby("date").size().rename("n_files").reset_index()
    g = tot.merge(g, on="date", how="left")
    g["D_dms"] = g["D_mean"].apply(lambda x: fmt_dms(x, 1) if pd.notna(x) else "")
    return g
