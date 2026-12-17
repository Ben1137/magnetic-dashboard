// Thin fetch wrapper + typed endpoints for the FastAPI backend.
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Every state-changing request carries this header; the server refuses writes without it (cross-site protection). */
export const WRITE_HEADERS = { "X-GeoMag": "1" };

/** FastAPI `detail`: a string, a validation list, or a bilingual {code, he, en}. */
export function detailText(d: unknown, fallback: string): string {
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((x: { msg: string }) => x.msg).join("; ");
  if (d && typeof d === "object" && "he" in d) {
    const m = d as { he: string; en: string };
    return document.documentElement.lang === "en" ? m.en : m.he;
  }
  return fallback;
}

async function fail(res: Response): Promise<never> {
  const b = await res.json().catch(() => ({}));
  throw new ApiError(res.status, detailText(b.detail, res.statusText));
}

export async function getJson<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const qs = params
    ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)])).toString()
    : "";
  const res = await fetch(`/api${path}${qs}`);
  if (!res.ok) return fail(res);
  return res.json() as Promise<T>;
}

export interface Health {
  version: string;
  db_configured: boolean;
  db_ok: boolean;
  readings?: number;
  raw_files?: number;
  points?: number;
  last_import?: number | null;
  db_error?: string;
  schema_missing?: string[];
}

export interface QC {
  method: "mad" | "trend" | "none";
  k: number;
  window_days: number;
  daily_delta: number;
  /** storm filter: readings taken at Kp >= kp_max are left out (0 = off) */
  kp_max: number;
}

export interface Kpi {
  year: number;
  D_mean: number;
  D_dms: string;
  rate_arcmin: number | null;
  n_days: number;
  prev_year: number;
  prev_D_mean: number;
  prev_rate_arcmin: number | null;
  last_date: string;
  last_daily_D: number;
  model_today: { model: string; D: number; uD: number; delta_arcmin: number };
  n_rejected: number;
  n_readings: number;
}

export interface Overview {
  empty: boolean;
  station: { code: string; name: string; lat: number; lon: number };
  kpi: Kpi;
  tolerances: Record<string, number>;
  readings: { datetime: string; D_dd: number; use: boolean; flag_reason: string }[];
  daily: { date: string; D_dd: number; n: number }[];
  annual: { year: number; D_mean: number; rate_prev_arcmin: number | null; n_days: number }[];
  models: Record<string, { t: number; D: number }[]>;
  issues: string[];
}

export const api = {
  health: () => getJson<Health>("/health"),
  overview: (qc: QC) => getJson<Overview>("/overview", { ...qc }),
};

// ---------------------------------------------------------------- calculators (stage 2)
export type ModelKey = "WMMHR" | "WMM" | "IGRF" | "WMM2020";
export interface ModelInfo { key: ModelKey; label: string; start: number; end: number }
export interface Validity { model: ModelKey; label: string; start: number; end: number; in_validity: boolean }
export interface Place { group: string; name: string; lat: number; lon: number; h_km: number }
export interface Loc { lat: number; lon: number; alt_km: number; alt_ref: "msl" | "ellipsoid" }

export interface DeclinationRes {
  date: string; decimal_year: number; lat: number; lon: number; alt_km: number; validity: Validity;
  D: number; D_dm: string; D_dms: string; dD: number; uD: number; summary: string;
  bgy_correction: null | { year: number; model: string; bgy_model: number; bgy_measured: number; offset_arcmin: number; D_corrected: number; D_corrected_dm: string };
}
export interface HistoricRes {
  model: string; label: string;
  rows: { year: number; D: number | null; D_dm: string; rate_arcmin: number | null }[];
  measured: null | { sukka: { year: number; D: number }[]; observatory: { year: number; D: number }[] };
}
export type Comp = "D" | "I" | "H" | "X" | "Y" | "Z" | "F";
export interface FieldRes {
  validity: Validity; end_validity: boolean;
  rows: ({ decimal_year: number } & Record<Comp, number | null>)[];
  change: Record<Comp, number>; uncertainty: Record<Comp, number>;
}
export interface GridRes { validity: Validity; component: string; date: string; alt_km: number; lat: number[]; lon: number[]; z: (number | null)[][] }
export interface CompassRes {
  bearing: number; validity: Validity; D: number; D_dm: string; uD: number; true_bearing: number; true_bearing_dms: string;
  convergence: number | null; grid_bearing: number | null;
  measured: null | { year: number; D: number; true_bearing: number; grid_bearing: number | null };
}
export interface CoordsRes { lat: number; lon: number; lat_dms: string; lon_dms: string; e: number; n: number; convergence: number | null }

