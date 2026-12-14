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
