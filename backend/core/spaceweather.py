"""
Space weather: planetary Kp / ap indices (GFZ Potsdam, definitive + nowcast) and the NOAA SWPC 3-day Kp forecast.

Kp is given for 3-hour UTC intervals (00-03, 03-06 ...). Every declination reading gets the Kp of the
interval it was taken in (observer local time -> UTC), so storm days can be flagged and, if Amos wants,
filtered out automatically.

Sources (no registration needed):
  GFZ   https://kp.gfz.de/app/json/?start=...&end=...&index=Kp     (since 1932; 'pre' = nowcast, 'def' = definitive)
  SWPC  https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json            (last ~7 days, fallback)
  SWPC  https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json   (observed + 3-day forecast)
SWPC changed these two files from "header row + rows of strings" to "list of objects" in 2026; both are read.
"""
from __future__ import annotations

import datetime as dt
import json
import ssl
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

GFZ_URL = "https://kp.gfz.de/app/json/"
SWPC_KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
SWPC_FORECAST_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json"
TIMEOUT = 25
UA = "GeoMag-dashboard/1.0 (Survey of Israel internal)"

KP_WARN = 4.0      # Kp >= 4: active / minor disturbance – reading flagged
KP_SEVERE = 6.0    # Kp >= 6: G2 storm and above – suggested for exclusion


def noaa_scale(kp: float | None) -> str | None:
    """NOAA geomagnetic storm scale from Kp: G1 = 5, G2 = 6, G3 = 7, G4 = 8, G5 = 9."""
    if kp is None or not np.isfinite(kp) or kp < 4.67:
        return None
    return f"G{min(5, int(np.floor(kp + 0.34)) - 4)}"


def storm_level(kp, warn=KP_WARN, severe=KP_SEVERE) -> str:
    if kp is None or not np.isfinite(kp):
        return ""
    return "severe" if kp >= severe else "warn" if kp >= warn else ""


# --------------------------------------------------------------------------- HTTP
def _ctx(ca_file: str | None = None):
    ctx = ssl.create_default_context()
    if ca_file:
        ctx.load_verify_locations(ca_file)    # org firewall root certificate (HTTPS inspection)
    return ctx


def _get_json(url: str, params: dict | None = None, ca_file: str | None = None):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_ctx(ca_file)) as r:
        return json.loads(r.read().decode("utf-8"))



# --------------------------------------------------------------------------- parsers (pure, unit-tested)
def parse_gfz(js: dict, index: str = "Kp") -> pd.DataFrame:
    """GFZ JSON -> DataFrame[t_utc, <index>, status]. t_utc = start of the 3-hour interval (naive UTC)."""
    if not js or "datetime" not in js:
        return pd.DataFrame(columns=["t_utc", index, "status"])
    df = pd.DataFrame({"t_utc": pd.to_datetime(js["datetime"], utc=True).tz_convert(None),
                       index: pd.to_numeric(pd.Series(js.get(index, [None] * len(js["datetime"]))), errors="coerce")})
    df["status"] = js.get("status", ["def"] * len(df))[: len(df)] if "status" in js else "def"
    return df


def _rows(js) -> list[dict]:
    """SWPC product JSON in either layout -> list of dicts with lower-case keys."""
    if not js:
        return []
    if isinstance(js[0], dict):
        return [{str(k).lower(): v for k, v in r.items()} for r in js]
    head = [str(h).lower() for h in js[0]]
    return [dict(zip(head, r)) for r in js[1:]]


def parse_swpc_kp(js) -> pd.DataFrame:
    rows = _rows(js)
    df = pd.DataFrame({"t_utc": pd.to_datetime([r.get("time_tag") for r in rows]),
                       "Kp": pd.to_numeric(pd.Series([r.get("kp") for r in rows]), errors="coerce")})
    df["status"] = "swpc"
    return df.dropna(subset=["Kp"])


def parse_swpc_forecast(js) -> pd.DataFrame:
    """-> DataFrame[t_utc, Kp, kind (observed|estimated|predicted), noaa_scale]."""
    rows = _rows(js)
    df = pd.DataFrame({"t_utc": pd.to_datetime([r.get("time_tag") for r in rows]),
                       "Kp": pd.to_numeric(pd.Series([r.get("kp") for r in rows]), errors="coerce"),
                       "kind": [str(r.get("observed") or "").lower() for r in rows]})
    df["noaa_scale"] = [noaa_scale(k) for k in df["Kp"]]
    return df.dropna(subset=["Kp"])