type P = Record<string, string | number | undefined>;
export const calc = {
  models: () => getJson<ModelInfo[]>("/calc/models"),
  places: () => getJson<Place[]>("/calc/places"),
  coords: (p: P) => getJson<CoordsRes>("/calc/coords", p),
  declination: (p: P) => getJson<DeclinationRes>("/calc/declination", p),
  historic: (p: P) => getJson<HistoricRes>("/calc/historic", p),
  field: (p: P) => getJson<FieldRes>("/calc/field", p),
  grid: (p: P) => getJson<GridRes>("/calc/grid", p),
  compass: (p: P) => getJson<CompassRes>("/calc/compass", p),
};

// ---------------------------------------------------------------- export
export interface SheetOut { name: string; rows: Record<string, unknown>[]; columns?: string[] }

export async function downloadExcel(filename: string, sheets: SheetOut[], rtl = false) {
  const res = await fetch("/api/export/excel", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...WRITE_HEADERS },
    body: JSON.stringify({ filename, sheets, rtl }),
  });
  if (!res.ok) return fail(res);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `${filename}.xlsx`;
  a.click();
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------- raw .in files (stage 3)
export interface Msg { code: string; he: string; en: string }
export interface RawFile {
  idx: number; file: string; folder: string; file_id: string | null; reading: number | null;
  date: string | null; date_source: string | null; t_first: string | null; t_last: string | null;
  D_dd: number | null; D_dms: string | null; dev_arcmin: number | null; use: boolean;
  status: "new" | "new_set" | "exists" | "exists_diff" | "renamed_twin" | null;
  warnings: Msg[]; blocking: boolean; error: string | null;
}
export interface RawDaily { date: string; n_files: number; n_used: number | null; D_mean: number | null; D_dms: string; spread_arcmin: number | null }
export interface RawBatch { batch_id: string; source: "upload" | "folder"; files: RawFile[]; daily: RawDaily[]; folder?: string; files_in_folder?: number }
export interface StoredRaw { raw_id: number; obs_id: number | null; file_name: string; folder: string | null; file_id: string | null; set_date: string | null; date_source: string | null; t_first: string | null; D_dd: number | null; warnings: string; imported_at: string; has_file: boolean;
  use_override: boolean | null; removed: boolean; decision_note: string | null; in_mean: boolean | null; flag_reason: string; flag_reason_en: string }
export interface SyncRes { files: number; new_files: number; new_readings: number; held: number; held_files?: string[]; log: string[] }
export interface Reading {
  obs_id: number; use_override: boolean | null; decision_note?: string | null; source_file: string | null; datetime: string; D_dd: number;
  observer: string | null; file_id: string | null; reading: number | null; excluded: boolean; note: string | null;
  flag_reason: string; flag_reason_en: string; use: boolean;
  kp?: number | null; storm?: "" | "warn" | "severe"; noaa_scale?: string | null;
}

async function send<T>(method: string, path: string, body?: unknown, form?: FormData): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: form ? WRITE_HEADERS : { "Content-Type": "application/json", ...WRITE_HEADERS },
    body: form ?? (body === undefined ? undefined : JSON.stringify(body)),
  });
  if (!res.ok) return fail(res);
  return res.json() as Promise<T>;
}

export const raw = {
  check: (files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f, f.name));
    return send<RawBatch>("POST", "/raw/check", undefined, fd);
  },
  scanFolder: () => send<RawBatch>("POST", "/raw/scan-folder"),
  commit: (batch_id: string, include: number[], date_override: Record<number, string>, observer: string | null) =>
    send<{ saved_files: number; new_readings: number }>("POST", "/raw/commit", { batch_id, include, date_override, observer }),
  sync: () => send<SyncRes>("POST", "/raw/sync"),
  stored: (qc?: QC) => getJson<StoredRaw[]>("/raw/stored", qc ? { ...qc } : undefined),
};

