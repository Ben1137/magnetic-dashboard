// Angle formatting shared by all pages (matches geomag.engine.fmt_dms).
// Results are wrapped in Unicode LTR isolates so "-3.43'" stays readable inside Hebrew text.
const ltr = (s: string) => `\u2066${s}\u2069`;
export function dms(deg: number, digits = 1): string {
  const sign = deg < 0 ? "-" : "";
  let a = Math.abs(deg);
  let d = Math.floor(a);
  a = (a - d) * 60;
  let m = Math.floor(a);
  let s = Number(((a - m) * 60).toFixed(digits));
  if (s >= 60) { s = 0; m += 1; }
  if (m >= 60) { m = 0; d += 1; }
  return ltr(`${sign}${d}° ${String(m).padStart(2, "0")}' ${s.toFixed(digits).padStart(digits + 3, "0")}"`);
}

export const arcmin = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : ltr(`${v >= 0 ? "+" : ""}${v.toFixed(digits)}'`);

export const deg = (v: number, digits = 4) => ltr(`${v.toFixed(digits)}°`);

// dd/mm/yyyy in both languages (Israeli convention)
export const dateHe = (iso: string) => {
  const d = new Date(iso);
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "2-digit", year: "numeric" });
};
