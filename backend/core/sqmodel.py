"""
Combined declination model and normalization of each reading to a fixed reference hour.

    D(t) = (a0 + a1·τ [+ a2·τ²])                       secular drift of the core field, τ = t − t0 [years]
         + Σk [ck cos(2πk t) + sk sin(2πk t)]           seasonal wave (period 365.25 d)
         + Σh [ph cos(2πh LT/24) + qh sin(2πh LT/24)]   diurnal Sq wave, LT = solar local time [h]
         + (optional) annual modulation of the first diurnal harmonic (Sq is ~2–3× larger in summer)

LT = UTC + longitude/15. Readings are taken in a narrow morning window (05:30–09:30 local), so the 24-hour
harmonics are only partly determined by the readings themselves (with BGY 2020–2024 data one diurnal harmonic is
stable, ~4' half-amplitude; two harmonics or the modulation terms are not – hence the defaults); the diurnal (and modulation) coefficients are
ridge-regularized, with the strength chosen by generalized cross-validation (GCV). The output says how well the
diurnal part is constrained (LT coverage, condition number, coefficient standard errors).

Alternative ('curve' mode): an Sq curve per month (ΔD vs LT, e.g. from quiet days at a reference observatory,
stored in geomag.sq_curve) replaces the fitted diurnal part.

Normalization: D_norm = D_obs − [Sq(LT_obs, t) − Sq(LT_ref, t)]  -> the value the reading would have had at the
reference hour (default 02:00 local, the quiet night base).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def solar_lt(t_utc: pd.Series, lon: float) -> np.ndarray:
    """Solar (mean) local time in hours for naive-UTC timestamps."""
    t = pd.to_datetime(t_utc)
    h = t.dt.hour + t.dt.minute / 60 + t.dt.second / 3600
    return ((h + lon / 15.0) % 24).to_numpy(float)


def decimal_year(t: pd.Series) -> np.ndarray:
    t = pd.to_datetime(t)
    y = t.dt.year
    start = pd.to_datetime(y.astype(str) + "-01-01")
    end = pd.to_datetime((y + 1).astype(str) + "-01-01")
    return (y + (t - start) / (end - start)).to_numpy(float)


def _design(t, lt, t0, degree, ks, hd, modulation):
    tau = t - t0
    cols, names, groups = [], [], []
    for p in range(degree + 1):
        cols.append(tau ** p); names.append(f"a{p}"); groups.append("secular")
    for k in range(1, ks + 1):
        cols += [np.cos(2 * np.pi * k * t), np.sin(2 * np.pi * k * t)]
        names += [f"season_c{k}", f"season_s{k}"]; groups += ["seasonal", "seasonal"]
    for h in range(1, hd + 1):
        w = 2 * np.pi * h * lt / 24
        cols += [np.cos(w), np.sin(w)]
        names += [f"diurnal_c{h}", f"diurnal_s{h}"]; groups += ["diurnal", "diurnal"]
    if modulation and hd >= 1:
        w = 2 * np.pi * lt / 24; a = 2 * np.pi * t
        cols += [np.cos(a) * np.cos(w), np.cos(a) * np.sin(w), np.sin(a) * np.cos(w), np.sin(a) * np.sin(w)]
        names += ["mod_cc", "mod_cs", "mod_sc", "mod_ss"]; groups += ["modulation"] * 4
    return np.column_stack(cols), names, groups


def _diurnal_part(coef: dict, t, lt, hd, modulation):
    """Sq(LT, t) from the fitted coefficients (arcmin if coef are in arcmin)."""
    t = np.asarray(t, float); lt = np.asarray(lt, float)
    out = np.zeros(np.broadcast(t, lt).shape)
    for h in range(1, hd + 1):
        w = 2 * np.pi * h * lt / 24
        out = out + coef.get(f"diurnal_c{h}", 0) * np.cos(w) + coef.get(f"diurnal_s{h}", 0) * np.sin(w)
    if modulation and hd >= 1:
        w = 2 * np.pi * lt / 24; a = 2 * np.pi * t
        out = out + (coef.get("mod_cc", 0) * np.cos(a) * np.cos(w) + coef.get("mod_cs", 0) * np.cos(a) * np.sin(w)
                     + coef.get("mod_sc", 0) * np.sin(a) * np.cos(w) + coef.get("mod_ss", 0) * np.sin(a) * np.sin(w))
    return out


def _ridge(A, y, pen, lam):
    """Ridge on the columns flagged in `pen` (columns standardized first). Returns coef, hat-trace, cov factor."""
    sd = A.std(axis=0); sd[sd == 0] = 1.0
    sd[~pen] = 1.0                      # keep secular/seasonal unscaled (not penalized anyway)
    As = A / sd
    P = np.diag(pen.astype(float)) * lam * len(y)
    M = As.T @ As + P
    Minv = np.linalg.pinv(M)
    cs = Minv @ As.T @ y
    H_tr = float(np.trace(As @ Minv @ As.T))
    return cs / sd, H_tr, Minv / np.outer(sd, sd)


def curve_correction(curve: pd.DataFrame, month: np.ndarray, lt: np.ndarray) -> np.ndarray:
    """Interpolate an Sq curve table (month, lt_hour, dD_arcmin) at (month, LT); periodic in LT."""
    out = np.full(len(lt), np.nan)
    for m in np.unique(month):
        c = curve[curve["month"] == m].sort_values("lt_hour")
        if c.empty:
            c = curve.groupby("lt_hour", as_index=False)["dD_arcmin"].mean().sort_values("lt_hour")
        x = np.r_[c["lt_hour"].values - 24, c["lt_hour"].values, c["lt_hour"].values + 24]
        v = np.tile(c["dD_arcmin"].values, 3)
        sel = month == m
        out[sel] = np.interp(lt[sel], x, v)
    return out


def fit(obs: pd.DataFrame, lon: float, *, degree: int = 1, seasonal: int = 2, diurnal: int = 1, modulation: bool = False,
        ridge: float | str = "auto", ref_hour_local: float = 2.0, tz_offset_h: float = 2.0, curve: pd.DataFrame | None = None) -> dict:
    """obs needs columns: t_utc, D_dd (only readings in use). Returns model, per-reading normalization and curves.
    ref_hour_local is converted to solar LT with the standard-time offset of the observers (Israel: UTC+2)."""
    o = obs.dropna(subset=["t_utc", "D_dd"]).copy()
    n_par = degree + 1 + 2 * seasonal + (0 if curve is not None else 2 * diurnal + (4 if modulation and diurnal else 0))
    if len(o) < n_par + 3:
        raise ValueError(f"Not enough readings for this model ({len(o)} readings, {n_par} parameters)")
    t = decimal_year(o["t_utc"]); lt = solar_lt(o["t_utc"], lon)
    t0 = float(np.round(t.mean(), 1))
    y = o["D_dd"].to_numpy(float) * 60.0                     # arcmin
    ref_lt = (ref_hour_local - tz_offset_h + lon / 15.0) % 24
    month = pd.to_datetime(o["t_utc"]).dt.month.to_numpy()

    if curve is not None and not curve.empty:
        sq_obs = curve_correction(curve, month, lt)
        sq_ref = curve_correction(curve, month, np.full(len(lt), ref_lt))
        A, names, groups = _design(t, lt, t0, degree, seasonal, 0, False)
        coef_v, *_ = np.linalg.lstsq(A, y - sq_obs, rcond=None)
        fitted = A @ coef_v + sq_obs
        H_tr, cov_f, lam, hd, mod = float(A.shape[1]), np.linalg.pinv(A.T @ A), 0.0, 0, False
        mode = "curve"
    else:
        A, names, groups = _design(t, lt, t0, degree, seasonal, diurnal, modulation)
        pen = np.array([g in ("diurnal", "modulation") for g in groups])
        lams = [0.0, 1e-4, 1e-3, 1e-2, 0.03, 0.1, 0.3, 1.0, 3.0] if ridge == "auto" else [float(ridge)]
        best = None
        for L in lams:
            c, tr, cf = _ridge(A, y, pen, L)
            r = y - A @ c
            gcv = len(y) * float(r @ r) / max(len(y) - tr, 1e-6) ** 2
            if best is None or gcv < best[0]:
                best = (gcv, L, c, tr, cf)
        _, lam, coef_v, H_tr, cov_f = best
        fitted = A @ coef_v
        hd, mod = diurnal, modulation
        cd = dict(zip(names, coef_v))
        sq_obs = _diurnal_part(cd, t, lt, hd, mod)
        sq_ref = _diurnal_part(cd, t, np.full(len(lt), ref_lt), hd, mod)
        mode = "fit"
    resid = y - fitted
    dof = max(len(y) - H_tr, 1.0)
    s2 = float(resid @ resid) / dof
    cov = cov_f * s2
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    coef = dict(zip(names, coef_v))
    corr = sq_obs - sq_ref                                  # arcmin to subtract
    o["lt_solar"] = lt
    o["sq_at_reading_arcmin"] = sq_obs
    o["sq_correction_arcmin"] = corr
    o["D_norm"] = (y - corr) / 60.0
    o["resid_arcmin"] = resid
    o["partial_diurnal_arcmin"] = y - (fitted - sq_obs)     # data minus secular+seasonal: what the diurnal part explains

    # curves for plots
    lt_grid = np.linspace(0, 24, 97)
    mid = t0 % 1
    if mode == "fit":
        sq_curve = {lbl: _diurnal_part(coef, np.floor(t0) + frac, lt_grid, hd, mod).tolist()
                    for lbl, frac in ((("winter", 0.04), ("equinox", 0.22), ("summer", 0.54)) if mod else (("summer", mid),))}
    else:
        sq_curve = {lbl: curve_correction(curve, np.full(len(lt_grid), m), lt_grid).tolist() for lbl, m in (("winter", 1), ("equinox", 3), ("summer", 7))}
    yr = np.linspace(0, 1, 73)
    seas = np.zeros_like(yr)
    for k in range(1, seasonal + 1):
        seas += coef[f"season_c{k}"] * np.cos(2 * np.pi * k * yr) + coef[f"season_s{k}"] * np.sin(2 * np.pi * k * yr)
    amp_season = float((seas.max() - seas.min()) / 2)
    amp_diurnal = float((np.max(sq_curve["summer"]) - np.min(sq_curve["summer"])) / 2)
    rate = coef.get("a1", 0.0) + (2 * coef.get("a2", 0.0) * (t.max() - t0) if degree >= 2 else 0.0)

    cov_ok = np.ptp(lt) if len(lt) else 0
    # standard error of the correction for each reading (diurnal coefficients only)
    if mode == "fit":
        idx = [i for i, g in enumerate(groups) if g in ("diurnal", "modulation")]
        G = np.zeros((len(o), len(idx)))
        for j, i in enumerate(idx):
            e = dict.fromkeys(names, 0.0); e[names[i]] = 1.0
            G[:, j] = _diurnal_part(e, t, lt, hd, mod) - _diurnal_part(e, t, np.full(len(lt), ref_lt), hd, mod)
        C = cov[np.ix_(idx, idx)]
        o["sq_correction_se_arcmin"] = np.sqrt(np.maximum(np.einsum("ij,jk,ik->i", G, C, G), 0))
    else:
        o["sq_correction_se_arcmin"] = np.nan
    cond = float(np.linalg.cond(A / np.where(A.std(axis=0) == 0, 1, A.std(axis=0))))
    warn = []
    if mode == "fit" and cov_ok < 8:
        warn.append("lt_coverage")
    if mode == "fit" and lam > 0:
        warn.append("regularized")
    return {
        "mode": mode, "n": int(len(o)), "t0": t0, "ridge": lam, "edf": H_tr, "rms_arcmin": float(np.sqrt(s2)),
        "rate_arcmin_yr": float(rate), "seasonal_amp_arcmin": amp_season, "diurnal_amp_summer_arcmin": amp_diurnal,
        "lt_min": float(lt.min()), "lt_max": float(lt.max()), "lt_span_h": float(cov_ok), "ref_lt_solar": float(ref_lt),
        "condition": cond, "warnings": warn,
        "coef": [{"name": nm, "group": g, "value": float(v), "se": float(s)} for nm, g, v, s in zip(names, groups, coef_v, se)],
        "readings": o, "lt_grid": lt_grid.tolist(), "sq_curve": sq_curve,
        "season_curve": {"doy": (yr * 365.25).tolist(), "dD_arcmin": seas.tolist()},
    }


def hour_effect(obs: pd.DataFrame, lon: float, detrend_window_days: int = 90) -> pd.DataFrame:
    """Model-free check: residual from a rolling median (secular+seasonal) vs observer local hour, binned."""
    o = obs.dropna(subset=["datetime", "D_dd"]).sort_values("datetime").copy()
    base = o.set_index("datetime")["D_dd"].rolling(f"{detrend_window_days}D", center=True, min_periods=3).median()
    o["resid_arcmin"] = (o["D_dd"].values - base.values) * 60
    o["hour"] = pd.to_datetime(o["datetime"]).dt.hour + pd.to_datetime(o["datetime"]).dt.minute / 60
    o = o[pd.to_datetime(o["datetime"]).dt.time != pd.Timestamp("00:00").time()]
    o["bin"] = (o["hour"] * 2).round() / 2
    g = o.groupby("bin")["resid_arcmin"].agg(["mean", "std", "count"]).reset_index()
    return g.rename(columns={"bin": "local_hour", "mean": "mean_resid_arcmin", "std": "std_arcmin", "count": "n"})
