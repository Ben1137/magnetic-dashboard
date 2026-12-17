"""GEM 5-point site check: total field F at the centre and 4 points N/E/S/W at distance d.

A site is magnetically clean when no point differs from the centre by the tolerance (default 10 nT,
≈ 1' of declination at Bar Giora's H ≈ 30 170 nT). If the centre is read again at the end, the
time variation of the field during the check is removed linearly before comparing.
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from core import gem as G

POSITIONS = ["C", "N", "E", "S", "W", "C2"]
OFFSETS = {"C": (0, 0), "N": (0, 1), "E": (1, 0), "S": (0, -1), "W": (-1, 0), "C2": (0, 0)}


def _t(v) -> float | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = dt.datetime.fromisoformat(str(v))
    return t.timestamp()


def grade(abs_dF: float, tol_nT: float) -> str:
    """pass: below 70 % of the tolerance · marginal: up to the tolerance · fail: above it."""
    return "fail" if abs_dF > tol_nT else ("marginal" if abs_dF > 0.7 * tol_nT else "pass")


def evaluate(readings: dict, distance_m: float = 5.0, tol_nT: float = 10.0, H: float = 30170.0) -> dict:
    """readings: {pos: {"values": [F...], "t": iso time or seconds}} for pos in C, N, E, S, W and optional C2."""
    pts: dict[str, dict] = {}
    for pos in POSITIONS:
        r = readings.get(pos) or {}
        vals = [float(v) for v in (r.get("values") or []) if v not in (None, "") and np.isfinite(float(v))]
        if not vals:
            continue
        pts[pos] = {"mean": float(np.mean(vals)), "n": len(vals), "spread": float(np.ptp(vals)) if len(vals) > 1 else 0.0,
                    "t": _t(r.get("t")), "values": vals}
    missing = [p for p in POSITIONS[:5] if p not in pts]
    if missing:
        return {"complete": False, "missing": missing, "points": pts}
    c0 = pts["C"]
    drift_rate, drift_total, drift_ok = 0.0, None, None
    if "C2" in pts:
        drift_total = pts["C2"]["mean"] - c0["mean"]
        t0, t1 = c0["t"], pts["C2"]["t"]
        if t0 is not None and t1 is not None and t1 > t0:
            drift_rate = drift_total / (t1 - t0)                       # nT per second
        drift_ok = abs(drift_total) <= tol_nT / 2
    rows = []
    for pos in ("N", "E", "S", "W"):
        p = pts[pos]
        corr = 0.0
        if drift_rate and p["t"] is not None and c0["t"] is not None:
            corr = drift_rate * (p["t"] - c0["t"])
        elif "C2" in pts and drift_total is not None and (p["t"] is None or c0["t"] is None):
            # no times: assume the points were read evenly between the two centre readings
            corr = drift_total * (("N", "E", "S", "W").index(pos) + 1) / 5
        d = p["mean"] - corr - c0["mean"]
        rows.append({"pos": pos, "F": p["mean"], "drift_corr_nT": corr, "dF_nT": d, "abs_dF_nT": abs(d), "n": p["n"], "spread_nT": p["spread"],
                     "dx": OFFSETS[pos][0] * distance_m, "dy": OFFSETS[pos][1] * distance_m,
                     "status": grade(abs(d), tol_nT)})
    dF = {r["pos"]: r["dF_nT"] for r in rows}
    gx = (dF["E"] - dF["W"]) / (2 * distance_m)
    gy = (dF["N"] - dF["S"]) / (2 * distance_m)
    worst = max(rows, key=lambda r: r["abs_dF_nT"])
    unstable = [pos for pos, p in pts.items() if p["spread"] > tol_nT / 2]
    max_d = worst["abs_dF_nT"]
    status = grade(max_d, tol_nT)
    if drift_ok is False and status == "pass":
        status = "marginal"
    return {"complete": True, "points": pts, "rows": rows, "status": status, "max_dF_nT": max_d, "worst": worst["pos"],
            "gradient_nT_m": {"east": gx, "north": gy, "total": float(np.hypot(gx, gy)),
                              "azimuth_deg": float(np.degrees(np.arctan2(gx, gy)) % 360)},
            "range_nT": float(np.ptp([c0["mean"]] + [r["F"] - r["drift_corr_nT"] for r in rows])),
            "dD_arcmin_max": float(G.nT_to_arcmin(max_d, H)), "drift_total_nT": drift_total, "drift_ok": drift_ok,
            "unstable": unstable, "tol_nT": tol_nT, "distance_m": distance_m, "H": H}
