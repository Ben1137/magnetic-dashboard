"""
Local geomagnetic model engine (no internet / no NOAA API key needed).

Implements the spherical-harmonic synthesis used by NOAA's calculators for:
  * WMM-2025   (World Magnetic Model, degree 12, valid 2025.0-2030.0)
  * WMMHR-2025 (World Magnetic Model High Resolution, degree 133, crustal field)
  * IGRF-14    (International Geomagnetic Reference Field, 1900.0-2030.0)
  * WMM-2020   (previous WMM, 2020.0-2025.0, for historic comparisons)

Coefficient files (official NOAA / IAGA releases) are in geomag/models/.
When NOAA publishes a new model (e.g. WMM-2030 / IGRF-15) just drop the new
.COF/.shc file into that folder and register it in MODEL_FILES below.

Conventions (same as NOAA):
  X north, Y east, Z down [nT]; D, I in degrees (D east positive);
  secular variation per year; D/I SV returned in arc-minutes per year.
Accuracy check vs NOAA reference code: see tests/test_engine.py.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")

# WGS-84 ellipsoid and geomagnetic reference radius
A_WGS84 = 6378.137
F_WGS84 = 1 / 298.257223563
B_WGS84 = A_WGS84 * (1 - F_WGS84)
R_REF = 6371.2

# Error models published with the models (NOAA technical reports)
ERROR_MODELS = {
    "WMM": {"X": 137, "Y": 89, "Z": 141, "H": 133, "F": 138, "I": 0.20, "D_OFFSET": 0.26, "D_COEF": 5417},
    "WMMHR": {"X": 135, "Y": 85, "Z": 134, "H": 130, "F": 134, "I": 0.19, "D_OFFSET": 0.25, "D_COEF": 5205},
}

MODEL_INFO = {
    "WMMHR": dict(label="WMMHR-2025 (רזולוציה גבוהה, 2025-2030)", file="WMMHR_2025.COF", kind="cof", start=2025.0, end=2030.0),
    "WMM": dict(label="WMM-2025 (2025-2030)", file="WMM_2025.COF", kind="cof", start=2025.0, end=2030.0),
    "IGRF": dict(label="IGRF-14 (1900-2030)", file="IGRF14.shc", kind="shc", start=1900.0, end=2030.0),
    "WMM2020": dict(label="WMM-2020 (2020-2025, היסטורי)", file="WMM_2020.COF", kind="cof", start=2020.0, end=2025.0),
}


# --------------------------------------------------------------------------- loaders
@dataclass
class SHModel:
    name: str
    nmax: int
    # for COF models: single epoch + SV
    epoch: float | None = None
    g: np.ndarray | None = None
    h: np.ndarray | None = None
    gdot: np.ndarray | None = None
    hdot: np.ndarray | None = None
    # for SHC models: list of epochs with coefficients
    epochs: np.ndarray | None = None
    G: np.ndarray | None = None  # shape (n_epochs, nmax+1, nmax+1)
    H: np.ndarray | None = None
    start: float = 0.0
    end: float = 0.0

    def coeffs(self, t: float):
        """Return (g, h, gdot, hdot) at decimal year t."""
        if self.epochs is None:
            dtt = t - self.epoch
            return self.g + dtt * self.gdot, self.h + dtt * self.hdot, self.gdot, self.hdot
        ep = self.epochs
        if t >= ep[-1]:
            # IGRF: last column is SV-predicted value at end epoch -> linear between last two
            i = len(ep) - 2
        else:
            i = int(np.clip(np.searchsorted(ep, t, side="right") - 1, 0, len(ep) - 2))
        span = ep[i + 1] - ep[i]
        gd = (self.G[i + 1] - self.G[i]) / span
        hd = (self.H[i + 1] - self.H[i]) / span
        return self.G[i] + (t - ep[i]) * gd, self.H[i] + (t - ep[i]) * hd, gd, hd


def _load_cof(path: str, name: str) -> SHModel:
    rows = []
    with open(path) as fh:
        header = fh.readline().split()
        epoch = float(header[0])
        for line in fh:
            p = line.split()
            if len(p) < 6 or p[0].startswith("9999"):
                break
            rows.append([float(v) for v in p[:6]])
    arr = np.array(rows)
    nmax = int(arr[:, 0].max())
    g = np.zeros((nmax + 1, nmax + 1)); h = np.zeros_like(g)
    gd = np.zeros_like(g); hd = np.zeros_like(g)
    for n, m, a, b, c, d in arr:
        n = int(n); m = int(m)
        g[n, m], h[n, m], gd[n, m], hd[n, m] = a, b, c, d
    return SHModel(name, nmax, epoch=epoch, g=g, h=h, gdot=gd, hdot=hd, start=epoch, end=epoch + 5)


def _load_shc(path: str, name: str) -> SHModel:
    with open(path) as fh:
        lines = [l for l in fh if not l.startswith("#")]
    head = lines[0].split()
    nmax = int(head[1])
    epochs = np.array([float(v) for v in lines[1].split()])
    G = np.zeros((len(epochs), nmax + 1, nmax + 1)); H = np.zeros_like(G)
    for line in lines[2:]:
        p = line.split()
        if len(p) < 3:
            continue
        n, m = int(p[0]), int(p[1])
        vals = np.array([float(v) for v in p[2:]])
        if m >= 0:
            G[:, n, m] = vals
        else:
            H[:, n, -m] = vals
    return SHModel(name, nmax, epochs=epochs, G=G, H=H, start=epochs[0], end=epochs[-1])


@lru_cache(maxsize=None)
def get_model(name: str) -> SHModel:
    info = MODEL_INFO[name]
    path = os.path.join(MODEL_DIR, info["file"])
    m = _load_cof(path, name) if info["kind"] == "cof" else _load_shc(path, name)
    m.start, m.end = info["start"], info["end"]
    return m


# --------------------------------------------------------------------------- time
def decimal_year(d) -> float:
    if isinstance(d, (int, float, np.floating)):
        return float(d)
    if isinstance(d, str):
        d = dt.date.fromisoformat(d[:10])
    if isinstance(d, dt.datetime):
        start = dt.datetime(d.year, 1, 1)
        length = (dt.datetime(d.year + 1, 1, 1) - start).total_seconds()
        return d.year + (d - start).total_seconds() / length
    doy = d.timetuple().tm_yday
    ndays = 366 if (d.year % 4 == 0 and (d.year % 100 != 0 or d.year % 400 == 0)) else 365
    return d.year + (doy - 1) / ndays


# --------------------------------------------------------------------------- core synthesis
def _geodetic_to_geocentric(lat_deg, h_km):
    lat = np.radians(lat_deg)
    a2, b2 = A_WGS84 ** 2, B_WGS84 ** 2
    clat, slat = np.cos(lat), np.sin(lat)
    rho = np.sqrt(a2 * clat ** 2 + b2 * slat ** 2)
    rc = np.sqrt(h_km ** 2 + 2 * h_km * rho + (a2 ** 2 * clat ** 2 + b2 ** 2 * slat ** 2) / rho ** 2)
    cd = (h_km + rho) / rc
    sd = (a2 - b2) / rho * clat * slat / rc
    # geocentric latitude: sin(lat_c) = sin(lat)*cd - cos(lat)*sd
    slat_c = slat * cd - clat * sd
    lat_c = np.arcsin(np.clip(slat_c, -1, 1))
    return rc, lat_c, cd, sd


def _synth(g, h, nmax, r, lat_c, lon_rad, secular=False):
    """Return geocentric X', Y', Z' (north, east, down)."""
    theta = np.pi / 2 - lat_c
    ct, st = np.cos(theta), np.sin(theta)
    st = np.where(np.abs(st) < 1e-10, 1e-10, st)
    npt = r.shape[0]
    X = np.zeros(npt); Y = np.zeros(npt); Z = np.zeros(npt)
    ar = R_REF / r
    arn = [ar ** (n + 2) for n in range(nmax + 1)]
    cosm = [np.cos(m * lon_rad) for m in range(nmax + 1)]
    sinm = [np.sin(m * lon_rad) for m in range(nmax + 1)]
    Pmm = np.ones(npt)
    for m in range(nmax + 1):
        if m == 1:
            Pmm = st.copy()
        elif m > 1:
            Pmm = Pmm * st * np.sqrt((2 * m - 1) / (2 * m))
        P_nm2 = np.zeros(npt)
        P_nm1 = Pmm
        for n in range(max(m, 1), nmax + 1):
            if n == m:
                P = Pmm
                P_prev = np.zeros(npt)
            else:
                P = ((2 * n - 1) * ct * P_nm1 - np.sqrt((n - 1) ** 2 - m ** 2) * P_nm2) / np.sqrt(n * n - m * m)
                P_prev = P_nm1
            dP = (n * ct * P - np.sqrt(n * n - m * m) * P_prev) / st
            gnm, hnm = g[n, m], h[n, m]
            if gnm != 0.0 or hnm != 0.0:
                cs = gnm * cosm[m] + hnm * sinm[m]
                sn = gnm * sinm[m] - hnm * cosm[m]
                X += arn[n] * cs * dP
                Y += arn[n] * m * sn * P / st
                Z -= (n + 1) * arn[n] * cs * P
            if n > m:
                P_nm2, P_nm1 = P_nm1, P
            else:
                P_nm2, P_nm1 = np.zeros(npt), P
    return X, Y, Z