export const observations = {
  list: (year: number | undefined, qc: QC) => getJson<Reading[]>("/readings", { year, ...qc }),
  add: (o: { date: string; time: string; D: string; observer?: string; file_id?: string; reading?: number | null; note?: string }) =>
    send<{ inserted: number; D_dd: number; D_dms: string }>("POST", "/observations", o),
  setUse: (obs_id: number, use: boolean | null, reason?: string) => send<{ obs_id: number }>("PATCH", `/observations/${obs_id}`, { use, reason }),
  remove: (obs_id: number) => send<{ deleted: number }>("DELETE", `/observations/${obs_id}`),
  decide: (obs_ids: number[], action: DecisionAction, reason?: string) =>
    send<{ changed: number }>("POST", "/observations/decide", { obs_ids, action, reason: reason || undefined }),
  removed: () => getJson<RemovedReading[]>("/observations/removed"),
  log: (obs_id?: number) => getJson<DecisionLog[]>("/observations/log", { obs_id }),
};

export type DecisionAction = "auto" | "use" | "exclude" | "remove" | "restore";
export interface RemovedReading { obs_id: number; datetime: string; D_dd: number; D_dms: string; file_id: string; source_file: string | null; removed_at: string; reason: string | null }
export interface DecisionLog {
  log_id: number; obs_id: number | null; action: DecisionAction | "excel_update"; old: string | null; new: string | null;
  reason: string | null; client: string | null; at: string; file_id: string | null; date: string | null; D_dd: number | null;
}

// ---------------------------------------------------------------- annual product + report (stage 4)
export interface AnnualRow {
  year: number; D_mean: number; D_dms: string; D_dm: string; D_median: number; D_std: number | null; D_min: number; D_max: number;
  n_days: number; n_readings: number; sem_arcmin: number | null; rate_prev_arcmin: number | null; rate_fit_arcmin: number | null;
  rate_3y_arcmin: number | null; first: string; last: string; coverage_ok: boolean;
}
export interface Published { D_mean: number; rate_arcmin: number | null; published: boolean; published_on: string | null; approved_by: string | null; note: string | null }
export interface AnnualProduct {
  annual: AnnualRow[]; with_history: { year: number; D_mean: number; source: "history" | "measured"; rate_prev_arcmin: number | null }[];
  published: Record<string, Published>; tolerances: Record<string, number>;
}
export interface YearDetail {
  year: number;
  stats: { D_mean: number; D_dms: string; D_dm: string; D_std: number | null; sem_arcmin: number | null; n_days: number; n_readings: number; rate_prev_arcmin: number | null; rate_fit_arcmin: number | null; rate_3y_arcmin: number | null };
  readings: (Reading & { date: string; julian_day: number; D_d: number; D_m: number; D_s: number; day_spread: number | null; z: number | null })[];
  daily: { date: string; D_dd: number; n: number; spread: number | null }[];
  models: { model: string; D: number; delta_arcmin: number; uD: number }[];
  trend: null | { rate_end_arcmin: number; seasonal_amp_arcmin: number; rms_arcmin: number };
  published: Published | null;
}

export const qcQuery = (qc: QC) => new URLSearchParams(Object.entries(qc).map(([k, v]) => [k, String(v)])).toString();

export const annualApi = {
  product: (qc: QC) => getJson<AnnualProduct>("/annual/product", { ...qc }),
  year: (y: number, qc: QC) => getJson<YearDetail>(`/annual/year/${y}`, { ...qc }),
  publish: (y: number, qc: QC, approved_by: string, note: string, published = true) =>
    send<{ year: number }>("POST", `/annual/year/${y}/publish?${qcQuery(qc)}`, { approved_by, note, published }),
  reportUrl: (y: number, qc: QC, lang: string, notes: string) =>
    `/api/annual/report/${y}?${qcQuery(qc)}&lang=${lang}&notes=${encodeURIComponent(notes)}`,
  measUrl: (qc: QC) => `/api/annual/export/meas.xlsx?${qcQuery(qc)}`,
};

