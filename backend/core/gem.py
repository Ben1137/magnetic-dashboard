"""
GEM Systems magnetometer (GSM-19 Overhauser / proton) file import and disturbance check.

Amos' rule: the total-field variation at a measurement site must be single digit nT;
~10 nT ≈ 1 arc-minute of declination is the maximum allowed.

Physical basis: a horizontal disturbance ΔY (perpendicular to H) rotates the horizontal
field by ΔD ≈ ΔY / H  [rad].  At BGY H ≈ 30 170 nT -> 10 nT ≈ 1.14'.

The parser is deliberately tolerant because the exact export format of the unit being
purchased is not known yet (ASSUMPTION - re-check with a real file):
  * lines starting with '/', '#', ';' or letters are headers
  * a column whose values are 20 000 - 70 000 is the total field [nT]
  * a column with values like 123456.0 (hhmmss[.s]) is time; 'sq' 0-99 is signal quality
  * optional X / Y (survey line / station or coordinates)
"""
from __future__ import annotations

import io
import re

import numpy as np
import pandas as pd


def nT_to_arcmin(nT, H=30170.0):
    return np.degrees(np.asarray(nT, float) / H) * 60.0


def arcmin_to_nT(arcmin, H=30170.0):
    return np.radians(np.asarray(arcmin, float) / 60.0) * H


def parse_gem(data: bytes | str, name="gem.txt") -> pd.DataFrame:
    text = data.decode("latin-1") if isinstance(data, (bytes, bytearray)) else data
    if name.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(data))
        return _normalise(df)
    header = None
    rows = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s[0] in "/#;":
            low = s.lstrip("/#; ").lower()
            if re.search(r"\bnt\b", low) and len(low.split()) >= 2:
                header = low.replace(",", " ").split()
            continue
        parts = re.split(r"[,\s;\t]+", s)
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            if re.search(r"\bnt\b", s.lower()):
                header = s.lower().replace(",", " ").split()
            continue
        rows.append(vals)
    if not rows:
        raise ValueError("לא נמצאו שורות נתונים בקובץ")
    w = max(len(r) for r in rows)
    arr = np.array([r + [np.nan] * (w - len(r)) for r in rows])
    cols = header if header and len(header) == w else [f"c{i}" for i in range(w)]
    return _normalise(pd.DataFrame(arr, columns=cols))


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    lc = {str(c).lower(): c for c in df.columns}
    out = pd.DataFrame(index=df.index)
    f_col = lc.get("nt") or lc.get("f") or lc.get("field")
    if f_col is None:
        for c in df.columns:
            v = pd.to_numeric(df[c], errors="coerce")
            if v.between(20000, 70000).mean() > 0.9:
                f_col = c; break
    if f_col is None:
        raise ValueError("לא זוהתה עמודת שדה כולל (nT)")
    out["F_nT"] = pd.to_numeric(df[f_col], errors="coerce")
    t_col = lc.get("time") or lc.get("hhmmss")
    if t_col is None:
        for c in df.columns:
            v = pd.to_numeric(df[c], errors="coerce")
            if c != f_col and v.between(0, 240000).all() and v.is_monotonic_increasing and v.max() > 100:
                t_col = c; break
    if t_col is not None:
        v = pd.to_numeric(df[t_col], errors="coerce")
        hh = (v // 10000); mm = (v // 100) % 100; ss = v % 100
        out["time_s"] = hh * 3600 + mm * 60 + ss
        out["time"] = pd.to_timedelta(out["time_s"], unit="s")
    else:
        out["time_s"] = np.arange(len(df), dtype=float)
    q = lc.get("sq") or lc.get("quality")
    if q is not None:
        out["sq"] = pd.to_numeric(df[q], errors="coerce")
    for k in ("x", "y", "line", "station"):
        if k in lc:
            out[k] = pd.to_numeric(df[lc[k]], errors="coerce")
    return out.dropna(subset=["F_nT"]).reset_index(drop=True)


def check_disturbance(df: pd.DataFrame, tol_nT=10.0, H=30170.0, min_quality=None) -> dict:
    d = df.copy()
    if min_quality is not None and "sq" in d:
        d = d[d["sq"] >= min_quality]
    F = d["F_nT"].values
    med = np.median(F)
    d["dev_nT"] = F - med
    d["jump_nT"] = np.r_[0, np.diff(F)]
    d["dev_arcmin"] = nT_to_arcmin(d["dev_nT"], H)
    d["flag"] = d["dev_nT"].abs() > tol_nT
    rng = float(np.ptp(F))
    summary = {
        "n": int(len(d)), "F_median": float(med), "F_mean": float(F.mean()), "F_std": float(F.std(ddof=1)) if len(F) > 1 else 0.0,
        "F_range": rng, "max_jump": float(np.abs(d["jump_nT"]).max()),
        "range_arcmin_equiv": float(nT_to_arcmin(rng, H)), "n_flagged": int(d["flag"].sum()),
        "tol_nT": tol_nT, "tol_arcmin": float(nT_to_arcmin(tol_nT, H)),
        "status": "תקין ✅" if rng <= tol_nT else ("גבולי ⚠️" if rng <= 2 * tol_nT else "מופרע ❌"),
    }
    return {"data": d, "summary": summary}


def sample_file(seed=1, n=120, base=45233.0, disturbed=False) -> str:
    """Synthetic GSM-19 style base-station file for demo / testing."""
    rng = np.random.default_rng(seed)
    t0 = 6 * 3600
    lines = ["/Gem Systems GSM-19 demo file (synthetic)", "/time nT sq"]
    for i in range(n):
        t = t0 + i * 10
        f = base + 1.5 * np.sin(i / 25) + rng.normal(0, 0.4)
        if disturbed and 60 < i < 75:
            f += 18
        hh, mm, ss = t // 3600, (t // 60) % 60, t % 60
        lines.append(f"{hh:02d}{mm:02d}{ss:02d}.0 {f:.2f} 99")
    return "\n".join(lines)
