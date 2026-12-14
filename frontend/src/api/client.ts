// Thin fetch wrapper + typed endpoints for the FastAPI backend.
export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function getJson<T>(path: string, params?: Record<string, string | number | undefined>): Promise<T> {
  const qs = params
    ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)])).toString()
    : "";
  const res = await fetch(`/api${path}${qs}`);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, detail);
  }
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
}

export interface QC {
  method: "mad" | "trend" | "none";
  k: number;
  window_days: number;
  daily_delta: number;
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
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename, sheets, rtl }),
  });
  if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))).detail ?? res.statusText);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `${filename}.xlsx`;
  a.click();
  URL.revokeObjectURL(url);
}