// ---------------------------------------------------------------- comparisons + import (stage 5)
export interface TrendRes { rate_end_arcmin: number; seasonal_amp_arcmin: number[]; rms_arcmin: number; n: number; t_end: number;
  fit: { date: string; D: number }[]; forecast: { date: string; D: number }[]; daily: { date: string; D: number; resid_arcmin: number }[] }
export interface MvmRes { models: string[]; daily: Record<string, number | string | null>[]; yearly: Record<string, number | null>[] }
export interface PeriodStats { n: number; mean: number; std_arcmin: number; values: { date: string; D: number }[] }
export interface PeriodsRes { a: PeriodStats; b: PeriodStats; diff_arcmin: number; rate_arcmin_per_year: number | null; years_between: number; t: number; p: number }
export interface HistoryRes {
  history: { year: number; obs_observatory: number | null; obs_sukka: number | null; model_igrf: number | null }[];
  annual: { year: number; D_mean: number; rate_prev_arcmin: number | null }[];
  igrf: { t: number; D: number }[];
  combined: { year: number; D_mean: number; source: string; rate_prev_arcmin: number | null }[];
}
export interface StationRes { code: string; lat: number; lon: number; h_km: number; n_readings: number;
  annual: { year: number; D_mean: number; n_days: number; igrf: number; station_minus_igrf_arcmin: number; minus_bgy_arcmin?: number | null }[] }
export interface TableCheck { import_id: string; file: string; issues: string[];
  summary: { station: string; n: number; new: number; first: string; last: string }[];
  preview: { station: string; datetime: string; D_dd: number; observer: string | null; note: string | null; exists: boolean }[] }

export const compareApi = {
  trend: (p: Record<string, number>, qc: QC) => getJson<TrendRes>("/compare/trend", { ...p, ...qc }),
  mvm: (qc: QC) => getJson<MvmRes>("/compare/model-vs-measured", { ...qc }),
  periods: (p: Record<string, string>, qc: QC) => getJson<PeriodsRes>("/compare/periods", { ...p, ...qc }),
  history: (qc: QC) => getJson<HistoryRes>("/compare/history", { ...qc }),
  stations: (qc: QC) => getJson<StationRes[]>("/compare/stations", { ...qc }),
  daily: (qc: QC) => getJson<{ date: string; year: number; decimal_year: number; D_dd: number; n: number }[]>("/daily", { ...qc }),
};

export const importApi = {
  tableCheck: (file: File, station: string) => {
    const fd = new FormData(); fd.append("file", file, file.name); fd.append("station", station);
    return send<TableCheck>("POST", "/import/table/check", undefined, fd);
  },
  tableCommit: (import_id: string) => send<{ inserted: number }>("POST", "/import/table/commit", { import_id }),
  meas: (file: File) => { const fd = new FormData(); fd.append("file", file, file.name); return send<{ result: Record<string, number>; issues: string[] }>("POST", "/import/meas", undefined, fd); },
};

// ---------------------------------------------------------------- stage 6: map, QGIS layer, kriging
export interface MapParams { epoch: number; reduce: "bgy" | "model" | "none"; model: string }
export interface KrigeParams extends MapParams { variogram: string; step: number; max_dist_km: number; detrend: "model" | "none" }
export interface FieldPoint {
  point_id: number; name: string; number: number | null; lat: number; lon: number; itm_e: number; itm_n: number;
  epoch: number; D_meas: number; delta_from_bgy: number | null; shift_arcmin: number; D_epoch: number;
  model_D: number; resid_arcmin: number; source: string; krig_D?: number; krig_minus_meas_arcmin?: number;
}
export interface ReduceInfo { method: string; epoch: number; model: string; bgy_target?: number | null; fallback?: string }
export interface MapStation { code: string; lat: number; lon: number; itm_e: number | null; itm_n: number | null; n: number }
export interface PointsRes { info: ReduceInfo; points: FieldPoint[]; stations: MapStation[] }
export interface MapConfig { tiles: string | null; attribution: string; bbox: [number, number, number, number]; models: string[] }
export interface Stat { n: number; mean?: number; min?: number; max?: number; rms?: number }
export type Grid = (number | null)[][];
export interface OfficialNode { node: number; lon: number; lat: number; column: string; official: number; krig: number | null; model: number; krig_minus_official_arcmin: number | null; model_minus_official_arcmin: number }
export interface KrigeRes {
  info: ReduceInfo; variogram: string; variogram_params: number[]; variogram_units: string; detrend: string;
  lon: number[]; lat: number[]; krig: Grid; sigma_arcmin: Grid; model: Grid; delta_arcmin: Grid;
  stats: Record<"krig" | "model" | "delta_arcmin" | "sigma_arcmin" | "krig_minus_meas_arcmin", Stat>;
  points: FieldPoint[]; official: OfficialNode[];
}
export interface CompareRes {
  model: string; distance_km: number; azimuth_deg: number; model_a: number; model_b: number; model_diff_arcmin: number;
  value_a: number | null; value_b: number | null; value_diff_arcmin?: number; gradient_arcmin_per_km?: number;
  resid_a_arcmin?: number; resid_b_arcmin?: number;
}
export interface LayerCheck {
  layer_id: string; file: string; layers: string[]; n: number; fields: string[]; numeric_fields: string[];
  guess: { name: string | null; number: string | null; value: string | null; delta: string | null };
  bbox: number[]; preview: Record<string, unknown>[];
}
export interface SavedGrid { run_id: number; created_at: string; epoch: number; kind: string; model_name: string | null; variogram: string | null; note: string | null; nodes: number }

