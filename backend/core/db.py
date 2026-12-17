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


def upsert_observations(eng, obs: pd.DataFrame, source_file: str, update_existing: bool = False, stats: dict | None = None) -> int:
    """Insert readings; existing (station, time, value, file_id) rows are skipped. Returns rows inserted.
    update_existing=True (re-imported MEAS workbook): for rows already in the DB, take over the Excel
    'excluded' flag and the note when they changed there (logged in decision_log as excel_update).
    Dashboard decisions (use_override, removed) are never touched by an import. stats['updated'] = rows changed."""
    if stats is not None:
        stats.setdefault("updated", 0)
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
            ts = pd.Timestamp(r["datetime"]).to_pydatetime()
            fid = r.get("file_id") if pd.notna(r.get("file_id")) else ""
            # a reading typed into MEAS without a time (00:00) that is already in the DB with the time taken from its
            # raw .in file is the same reading – do not insert it a second time
            twin = None
            if fid and ts.hour == 0 and ts.minute == 0:
                twin = c.execute(text("""SELECT obs_id FROM geomag.observation WHERE station_id=:st AND obs_date=:d
                                         AND lower(replace(file_id,'.',''))=:f AND abs(d_dd-:v) < 0.0003 LIMIT 1"""),
                                 dict(st=sid[r["station"]], d=ts.date(), f=str(fid).lower().replace(".", ""), v=float(r["D_dd"]))).scalar()
            inserted = 0
            if twin is None:
                res = c.execute(text("""
                INSERT INTO geomag.observation(station_id, obs_time, decimal_year, d_dd, d_deg, d_min, d_sec, reading_no,
                    file_id, observer_id, excluded, note, source_file, source_sheet, source_row, batch_id)
                VALUES (:st, :t, :dy, :dd, :d, :m, :s, :rd, :fid, :ob, :ex, :note, :sf, :ss, :sr, :b)
                ON CONFLICT ON CONSTRAINT observation_uk DO NOTHING"""),
                dict(st=sid[r["station"]], t=ts, dy=float(r["decimal_year"]),
                     dd=float(r["D_dd"]), d=int(r["D_d"]), m=int(r["D_m"]), s=float(r["D_s"]),
                     rd=None if pd.isna(r.get("reading")) else int(r["reading"]),
                     fid=fid, ob=_observer_id(c, r.get("observer"), cache), ex=bool(r.get("excluded", False)),
                     note=r.get("note") if pd.notna(r.get("note")) else None,
                     sf=r.get("source_file"), ss=r.get("source_sheet"),
                     sr=None if pd.isna(r.get("source_row")) else int(r["source_row"]), b=batch))
                inserted = res.rowcount
            n += inserted
            if update_existing and inserted == 0:
                ex = bool(r.get("excluded", False)); note = r.get("note") if pd.notna(r.get("note")) else None
                old = c.execute(text("SELECT obs_id, excluded, note FROM geomag.observation WHERE obs_id=:i"), {"i": twin}).first() if twin else \
                    c.execute(text("""SELECT obs_id, excluded, note FROM geomag.observation
                                      WHERE station_id=:st AND obs_time=:t AND d_dd=:dd AND file_id=:fid"""),
                              dict(st=sid[r["station"]], t=ts, dd=float(r["D_dd"]), fid=fid)).first()
                if old and (bool(old.excluded) != ex or (old.note or None) != note):
                    c.execute(text("UPDATE geomag.observation SET excluded=:ex, note=:note WHERE obs_id=:i"),
                              dict(ex=ex, note=note, i=old.obs_id))
                    _log(c, old.obs_id, "excel_update", f"excluded={bool(old.excluded)}; note={old.note or ''}",
                         f"excluded={ex}; note={note or ''}", f"re-import of {source_file}", None)
                    if stats is not None:
                        stats["updated"] += 1
        c.execute(text("UPDATE geomag.import_batch SET n_rows=:n WHERE batch_id=:b"), {"n": n, "b": batch})
    return n


