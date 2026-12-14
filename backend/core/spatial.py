"""
Spatial tools: QGIS layer import, ITM<->WGS84, point-to-point comparison,
ordinary kriging grid, model grid and kriging-minus-model delta.
"""
from __future__ import annotations

import io
import os
import tempfile
import zipfile

import numpy as np
import pandas as pd
from pyproj import Geod, Transformer

from geomag import engine as E

ITM = "EPSG:2039"   # Israeli Transverse Mercator (Israel 1993 / Israeli TM Grid)
WGS = "EPSG:4326"
_to_wgs = Transformer.from_crs(ITM, WGS, always_xy=True)
_to_itm = Transformer.from_crs(WGS, ITM, always_xy=True)
GEOD = Geod(ellps="WGS84")


def itm_to_wgs(e, n):
    lon, lat = _to_wgs.transform(np.asarray(e, float), np.asarray(n, float))
    return lat, lon


def wgs_to_itm(lat, lon):
    e, n = _to_itm.transform(np.asarray(lon, float), np.asarray(lat, float))
    return e, n


# ----------------------------------------------------------------------------- layer import
def read_layer(uploaded_name: str, data: bytes, layer: str | None = None):
    """Read GeoPackage / zipped Shapefile / GeoJSON / KML / CSV(with E,N or lon,lat) into a
    GeoDataFrame in WGS84 with lon/lat columns. Returns (gdf, list_of_layers)."""
    import geopandas as gpd
    name = uploaded_name.lower()
    tmp = tempfile.mkdtemp()
    layers = []
    if name.endswith(".csv") or name.endswith(".xlsx"):
        df = pd.read_csv(io.BytesIO(data)) if name.endswith(".csv") else pd.read_excel(io.BytesIO(data))
        cols = {c.lower(): c for c in df.columns}
        if "lon" in cols and "lat" in cols:
            gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[cols["lon"]], df[cols["lat"]]), crs=WGS)
        else:
            e = cols.get("east") or cols.get("e") or cols.get("x"); n = cols.get("north") or cols.get("n") or cols.get("y")
            gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[e], df[n]), crs=ITM)
    else:
        path = os.path.join(tmp, os.path.basename(uploaded_name))
        with open(path, "wb") as fh:
            fh.write(data)
        if name.endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                z.extractall(tmp)
            shp = [os.path.join(dp, f) for dp, _, fs in os.walk(tmp) for f in fs if f.lower().endswith((".shp", ".gpkg", ".geojson"))]
            if not shp:
                raise ValueError("לא נמצא קובץ shp/gpkg בתוך ה-ZIP")
            path = shp[0]
        try:
            import pyogrio
            layers = [l[0] for l in pyogrio.list_layers(path)]
        except Exception:
            layers = []
        gdf = gpd.read_file(path, layer=layer) if layer else gpd.read_file(path)
        if gdf.crs is None:
            # ASSUMPTION: no CRS + large coordinates -> ITM
            b = gdf.total_bounds
            gdf = gdf.set_crs(ITM if b[0] > 1000 else WGS)
    gdf = gdf[gdf.geometry.notna()].copy()
    if not all(gdf.geom_type == "Point"):
        gdf["geometry"] = gdf.geometry.representative_point()
    itm = gdf.to_crs(ITM)
    gdf = gdf.to_crs(WGS)
    gdf["lon"] = gdf.geometry.x; gdf["lat"] = gdf.geometry.y
    gdf["itm_e"] = itm.geometry.x; gdf["itm_n"] = itm.geometry.y
    return gdf, layers


def points_from_meas(points_df: pd.DataFrame) -> pd.DataFrame:
    """QGISDATA_* sheet (ITM) -> DataFrame with lat/lon."""
    p = points_df.copy()
    p["lat"], p["lon"] = itm_to_wgs(p["itm_e"].values, p["itm_n"].values)
    return p


def numeric_fields(df: pd.DataFrame):
    skip = {"lat", "lon", "itm_e", "itm_n", "number", "node", "fid", "id", "geometry"}
    return [c for c in df.columns if c not in skip and pd.api.types.is_numeric_dtype(df[c])]


# ----------------------------------------------------------------------------- comparisons
def compare_points(p1: dict, p2: dict, field1: str, field2: str, model="WMMHR", date=2026.0):
    """Compare two (point, measurement) selections. Returns table rows."""
    az12, az21, dist = GEOD.inv(p1["lon"], p1["lat"], p2["lon"], p2["lat"])
    m1 = E.point(p1["lat"], p1["lon"], 0, date, model); m2 = E.point(p2["lat"], p2["lon"], 0, date, model)
    v1, v2 = float(p1[field1]), float(p2[field2])
    return {
        "מרחק [ק\"מ]": dist / 1000, "אזימוט 1→2 [°]": az12 % 360,
        "ערך נקודה 1 [°]": v1, "ערך נקודה 2 [°]": v2,
        "הפרש 2-1 [°]": v2 - v1, "הפרש 2-1 [']": (v2 - v1) * 60,
        f"מודל {model} נק' 1 [°]": m1["D"], f"מודל {model} נק' 2 [°]": m2["D"],
        "הפרש מודל 2-1 [']": (m2["D"] - m1["D"]) * 60,
        "שארית (מדוד-מודל) נק' 1 [']": (v1 - m1["D"]) * 60,
        "שארית (מדוד-מודל) נק' 2 [']": (v2 - m2["D"]) * 60,
        "גרדיאנט מדוד ['/ק\"מ]": (v2 - v1) * 60 / max(dist / 1000, 1e-6),
    }


