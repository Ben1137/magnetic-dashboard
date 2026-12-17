"""
Analysis: daily means, noise / outlier filtering, annual product (the yearly
declination + secular-change figure that Survey of Israel publishes), trend
models and model-vs-measurement comparison.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from geomag import engine as E

DEFAULT_TOL = {
    "DAILY_DELTA": 0.025,          # deg, max spread between readings of the same day
    "MODEL_VS_MEAS": 0.30,         # deg
    "ANNUAL_CHANGE_MAX": 0.10,     # deg / year
    "KP_WARN": 4.0,                # Kp at the reading time from which it is flagged
    "KP_SEVERE": 6.0,              # Kp from which exclusion is suggested (G2+)
}


def tolerances_from_sheet(tol_df: pd.DataFrame | None) -> dict:
    t = dict(DEFAULT_TOL)
    if tol_df is not None and not tol_df.empty:
        for _, r in tol_df.iterrows():
            p = str(r["parameter"]).upper()
            if p.startswith("DAILY_DELTA") and pd.notna(r["max"]):
                t["DAILY_DELTA"] = float(r["max"])
            elif p.startswith("MODEL_VS_MEAS") and pd.notna(r["max"]):
                t["MODEL_VS_MEAS"] = float(r["max"])
            elif p.startswith("ANNUAL CHANGE") and pd.notna(r["max"]):
                t["ANNUAL_CHANGE_MAX"] = float(r["max"])
            elif p in ("KP_WARN", "KP_SEVERE") and pd.notna(r["min"]):
                t[p] = float(r["min"])
    return t


# ----------------------------------------------------------------------------- filtering
def flag_outliers(obs: pd.DataFrame, method: str = "mad", k: float = 3.5, window_days: int = 120,
                  daily_delta: float = 0.025) -> pd.DataFrame:
    """Adds columns: resid, z, flag_outlier, flag_daily_spread, flag_reason, use.
    method: 'mad'  – robust z-score of residual from a rolling median (window_days)
            'trend' – robust z-score of residual from a linear trend per year
            'none'
    Readings already marked excluded (e.g. 'Excluded-Geomagnetic storm') stay excluded."""
    df = obs.copy().sort_values("datetime").reset_index(drop=True)
    df["resid"] = np.nan; df["z"] = np.nan
    df["flag_outlier"] = False; df["flag_daily_spread"] = False
    if df.empty:
        df["flag_reason"] = ""; df["flag_reason_en"] = ""; df["use"] = True
        return df
    for st, g in df.groupby("station"):
        s = g.set_index("datetime")["D_dd"]
        if method == "mad":
            base = s.rolling(f"{window_days}D", center=True, min_periods=3).median()
            base = base.fillna(s.median())
        elif method == "trend":
            t = g["decimal_year"].values
            base = pd.Series(np.nan, index=s.index)
            for y, gy in g.groupby("year"):
                tt = gy["decimal_year"].values
                if len(gy) >= 4:
                    p = np.polyfit(tt, gy["D_dd"].values, 1)
                    base.loc[gy["datetime"].values] = np.polyval(p, tt)
                else:
                    base.loc[gy["datetime"].values] = gy["D_dd"].median()
        else:
            base = s * 0 + s.median()
        resid = s.values - base.values
        mad = np.nanmedian(np.abs(resid - np.nanmedian(resid))) * 1.4826 or np.nanstd(resid) or 1e-9
        z = (resid - np.nanmedian(resid)) / mad
        df.loc[g.index, "resid"] = resid
        df.loc[g.index, "z"] = z
        if method != "none":
            df.loc[g.index, "flag_outlier"] = np.abs(z) > k
    # same-day spread check (readings in1/in2/in3)
    rng = df.groupby(["station", "date"])["D_dd"].transform(lambda x: x.max() - x.min())
    med = df.groupby(["station", "date"])["D_dd"].transform("median")
    df["day_spread"] = rng
    df["flag_daily_spread"] = (rng > daily_delta) & ((df["D_dd"] - med).abs() > daily_delta / 2)
    reasons, reasons_en = [], []
    for _, r in df.iterrows():
        rs, en = [], []
        if r["excluded"]:
            rs.append("סומן ע\"י המודד: " + str(r.get("note") or "excluded"))
            en.append("Marked by observer: " + str(r.get("note") or "excluded"))
        if r["flag_outlier"]:
            rs.append(f"חריג סטטיסטי |z|={abs(r['z']):.1f}")
            en.append(f"Statistical outlier |z|={abs(r['z']):.1f}")
        if r["flag_daily_spread"]:
            rs.append(f"פיזור יומי {r['day_spread']*60:.1f}' > {daily_delta*60:.1f}'")
            en.append(f"Daily spread {r['day_spread']*60:.1f}' > {daily_delta*60:.1f}'")
        reasons.append("; ".join(rs))
        reasons_en.append("; ".join(en))
    df["flag_reason"] = reasons
    df["flag_reason_en"] = reasons_en
    df["use"] = ~(df["excluded"] | df["flag_outlier"] | df["flag_daily_spread"])
    return df


def daily_means(df: pd.DataFrame, use_only=True) -> pd.DataFrame:
    d = df[df["use"]] if use_only and "use" in df else df
    if d.empty:
        return pd.DataFrame(columns=["station", "date", "year", "decimal_year", "D_dd", "n", "spread"])
    g = d.groupby(["station", "date"]).agg(D_dd=("D_dd", "mean"), n=("D_dd", "size"),
                                           spread=("D_dd", lambda x: x.max() - x.min()),
                                           decimal_year=("decimal_year", "mean"),
                                           observer=("observer", lambda x: ", ".join(sorted({str(v) for v in x if pd.notna(v) and v})))).reset_index()
    g["year"] = g["date"].dt.year
    return g


# ----------------------------------------------------------------------------- annual product
def annual_product(daily: pd.DataFrame, station="BGY", year_mode="calendar") -> pd.DataFrame:
    """Yearly mean declination (mean of daily means) and annual rate of change.
    rate_prev  = mean(Y) - mean(Y-1)               [arc-min / yr]   (Survey of Israel convention)
    rate_fit   = slope of linear fit of daily means within the year   [arc-min / yr]
    rate_3y    = slope of linear fit over the last 3 years of daily means [arc-min / yr]"""
    d = daily[daily["station"] == station].copy()
    if d.empty:
        return pd.DataFrame()
    rows = []
    for y, g in d.groupby("year"):
        t = g["decimal_year"].values; v = g["D_dd"].values
        slope = np.polyfit(t, v, 1)[0] * 60 if len(g) >= 4 and np.ptp(t) > 0.25 else np.nan
        last3 = d[(d["decimal_year"] > y + 1 - 3) & (d["year"] <= y)]
        slope3 = np.polyfit(last3["decimal_year"], last3["D_dd"], 1)[0] * 60 if len(last3) >= 6 else np.nan
        rows.append(dict(year=int(y), D_mean=v.mean(), D_median=np.median(v), D_std=v.std(ddof=1) if len(v) > 1 else np.nan,
                         D_min=v.min(), D_max=v.max(), n_days=len(g), n_readings=int(g["n"].sum()),
                         sem_arcmin=(v.std(ddof=1) / np.sqrt(len(v)) * 60) if len(v) > 1 else np.nan,
                         rate_fit_arcmin=slope, rate_3y_arcmin=slope3, first=g["date"].min().date(), last=g["date"].max().date()))
    a = pd.DataFrame(rows).sort_values("year")
    a["rate_prev_deg"] = a["D_mean"].diff()
    a["rate_prev_arcmin"] = a["rate_prev_deg"] * 60
    a["D_dms"] = a["D_mean"].apply(lambda x: E.fmt_dms(x, 1))
    a["D_dm"] = a["D_mean"].apply(lambda x: E.fmt_dm(x))
    a["coverage_ok"] = a["n_days"] >= 10
    return a.reset_index(drop=True)


def merge_official_history(annual: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """Prepend the 1984-2019 historic BGY series (yearly values) to the computed annual product."""
    if history is None or history.empty:
        return annual
    h = history.dropna(subset=["obs_observatory"]).copy()
    h["yr"] = h["year"].astype(float)
    hy = h.groupby(np.floor(h["yr"]).astype(int))["obs_observatory"].mean().reset_index()
    hy.columns = ["year", "D_mean"]
    hy["source"] = "D_bgy-1984-2019 (היסטורי)"
    a = annual[["year", "D_mean"]].copy(); a["source"] = "מחושב ממדידות"
    allv = pd.concat([hy[~hy["year"].isin(a["year"])], a]).sort_values("year").reset_index(drop=True)
    allv["rate_prev_arcmin"] = allv["D_mean"].diff() * 60 / allv["year"].diff()
    return allv


# ----------------------------------------------------------------------------- trend model
def fit_trend(daily: pd.DataFrame, degree=1, harmonics=1, t0=None):
    """Least squares: D(t) = poly(t-t0, degree) + sum_k a_k cos(2πkt) + b_k sin(2πkt).
    Returns dict with coefficients, rate (arc-min/yr at t_end), seasonal amplitude, rms, predict()."""
    t = daily["decimal_year"].values; y = daily["D_dd"].values
    if len(t) < degree + 2 * harmonics + 2:
        return None
    t0 = t0 if t0 is not None else np.round(t.mean(), 1)
    tt = t - t0
    cols = [tt ** p for p in range(degree + 1)]
    for k in range(1, harmonics + 1):
        cols += [np.cos(2 * np.pi * k * t), np.sin(2 * np.pi * k * t)]
    A = np.column_stack(cols)
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    resid = y - A @ coef

    def predict(tn):
        tn = np.asarray(tn, float); x = tn - t0
        c = [x ** p for p in range(degree + 1)]
        for k in range(1, harmonics + 1):
            c += [np.cos(2 * np.pi * k * tn), np.sin(2 * np.pi * k * tn)]
        return np.column_stack(c) @ coef

    def rate(tn):
        x = tn - t0
        return sum(p * coef[p] * x ** (p - 1) for p in range(1, degree + 1)) * 60

    amp = [float(np.hypot(coef[degree + 1 + 2 * i], coef[degree + 2 + 2 * i]) * 60) for i in range(harmonics)]
    return dict(coef=coef, t0=t0, rms_arcmin=float(resid.std() * 60), rate_end=float(rate(t.max())),
                seasonal_amp_arcmin=amp, predict=predict, rate=rate, resid=resid)


# ----------------------------------------------------------------------------- model comparison
def model_vs_measured(daily: pd.DataFrame, lat, lon, h_km=0.0, models=("WMMHR", "WMM", "IGRF")) -> pd.DataFrame:
    out = daily.copy()
    for m in models:
        ts = E.time_series(lat, lon, h_km, out["decimal_year"].values, m)
        out[f"model_{m}"] = ts["D"].values
        out[f"delta_{m}"] = out[f"model_{m}"] - out["D_dd"]
    return out


def model_series(lat, lon, h_km, t_start, t_end, model="IGRF", step=0.25):
    info = E.MODEL_INFO[model]
    ts = np.arange(max(t_start, info["start"]), min(t_end, info["end"]) + 1e-9, step)
    if len(ts) == 0:
        return pd.DataFrame(columns=["decimal_year", "D"])
    return E.time_series(lat, lon, h_km, ts, model)[["decimal_year", "D"]]