const qs = (o: object) => new URLSearchParams(Object.entries(o).map(([k, v]) => [k, String(v)])).toString();

export const mapApi = {
  config: () => getJson<MapConfig>("/map/config"),
  points: (p: MapParams, qc: QC) => getJson<PointsRes>("/map/points", { ...p, ...qc }),
  krige: (p: KrigeParams, qc: QC) => getJson<KrigeRes>("/map/krige", { ...p, ...qc }),
  cv: (p: KrigeParams, qc: QC) => getJson<{ stats: Stat; rows: { name: string; lon: number; lat: number; measured: number; loo_error_arcmin: number }[] }>("/map/krige/cv", { ...p, ...qc }),
  compare: (body: { a: { lat: number; lon: number; value?: number | null }; b: { lat: number; lon: number; value?: number | null }; model: string; epoch: number }) =>
    send<CompareRes>("POST", "/map/compare", body),
  save: (p: KrigeParams, qc: QC) => send<{ run_ids: Record<string, number>; nodes: number }>("POST", `/map/krige/save?${qs({ ...p, ...qc })}`),
  grids: () => getJson<SavedGrid[]>("/map/grids"),
  krigeUrl: (fmt: "xlsx" | "tif" | "csv", layer: string, p: KrigeParams, qc: QC) => `/api/map/krige/export?${qs({ fmt, layer, ...p, ...qc })}`,
  pointsUrl: (fmt: "geojson" | "csv" | "xlsx", p: MapParams, qc: QC) => `/api/map/points/export?${qs({ fmt, ...p, ...qc })}`,
  layerCheck: (file: File, layer?: string) => {
    const fd = new FormData(); fd.append("file", file, file.name); if (layer) fd.append("layer", layer);
    return send<LayerCheck>("POST", "/map/layer/check", undefined, fd);
  },
  layerCommit: (body: { layer_id: string; name_field: string; number_field: string | null; value_field: string; value_kind: "D_dd" | "delta"; epoch: number; source: string }, qc: QC) =>
    send<{ saved: number; skipped: number }>("POST", `/map/layer/commit?${qs(qc)}`, body),
};

// ---------------------------------------------------------------- stage 7: GEM magnetometer
export type GemStatus = "ok" | "marginal" | "disturbed";
export interface GemSummary {
  n: number; F_median: number; F_mean: number; F_std: number; F_range: number; max_jump: number; range_arcmin_equiv: number;
  n_flagged: number; tol_nT: number; tol_arcmin: number; status: GemStatus; H_nT: number; window_min: number;
  max_window_range_nT: number; max_window_range_arcmin: number; window_status: GemStatus; start_s: number; end_s: number;
  has_clock: boolean; n_intervals: number;
}
export interface GemInterval { start_s: number; end_s: number; start: string; end: string; max_range_nT: number }
export interface GemReading {
  obs_id: number; time: string; D_dd: number; file_id: string | null; reading: number | null; use_override: boolean | null;
  gem_range_nT: number | null; n_gem: number; status: GemStatus | "no_gem";
}
export interface GemResult {
  summary: GemSummary; series: { t: number[]; F: number[]; win: number[] }; intervals: GemInterval[]; readings: GemReading[];
}
export interface GemFile extends Partial<GemResult> { file: string; idx?: number; date?: string | null; error?: string }
export interface GemSession {
  session_id: number; session_date: string; site: string; point_id: number | null; point_name: string | null; instrument: string | null;
  source_file: string; f_median: number; f_range: number; f_std: number; tol_nt: number; status: GemStatus; note: string | null; n: number;
}
export interface GemParams { tol_nT: number; window_min: number; min_quality: number | null; time_offset_h: number; station: string }