def compute(lat, lon, alt_km=0.0, date=2026.0, model="WMMHR", alt_ref="msl"):
    """Compute the full magnetic field at one or many points.

    lat, lon: degrees (scalars or arrays, N/E positive). alt_km: height in km.
    alt_ref: 'msl' (mean sea level) or 'ellipsoid' (GPS). For Israel the geoid
             undulation is ~+17..+22 m; the effect on D is < 0.01'. We apply a
             constant 0.02 km when converting MSL->ellipsoid inside Israel's box.
    Returns dict of numpy arrays: X Y Z H F D I (+ dX ... dD dI SV, + uncertainties).
    """
    lat = np.atleast_1d(np.asarray(lat, float))
    lon = np.atleast_1d(np.asarray(lon, float))
    alt = np.broadcast_to(np.atleast_1d(np.asarray(alt_km, float)), lat.shape).copy()
    lat, lon = np.broadcast_arrays(lat, lon)
    alt = np.broadcast_to(alt, lat.shape)
    if alt_ref == "msl":
        in_il = (lat > 29) & (lat < 34) & (lon > 33.5) & (lon < 36.5)
        alt = alt + np.where(in_il, 0.02, 0.0)
    t = decimal_year(date)
    mdl = get_model(model)
    g, h, gd, hd = mdl.coeffs(t)
    rc, lat_c, cd, sd = _geodetic_to_geocentric(lat, alt)
    lonr = np.radians(lon)
    Xc, Yc, Zc = _synth(g, h, mdl.nmax, rc.ravel(), lat_c.ravel(), lonr.ravel())
    dXc, dYc, dZc = _synth(gd, hd, mdl.nmax, rc.ravel(), lat_c.ravel(), lonr.ravel())
    # rotate geocentric -> geodetic
    cdr, sdr = cd.ravel(), sd.ravel()
    X = Xc * cdr + Zc * sdr; Z = Zc * cdr - Xc * sdr; Y = Yc
    dX = dXc * cdr + dZc * sdr; dZ = dZc * cdr - dXc * sdr; dY = dYc
    H = np.hypot(X, Y); F = np.hypot(H, Z)
    D = np.degrees(np.arctan2(Y, X)); I = np.degrees(np.arctan2(Z, H))
    dH = (X * dX + Y * dY) / H
    dF = (X * dX + Y * dY + Z * dZ) / F
    dD = np.degrees((X * dY - Y * dX) / H ** 2) * 60.0  # arcmin / yr
    dI = np.degrees((H * dZ - Z * dH) / F ** 2) * 60.0
    shp = lat.shape
    out = dict(X=X, Y=Y, Z=Z, H=H, F=F, D=D, I=I, dX=dX, dY=dY, dZ=dZ, dH=dH, dF=dF, dD=dD, dI=dI)
    em = ERROR_MODELS["WMMHR" if model == "WMMHR" else "WMM"]
    out["uD"] = np.sqrt(em["D_OFFSET"] ** 2 + (em["D_COEF"] / H) ** 2)
    for k in ("X", "Y", "Z", "H", "F", "I"):
        out["u" + k] = np.full_like(H, em[k])
    out = {k: v.reshape(shp) for k, v in out.items()}
    out["decimal_year"] = t
    out["model"] = model
    out["in_validity"] = mdl.start <= t <= mdl.end
    return out