# ----------------------------------------------------------------------------- kriging
def krige(lon, lat, values, grid_lon, grid_lat, variogram="spherical", nlags=12, use_itm=True):
    """Ordinary kriging. Works in ITM metres (isotropic distances) by default.
    Returns (z_grid, sigma_grid, krig_object)."""
    from pykrige.ok import OrdinaryKriging
    lon = np.asarray(lon, float); lat = np.asarray(lat, float); v = np.asarray(values, float)
    ok = np.isfinite(lon) & np.isfinite(lat) & np.isfinite(v)
    lon, lat, v = lon[ok], lat[ok], v[ok]
    if use_itm:
        x, y = wgs_to_itm(lat, lon); x = x / 1000; y = y / 1000  # km
        GL, GT = np.meshgrid(grid_lon, grid_lat)
        gx, gy = wgs_to_itm(GT.ravel(), GL.ravel())
        OK = OrdinaryKriging(x, y, v, variogram_model=variogram, nlags=nlags, enable_plotting=False)
        z, ss = OK.execute("points", gx / 1000, gy / 1000)
        z = np.asarray(z).reshape(GL.shape); ss = np.asarray(ss).reshape(GL.shape)
    else:
        OK = OrdinaryKriging(lon, lat, v, variogram_model=variogram, nlags=nlags, enable_plotting=False,
                             coordinates_type="geographic")
        z, ss = OK.execute("grid", grid_lon, grid_lat)
        z = np.asarray(z); ss = np.asarray(ss)
    return z, np.sqrt(np.maximum(ss, 0)), OK


def krige_cross_validation(lon, lat, values, variogram="spherical", max_n=400):
    """Leave-one-out cross validation -> DataFrame of residuals."""
    from pykrige.ok import OrdinaryKriging
    lon = np.asarray(lon, float); lat = np.asarray(lat, float); v = np.asarray(values, float)
    x, y = wgs_to_itm(lat, lon); x = x / 1000; y = y / 1000
    n = min(len(v), max_n)
    res = []
    for i in range(n):
        m = np.ones(len(v), bool); m[i] = False
        try:
            OK = OrdinaryKriging(x[m], y[m], v[m], variogram_model=variogram, enable_plotting=False)
            z, _ = OK.execute("points", x[i:i + 1], y[i:i + 1])
            res.append(float(z[0]) - v[i])
        except Exception:
            res.append(np.nan)
    return pd.DataFrame({"lon": lon[:n], "lat": lat[:n], "measured": v[:n], "loo_error": res})


def model_grid(grid_lon, grid_lat, date, model="WMMHR", component="D", h_km=0.0):
    GL, GT = np.meshgrid(grid_lon, grid_lat)
    r = E.compute(GT.ravel(), GL.ravel(), h_km, date, model)
    return r[component].reshape(GL.shape)


def grid_to_frame(grid_lon, grid_lat, **layers):
    GL, GT = np.meshgrid(grid_lon, grid_lat)
    df = pd.DataFrame({"lon": GL.ravel(), "lat": GT.ravel()})
    e, n = wgs_to_itm(df["lat"].values, df["lon"].values)
    df["itm_e"] = np.round(e, 1); df["itm_n"] = np.round(n, 1)
    for k, v in layers.items():
        df[k] = np.asarray(v).ravel()
    return df


def sample_grid(grid_lon, grid_lat, Z, lon, lat):
    """Bilinear sampling of a grid at points."""
    from scipy.interpolate import RegularGridInterpolator
    f = RegularGridInterpolator((grid_lat, grid_lon), Z, bounds_error=False, fill_value=np.nan)
    return f(np.column_stack([lat, lon]))


def grid_to_geotiff(grid_lon, grid_lat, Z) -> bytes:
    """Write a single-band GeoTIFF (WGS84) that QGIS opens directly. Needs rasterio; falls back to ESRI ASCII grid."""
    try:
        import rasterio
        from rasterio.transform import from_origin
        dx = grid_lon[1] - grid_lon[0]; dy = grid_lat[1] - grid_lat[0]
        tr = from_origin(grid_lon[0] - dx / 2, grid_lat[-1] + dy / 2, dx, dy)
        buf = io.BytesIO()
        with rasterio.MemoryFile() as mf:
            with mf.open(driver="GTiff", height=Z.shape[0], width=Z.shape[1], count=1, dtype="float32",
                         crs="EPSG:4326", transform=tr, nodata=-9999) as ds:
                ds.write(np.flipud(np.nan_to_num(Z, nan=-9999)).astype("float32"), 1)
            buf.write(mf.read())
        return buf.getvalue(), "tif"
    except Exception:
        dx = grid_lon[1] - grid_lon[0]
        lines = [f"ncols {Z.shape[1]}", f"nrows {Z.shape[0]}", f"xllcorner {grid_lon[0]-dx/2}",
                 f"yllcorner {grid_lat[0]-dx/2}", f"cellsize {dx}", "NODATA_value -9999"]
        for row in np.flipud(np.nan_to_num(Z, nan=-9999)):
            lines.append(" ".join(f"{v:.6f}" for v in row))
        return "\n".join(lines).encode(), "asc"
