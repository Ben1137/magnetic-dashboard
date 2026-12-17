"""
Parse Amos's MEAS workbook (and any similar extra Excel/CSV file) into tidy tables.

Tables produced (pandas DataFrames):
  obs        one row per declination reading (BGY hut etc.)
  history    yearly historic series (D_bgy-1984-2019: observatory / sukka / model)
  points     field points (QGISDATA_* sheets, ITM coordinates)
  grid       kriging grid nodes (GRID_KRIG)
  stations   observatories (OBS_LOC)
  tolerances (מידע כללי)
  issues     data-quality notes found while parsing (#REF!, missing values ...)

ASSUMPTIONS (to confirm with Amos) are marked with  # ASSUMPTION
"""
from __future__ import annotations

import datetime as dt
import io
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

BGY = dict(code="BGY", name="Bar Giora", lat=31 + 43 / 60 + 45 / 3600, lon=35 + 4 / 60 + 20 / 3600,
           h_km=0.67, itm_e=208600, itm_n=625800)

OBS_COLUMNS = ["station", "datetime", "date", "year", "decimal_year", "D_dd", "D_d", "D_m", "D_s",
               "observer", "file_id", "reading", "excluded", "note", "source_file", "source_sheet", "source_row"]

FILE_RE = re.compile(r"([a-z]{3})(\d{2})(\d{2})(\d{2})in(\d+)", re.I)


@dataclass
class MeasData:
    obs: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=OBS_COLUMNS))
    history: pd.DataFrame = field(default_factory=pd.DataFrame)
    points: pd.DataFrame = field(default_factory=pd.DataFrame)
    grid: pd.DataFrame = field(default_factory=pd.DataFrame)
    stations: pd.DataFrame = field(default_factory=pd.DataFrame)
    tolerances: pd.DataFrame = field(default_factory=pd.DataFrame)
    continuous: pd.DataFrame = field(default_factory=pd.DataFrame)
    issues: list = field(default_factory=list)
    kp: pd.DataFrame = field(default_factory=pd.DataFrame)          # 3-hourly Kp/ap (space_weather_kp)
    sheets: list = field(default_factory=list)


# ----------------------------------------------------------------------------- helpers
def _num(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (int, float, np.integer, np.floating)):
        return float(v)
    try:
        return float(str(v).strip())
    except ValueError:
        return None


def _dms(d, m, s):
    d, m, s = _num(d), _num(m), _num(s)
    if d is None:
        return None
    return d + (m or 0) / 60 + (s or 0) / 3600


def _split_dd(dd):
    d = int(dd); m = int((dd - d) * 60); s = round((dd - d - m / 60) * 3600, 1)
    if s >= 60:
        s -= 60; m += 1
    return d, m, s


def _dec_year(ts: pd.Timestamp):
    start = pd.Timestamp(ts.year, 1, 1)
    return ts.year + (ts - start).total_seconds() / ((pd.Timestamp(ts.year + 1, 1, 1) - start).total_seconds())


def _row_obs(station, ts, dd, observer=None, file_id=None, reading=None, excluded=False, note=None,
             src_file="", sheet="", row=0):
    d, m, s = _split_dd(dd)
    return dict(station=station, datetime=ts, date=ts.normalize(), year=ts.year, decimal_year=_dec_year(ts),
                D_dd=dd, D_d=d, D_m=m, D_s=s, observer=observer, file_id=file_id, reading=reading,
                excluded=bool(excluded), note=note, source_file=src_file, source_sheet=sheet, source_row=row)


def _find_row(rows, predicate, limit=15):
    for i, r in enumerate(rows[:limit]):
        if predicate(r):
            return i
    return None


def _cells(r):
    return [str(c).strip() if c is not None else "" for c in r]