def point(lat, lon, alt_km=0.0, date=2026.0, model="WMMHR", alt_ref="msl"):
    """Single point convenience -> dict of floats."""
    r = compute(lat, lon, alt_km, date, model, alt_ref)
    return {k: (float(np.ravel(v)[0]) if isinstance(v, np.ndarray) else v) for k, v in r.items()}


# --------------------------------------------------------------------------- formatting helpers
def dd_to_dms(dd: float, sec_dec: int = 0):
    sign = -1 if dd < 0 else 1
    a = abs(dd)
    d = int(a); m = int((a - d) * 60); s = (a - d - m / 60) * 3600
    s = round(s, sec_dec)
    if s >= 60:
        s -= 60; m += 1
    if m >= 60:
        m -= 60; d += 1
    return sign, d, m, s


def fmt_dm(dd: float, pos="E", neg="W") -> str:
    """4.675 -> 4° 40' E  (NOAA style, rounded to the minute)."""
    sign, d, m, s = dd_to_dms(dd)
    tot = round((d + m / 60 + s / 3600) * 60)
    return f"{tot // 60}° {tot % 60}' {pos if sign > 0 else neg}"


def fmt_dms(dd: float, sec_dec=1) -> str:
    sign, d, m, s = dd_to_dms(dd, sec_dec)
    return f"{'-' if sign < 0 else ''}{d}° {m:02d}' {s:0{3 + sec_dec if sec_dec else 2}.{sec_dec}f}\""