export const gemApi = {
  check: (files: File[], p: GemParams) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f, f.name));
    Object.entries(p).forEach(([k, v]) => v !== null && v !== undefined && fd.append(k, String(v)));
    return send<{ batch_id: string; files: GemFile[] }>("POST", "/gem/check", undefined, fd);
  },
  commit: (batch_id: string, files: { idx: number; date: string; instrument?: string | null; note?: string | null }[]) =>
    send<{ session_ids: number[] }>("POST", "/gem/commit", { batch_id, files }),
  sessions: () => getJson<GemSession[]>("/gem/sessions"),
  session: (id: number, window_min: number, time_offset_h: number) =>
    getJson<GemResult & { session: Record<string, unknown> }>(`/gem/sessions/${id}`, { window_min, time_offset_h }),
  remove: (id: number) => send<{ deleted: number }>("DELETE", `/gem/sessions/${id}`),
  exportUrl: (id: number) => `/api/gem/sessions/${id}/export`,
  sampleUrl: (disturbed: boolean) => `/api/gem/sample?disturbed=${disturbed}`,
};

// ---------------------------------------------------------------- round 1: space weather (Kp / ap)
export type StormLevel = "" | "warn" | "severe";
export interface SWStatus {
  n: number; first: string | null; last: string | null; fetched_at: string | null; n_definitive: number; last_definitive: string | null;
  forecast_fetched_at: string | null; forecast_until: string | null; internet: boolean; timezone: string; kp_warn: number; kp_severe: number;
}
export interface KpPoint { t_utc: string; Kp: number; ap?: number | null; status?: string; source?: string; kind?: string; noaa_scale?: string | null }
export interface ForecastDay { date: string; kp_max: number; kp_morning_max: number | null; noaa_scale: string | null; kind: string; advice: "go" | "caution" | "no_go" }
export interface Forecast { series: KpPoint[]; days: ForecastDay[]; upcoming: ForecastDay[]; fetched_at: string | null; error: string | null; kp_warn: number; kp_severe: number }
export interface KpReading {
  obs_id: number; datetime: string; t_utc: string; D_dd: number; file_id: string | null; observer: string | null; kp: number | null; ap: number | null;
  kp_day_max: number | null; kp_source: string; storm: StormLevel; noaa_scale: string | null; use: boolean; use_override: boolean | null;
  flag_reason: string; flag_reason_en: string;
}
export const spaceWeather = {
  status: () => getJson<SWStatus>("/spaceweather/status"),
  sync: () => send<{ kp_values: number; forecast_values: number; errors: string[]; log: string[] }>("POST", "/spaceweather/sync"),
  forecast: () => getJson<Forecast>("/spaceweather/forecast"),
  kp: (start: string, end: string, qc: QC) => getJson<{ kp: KpPoint[]; readings: KpReading[] }>("/spaceweather/kp", { start, end, ...qc }),
  readings: (year: number | undefined, qc: QC) =>
    getJson<{ summary: { n: number; with_kp: number; warn: number; severe: number; suggest_exclude: number }; rows: KpReading[]; suggest_exclude: number[] }>(
      "/spaceweather/readings", { year, ...qc }),
};

