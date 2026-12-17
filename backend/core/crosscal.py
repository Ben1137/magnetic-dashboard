"""
Cross-calibration against an active INTERMAGNET observatory, and transfer functions between (closed) observatories.

1. Reference-observatory reduction (the continuous BGY observatory stopped ~2022/3, Amatzia was destroyed):
   minute D from an INTERMAGNET observatory at a similar geomagnetic latitude is downloaded for every measuring day
   (BGS Edinburgh GIN web service, IAGA-2002 format, no registration). The external variation at the reading time is
        ΔD_ref(t) = D_ref(t) − B_ref(day)        B_ref = quiet-night base of that day (00–03 solar local time)
   and the reading is reduced to the night base:
        D_red = D_field − k · ΔD_ref(t)
   k (default 1) scales the reference variation to BGY; it can be estimated by regressing the BGY residuals on ΔD_ref.
   The same downloads give a monthly Sq curve from quiet days (Kp ≤ 2), stored in geomag.sq_curve for the Sq model.

2. Transfer function between observatories (BGY observatory / BGY hut / Amatzia / Eilat / Hermon): from overlapping
   annual means, D_B = D_A + offset (+ drift · (t − t̄)); offsets, their scatter and n form a matrix, and every series
   is carried to the reference station through the best-determined chain, giving one continuous time axis.
"""
from __future__ import annotations

import datetime as dt
import re
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

GIN_URL = "https://imag-data.bgs.ac.uk/GIN_V1/GINServices"
TIMEOUT = 40

# INTERMAGNET observatories around the eastern Mediterranean (IAGA code: name, lat, lon). Any other code can be typed.
OBSERVATORIES = {
    "IZN": ("Iznik, Turkey", 40.43, 29.72),
    "PEG": ("Pedeli, Greece", 38.08, 23.93),
    "PAG": ("Panagyurishte, Bulgaria", 42.51, 24.18),
    "SUA": ("Surlari, Romania", 44.68, 26.25),
    "ISK": ("Kandilli, Turkey", 41.06, 29.06),
    "DUR": ("Duronia, Italy", 41.65, 14.47),
    "AQU": ("L'Aquila, Italy", 42.38, 13.32),
}
DEFAULT_OBS = "IZN"
MISSING = (99999.0, 88888.0)


# --------------------------------------------------------------------------- IAGA-2002
def parse_iaga2002(text: str) -> tuple[pd.DataFrame, dict]:
    """IAGA-2002 text -> (DataFrame[t_utc, D_deg, H_nT, F_nT ...], header). D from X,Y (atan2) or from the D column
    (minutes of arc)."""
    head, rows, cols = {}, [], None
    for line in text.splitlines():
        if not line.strip():
            continue
        if cols is None:
            if line.startswith("DATE"):
                cols = line.replace("|", " ").split()
                continue
            if line.rstrip().endswith("|"):
                body = line.strip().rstrip("|").strip()
                m = re.match(r"(.{0,24}?)\s{2,}(.*)$", body)
                if m and not body.startswith("#"):
                    head[m.group(1).strip()] = m.group(2).strip()
            continue
        rows.append(line.split())
    if not cols or not rows:
        raise ValueError("No IAGA-2002 data in the response")
    df = pd.DataFrame(rows, columns=cols[: len(rows[0])])
    df["t_utc"] = pd.to_datetime(df["DATE"] + " " + df["TIME"])
    code = head.get("IAGA Code", "").strip() or cols[3][:3]
    comp = {}
    for c in cols[3:]:
        v = pd.to_numeric(df[c], errors="coerce")
        v = v.where(~v.isin(MISSING) & (v.abs() < 88000))
        comp[c[len(code):] if c.startswith(code) else c[-1]] = v
    out = pd.DataFrame({"t_utc": df["t_utc"]})
    if "X" in comp and "Y" in comp:
        out["D_deg"] = np.degrees(np.arctan2(comp["Y"], comp["X"]))
        out["H_nT"] = np.hypot(comp["X"], comp["Y"])
    elif "D" in comp:
        out["D_deg"] = comp["D"] / 60.0          # IAGA-2002: D in minutes of arc
        out["H_nT"] = comp.get("H")
    else:
        raise ValueError(f"No X/Y or D component in the file (columns: {cols[3:]})")
    for k in ("Z", "F", "G"):
        if k in comp:
            out[f"{k}_nT"] = comp[k]
    head["code"] = code
    return out, head


