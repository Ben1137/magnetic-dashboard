// Colour scales and grid → image rendering for the map overlay.
import type { Grid } from "../../api/client";

type RGB = [number, number, number];
const VIRIDIS: RGB[] = [[68, 1, 84], [72, 40, 120], [62, 74, 137], [49, 104, 142], [38, 130, 142], [31, 158, 137], [53, 183, 121], [110, 206, 88], [181, 222, 43], [253, 231, 37]];
const DIVERGING: RGB[] = [[33, 102, 172], [103, 169, 207], [209, 229, 240], [247, 247, 247], [253, 219, 199], [239, 138, 98], [178, 24, 43]];

export type Scale = "seq" | "div";

function interp(stops: RGB[], f: number): RGB {
  const x = Math.min(1, Math.max(0, f)) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(x));
  const t = x - i;
  return [0, 1, 2].map((k) => Math.round(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * t)) as RGB;
}

export const color = (scale: Scale, f: number) => interp(scale === "seq" ? VIRIDIS : DIVERGING, f);
export const css = (c: RGB) => `rgb(${c[0]},${c[1]},${c[2]})`;
export const gradientCss = (scale: Scale, dir: "to right" | "to left" = "to right") =>
  `linear-gradient(${dir}, ${Array.from({ length: 11 }, (_, i) => css(color(scale, i / 10))).join(",")})`;

/** Range for colouring: robust (2–98 %) for sequential, symmetric for diverging. */
export function range(values: number[], scale: Scale): [number, number] {
  const v = values.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return [0, 1];
  const q = (p: number) => v[Math.min(v.length - 1, Math.max(0, Math.round(p * (v.length - 1))))];
  if (scale === "div") {
    const m = Math.max(Math.abs(q(0.02)), Math.abs(q(0.98))) || 1;
    return [-m, m];
  }
  const a = q(0.02), b = q(0.98);
  return a === b ? [a - 1e-6, b + 1e-6] : [a, b];
}

const merc = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));

/** Render a lat/lon grid (rows = ascending lat) to a PNG data URL, resampled to Web-Mercator rows
 *  so it lines up with the base map. Returns the url and the four corner coordinates for MapLibre. */
export function gridImage(lon: number[], lat: number[], Z: Grid, scale: Scale, [lo, hi]: [number, number], alpha = 0.72) {
  const dx = lon.length > 1 ? lon[1] - lon[0] : 0.05, dy = lat.length > 1 ? lat[1] - lat[0] : 0.05;
  const W = lon.length * 4, H = lat.length * 4;
  const lat0 = lat[0] - dy / 2, lat1 = lat[lat.length - 1] + dy / 2;
  const lon0 = lon[0] - dx / 2, lon1 = lon[lon.length - 1] + dx / 2;
  const m0 = merc(lat0), m1 = merc(lat1);
  const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
  const ctx = cv.getContext("2d")!;
  const img = ctx.createImageData(W, H);
  for (let y = 0; y < H; y++) {
    const m = m1 - ((y + 0.5) / H) * (m1 - m0);
    const la = (360 / Math.PI) * Math.atan(Math.exp(m)) - 90;
    const i = Math.min(lat.length - 1, Math.max(0, Math.floor((la - lat0) / dy)));
    for (let x = 0; x < W; x++) {
      const j = Math.min(lon.length - 1, Math.floor((x / W) * lon.length));
      const v = Z[i]?.[j];
      const o = (y * W + x) * 4;
      if (v === null || v === undefined || !Number.isFinite(v)) { img.data[o + 3] = 0; continue; }
      const c = color(scale, (v - lo) / (hi - lo));
      img.data[o] = c[0]; img.data[o + 1] = c[1]; img.data[o + 2] = c[2]; img.data[o + 3] = Math.round(alpha * 255);
    }
  }
  ctx.putImageData(img, 0, 0);
  return {
    url: cv.toDataURL("image/png"),
    coordinates: [[lon0, lat1], [lon1, lat1], [lon1, lat0], [lon0, lat0]] as [[number, number], [number, number], [number, number], [number, number]],
  };
}