# ----------------------------------------------------------------------------- sheet parsers
def _parse_classic(rows, sheet, src, issues):
    """AVG2020..AVG2024 + 2020_2026_GRAPH_BGY layout:
    run#, day, month, year, hour, minute, julian, deg, min, sec, decimal-deg"""
    hi = _find_row(rows, lambda r: any("מעלות עשרוניות" in c for c in _cells(r)))
    if hi is None:
        return []
    hdr = _cells(rows[hi])
    c_dd = next(i for i, c in enumerate(hdr) if "מעלות עשרוניות" in c)
    c_day = 1; c_mon = 2; c_year = 3; c_hr = 4; c_min = 5
    c_deg = next((i for i, c in enumerate(hdr) if c == "מעלות"), 7)
    out = []
    for k, r in enumerate(rows[hi + 1:], start=hi + 2):
        r = list(r) + [None] * 20
        y, mo, d = _num(r[c_year]), _num(r[c_mon]), _num(r[c_day])
        if not (y and mo and d) or y < 1900:
            continue
        dd = _num(r[c_dd])
        dd_dms = _dms(r[c_deg], r[c_deg + 1], r[c_deg + 2]) if _num(r[c_deg + 1]) is not None else None
        if dd is None and dd_dms is None:
            for c in r[:c_dd + 1]:
                if isinstance(c, str) and c.startswith("#"):
                    issues.append(f"{sheet} שורה {k}: ערך שגוי {c}")
                    break
            continue
        if dd is None:
            dd = dd_dms
        elif dd_dms is not None and abs(dd - dd_dms) > 1 / 3600 * 1.5:
            issues.append(f"{sheet} שורה {k}: אי-התאמה בין מעלות עשרוניות ({dd:.5f}) ל-D/M/S ({dd_dms:.5f})")
        try:
            ts = pd.Timestamp(int(y), int(mo), int(d), int(_num(r[c_hr]) or 0), int(_num(r[c_min]) or 0))
        except ValueError:
            issues.append(f"{sheet} שורה {k}: תאריך לא חוקי {d}/{mo}/{y}")
            continue
        out.append(_row_obs("BGY", ts, dd, sheet=sheet, src_file=src, row=k))
    return out


def _date_from_fileid(a, b, c, sheet, julian=None):
    """File names are bgyDDMMYYinN in 2026 but bgyYYMMDDinN in 2025.
    ASSUMPTION: pick the order whose year matches the sheet year (AVGyyyy), then julian day."""
    m = re.search(r"(\d{4})", sheet)
    sheet_year = int(m.group(1)) if m else None
    cands = []
    for d_, mo_, y_ in ((a, b, c), (c, b, a)):
        try:
            cands.append(dt.datetime(2000 + int(y_), int(mo_), int(d_)))
        except ValueError:
            pass
    if sheet_year:
        same = [x for x in cands if x.year == sheet_year]
        if julian and _num(julian):
            same = [x for x in same if x.timetuple().tm_yday == int(_num(julian))] or same
        if same:
            return same[0]
    return cands[0] if cands else None


def _parse_filelog(rows, sheet, src, issues):
    """AVG2025 / AVG2026 layout: FILE (bgyDDMMYYinN), DATE, ..., D M S or AVG_ALL, Notes."""
    hi = _find_row(rows, lambda r: "FILE" in _cells(r))
    if hi is None:
        return []
    hdr = _cells(rows[hi])
    col = {}
    for i, c in enumerate(hdr):
        col.setdefault(c, i)  # first occurrence only (second D/M/S block = daily mean)
    c_file = col["FILE"]
    out = []
    seen = set()
    for k, r in enumerate(rows[hi + 1:], start=hi + 2):
        r = list(r) + [None] * 30
        fid = r[c_file]
        if not isinstance(fid, str) or not FILE_RE.search(fid):
            continue
        mt = FILE_RE.search(fid)
        prefix, dd_, mm_, yy_, rd = mt.groups()
        date = r[col["DATE"]] if "DATE" in col else None
        if not isinstance(date, (dt.datetime, dt.date)):
            date = _date_from_fileid(dd_, mm_, yy_, sheet, r[col["JULIAN DAY"]] if "JULIAN DAY" in col else None)
            if date is None:
                issues.append(f"{sheet} שורה {k} ({fid}): לא ניתן לפענח תאריך משם הקובץ")
                continue
        hh = _num(r[col["Meas_H"]]) if "Meas_H" in col else None
        mi = _num(r[col["Meas_M"]]) if "Meas_M" in col else None
        ts = pd.Timestamp(date).normalize() + pd.Timedelta(hours=hh or 0, minutes=mi or 0)
        if fid in seen:  # second summary block in AVG2025 repeats the file ids
            continue
        seen.add(fid)
        val = None
        if "AVG_ALL" in col:  # AVG2025: individual value is AVG_ALL, D/M/S there is the daily mean
            val = _num(r[col["AVG_ALL"]])
        if val is None and "D" in col and col["D"] < col.get("AVG per day", 99) and _num(r[col["D"]]) is not None:
            val = _dms(r[col["D"]], r[col["M"]], r[col["S"]])
        if val is None:
            bad = [c for c in r if isinstance(c, str) and c.startswith("#")]
            issues.append(f"{sheet} שורה {k} ({fid}): אין ערך דקלינציה {bad[0] if bad else ''}")
            continue
        observer = r[col["Notes"]] if "Notes" in col else None
        note = r[col["Notes"] + 1] if "Notes" in col else None
        note = note if isinstance(note, str) else None
        excluded = bool(note and re.search(r"exclud|storm|סערה|לא להשתמש", note, re.I))
        out.append(_row_obs("BGY", ts, val, observer=observer if isinstance(observer, str) else None,
                            file_id=fid, reading=int(rd), excluded=excluded, note=note,
                            sheet=sheet, src_file=src, row=k))
    return out


