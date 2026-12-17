-- =====================================================================
--  Geomagnetic / declination database – Survey of Israel (מפ"י)
--  Target: PostgreSQL 14+ with PostGIS 3 (installed on geophyse1: PostgreSQL 19)   (server: geophyse1)
--  Run:  psql -h geophyse1 -U geomag_admin -d geomag -f schema.sql
--  Safe to re-run (IF NOT EXISTS everywhere).
-- =====================================================================
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS geomag;
SET search_path = geomag, public;

-- ---------------------------------------------------------------- reference tables
CREATE TABLE IF NOT EXISTS station (
    station_id    serial PRIMARY KEY,
    code          text UNIQUE NOT NULL,            -- BGY, AMATZIA, HERMON, EILAT ...
    name          text,
    kind          text DEFAULT 'hut',              -- observatory | hut | field_point
    active        boolean DEFAULT true,
    lat           double precision,
    lon           double precision,
    h_ellips_km   double precision,
    itm_e         double precision,
    itm_n         double precision,
    geom          geometry(Point, 4326),
    closed_on     date,
    notes         text
);

CREATE TABLE IF NOT EXISTS observer (
    observer_id serial PRIMARY KEY,
    name        text UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS import_batch (
    batch_id     serial PRIMARY KEY,
    source_file  text NOT NULL,
    imported_at  timestamptz DEFAULT now(),
    imported_by  text DEFAULT current_user,
    n_rows       integer,
    notes        text
);

-- ---------------------------------------------------------------- raw declination readings
CREATE TABLE IF NOT EXISTS observation (
    obs_id        bigserial PRIMARY KEY,
    station_id    integer NOT NULL REFERENCES station,
    obs_time      timestamp NOT NULL,              -- local time as written by observers
    obs_date      date GENERATED ALWAYS AS (obs_time::date) STORED,
    decimal_year  double precision,
    d_dd          double precision NOT NULL,       -- declination, decimal degrees, East +
    d_deg         integer,
    d_min         integer,
    d_sec         double precision,
    reading_no    smallint,                        -- in1 / in2 / in3
    file_id       text,                            -- e.g. bgy070126in1
    observer_id   integer REFERENCES observer,
    excluded      boolean DEFAULT false,           -- excluded by observer (storm etc.)
    qc_flag       text,                            -- set by dashboard QC
    use_override  boolean,                         -- manual decision in dashboard: true=use, false=reject, NULL=auto
    note          text,
    source_file   text,
    source_sheet  text,
    source_row    integer,
    batch_id      integer REFERENCES import_batch,
    created_at    timestamptz DEFAULT now(),
    CONSTRAINT observation_uk UNIQUE (station_id, obs_time, d_dd, file_id)
);
CREATE INDEX IF NOT EXISTS observation_date_idx ON observation (station_id, obs_date);
ALTER TABLE observation ADD COLUMN IF NOT EXISTS use_override boolean;
-- removed from the database by Amos (soft delete: hidden from every calculation and list, can be restored)
ALTER TABLE observation ADD COLUMN IF NOT EXISTS removed_at timestamptz;
ALTER TABLE observation ADD COLUMN IF NOT EXISTS decision_note text;      -- why the reading was used / excluded / removed

-- every decision taken in the dashboard (and every change that came from a re-imported MEAS workbook)
CREATE TABLE IF NOT EXISTS decision_log (
    log_id      bigserial PRIMARY KEY,
    obs_id      bigint REFERENCES observation ON DELETE CASCADE,
    action      text NOT NULL,                     -- auto | use | exclude | remove | restore | excel_update
    old_value   text,
    new_value   text,
    reason      text,
    client      text,                              -- address of the PC that made the change (there is no login)
    at          timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS decision_log_obs_idx ON decision_log (obs_id, at);

-- raw hut files (bgyDDMMYY.inN.xlsx): every reading kept for audit / recomputation
CREATE TABLE IF NOT EXISTS raw_set (
    raw_id          bigserial PRIMARY KEY,
    obs_id          bigint REFERENCES observation ON DELETE SET NULL,
    file_name       text NOT NULL,
    folder          text,
    file_id         text,
    set_date        date,
    date_source     text,                          -- DDMMYY / folder / ...
    t_first         time,
    t_last          time,
    mark_1          double precision,              -- azimuth-mark readings [deg]
    mark_2          double precision,
    mag_1           double precision,              -- magnet readings [deg]
    mag_2           double precision,
    mag_3           double precision,
    mag_4           double precision,
    c_mark_azimuth  double precision,              -- true azimuth of the mark (C)
    d_dd            double precision,              -- C-(A-B)
    d_independent   double precision,
    warnings        text,
    file_bytes      bytea,                         -- original file, so nothing is lost
    imported_at     timestamptz DEFAULT now(),
    CONSTRAINT raw_set_uk UNIQUE (file_id, set_date, mag_1, mark_1)
);

-- settings / tolerances (sheet 'מידע כללי')
CREATE TABLE IF NOT EXISTS setting (
    key    text PRIMARY KEY,
    vmin   double precision,
    vmax   double precision,
    note   text
);
INSERT INTO setting(key, vmin, vmax, note) VALUES
 ('DAILY_DELTA', 0.01, 0.025, 'max spread between readings of a day [deg]'),
 ('MINMAX_ANNUAL_DELTA', 0.1, 0.14, NULL),
 ('MODEL_VS_MEAS', 0.2, 0.3, NULL),
 ('OBSERVATORY_VS_MEAS', 0.01, 0.025, NULL),
 ('ANNUAL CHANGE(AVG MEAS_DATA)', 0.01, 0.1, NULL)
ON CONFLICT (key) DO NOTHING;

-- ---------------------------------------------------------------- space weather (Kp / ap)
CREATE TABLE IF NOT EXISTS space_weather_kp (
    t_utc       timestamp PRIMARY KEY,             -- start of the 3-hour UTC interval
    kp          real,
    ap          real,
    status      text,                              -- def (definitive) | pre (nowcast) | swpc
    source      text,                              -- GFZ | SWPC
    fetched_at  timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS kp_forecast (
    t_utc       timestamp PRIMARY KEY,
    kp          real,
    kind        text,                              -- observed | estimated | predicted
    noaa_scale  text,                              -- G1..G5
    fetched_at  timestamptz DEFAULT now()
);
INSERT INTO setting(key, vmin, vmax, note) VALUES
 ('KP_WARN', 4, NULL, 'Kp at the reading time from which it is flagged'),
 ('KP_SEVERE', 6, NULL, 'Kp from which exclusion is suggested (G2 storm)')
ON CONFLICT (key) DO NOTHING;

-- Sq (solar quiet) diurnal curve per month: deviation of D from its daily mean vs solar local time.
-- Filled from quiet days at a reference observatory (INTERMAGNET) and used to normalize readings to a fixed hour.
CREATE TABLE IF NOT EXISTS sq_curve (
    source      text NOT NULL,                     -- e.g. 'IZN 2024-2026 quiet days'
    month       smallint NOT NULL,                 -- 1..12
    lt_hour     real NOT NULL,                     -- solar local time at BGY [h]
    dd_arcmin   real,                              -- D minus daily mean [arcmin]
    n_days      integer,
    created_at  timestamptz DEFAULT now(),
    PRIMARY KEY (source, month, lt_hour)
);

-- minute data of a reference INTERMAGNET observatory, downloaded for measuring days and quiet days
CREATE TABLE IF NOT EXISTS ref_obs_minute (
    code   text NOT NULL,                          -- IAGA code, e.g. IZN
    t_utc  timestamp NOT NULL,
    d_deg  double precision,
    h_nt   real,
    f_nt   real,
    PRIMARY KEY (code, t_utc)
);
CREATE TABLE IF NOT EXISTS ref_obs_day (
    code        text NOT NULL,
    day         date NOT NULL,
    n_minutes   integer,
    error       text,
    fetched_at  timestamptz DEFAULT now(),
    PRIMARY KEY (code, day)
);

-- ---------------------------------------------------------------- historic yearly series (1984-2019 etc.)
CREATE TABLE IF NOT EXISTS historic_annual (
    station_id       integer REFERENCES station,
    epoch            double precision,             -- 1984, 1984.5 ...
    d_observatory    double precision,
    d_sukka          double precision,
    d_model          double precision,
    model_name       text,
    source           text,
    PRIMARY KEY (station_id, epoch)
);

-- ---------------------------------------------------------------- continuous observatory data (BGY until ~2022/3)
CREATE TABLE IF NOT EXISTS observatory_series (
    station_id  integer REFERENCES station,
    t           timestamp NOT NULL,
    x_nt        real, y_nt real, z_nt real, f_nt real,
    d_dd        double precision,
    i_dd        double precision,
    resolution  interval DEFAULT '1 minute',
    source      text,
    PRIMARY KEY (station_id, t)
);

-- ---------------------------------------------------------------- field points (QGIS layer) and their measurements
CREATE TABLE IF NOT EXISTS field_point (
    point_id   serial PRIMARY KEY,
    name       text,
    number     integer,
    itm_e      double precision,
    itm_n      double precision,
    h_m        double precision,
    geom_itm   geometry(Point, 2039),
    geom       geometry(Point, 4326),
    source     text,
    CONSTRAINT field_point_uk UNIQUE (name, number)
);
CREATE INDEX IF NOT EXISTS field_point_gix ON field_point USING gist (geom);

CREATE TABLE IF NOT EXISTS field_measurement (
    meas_id         bigserial PRIMARY KEY,
    point_id        integer REFERENCES field_point,
    epoch           double precision,              -- epoch the value refers to (e.g. 2024.5)
    meas_date       date,
    d_dd            double precision,
    delta_from_bgy  double precision,
    f_nt            double precision,              -- GEM total field, if measured
    method          text,                          -- theodolite+fluxgate / reduced / etc.
    source          text,
    note            text,
    CONSTRAINT field_measurement_uk UNIQUE (point_id, epoch, source)
);

-- ---------------------------------------------------------------- kriging / model grids
CREATE TABLE IF NOT EXISTS grid_run (
    run_id        serial PRIMARY KEY,
    created_at    timestamptz DEFAULT now(),
    epoch         double precision,
    kind          text,                            -- kriging | model | delta | official_grid
    model_name    text,                            -- WMMHR-2025, IGRF-14, ...
    variogram     text,
    params        jsonb,
    note          text
);
CREATE TABLE IF NOT EXISTS grid_node (
    run_id    integer REFERENCES grid_run ON DELETE CASCADE,
    node      integer,
    lat       double precision,
    lon       double precision,
    value     double precision,
    sigma     double precision,
    geom      geometry(Point, 4326),
    PRIMARY KEY (run_id, node)
);

-- ---------------------------------------------------------------- GEM magnetometer
CREATE TABLE IF NOT EXISTS gem_session (
    session_id   serial PRIMARY KEY,
    station_id   integer REFERENCES station,
    point_id     integer REFERENCES field_point,
    session_date date,
    instrument   text,                             -- GSM-19 serial ...
    source_file  text,
    f_median     double precision,
    f_range      double precision,
    f_std        double precision,
    tol_nt       double precision DEFAULT 10,
    status       text,
    note         text
);
CREATE TABLE IF NOT EXISTS gem_reading (
    session_id integer REFERENCES gem_session ON DELETE CASCADE,
    seq        integer,
    t          interval,
    f_nt       double precision,
    sq         smallint,
    PRIMARY KEY (session_id, seq)
);

-- GEM 5-point site check (centre + N/E/S/W, optional closing centre reading)
CREATE TABLE IF NOT EXISTS site_check (
    check_id     serial PRIMARY KEY,
    created_at   timestamptz DEFAULT now(),
    check_time   timestamptz,
    site         text,
    station_id   integer REFERENCES station,
    point_id     integer REFERENCES field_point ON DELETE SET NULL,
    itm_e        double precision,
    itm_n        double precision,
    distance_m   double precision,
    tol_nt       double precision,
    operator     text,
    instrument   text,
    status       text,
    max_df_nt    double precision,
    gradient_nt_m double precision,
    drift_nt     double precision,
    readings     jsonb,
    result       jsonb,
    note         text,
    client       text
);

-- ---------------------------------------------------------------- published annual product
CREATE TABLE IF NOT EXISTS annual_product (
    station_id      integer REFERENCES station,
    year            integer,
    d_mean          double precision,
    d_std           double precision,
    n_days          integer,
    n_readings      integer,
    rate_arcmin_yr  double precision,
    published       boolean DEFAULT false,
    published_on    date,
    approved_by     text,
    note            text,
    PRIMARY KEY (station_id, year)
);

-- ---------------------------------------------------------------- views
CREATE OR REPLACE VIEW v_daily_mean AS
SELECT s.code AS station, o.obs_date, extract(year FROM o.obs_date)::int AS year,
       avg(o.d_dd) AS d_mean, count(*) AS n, max(o.d_dd) - min(o.d_dd) AS spread
FROM observation o JOIN station s USING (station_id)
WHERE coalesce(o.use_override, NOT o.excluded) AND o.removed_at IS NULL
GROUP BY s.code, o.obs_date;

-- looks like Amos' AVGyyyy sheets (one row per reading + daily mean), for Excel users / QGIS
CREATE OR REPLACE VIEW v_meas AS
SELECT s.code AS station, extract(year FROM o.obs_date)::int AS year,
       o.file_id AS "FILE", o.obs_date AS "DATE", extract(doy FROM o.obs_date)::int AS "JULIAN DAY",
       o.d_deg AS "D", o.d_min AS "M", round(o.d_sec::numeric, 1) AS "S", o.d_dd AS "DD",
       avg(o.d_dd) FILTER (WHERE coalesce(o.use_override, NOT o.excluded)) OVER (PARTITION BY o.station_id, o.obs_date) AS "AVG per day",
       ob.name AS "Observer", o.note AS "Notes", to_char(o.obs_time, 'HH24:MI') AS "Time",
       coalesce(o.use_override, NOT o.excluded) AS used
FROM observation o JOIN station s USING (station_id) LEFT JOIN observer ob USING (observer_id)
WHERE o.removed_at IS NULL
ORDER BY o.obs_time;

CREATE OR REPLACE VIEW v_annual AS
SELECT station, year, avg(d_mean) AS d_mean, stddev(d_mean) AS d_std, count(*) AS n_days,
       (avg(d_mean) - lag(avg(d_mean)) OVER (PARTITION BY station ORDER BY year)) * 60 AS rate_arcmin_yr
FROM v_daily_mean GROUP BY station, year;

-- the view QGIS can load directly (Layer > Add PostGIS layer)
CREATE OR REPLACE VIEW v_field_points_latest AS
SELECT DISTINCT ON (p.point_id) p.point_id, p.name, p.number, m.epoch, m.d_dd, m.delta_from_bgy, p.geom
FROM field_point p LEFT JOIN field_measurement m USING (point_id)
ORDER BY p.point_id, m.epoch DESC NULLS LAST;

-- ---------------------------------------------------------------- seed stations (OBS_LOC sheet)
INSERT INTO station (code, name, kind, lat, lon, h_ellips_km, itm_e, itm_n, active, geom) VALUES
 ('BGY',     'Bar Giora',  'hut',          31.729167, 35.072222, 0.67, 208600, 625800, true,  ST_SetSRID(ST_MakePoint(35.072222, 31.729167), 4326)),
 ('AMATZIA', 'Amatzia',    'observatory',  31.632500, 34.913611, 0.35, NULL,   NULL,   false, ST_SetSRID(ST_MakePoint(34.913611, 31.632500), 4326)),
 ('HERMON',  'Hermon',     'observatory',  33.307778, 35.771111, 1.57, 272220, 810530, false, ST_SetSRID(ST_MakePoint(35.771111, 33.307778), 4326)),
 ('EILAT',   'Eilat',      'observatory',  29.666389, 34.956389, 0.40, NULL,   NULL,   false, ST_SetSRID(ST_MakePoint(34.956389, 29.666389), 4326))
ON CONFLICT (code) DO NOTHING;