// ---------------------------------------------------------------- round 1: Sq diurnal + seasonal model
export interface SqParams { degree: number; seasonal: number; diurnal: number; modulation: boolean; ridge: string; ref_hour: number; from_year: number; curve?: string }
export interface SqFit {
  mode: "fit" | "curve"; n: number; t0: number; ridge: number; edf: number; rms_arcmin: number; rate_arcmin_yr: number; seasonal_amp_arcmin: number;
  diurnal_amp_summer_arcmin: number; lt_min: number; lt_max: number; lt_span_h: number; ref_lt_solar: number; condition: number; warnings: string[];
  coef: { name: string; group: string; value: number; se: number }[];
  readings: { obs_id: number; datetime: string; file_id: string | null; D_dd: number; lt_solar: number; sq_correction_arcmin: number; sq_correction_se_arcmin: number | null; D_norm: number; resid_arcmin: number; partial_diurnal_arcmin: number }[];
  lt_grid: number[]; sq_curve: Record<string, number[]>; season_curve: { doy: number[]; dD_arcmin: number[] };
  daily: { date: string; D: number; D_norm: number; corr: number; n: number }[];
  annual: { year: number; D_mean: number; D_norm_mean: number; n_days: number; diff_arcmin: number; rate_arcmin: number | null; rate_norm_arcmin: number | null }[];
  hour_effect: { local_hour: number; mean_resid_arcmin: number; std_arcmin: number | null; n: number }[];
  ref_hour_local: number;
}
export const sqApi = {
  fit: (p: SqParams, qc: QC) => getJson<SqFit>("/sq/fit", { ...p, modulation: String(p.modulation), ...qc }),
  curves: () => getJson<{ source: string; months: number; n_days: number | null; created_at: string }[]>("/sq/curves"),
};

// ---------------------------------------------------------------- round 1: cross-calibration + transfer between observatories
export interface RefObservatory { code: string; name: string; lat: number; lon: number; days_ok: number; days_tried: number }
export interface PairOffset {
  a: string; b: string; n: number; offset_arcmin: number; mean_arcmin: number; std_arcmin: number; robust_std_arcmin: number; sem_arcmin: number;
  outlier_epochs: number[]; drift_arcmin_yr: number | null; beta: number | null; from: number; to: number;
}
export interface TransferResult {
  reference: string;
  series: Record<string, { epoch: number; D: number }[]>;
  pairs: PairOffset[];
  shifts: Record<string, { shift_arcmin: number; sigma_arcmin: number; path: string[] }>;
  merged: { epoch: number; series: string; D_raw: number; shift_arcmin: number; D_at_reference: number }[];
  unlinked: string[];
}
export interface ReduceRow extends Record<string, unknown> { obs_id: number; datetime: string; t_utc: string; D_dd: number; D_reduced: number | null; dD_ref_arcmin: number | null; file_id: string | null; use: boolean; resid_arcmin: number | null; resid_reduced_arcmin: number | null }
export interface ReduceResult {
  code: string; n: number; scale?: number; days_with_ref: number; days_needed: number;
  k_estimate: { k: number | null; r?: number | null; n?: number };
  stats: { n_with_ref?: number; resid_rms_before?: number | null; resid_rms_after?: number | null; daily_spread_mean_before?: number | null; daily_spread_mean_after?: number | null; dD_ref_mean?: number | null };
  rows: ReduceRow[];
}
const qsq = (p: Record<string, string | number | boolean | undefined>) =>
  "?" + new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)])).toString();
export const crossCalApi = {
  observatories: () => getJson<{ default: string; internet: boolean; list: RefObservatory[] }>("/crosscal/observatories"),
  sync: (code: string, from_year: number, qc: QC) =>
    send<{ code: string; minutes: number; days_fetched: number; days_left: number; errors: string[] }>("POST", "/crosscal/sync" + qsq({ code, from_year, max_days: 60, ...qc })),
  reduce: (code: string, from_year: number, k: number | undefined, qc: QC) => getJson<ReduceResult>("/crosscal/reduce", { code, from_year, scale: k, ...qc }),
  sqCurve: (code: string) => send<{ source: string; quiet_days: number; months: number; errors: string[] }>("POST", "/crosscal/sq-curve" + qsq({ code })),
  transfer: (reference: string, qc: QC) => getJson<TransferResult>("/crosscal/transfer", { reference, ...qc }),
};