def upsert_history(eng, hist: pd.DataFrame, station="BGY"):
    if hist is None or hist.empty:
        return 0
    with eng.begin() as c:
        ids = _station_ids(c)
        sid = ids[station]
        if "obs_amatzia" in hist and "AMATZIA" in ids:      # Amos' check column: Amatzia observatory annual D
            for _, r in hist[hist["obs_amatzia"].notna()].iterrows():
                c.execute(text("""INSERT INTO geomag.historic_annual(station_id, epoch, d_observatory, source)
                    VALUES (:s,:e,:o,'D_bgy-1984-2019 (Amatzia check)')
                    ON CONFLICT (station_id, epoch) DO UPDATE SET d_observatory=EXCLUDED.d_observatory"""),
                    dict(s=ids["AMATZIA"], e=float(r["year"]), o=_f(r["obs_amatzia"])))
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
    q = """SELECT o.obs_id, o.use_override, o.decision_note, s.code AS station, o.obs_time AS datetime, o.d_dd AS "D_dd", o.d_deg AS "D_d", o.d_min AS "D_m", o.d_sec AS "D_s",
                  ob.name AS observer, o.file_id, o.reading_no AS reading, o.excluded, o.note, o.source_file, o.source_sheet, o.source_row
           FROM geomag.observation o JOIN geomag.station s USING (station_id) LEFT JOIN geomag.observer ob USING (observer_id)
           WHERE o.removed_at IS NULL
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
    md.kp = read_kp(eng)
    return md


def _log(c, obs_id, action, old, new, reason, client):
    c.execute(text("""INSERT INTO geomag.decision_log(obs_id, action, old_value, new_value, reason, client)
                      VALUES (:o,:a,:ov,:nv,:r,:cl)"""), dict(o=obs_id, a=action, ov=old, nv=new, r=reason or None, cl=client))


def _use_label(u):
    return "auto" if u is None else ("use" if u else "exclude")


def set_use_override(eng, obs_id: int, use: bool | None, reason: str | None = None, client: str | None = None) -> bool:
    """Manual use decision for one reading (true=use, false=exclude, None=automatic QC). Logged."""
    return set_use_many(eng, [obs_id], use, reason, client) == 1


def set_use_many(eng, obs_ids: list[int], use: bool | None, reason: str | None = None, client: str | None = None) -> int:
    n = 0
    with eng.begin() as c:
        for oid in obs_ids:
            old = c.execute(text("SELECT use_override FROM geomag.observation WHERE obs_id=:i FOR UPDATE"), {"i": int(oid)}).first()
            if not old:
                continue
            c.execute(text("UPDATE geomag.observation SET use_override=:u, decision_note=:r WHERE obs_id=:i"),
                      {"u": use, "r": reason or None, "i": int(oid)})
            _log(c, int(oid), _use_label(use), _use_label(old[0]), _use_label(use), reason, client)
            n += 1
    return n


def set_removed(eng, obs_ids: list[int], removed: bool, reason: str | None = None, client: str | None = None) -> int:
    """Remove readings from the database (soft: hidden from every calculation and list) or restore them. Logged."""
    n = 0
    with eng.begin() as c:
        for oid in obs_ids:
            row = c.execute(text("SELECT removed_at FROM geomag.observation WHERE obs_id=:i FOR UPDATE"), {"i": int(oid)}).first()
            if not row or (row[0] is not None) == removed:
                continue
            c.execute(text("UPDATE geomag.observation SET removed_at=CASE WHEN :rm THEN now() END, decision_note=:r WHERE obs_id=:i"),
                      {"rm": removed, "r": reason or None, "i": int(oid)})
            _log(c, int(oid), "remove" if removed else "restore", None, None, reason, client)
            n += 1
    return n


def decision_log(eng, obs_id: int | None = None, limit: int = 200) -> pd.DataFrame:
    q = """SELECT l.log_id, l.obs_id, l.action, l.old_value, l.new_value, l.reason, l.client, l.at,
                  o.file_id, o.obs_time::date AS obs_date, o.d_dd
           FROM geomag.decision_log l LEFT JOIN geomag.observation o USING (obs_id)
           WHERE (:o IS NULL OR l.obs_id = :o) ORDER BY l.at DESC, l.log_id DESC LIMIT :n"""
    return pd.read_sql(text(q), eng, params={"o": obs_id, "n": int(limit)})


SCHEMA_CHECKS = [("observation", "removed_at"), ("decision_log", "log_id"), ("space_weather_kp", "kp"), ("kp_forecast", "kp"), ("sq_curve", "dd_arcmin"), ("ref_obs_minute", "d_deg"), ("ref_obs_day", "n_minutes"), ("site_check", "readings")]


def missing_schema(eng) -> list[str]:
    """Columns/tables this version needs that the database does not have yet (server\\update_schema.bat adds them)."""
    with eng.connect() as c:
        have = {(t, col) for t, col in c.execute(text("""SELECT table_name, column_name FROM information_schema.columns
                                                         WHERE table_schema='geomag'"""))}
    return [f"{t}.{col}" for t, col in SCHEMA_CHECKS if (t, col) not in have]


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
    """Migration of the whole MEAS workbook into the database. Repeatable: new readings are added and,
    for readings already in the DB, changes Amos made in Excel (excluded flag, note) are taken over."""
    st: dict = {}
    n = upsert_observations(eng, md.obs, source_name, update_existing=True, stats=st)
    return dict(readings=n, updated_from_excel=st.get("updated", 0), history=upsert_history(eng, md.history),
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


# ----------------------------------------------------------------------------- space weather
def store_kp(eng, df: pd.DataFrame) -> int:
    """Upsert 3-hourly Kp/ap. A definitive GFZ value is never replaced by a nowcast/SWPC value."""
    if df is None or df.empty:
        return 0
    rows = [dict(t=pd.Timestamp(r.t_utc).to_pydatetime(), kp=_f(r.Kp), ap=_f(getattr(r, "ap", None)),
                 st=str(getattr(r, "status", "") or ""), src=str(getattr(r, "source", "") or "")) for r in df.itertuples()]
    with eng.begin() as c:
        c.execute(text("""INSERT INTO geomag.space_weather_kp(t_utc, kp, ap, status, source) VALUES (:t,:kp,:ap,:st,:src)
                          ON CONFLICT (t_utc) DO UPDATE SET kp=EXCLUDED.kp, ap=coalesce(EXCLUDED.ap, space_weather_kp.ap),
                              status=EXCLUDED.status, source=EXCLUDED.source, fetched_at=now()
                          WHERE space_weather_kp.status IS DISTINCT FROM 'def' OR EXCLUDED.status = 'def'"""), rows)
    return len(rows)


def read_kp(eng, start=None, end=None) -> pd.DataFrame:
    try:
        df = pd.read_sql(text("""SELECT t_utc, kp AS "Kp", ap, status, source FROM geomag.space_weather_kp
                                 WHERE (CAST(:a AS timestamp) IS NULL OR t_utc >= :a) AND (CAST(:b AS timestamp) IS NULL OR t_utc <= :b)
                                 ORDER BY t_utc"""), eng, params={"a": start, "b": end})
    except Exception:
        return pd.DataFrame(columns=["t_utc", "Kp", "ap", "status", "source"])
    df["t_utc"] = pd.to_datetime(df["t_utc"])
    return df


def store_forecast(eng, fc: pd.DataFrame) -> int:
    if fc is None or fc.empty:
        return 0
    rows = [dict(t=pd.Timestamp(r.t_utc).to_pydatetime(), kp=_f(r.Kp), k=r.kind, g=r.noaa_scale if isinstance(r.noaa_scale, str) else None) for r in fc.itertuples()]
    with eng.begin() as c:
        c.execute(text("""INSERT INTO geomag.kp_forecast(t_utc, kp, kind, noaa_scale) VALUES (:t,:kp,:k,:g)
                          ON CONFLICT (t_utc) DO UPDATE SET kp=EXCLUDED.kp, kind=EXCLUDED.kind, noaa_scale=EXCLUDED.noaa_scale, fetched_at=now()"""), rows)
    return len(rows)


def read_forecast(eng, since=None) -> pd.DataFrame:
    try:
        df = pd.read_sql(text("""SELECT t_utc, kp AS "Kp", kind, noaa_scale, fetched_at FROM geomag.kp_forecast
                                 WHERE CAST(:s AS timestamp) IS NULL OR t_utc >= :s ORDER BY t_utc"""), eng, params={"s": since})
    except Exception:
        return pd.DataFrame(columns=["t_utc", "Kp", "kind", "noaa_scale", "fetched_at"])
    df["t_utc"] = pd.to_datetime(df["t_utc"])
    return df


# ----------------------------------------------------------------------------- Sq curves
def sq_curve_sources(eng) -> list[dict]:
    try:
        df = pd.read_sql("""SELECT source, count(DISTINCT month) AS months, max(n_days) AS n_days, max(created_at) AS created_at
                            FROM geomag.sq_curve GROUP BY source ORDER BY max(created_at) DESC""", eng)
    except Exception:
        return []
    return [{"source": r.source, "months": int(r.months), "n_days": None if pd.isna(r.n_days) else int(r.n_days),
             "created_at": str(r.created_at)[:19]} for r in df.itertuples()]


def read_sq_curve(eng, source: str) -> pd.DataFrame:
    df = pd.read_sql(text("""SELECT month, lt_hour, dd_arcmin AS "dD_arcmin", n_days FROM geomag.sq_curve
                             WHERE source=:s ORDER BY month, lt_hour"""), eng, params={"s": source})
    return df


def store_sq_curve(eng, source: str, curve: pd.DataFrame) -> int:
    with eng.begin() as c:
        c.execute(text("DELETE FROM geomag.sq_curve WHERE source=:s"), {"s": source})
        rows = [dict(s=source, m=int(r.month), h=float(r.lt_hour), v=_f(r.dD_arcmin), n=None if pd.isna(getattr(r, "n_days", np.nan)) else int(r.n_days))
                for r in curve.itertuples()]
        if rows:
            c.execute(text("INSERT INTO geomag.sq_curve(source, month, lt_hour, dd_arcmin, n_days) VALUES (:s,:m,:h,:v,:n)"), rows)
    return len(curve)


# ----------------------------------------------------------------------------- reference observatory (INTERMAGNET)
def store_ref_minutes(eng, code: str, df: pd.DataFrame, days: list, error: str | None = None) -> int:
    rows = [dict(c=code, t=pd.Timestamp(r.t_utc).to_pydatetime(), d=_f(r.D_deg), h=_f(getattr(r, "H_nT", None)),
                 f=_f(getattr(r, "F_nT", None))) for r in df.itertuples()] if df is not None and not df.empty else []
    with eng.begin() as c:
        if rows:
            c.execute(text("""INSERT INTO geomag.ref_obs_minute(code, t_utc, d_deg, h_nt, f_nt) VALUES (:c,:t,:d,:h,:f)
                              ON CONFLICT (code, t_utc) DO UPDATE SET d_deg=EXCLUDED.d_deg, h_nt=EXCLUDED.h_nt, f_nt=EXCLUDED.f_nt"""), rows)
        for d in days:
            n = int((pd.to_datetime(df["t_utc"]).dt.date == d).sum()) if rows else 0
            c.execute(text("""INSERT INTO geomag.ref_obs_day(code, day, n_minutes, error) VALUES (:c,:d,:n,:e)
                              ON CONFLICT (code, day) DO UPDATE SET n_minutes=EXCLUDED.n_minutes, error=EXCLUDED.error, fetched_at=now()"""),
                      dict(c=code, d=d, n=n, e=error))
    return len(rows)


def ref_days(eng, code: str) -> dict:
    df = pd.read_sql(text("SELECT day, n_minutes, error FROM geomag.ref_obs_day WHERE code=:c"), eng, params={"c": code})
    return {r.day: (r.n_minutes, r.error) for r in df.itertuples()}


def read_ref_minutes(eng, code: str, days: list) -> pd.DataFrame:
    if not days:
        return pd.DataFrame(columns=["t_utc", "D_deg", "H_nT", "F_nT"])
    df = pd.read_sql(text("""SELECT t_utc, d_deg AS "D_deg", h_nt AS "H_nT", f_nt AS "F_nT" FROM geomag.ref_obs_minute
                             WHERE code=:c AND t_utc::date = ANY(:d) ORDER BY t_utc"""), eng, params={"c": code, "d": list(days)})
    df["t_utc"] = pd.to_datetime(df["t_utc"])
    return df


def historic_all(eng) -> pd.DataFrame:
    return pd.read_sql("""SELECT s.code, h.epoch, h.d_observatory, h.d_sukka, h.source FROM geomag.historic_annual h
                          JOIN geomag.station s USING (station_id) ORDER BY s.code, h.epoch""", eng)