def fetch_minutes(code: str, start: dt.date, days: int = 1, ca_file: str | None = None) -> pd.DataFrame:
    import ssl
    q = {"Request": "GetData", "observatoryIagaCode": code.upper(), "samplesPerDay": "Minute", "dataStartDate": f"{start:%Y-%m-%d}",
         "dataDuration": str(int(days)), "publicationState": "best-avail", "format": "iaga2002", "recordTermination": "UNIX"}
    ctx = ssl.create_default_context()
    if ca_file:
        ctx.load_verify_locations(ca_file)
    req = urllib.request.Request(GIN_URL + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "GeoMag-dashboard/1.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
        txt = r.read().decode("latin-1")
    df, _ = parse_iaga2002(txt)
    return df


# --------------------------------------------------------------------------- reduction
def night_base(ref: pd.DataFrame, lon_bgy: float, lo_h: float = 0.0, hi_h: float = 3.0) -> pd.Series:
    """Per UTC day: mean reference D while BGY solar local time is between lo_h and hi_h (quiet night)."""
    r = ref.dropna(subset=["D_deg"]).copy()
    lt = (r["t_utc"].dt.hour + r["t_utc"].dt.minute / 60 + lon_bgy / 15) % 24
    r["day"] = (r["t_utc"] + pd.to_timedelta(lon_bgy / 15, unit="h")).dt.normalize()   # local solar day
    night = r[(lt >= lo_h) & (lt < hi_h)]
    return night.groupby("day")["D_deg"].mean()


def reduce_readings(readings: pd.DataFrame, ref: pd.DataFrame, lon_bgy: float, window_min: int = 5, k: float = 1.0,
                    base: str = "night") -> pd.DataFrame:
    """readings: obs_id, t_utc, D_dd. Adds ref_D, ref_base, dD_ref_arcmin (variation at the reading time), D_reduced."""
    o = readings.copy()
    r = ref.dropna(subset=["D_deg"]).sort_values("t_utc").set_index("t_utc")["D_deg"]
    if base == "night":
        b = night_base(ref, lon_bgy)
    else:
        b = ref.assign(day=(ref["t_utc"] + pd.to_timedelta(lon_bgy / 15, unit="h")).dt.normalize()).groupby("day")["D_deg"].mean()
    vals, bases = [], []
    for t in pd.to_datetime(o["t_utc"]):
        w = r[(r.index >= t - pd.Timedelta(minutes=window_min)) & (r.index <= t + pd.Timedelta(minutes=window_min))]
        vals.append(float(w.mean()) if len(w) else np.nan)
        bases.append(b.get((t + pd.Timedelta(hours=lon_bgy / 15)).normalize(), np.nan))
    o["ref_D"] = vals
    o["ref_base"] = bases
    o["dD_ref_arcmin"] = (o["ref_D"] - o["ref_base"]) * 60
    o["D_reduced"] = o["D_dd"] - k * o["dD_ref_arcmin"] / 60
    return o


def estimate_k(resid_arcmin: np.ndarray, dref_arcmin: np.ndarray) -> dict:
    """Least-squares slope of BGY residuals on the reference variation (through the origin) and correlation."""
    m = np.isfinite(resid_arcmin) & np.isfinite(dref_arcmin)
    if m.sum() < 5 or np.allclose(dref_arcmin[m], 0):
        return {"k": None, "r": None, "n": int(m.sum())}
    x, y = dref_arcmin[m], resid_arcmin[m]
    k = float((x @ y) / (x @ x))
    r = float(np.corrcoef(x, y)[0, 1])
    return {"k": k, "r": r, "n": int(m.sum())}


def sq_curve_from_quiet_days(ref: pd.DataFrame, lon_ref: float, step_h: float = 0.5) -> pd.DataFrame:
    """Monthly Sq curve: D minus its daily mean vs solar local time of the reference observatory
    (Sq is locked to local time, so the curve is used at BGY's own solar time). Returns month, lt_hour, dD_arcmin, n_days."""
    r = ref.dropna(subset=["D_deg"]).copy()
    r["lt"] = (r["t_utc"].dt.hour + r["t_utc"].dt.minute / 60 + lon_ref / 15) % 24
    r["day"] = (r["t_utc"] + pd.to_timedelta(lon_ref / 15, unit="h")).dt.normalize()
    cnt = r.groupby("day")["D_deg"].transform("size")
    r = r[cnt >= 1200]                                            # nearly complete days only
    r["dev"] = (r["D_deg"] - r.groupby("day")["D_deg"].transform("mean")) * 60
    r["month"] = r["day"].dt.month
    r["bin"] = (np.floor(r["lt"] / step_h) * step_h + step_h / 2) % 24
    g = r.groupby(["month", "bin"]).agg(dD_arcmin=("dev", "mean"), n_days=("day", "nunique")).reset_index()
    return g.rename(columns={"bin": "lt_hour"})


# --------------------------------------------------------------------------- transfer functions between observatories
def pair_offset(a: pd.Series, b: pd.Series) -> dict | None:
    """a, b: annual D [deg] indexed by epoch. Offset b − a over common epochs [arcmin] with scatter and drift."""
    common = a.index.intersection(b.index)
    common = [e for e in common if np.isfinite(a[e]) and np.isfinite(b[e])]
    if len(common) < 2:
        return None
    d = (b[common] - a[common]).astype(float) * 60
    t = np.asarray(common, float)
    drift = float(np.polyfit(t - t.mean(), d.values, 1)[0]) if len(common) >= 3 else None
    beta = float(np.polyfit(a[common].astype(float), b[common].astype(float), 1)[0]) if len(common) >= 3 else None
    # robust: median offset, scatter from the MAD (one bad year does not move the transfer)
    med = float(d.median())
    mad = float(np.median(np.abs(d - med)) * 1.4826)
    outliers = [float(e) for e, v in zip(t, d.values) if abs(v - med) > 4 * max(mad, 0.1)]
    return {"n": len(common), "offset_arcmin": med, "mean_arcmin": float(d.mean()), "std_arcmin": float(d.std(ddof=1)),
            "robust_std_arcmin": mad, "sem_arcmin": float(1.253 * max(mad, 0.05) / np.sqrt(len(common))), "outlier_epochs": outliers,
            "drift_arcmin_yr": drift, "beta": beta, "from": float(min(t)), "to": float(max(t))}


def transfer_matrix(series: dict[str, pd.Series]) -> list[dict]:
    names = list(series)
    out = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            p = pair_offset(series[a], series[b])
            if p:
                out.append({"a": a, "b": b, **p})
    return out


def merge_series(series: dict[str, pd.Series], reference: str, pairs: list[dict]) -> tuple[pd.DataFrame, dict]:
    """Carry each series to `reference` through the chain of pairs with the smallest summed uncertainty (Dijkstra)."""
    import heapq
    edges: dict[str, list] = {n: [] for n in series}
    for p in pairs:
        w = (p["sem_arcmin"] if p["sem_arcmin"] is not None else 1.0) ** 2 + 1e-6
        edges[p["a"]].append((p["b"], p["offset_arcmin"], w))      # D_b = D_a + off
        edges[p["b"]].append((p["a"], -p["offset_arcmin"], w))
    # shift[n] = arcmin to ADD to series n to express it at the reference
    best = {reference: (0.0, 0.0, [reference])}
    pq = [(0.0, reference)]
    while pq:
        cost, n = heapq.heappop(pq)
        if cost > best[n][1]:
            continue
        for m, off, w in edges[n]:
            # D_m = D_n + off  ->  D_ref = D_m + shift_m, with shift_m = shift_n - off
            s, c = best[n][0] - off, cost + w
            if m not in best or c < best[m][1]:
                best[m] = (s, c, best[n][2] + [m])
                heapq.heappush(pq, (c, m))
    rows = []
    for n, s in series.items():
        if n not in best:
            continue
        shift, cost, path = best[n]
        for e, v in s.items():
            if np.isfinite(v):
                rows.append({"epoch": float(e), "series": n, "D_raw": float(v), "shift_arcmin": shift, "D_at_reference": float(v) + shift / 60})
    df = pd.DataFrame(rows).sort_values(["epoch", "series"]) if rows else pd.DataFrame(columns=["epoch", "series", "D_raw", "shift_arcmin", "D_at_reference"])
    info = {n: {"shift_arcmin": best[n][0], "sigma_arcmin": float(np.sqrt(best[n][1])), "path": best[n][2]} for n in best}
    return df, info