def parse_angle(text) -> float:
    """Accept 4.675 / 4 40 30 / 4°40'30" / 4:40:30 -> decimal degrees."""
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip().upper()
    neg = s.startswith("-") or s.endswith("W") or s.endswith("S")
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    if not nums:
        raise ValueError(text)
    v = nums[0] + (nums[1] / 60 if len(nums) > 1 else 0) + (nums[2] / 3600 if len(nums) > 2 else 0)
    return -v if neg else v


def time_series(lat, lon, alt_km, times, model="IGRF", alt_ref="msl"):
    """Fast exact series at one location for many decimal-year times.
    The field is linear in time inside each model segment (WMM: one segment, IGRF: 5-year
    segments), so we synthesise X,Y,Z and their SV once per segment and extrapolate linearly.
    Returns DataFrame [decimal_year, X, Y, Z, H, F, D, I]. Times outside validity -> NaN."""
    import pandas as pd
    mdl = get_model(model)
    t = np.asarray([decimal_year(x) for x in np.atleast_1d(times)], float)
    out = np.full((len(t), 3), np.nan)
    if mdl.epochs is None:
        seg_bases = [mdl.epoch]
        seg_of = np.zeros(len(t), int)
    else:
        ep = mdl.epochs
        seg_of = np.clip(np.searchsorted(ep, t, side="right") - 1, 0, len(ep) - 2)
        seg_bases = list(ep[:-1])
    valid = (t >= mdl.start - 1e-9) & (t <= mdl.end + 1e-9)
    for s in np.unique(seg_of[valid]):
        base = seg_bases[s] if mdl.epochs is not None else mdl.epoch
        r = compute(lat, lon, alt_km, base + (1e-6 if mdl.epochs is not None else 0), model, alt_ref)
        idx = np.where(valid & (seg_of == s))[0]
        dtt = t[idx] - base
        out[idx, 0] = float(r["X"].ravel()[0]) + dtt * float(r["dX"].ravel()[0])
        out[idx, 1] = float(r["Y"].ravel()[0]) + dtt * float(r["dY"].ravel()[0])
        out[idx, 2] = float(r["Z"].ravel()[0]) + dtt * float(r["dZ"].ravel()[0])
    X, Y, Z = out.T
    H = np.hypot(X, Y)
    return pd.DataFrame(dict(decimal_year=t, X=X, Y=Y, Z=Z, H=H, F=np.hypot(H, Z),
                             D=np.degrees(np.arctan2(Y, X)), I=np.degrees(np.arctan2(Z, H))))