# --------------------------------------------------------------------------- fetchers
def fetch_gfz(start: dt.date, end: dt.date, ca_file: str | None = None) -> pd.DataFrame:
    """Kp + ap (3-hourly) from GFZ for [start, end] (inclusive)."""
    p = {"start": f"{start:%Y-%m-%d}T00:00:00Z", "end": f"{end:%Y-%m-%d}T23:59:59Z"}
    kp = parse_gfz(_get_json(GFZ_URL, {**p, "index": "Kp"}, ca_file), "Kp")
    try:
        ap = parse_gfz(_get_json(GFZ_URL, {**p, "index": "ap"}, ca_file), "ap")[["t_utc", "ap"]]
        kp = kp.merge(ap, on="t_utc", how="left")
    except Exception:
        kp["ap"] = np.nan
    kp["source"] = "GFZ"
    return kp


def fetch_swpc_recent(ca_file: str | None = None) -> pd.DataFrame:
    df = parse_swpc_kp(_get_json(SWPC_KP_URL, ca_file=ca_file))
    df["ap"] = df["Kp"].map(kp_to_ap)
    df["source"] = "SWPC"
    return df


def fetch_forecast(ca_file: str | None = None) -> pd.DataFrame:
    return parse_swpc_forecast(_get_json(SWPC_FORECAST_URL, ca_file=ca_file))


# Kp (in thirds) -> ap, Bartels' table
_KP_AP = {0: 0, 1 / 3: 2, 2 / 3: 3, 1: 4, 4 / 3: 5, 5 / 3: 6, 2: 7, 7 / 3: 9, 8 / 3: 12, 3: 15, 10 / 3: 18, 11 / 3: 22, 4: 27,
          13 / 3: 32, 14 / 3: 39, 5: 48, 16 / 3: 56, 17 / 3: 67, 6: 80, 19 / 3: 94, 20 / 3: 111, 7: 132, 22 / 3: 154,
          23 / 3: 179, 8: 207, 25 / 3: 236, 26 / 3: 300, 9: 400}


def kp_to_ap(kp) -> float:
    if kp is None or not np.isfinite(kp):
        return np.nan
    keys = np.array(list(_KP_AP))
    return float(_KP_AP[keys[np.argmin(np.abs(keys - kp))]])


# --------------------------------------------------------------------------- readings
def to_utc(local: pd.Series, tz: str = "Asia/Jerusalem") -> pd.Series:
    """Observer local wall-clock time -> naive UTC (handles summer time; ambiguous/nonexistent hours shifted)."""
    s = pd.to_datetime(local)
    if tz.upper() == "UTC":
        return s
    loc = s.dt.tz_localize(ZoneInfo(tz), ambiguous="NaT", nonexistent="shift_forward")
    # the repeated hour at the end of summer time: take the first (summer) occurrence
    miss = loc.isna() & s.notna()
    if miss.any():
        loc[miss] = s[miss].dt.tz_localize(ZoneInfo(tz), ambiguous=True)
    return loc.dt.tz_convert("UTC").dt.tz_localize(None)


def attach_kp(obs: pd.DataFrame, kp: pd.DataFrame, tz: str = "Asia/Jerusalem", warn=KP_WARN, severe=KP_SEVERE) -> pd.DataFrame:
    """Add t_utc, kp, ap, kp_day_max (UTC day), storm ('' | warn | severe), noaa_scale to readings.
    Readings without a time (00:00 typed into MEAS) get the day's maximum Kp instead (conservative)."""
    o = obs.copy()
    if o.empty:
        for c in ("t_utc", "kp", "ap", "kp_day_max", "storm", "noaa_scale", "kp_source"):
            o[c] = pd.Series(dtype=float if c in ("kp", "ap", "kp_day_max") else object)
        return o
    o["t_utc"] = to_utc(o["datetime"], tz)
    if kp is None or kp.empty:
        o["kp"] = np.nan; o["ap"] = np.nan; o["kp_day_max"] = np.nan
    else:
        k = kp.dropna(subset=["Kp"]).sort_values("t_utc").drop_duplicates("t_utc", keep="last")
        slot = o["t_utc"].dt.floor("3h")
        m = k.set_index("t_utc")
        o["kp"] = slot.map(m["Kp"]).astype(float)
        o["ap"] = slot.map(m["ap"]).astype(float) if "ap" in m else np.nan
        day = k.assign(d=k["t_utc"].dt.normalize()).groupby("d")["Kp"].max()
        o["kp_day_max"] = o["t_utc"].dt.normalize().map(day).astype(float)
        untimed = pd.to_datetime(o["datetime"]).dt.time == dt.time(0, 0)
        o.loc[untimed, "kp"] = o.loc[untimed, "kp_day_max"]
    o["kp_source"] = np.where(pd.to_datetime(o["datetime"]).dt.time == dt.time(0, 0), "day max", "3-hour")
    o["storm"] = [storm_level(v, warn, severe) for v in o["kp"]]
    o["noaa_scale"] = [noaa_scale(v) for v in o["kp"]]
    return o


