"""Three norths at a point: true north, ITM grid north (EPSG:2039) and magnetic north.

Conventions (all angles in degrees, clockwise / east positive):
  * D       = declination, the true azimuth of magnetic north.
  * gamma   = grid convergence, the true azimuth of grid north. For a transverse Mercator grid
              gamma ≈ (lon − lon0)·sin(lat), lon0 = 35.2045° for ITM: negative west of the central
              meridian (Bar Giora, Jerusalem, Tel Aviv), positive east of it.
  * grid bearing = true bearing − gamma
  * GM angle = D − gamma = grid azimuth of magnetic north (the "grid-magnetic angle" printed on maps);
    grid bearing = magnetic (compass) bearing + GM.
"""
from __future__ import annotations

import numpy as np
from pyproj import Proj

from core import spatial as S

ITM_LON0 = 35.2045169444444
_ITM = Proj("EPSG:2039")


def in_itm_area(lat: float, lon: float) -> bool:
    return 28 < lat < 35 and 32 < lon < 38


def convergence(lat: float, lon: float) -> float | None:
    """ITM grid convergence gamma = true azimuth of grid north [deg]; None outside the ITM area.
    pyproj's meridian_convergence uses this sign (checked against the grid azimuth of a true-north step in the tests)."""
    if not in_itm_area(lat, lon):
        return None
    return float(_ITM.get_factors(lon, lat).meridian_convergence)


def grid_azimuth_of_true_north(lat: float, lon: float, step_deg: float = 1e-3) -> float:
    """Numerical check: grid azimuth [deg] of a short step due north (= −gamma)."""
    e0, n0 = S.wgs_to_itm(lat, lon)
    e1, n1 = S.wgs_to_itm(lat + step_deg, lon)
    return float(np.degrees(np.arctan2(e1 - e0, n1 - n0)))


def norths(lat: float, lon: float, D: float, annual_change_arcmin: float | None = None) -> dict:
    g = convergence(lat, lon)
    gm = None if g is None else D - g
    return {"lat": lat, "lon": lon, "D": D, "gamma": g, "gm_angle": gm,
            "annual_change_arcmin": annual_change_arcmin,
            # azimuths of the three lines relative to grid north, for drawing on a grid map
            "grid_az": {"true": None if g is None else -g, "grid": 0.0, "magnetic": gm}}