def _parse_history(rows):
    hi = _find_row(rows, lambda r: "שנה" in _cells(r))
    if hi is None:
        return pd.DataFrame()
    recs = []
    for r in rows[hi + 1:]:
        r = list(r) + [None] * 20
        y = _num(r[1])
        if not y or y < 1800:
            continue
        recs.append(dict(year=y, obs_observatory=_num(r[4]), obs_sukka=_num(r[7]), model_igrf=_num(r[13]),
                         obs_minus_sukka=_num(r[10]), obs_amatzia=_num(r[25])))
    return pd.DataFrame(recs)


def _parse_points(rows, sheet):
    hi = _find_row(rows, lambda r: "East" in _cells(r) and "North" in _cells(r))
    if hi is None:
        return pd.DataFrame()
    hdr = _cells(rows[hi])
    recs = []
    for r in rows[hi + 1:]:
        r = list(r) + [None] * 10
        e, n = _num(r[hdr.index("East")]), _num(r[hdr.index("North")])
        if e is None or n is None:
            continue
        D = _num(r[4])
        recs.append(dict(name=str(r[0]).strip() if r[0] is not None else "", number=_num(r[1]),
                         itm_e=e, itm_n=n, D_dd=D, delta_from_bgy=_num(r[5]), source_sheet=sheet))
    return pd.DataFrame(recs)


def _parse_grid(rows):
    hdr = _cells(rows[0])
    recs = []
    for r in rows[1:]:
        if _num(r[1]) is None:
            continue
        rec = dict(node=_num(r[0]), lon=_num(r[1]), lat=_num(r[2]))
        for i, h in enumerate(hdr[3:], start=3):
            if h:
                rec[h] = _num(r[i])
        recs.append(rec)
    return pd.DataFrame(recs)


def _parse_stations(rows):
    recs = []
    for r in rows[2:]:
        r = list(r) + [None] * 12
        if not r[0]:
            continue
        lat = _dms(r[1], r[2], r[3]); lon = _dms(r[4], r[5], r[6])
        if lat is None or lon is None:
            continue
        recs.append(dict(code=str(r[0]).strip(), lat=lat, lon=lon, h_km=_num(r[7]), itm_e=_num(r[8]), itm_n=_num(r[9])))
    return pd.DataFrame(recs)


def _parse_generic_table(df: pd.DataFrame, src: str, sheet: str, issues):
    """Any simple table with a date column and a declination column (CSV / extra Excel files).
    Recognised headers (case-insensitive): date/תאריך, time/שעה, D_dd/declination/דקלינציה/dec,
    or D + M + S, observer/מודד, station/תחנה, note/הערה."""
    cols = {str(c).strip().lower(): c for c in df.columns}
    pick = lambda *names: next((cols[n] for n in names if n in cols), None)
    c_date = pick("date", "תאריך", "datetime")
    c_dd = pick("d_dd", "declination", "dec", "דקלינציה", "dd", "מעלות עשרוניות")
    c_d, c_m, c_s = pick("d", "deg", "מעלות"), pick("m", "min", "דקות"), pick("s", "sec", "שניות")
    if c_date is None or (c_dd is None and c_d is None):
        return []
    c_time = pick("time", "שעה"); c_obs = pick("observer", "מודד"); c_st = pick("station", "תחנה")
    c_note = pick("note", "notes", "הערה", "הערות")
    out = []
    for k, r in df.iterrows():
        try:
            ts = pd.Timestamp(r[c_date])
        except Exception:
            continue
        if pd.isna(ts):
            continue
        if c_time is not None and pd.notna(r[c_time]):
            try:
                t = pd.to_datetime(str(r[c_time])).time()
                ts = ts.normalize() + pd.Timedelta(hours=t.hour, minutes=t.minute)
            except Exception:
                pass
        val = _num(r[c_dd]) if c_dd is not None else _dms(r[c_d], r[c_m], r[c_s])
        if val is None:
            continue
        note = r[c_note] if c_note is not None and pd.notna(r[c_note]) else None
        out.append(_row_obs(str(r[c_st]) if c_st is not None and pd.notna(r[c_st]) else "BGY", ts, val,
                            observer=r[c_obs] if c_obs is not None and pd.notna(r[c_obs]) else None,
                            excluded=bool(note and re.search(r"exclud|storm|סערה", str(note), re.I)), note=note,
                            sheet=sheet, src_file=src, row=int(k) + 2))
    return out