// ---------------------------------------------------------------- round 1: three norths
export type NorthSource = "kriging" | "bgy" | "model" | "manual";
export interface NorthsRes {
  lat: number; lon: number; e: number; n: number; date: string; epoch: number; model: string;
  D: number; D_model: number; D_minus_model_arcmin: number; gamma: number; gm_angle: number;
  annual_change_arcmin: number | null; annual_change_source: string; sv_model_arcmin: number; sigma_arcmin: number | null;
  source: NorthSource; source_used: NorthSource; note: string | null; bgy_year?: number;
  D_dms: string; gamma_dms: string; gm_dms: string;
}
export const northsApi = {
  point: (p: { lat: number; lon: number; date: string; source: NorthSource; model: string; D?: number }, qc: QC) =>
    getJson<NorthsRes>("/norths/point", { ...p, ...qc }),
};

// ---------------------------------------------------------------- round 1: kriging variance, LOOCV, re-survey plan
export interface DesignOpts { n_new: number; min_sep_km: number; z_limit: number; old_years: number }
export interface DesignStation extends Record<string, unknown> {
  point_id: number; name: string; lon: number; lat: number; itm_e: number; itm_n: number; epoch: number; years_since: number; D_epoch: number;
  loo_error_arcmin: number; loo_sigma_arcmin: number; z: number; score: number; reasons: string; nearest_station: string; nearest_km: number;
}
export interface DesignSite extends Record<string, unknown> {
  rank: number; lat: number; lon: number; itm_e: number; itm_n: number; sigma_before: number; max_sigma_before: number; mean_sigma_before: number;
  mean_sigma_after_all: number; max_sigma_after_all: number; nearest_station: string; nearest_km: number;
}
export interface DesignRes {
  info: { model: string }; variogram: string; variogram_params: number[]; variogram_units: string;
  lon: number[]; lat: number[]; sigma_arcmin: (number | null)[][]; sigma_stats: Stat; candidates: number;
  cv_stats: { n: number; me: number; rmse: number; mae: number; mean_z: number | null; rms_z: number | null; n_outliers: number };
  points: DesignStation[]; new_sites: DesignSite[];
}
export const designApi = {
  run: (p: KrigeParams, o: DesignOpts, qc: QC) => getJson<DesignRes>("/map/krige/design", { ...p, ...o, ...qc }),
};

// ---------------------------------------------------------------- round 1: GEM 5-point site check
export type SitePos = "C" | "N" | "E" | "S" | "W" | "C2";
export type SiteReadings = Partial<Record<SitePos, { values: (number | null)[]; t?: string | null }>>;
export interface SiteCheckBody {
  readings: SiteReadings; distance_m: number; tol_nT: number; date?: string; site?: string; point_id?: number | null; station?: string | null;
  itm_e?: number | null; itm_n?: number | null; operator?: string; instrument?: string; note?: string;
}
export interface SiteRow { pos: SitePos; F: number; drift_corr_nT: number; dF_nT: number; abs_dF_nT: number; n: number; spread_nT: number; dx: number; dy: number; status: "pass" | "marginal" | "fail" }
export interface SiteEval {
  complete: boolean; missing?: SitePos[]; points: Record<string, { mean: number; n: number; spread: number; t: number | null }>;
  rows?: SiteRow[]; status?: "pass" | "marginal" | "fail"; max_dF_nT?: number; worst?: SitePos;
  gradient_nT_m?: { east: number; north: number; total: number; azimuth_deg: number }; range_nT?: number; dD_arcmin_max?: number;
  drift_total_nT?: number | null; drift_ok?: boolean | null; unstable?: string[]; tol_nT?: number; distance_m?: number; check_id?: number;
}
export interface SiteCheckRow extends Record<string, unknown> {
  check_id: number; created_at: string; check_time: string | null; site: string | null; point_id: number | null; itm_e: number | null; itm_n: number | null;
  distance_m: number; tol_nt: number; operator: string | null; instrument: string | null; status: string; max_df_nt: number; gradient_nt_m: number; drift_nt: number | null; note: string | null;
}
export const siteCheckApi = {
  evaluate: (b: SiteCheckBody) => send<SiteEval>("POST", "/gem/sitecheck/evaluate", b),
  save: (b: SiteCheckBody) => send<SiteEval>("POST", "/gem/sitecheck", b),
  list: () => getJson<SiteCheckRow[]>("/gem/sitecheck"),
  remove: (id: number) => send<{ deleted: number }>("DELETE", `/gem/sitecheck/${id}`),
};