def forecast_days(fc: pd.DataFrame, tz: str = "Asia/Jerusalem", warn=KP_WARN, severe=KP_SEVERE) -> list[dict]:
    """Per local day: max Kp, NOAA scale, and advice for field work (go / caution / no-go)."""
    if fc is None or fc.empty:
        return []
    f = fc.copy()
    f["t_local"] = pd.to_datetime(f["t_utc"]).dt.tz_localize("UTC").dt.tz_convert(ZoneInfo(tz)).dt.tz_localize(None)
    f["day"] = f["t_local"].dt.date
    out = []
    for d, g in f.groupby("day"):
        mx = float(g["Kp"].max())
        morning = g[(g["t_local"].dt.hour >= 3) & (g["t_local"].dt.hour < 12)]
        out.append({"date": d.isoformat(), "kp_max": mx, "kp_morning_max": float(morning["Kp"].max()) if len(morning) else None,
                    "noaa_scale": noaa_scale(mx), "kind": "predicted" if (g["kind"] == "predicted").all() else
                    "observed" if (g["kind"] == "observed").all() else "mixed",
                    "advice": "no_go" if mx >= severe else "caution" if mx >= warn else "go"})
    return out


# --------------------------------------------------------------------------- sync into the DB
def sync(eng, ca_file: str | None = None, start: dt.date | None = None, log=print) -> dict:
    """Bring geomag.space_weather_kp up to date: definitive/nowcast Kp from GFZ for every day since the first
    reading (or `start`), refreshing the last 60 days (nowcast -> definitive); SWPC as fallback for the last week.
    Also stores the latest 3-day forecast. Safe to run any time; only missing/provisional days are fetched."""
    from sqlalchemy import text
    from core import db as DB
    today = dt.datetime.now(dt.timezone.utc).date()
    with eng.connect() as c:
        first_obs = c.execute(text("SELECT min(obs_time)::date FROM geomag.observation")).scalar()
        have_min, last_def = c.execute(text("""SELECT min(t_utc)::date, max(t_utc) FILTER (WHERE status='def')::date
                                               FROM geomag.space_weather_kp""")).first()
    want_from = start or ((first_obs - dt.timedelta(days=1)) if first_obs else today - dt.timedelta(days=365))
    ranges = []
    if have_min is None or want_from < have_min:
        ranges.append((want_from, (have_min - dt.timedelta(days=1)) if have_min else today))
    refresh_from = min(today - dt.timedelta(days=60), last_def + dt.timedelta(days=1)) if last_def else today - dt.timedelta(days=60)
    refresh_from = max(refresh_from, want_from)
    if not ranges or ranges[-1][1] < refresh_from:
        ranges.append((refresh_from, today))
    n, errors = 0, []
    for a, b in ranges:
        cur = a
        while cur <= b:
            e = min(b, cur + dt.timedelta(days=364))
            try:
                df = fetch_gfz(cur, e, ca_file)
                n += DB.store_kp(eng, df)
                log(f"GFZ {cur}..{e}: {len(df)} values")
            except Exception as ex:
                errors.append(f"GFZ {cur}..{e}: {ex}")
                log(errors[-1])
            cur = e + dt.timedelta(days=1)
    try:
        n += DB.store_kp(eng, fetch_swpc_recent(ca_file))
    except Exception as ex:
        errors.append(f"SWPC Kp: {ex}")
    nf = 0
    try:
        nf = DB.store_forecast(eng, fetch_forecast(ca_file))
    except Exception as ex:
        errors.append(f"SWPC forecast: {ex}")
    return {"kp_values": n, "forecast_values": nf, "ranges": [[str(a), str(b)] for a, b in ranges], "errors": errors}