# ----------------------------------------------------------------------------- main entry
def load_workbook(file, name: str = "Meas.xlsx") -> MeasData:
    """file: path or bytes/file-like. Returns MeasData with all recognised content."""
    import openpyxl
    import warnings
    if isinstance(file, (bytes, bytearray)):
        file = io.BytesIO(file)
    md = MeasData()
    if name.lower().endswith((".csv", ".txt")):
        df = pd.read_csv(file)
        md.obs = pd.DataFrame(_parse_generic_table(df, name, "csv", md.issues), columns=OBS_COLUMNS)
        md.sheets = ["csv"]
        return md
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(file, data_only=True, read_only=True)
    obs = []
    for ws in wb.worksheets:
        title = ws.title
        md.sheets.append(title)
        rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
        if not rows:
            continue
        up = title.upper()
        if re.fullmatch(r"AVG\d{4}", up):
            got = _parse_filelog(rows, title, name, md.issues) or _parse_classic(rows, title, name, md.issues)
            obs += got
        elif "GRAPH_BGY" in up:
            md.continuous = pd.DataFrame(_parse_classic(rows, title, name, []), columns=OBS_COLUMNS)
        elif up.startswith("D_BGY"):
            md.history = _parse_history(rows)
        elif up.startswith("QGISDATA"):
            md.points = pd.concat([md.points, _parse_points(rows, title)], ignore_index=True)
        elif up == "GRID_KRIG":
            md.grid = _parse_grid(rows)
        elif up == "OBS_LOC":
            md.stations = _parse_stations(rows)
        elif title.strip() == "מידע כללי":
            md.tolerances = pd.DataFrame([dict(parameter=r[0], min=_num(r[1]), max=_num(r[2])) for r in rows[1:] if r and r[0]])
        else:
            # unknown sheet: try generic table (lets Amos load extra simple Excel files)
            try:
                hdr_i = _find_row(rows, lambda r: sum(isinstance(c, str) for c in r) >= 2, 5) or 0
                df = pd.DataFrame(rows[hdr_i + 1:], columns=[str(c) for c in rows[hdr_i]])
                obs += _parse_generic_table(df, name, title, md.issues)
            except Exception:
                pass
    md.obs = pd.DataFrame(obs, columns=OBS_COLUMNS)
    if not md.obs.empty:
        md.obs = md.obs.sort_values("datetime").reset_index(drop=True)
    _quality_checks(md)
    return md


def _quality_checks(md: MeasData):
    if md.obs.empty or md.continuous.empty:
        return
    a = set(md.obs["date"].dt.date)
    c = set(md.continuous["date"].dt.date)
    miss = sorted(a - c)
    if miss:
        md.issues.append(f"גיליון 2020_2026_GRAPH_BGY חסר {len(miss)} תאריכי מדידה שקיימים בגיליונות AVG (למשל {miss[-1]})")
    extra = sorted(c - a)
    if extra:
        md.issues.append(f"גיליון 2020_2026_GRAPH_BGY מכיל {len(extra)} תאריכים שלא קיימים בגיליונות AVG (למשל {extra[0]})")


def merge_obs(base: pd.DataFrame, new: pd.DataFrame, tol_deg: float = 1e-6):
    """Append new observations, skipping exact duplicates (same station, datetime and value).
    Returns merged frame and number of rows added."""
    if base is None or base.empty:
        return new.reset_index(drop=True), len(new)
    def key(df):
        return pd.Series([f"{a}|{pd.Timestamp(b)}|{round(float(c) / tol_deg)}|{'' if d is None or (isinstance(d, float) and np.isnan(d)) else d}"
                          for a, b, c, d in zip(df["station"], df["datetime"], df["D_dd"], df["file_id"])], index=df.index)
    existing = list(set(key(base)))
    mask = ~key(new).isin(existing)
    merged = pd.concat([base, new[mask]], ignore_index=True).sort_values("datetime").reset_index(drop=True)
    return merged, int(mask.sum())
