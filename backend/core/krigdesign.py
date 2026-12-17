"""Kriging diagnostics and survey design with a FIXED variogram (the one fitted to all points).

* LOOCV: each point is predicted from all the others with the same variogram. Gives the error and the
  kriging sigma at the point, and the standardized error z = error / sigma. A good model has mean z ≈ 0
  and RMS z ≈ 1; |z| > 2.5 marks a point that disagrees with its neighbours.
* Kriging variance depends only on where the points are, not on their values, so the effect of a new
  station can be computed before anyone goes to the field. New sites are picked greedily: each time the
  candidate node with the largest sigma is added as a station and the variance is recomputed.
* Re-survey ranking of existing stations: disagreement with neighbours (|z|), age of the last
  measurement, and isolation (sigma at the point without it = how much the map relies on it).
Coordinates are ITM kilometres throughout.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import ConvexHull, Delaunay, cKDTree


class FixedOK:
    """Ordinary kriging with a given variogram function gamma(h)."""

    def __init__(self, x: np.ndarray, y: np.ndarray, gamma):
        self.x, self.y, self.gamma = np.asarray(x, float), np.asarray(y, float), gamma
        n = len(self.x)
        d = np.hypot(self.x[:, None] - self.x[None, :], self.y[:, None] - self.y[None, :])
        A = np.ones((n + 1, n + 1))
        A[:n, :n] = gamma(d)
        np.fill_diagonal(A[:n, :n], 0.0)
        A[n, n] = 0.0
        self.A = A
        self._pinv = None

    def _solve(self, B: np.ndarray) -> np.ndarray:
        try:
            return np.linalg.solve(self.A, B)
        except np.linalg.LinAlgError:              # duplicate locations -> singular; least squares is still fine
            if self._pinv is None:
                self._pinv = np.linalg.pinv(self.A)
            return self._pinv @ B

    def weights(self, gx: np.ndarray, gy: np.ndarray, exact: bool = True) -> tuple[np.ndarray, np.ndarray]:
        """Kriging weights (n x m) and variance (m) at target points.
        exact=False treats the nugget as measurement noise of a NEW reading at the target: a target on top of a
        station keeps gamma(0+) = nugget, so it is not 'known exactly' from a different reading at the same place."""
        n = len(self.x)
        d0 = np.hypot(self.x[:, None] - np.asarray(gx)[None, :], self.y[:, None] - np.asarray(gy)[None, :])
        g0 = self.gamma(np.maximum(d0, 1e-9) if not exact else d0)
        if exact:
            g0[d0 == 0] = 0.0
        B = np.vstack([g0, np.ones((1, g0.shape[1]))])
        S = self._solve(B)
        var = np.einsum("ij,ij->j", S, B)          # λ'γ0 + μ
        return S[:n], np.maximum(var, 0.0)

    def predict(self, v: np.ndarray, gx, gy, exact: bool = True) -> tuple[np.ndarray, np.ndarray]:
        w, var = self.weights(np.atleast_1d(gx), np.atleast_1d(gy), exact)
        return np.asarray(v, float) @ w, np.sqrt(var)


def variogram_function(ok_obj):
    """gamma(h) from a fitted pykrige OrdinaryKriging object."""
    f, p = ok_obj.variogram_function, ok_obj.variogram_model_parameters
    return lambda h: f(p, np.asarray(h, float))


def loocv(x, y, v, gamma) -> pd.DataFrame:
    x, y, v = (np.asarray(a, float) for a in (x, y, v))
    n = len(v)
    pred, sig = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        m = np.ones(n, bool)
        m[i] = False
        ok = FixedOK(x[m], y[m], gamma)
        z, s = ok.predict(v[m], x[i], y[i], exact=False)
        pred[i], sig[i] = z[0], s[0]
    err = pred - v
    with np.errstate(divide="ignore", invalid="ignore"):
        zs = np.where(sig > 0, err / sig, np.nan)
    d, j = cKDTree(np.column_stack([x, y])).query(np.column_stack([x, y]), k=2) if n > 1 else (np.full((n, 2), np.inf), np.zeros((n, 2), int))
    return pd.DataFrame({"predicted": pred, "loo_error": err, "loo_sigma": sig, "z": zs, "nearest_km": d[:, 1], "nearest_idx": j[:, 1]})


def loocv_stats(cv: pd.DataFrame) -> dict:
    e, z = cv["loo_error"].to_numpy(float), cv["z"].to_numpy(float)
    e, z = e[np.isfinite(e)], z[np.isfinite(z)]
    if not e.size:
        return {"n": 0}
    return {"n": int(e.size), "me": float(e.mean()), "rmse": float(np.sqrt((e ** 2).mean())), "mae": float(np.abs(e).mean()),
            "mean_z": float(z.mean()) if z.size else None, "rms_z": float(np.sqrt((z ** 2).mean())) if z.size else None,
            "n_outliers": int((np.abs(z) > 2.5).sum())}


def inside_hull(px, py, gx, gy) -> np.ndarray:
    """True for targets inside the convex hull of the stations (keeps suggestions off the sea and abroad)."""
    pts = np.column_stack([px, py])
    if len(pts) < 3:
        return np.ones(len(gx), bool)
    hull = Delaunay(pts[ConvexHull(pts).vertices])
    return hull.find_simplex(np.column_stack([gx, gy])) >= 0


def greedy_new_sites(px, py, gamma, cx, cy, k: int = 10, min_sep_km: float = 8.0) -> pd.DataFrame:
    """Pick k candidate nodes that each time have the largest kriging sigma, adding each as a station."""
    px, py, cx, cy = (np.asarray(a, float) for a in (px, py, cx, cy))
    rows = []
    sx, sy = px.copy(), py.copy()
    alive = np.ones(len(cx), bool)
    for step in range(k):
        _, var = FixedOK(sx, sy, gamma).weights(cx, cy)
        sig = np.sqrt(var)
        sig_masked = np.where(alive, sig, -1)
        j = int(np.argmax(sig_masked))
        if sig_masked[j] <= 0:
            break
        rows.append({"rank": step + 1, "x_km": cx[j], "y_km": cy[j], "sigma_before": float(sig[j]),
                     "max_sigma_before": float(sig[alive].max()), "mean_sigma_before": float(sig.mean())})
        sx, sy = np.append(sx, cx[j]), np.append(sy, cy[j])
        alive &= np.hypot(cx - cx[j], cy - cy[j]) >= min_sep_km
    if rows:
        _, var = FixedOK(sx, sy, gamma).weights(cx, cy)
        after = np.sqrt(var)
        for r in rows:
            r["mean_sigma_after_all"] = float(after.mean())
            r["max_sigma_after_all"] = float(after.max())
    out = pd.DataFrame(rows)
    if not out.empty:
        d, i = cKDTree(np.column_stack([px, py])).query(out[["x_km", "y_km"]].to_numpy())
        out["nearest_idx"], out["nearest_km"] = i, d
    return out


def resurvey_ranking(cv: pd.DataFrame, years_since: np.ndarray, isolation_sigma: np.ndarray,
                     z_limit: float = 2.5, old_years: float = 10.0, dup_km: float = 0.05) -> pd.DataFrame:
    """Score = disagreement + age + isolation, each scaled to about 0..1, with the reasons spelled out."""
    z = np.abs(cv["z"].to_numpy(float))
    age = np.asarray(years_since, float)
    iso = np.asarray(isolation_sigma, float)
    iso_ref = np.nanpercentile(iso, 90) if np.isfinite(iso).any() else 1.0
    s_z = np.clip(np.nan_to_num(z) / (2 * z_limit), 0, 1)
    s_age = np.clip(np.nan_to_num(age) / (2 * old_years), 0, 1)
    s_iso = np.clip(np.nan_to_num(iso) / (iso_ref or 1.0), 0, 1)
    score = 0.5 * s_z + 0.3 * s_age + 0.2 * s_iso
    near = cv["nearest_km"].to_numpy(float) if "nearest_km" in cv else np.full(len(z), np.inf)
    reasons = []
    for zi, ai, ii, nk in zip(z, age, iso, near):
        r = ["duplicate"] if nk < dup_km else []
        if np.isfinite(zi) and zi > z_limit:
            r.append("disagrees")
        if np.isfinite(ai) and ai >= old_years:
            r.append("old")
        if np.isfinite(ii) and ii >= iso_ref:
            r.append("key")
        reasons.append(r)
    return pd.DataFrame({"score": score, "s_disagree": s_z, "s_age": s_age, "s_key": s_iso, "reasons": reasons})
