"""PostgreSQL/PostGIS access for the dashboard and the command-line loader."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

SCHEMA_SQL = os.path.join(os.path.dirname(__file__), "..", "db", "schema.sql")


def engine_from(url: str | None = None):
    from core.config import db_url
    return create_engine(url or db_url(), pool_pre_ping=True)


def init_schema(eng):
    sql = open(SCHEMA_SQL, encoding="utf-8").read()
    with eng.begin() as c:
        c.exec_driver_sql(sql)


def _station_ids(c):
    return dict(c.execute(text("SELECT code, station_id FROM geomag.station")).fetchall())


def _observer_id(c, name, cache):
    if not name or (isinstance(name, float) and np.isnan(name)):
        return None
    name = str(name).strip()
    if name not in cache:
        cache[name] = c.execute(text("INSERT INTO geomag.observer(name) VALUES (:n) ON CONFLICT (name) DO UPDATE SET name=EXCLUDED.name RETURNING observer_id"), {"n": name}).scalar()
    return cache[name]


def upsert_observations(eng, obs: pd.DataFrame, source_file: str) -> int:
    """Insert readings; existing (station, time, value, file_id) rows are skipped. Returns rows inserted."""
    if obs.empty:
        return 0
    with eng.begin() as c:
        sid = _station_ids(c)
        for code in set(obs["station"]) - set(sid):
            c.execute(text("INSERT INTO geomag.station(code) VALUES (:c) ON CONFLICT DO NOTHING"), {"c": code})
        sid = _station_ids(c)
        batch = c.execute(text("INSERT INTO geomag.import_batch(source_file, n_rows) VALUES (:f, :n) RETURNING batch_id"),
                          {"f": source_file, "n": len(obs)}).scalar()
        cache = {}
        n = 0
        for _, r in obs.iterrows():
            res = c.execute(text("""
                INSERT INTO geomag.observation(station_id, obs_time, decimal_year, d_dd, d_deg, d_min, d_sec, reading_no,
                    file_id, observer_id, excluded, note, source_file, source_sheet, source_row, batch_id)
                VALUES (:st, :t, :dy, :dd, :d, :m, :s, :rd, :fid, :ob, :ex, :note, :sf, :ss, :sr, :b)
                ON CONFLICT ON CONSTRAINT observation_uk DO NOTHING"""),
                dict(st=sid[r["station"]], t=pd.Timestamp(r["datetime"]).to_pydatetime(), dy=float(r["decimal_year"]),
                     dd=float(r["D_dd"]), d=int(r["D_d"]), m=int(r["D_m"]), s=float(r["D_s"]),
                     rd=None if pd.isna(r.get("reading")) else int(r["reading"]),
                     fid=r.get("file_id") if pd.notna(r.get("file_id")) else "",
                     ob=_observer_id(c, r.get("observer"), cache), ex=bool(r.get("excluded", False)),
                     note=r.get("note") if pd.notna(r.get("note")) else None,
                     sf=r.get("source_file"), ss=r.get("source_sheet"),
                     sr=None if pd.isna(r.get("source_row")) else int(r["source_row"]), b=batch))
            n += res.rowcount
        c.execute(text("UPDATE geomag.import_batch SET n_rows=:n WHERE batch_id=:b"), {"n": n, "b": batch})
    return n


def upsert_history(eng, hist: pd.DataFrame, station="BGY"):
    if hist is None or hist.empty:
        return 0
    with eng.begin() as c:
        sid = _station_ids(c)[station]
        for _, r in hist.iterrows():
            c.execute(text("""INSERT INTO geomag.historic_annual(station_id, epoch, d_observatory, d_sukka, d_model, model_name, source)
                VALUES (:s,:e,:o,:k,:m,'IGRF (NOAA)','D_bgy-1984-2019')
                ON CONFLICT (station_id, epoch) DO UPDATE SET d_observatory=EXCLUDED.d_observatory, d_sukka=EXCLUDED.d_sukka, d_model=EXCLUDED.d_model"""),
                dict(s=sid, e=float(r["year"]), o=_f(r["obs_observatory"]), k=_f(r["obs_sukka"]), m=_f(r["model_igrf"])))
    return len(hist)


def upsert_points(eng, points: pd.DataFrame, epoch=2024.5, source="QGISDATA_2024_5"):
    if points is None or points.empty:
        return 0
    with eng.begin() as c:
        for _, r in points.iterrows():
            pid = c.execute(text("""INSERT INTO geomag.field_point(name, number, itm_e, itm_n, geom_itm, geom, source)
                VALUES (:n, :no, :e, :nn, ST_SetSRID(ST_MakePoint(:e,:nn),2039), ST_Transform(ST_SetSRID(ST_MakePoint(:e,:nn),2039),4326), :src)
                ON CONFLICT (name, number) DO UPDATE SET itm_e=EXCLUDED.itm_e, itm_n=EXCLUDED.itm_n, geom_itm=EXCLUDED.geom_itm, geom=EXCLUDED.geom
                RETURNING point_id"""), dict(n=r["name"], no=None if pd.isna(r["number"]) else int(r["number"]),
                                            e=float(r["itm_e"]), nn=float(r["itm_n"]), src=source)).scalar()
            if pd.notna(r.get("D_dd")):
                c.execute(text("""INSERT INTO geomag.field_measurement(point_id, epoch, d_dd, delta_from_bgy, source)
                    VALUES (:p,:ep,:d,:dl,:src) ON CONFLICT ON CONSTRAINT field_measurement_uk DO UPDATE SET d_dd=EXCLUDED.d_dd, delta_from_bgy=EXCLUDED.delta_from_bgy"""),
                    dict(p=pid, ep=epoch, d=float(r["D_dd"]), dl=_f(r.get("delta_from_bgy")), src=source))
    return len(points)


def save_grid(eng, df: pd.DataFrame, value_col: str, epoch: float, kind: str, model_name=None, variogram=None, params=None, sigma_col=None):
    import json
    with eng.begin() as c:
        rid = c.execute(text("""INSERT INTO geomag.grid_run(epoch, kind, model_name, variogram, params)
            VALUES (:e,:k,:m,:v,CAST(:p AS jsonb)) RETURNING run_id"""),
            dict(e=epoch, k=kind, m=model_name, v=variogram, p=json.dumps(params or {}))).scalar()
        rows = [dict(r=rid, n=i + 1, la=float(r["lat"]), lo=float(r["lon"]), v=_f(r[value_col]),
                     s=_f(r[sigma_col]) if sigma_col else None) for i, r in df.reset_index(drop=True).iterrows()]
        if rows:
            c.execute(text("""INSERT INTO geomag.grid_node(run_id,node,lat,lon,value,sigma,geom)
                VALUES (:r,:n,:la,:lo,:v,:s,ST_SetSRID(ST_MakePoint(:lo,:la),4326))"""), rows)
    return rid


def read_observations(eng) -> pd.DataFrame:
    q = """SELECT o.obs_id, o.use_override, s.code AS station, o.obs_time AS datetime, o.d_dd AS "D_dd", o.d_deg AS "D_d", o.d_min AS "D_m", o.d_sec AS "D_s",
                  ob.name AS observer, o.file_id, o.reading_no AS reading, o.excluded, o.note, o.source_file, o.source_sheet, o.source_row
           FROM geomag.observation o JOIN geomag.station s USING (station_id) LEFT JOIN geomag.observer ob USING (observer_id)
           ORDER BY o.obs_time"""
    df = pd.read_sql(q, eng)
    df["datetime"] = pd.to_datetime(df["datetime"])
    df["date"] = df["datetime"].dt.normalize(); df["year"] = df["datetime"].dt.year
    start = pd.to_datetime(df["year"].astype(str) + "-01-01")
    end = pd.to_datetime((df["year"] + 1).astype(str) + "-01-01")
    df["decimal_year"] = df["year"] + (df["datetime"] - start) / (end - start)
    return df


def _f(v):
    try:
        v = float(v)
        return None if np.isnan(v) else v
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------------- full read (DB = primary store)
def read_all(eng):
    """Everything the dashboard needs, from the database, as a MeasData object."""
    from core.meas_loader import MeasData
    md = MeasData()
    md.obs = read_observations(eng)
    md.history = pd.read_sql("""SELECT epoch AS year, d_observatory AS obs_observatory, d_sukka AS obs_sukka,
                                       d_model AS model_igrf, NULL::float AS obs_minus_sukka
                                FROM geomag.historic_annual h JOIN geomag.station s USING (station_id)
                                WHERE s.code='BGY' ORDER BY epoch""", eng)
    md.points = pd.read_sql("""SELECT p.name, p.number, p.itm_e, p.itm_n, m.d_dd AS "D_dd", m.delta_from_bgy,
                                      coalesce(m.source, p.source) AS source_sheet
                               FROM geomag.field_point p LEFT JOIN LATERAL (
                                   SELECT * FROM geomag.field_measurement fm WHERE fm.point_id = p.point_id
                                   ORDER BY epoch DESC LIMIT 1) m ON true ORDER BY p.point_id""", eng)
    md.stations = pd.read_sql("""SELECT code, lat, lon, h_ellips_km AS h_km, itm_e, itm_n FROM geomag.station
                                 WHERE lat IS NOT NULL ORDER BY station_id""", eng)
    md.tolerances = pd.read_sql("SELECT key AS parameter, vmin AS min, vmax AS max FROM geomag.setting", eng)
    g = pd.read_sql("""SELECT r.note AS col, n.node, n.lon, n.lat, n.value FROM geomag.grid_run r
                       JOIN geomag.grid_node n USING (run_id) WHERE r.kind='official_grid' ORDER BY r.run_id, n.node""", eng)
    if not g.empty:
        md.grid = g.pivot_table(index=["node", "lon", "lat"], columns="col", values="value").reset_index()
    md.sheets = ["PostgreSQL"]
    return md


def set_use_override(eng, obs_id: int, use: bool | None):
    with eng.begin() as c:
        c.execute(text("UPDATE geomag.observation SET use_override=:u WHERE obs_id=:i"), {"u": use, "i": int(obs_id)})


def upsert_tolerances(eng, tol: pd.DataFrame):
    if tol is None or tol.empty:
        return 0
    with eng.begin() as c:
        for _, r in tol.iterrows():
            c.execute(text("""INSERT INTO geomag.setting(key, vmin, vmax) VALUES (:k,:a,:b)
                              ON CONFLICT (key) DO UPDATE SET vmin=EXCLUDED.vmin, vmax=EXCLUDED.vmax"""),
                      dict(k=str(r["parameter"]).strip(), a=_f(r["min"]), b=_f(r["max"])))
    return len(tol)


def upsert_official_grid(eng, grid: pd.DataFrame, source="GRID_KRIG"):
    """Each Dec... column of GRID_KRIG becomes one grid_run (kind='official_grid'); replaced on re-import."""
    if grid is None or grid.empty:
        return 0
    import re
    cols = [c for c in grid.columns if c not in ("node", "lon", "lat")]
    with eng.begin() as c:
        for col in cols:
            m = re.search(r"(20\d{2})", col)
            c.execute(text("DELETE FROM geomag.grid_run WHERE kind='official_grid' AND note=:n"), {"n": col})
            rid = c.execute(text("""INSERT INTO geomag.grid_run(epoch, kind, note, params) VALUES (:e,'official_grid',:n, CAST(:p AS jsonb))
                                    RETURNING run_id"""), dict(e=float(m.group(1)) if m else None, n=col, p='{"source": "%s"}' % source)).scalar()
            for _, r in grid.iterrows():
                c.execute(text("""INSERT INTO geomag.grid_node(run_id,node,lat,lon,value,geom)
                                  VALUES (:r,:n,:la,:lo,:v,ST_SetSRID(ST_MakePoint(:lo,:la),4326))"""),
                          dict(r=rid, n=int(r["node"]), la=float(r["lat"]), lo=float(r["lon"]), v=_f(r[col])))
    return len(cols)


def import_meas_workbook(eng, md, source_name="Meas.xlsx", points_epoch=2024.5) -> dict:
    """One-time (repeatable) migration of the whole MEAS workbook into the database."""
    return dict(readings=upsert_observations(eng, md.obs, source_name), history=upsert_history(eng, md.history),
                points=upsert_points(eng, md.points, points_epoch), grids=upsert_official_grid(eng, md.grid),
                settings=upsert_tolerances(eng, md.tolerances))


def insert_raw_sets(eng, raw: pd.DataFrame, files: dict, observer=None) -> int:
    """Store checked raw .in files: one observation per file + full readings in raw_set.
    files: {file_name: bytes}. Files already in the DB (same id/date/readings) are skipped."""
    from core import raw_import as R
    ok = raw[raw["date"].notna()]
    obs = R.to_obs(ok, observer)
    n = 0
    with eng.begin() as c:
        sid = _station_ids(c)["BGY"]
        fresh = []
        for _, o in obs.iterrows():
            # reading already in DB (e.g. typed into MEAS without time) -> attach time, don't duplicate
            ex = c.execute(text("""SELECT obs_id FROM geomag.observation WHERE station_id=:s AND obs_date=:d
                                   AND lower(replace(file_id,'.',''))=:f AND abs(d_dd-:v) < 0.0003"""),
                           dict(s=sid, d=o["date"].date(), f=o["file_id"], v=float(o["D_dd"]))).scalar()
            if ex:
                c.execute(text("""UPDATE geomag.observation SET obs_time=:t WHERE obs_id=:i AND obs_time::time='00:00'"""),
                          dict(t=pd.Timestamp(o["datetime"]).to_pydatetime(), i=ex))
            else:
                fresh.append(o)
    if fresh:
        n = upsert_observations(eng, pd.DataFrame(fresh), "raw .in import")
    with eng.begin() as c:
        sid = _station_ids(c)["BGY"]
        for (_, r), (_, o) in zip(ok.iterrows(), obs.iterrows()):
            oid = c.execute(text("""SELECT obs_id FROM geomag.observation WHERE station_id=:s AND obs_date=:d
                                    AND lower(replace(file_id,'.',''))=:f ORDER BY obs_id DESC LIMIT 1"""),
                            dict(s=sid, d=o["date"].date(), f=o["file_id"])).scalar()
            c.execute(text("""INSERT INTO geomag.raw_set(obs_id, file_name, folder, file_id, set_date, date_source, t_first, t_last,
                                  mark_1, mark_2, mag_1, mag_2, mag_3, mag_4, c_mark_azimuth, d_dd, d_independent, warnings, file_bytes)
                              VALUES (:o,:fn,:fo,:fid,:d,:ds,:t1,:t2,:k1,:k2,:m1,:m2,:m3,:m4,:c,:dd,:di,:w,:b)
                              ON CONFLICT ON CONSTRAINT raw_set_uk DO NOTHING"""),
                      dict(o=oid, fn=r["file"], fo=r.get("folder") or None, fid=r["file_id"], d=r["date"], ds=r["date_source"],
                           t1=r["t_first"], t2=r["t_last"], k1=r["mark_1"], k2=r["mark_2"], m1=r["mag_1"], m2=r["mag_2"],
                           m3=r["mag_3"], m4=r["mag_4"], c=r["C_mark_azimuth"], dd=r["D_dd"], di=r["D_independent"],
                           w=r["warnings_text"] or None, b=files.get(r["file"])))
    return n


def db_status(eng) -> dict:
    with eng.connect() as c:
        return dict(c.execute(text("""SELECT 'readings', count(*) FROM geomag.observation UNION ALL
                                      SELECT 'raw_files', count(*) FROM geomag.raw_set UNION ALL
                                      SELECT 'points', count(*) FROM geomag.field_point UNION ALL
                                      SELECT 'last_import', extract(epoch FROM max(imported_at))::bigint FROM geomag.import_batch""")).fetchall())
