import { forwardRef } from "react";

export interface NorthsDiagramProps {
  D: number;                // true azimuth of magnetic north [deg]
  gamma: number;            // true azimuth of grid north [deg]
  annual?: number | null;   // annual change of D [arcmin/yr]
  lang: "he" | "en";
  toScale: boolean;
  title?: string;
  place?: string;           // e.g. "E 208600  N 625800"
  date?: string;            // dd/mm/yyyy
  source?: string;
}

const W = 440, H = 600, OX = 220, OY = 360, L = 270;

/** Angles on the drawing. Not to scale (the usual practice): small angles are opened up, order and sides are kept. */
export function drawAngle(a: number, toScale: boolean) {
  if (toScale) return a;
  if (Math.abs(a) < 0.005) return 0;
  return Math.sign(a) * Math.min(38, 7 + 3.5 * Math.abs(a));
}

const pt = (deg: number, r: number) => [OX + r * Math.sin((deg * Math.PI) / 180), OY - r * Math.cos((deg * Math.PI) / 180)] as const;

function arc(a1: number, a2: number, r: number) {
  const [x1, y1] = pt(a1, r), [x2, y2] = pt(a2, r);
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 0 ${a2 > a1 ? 1 : 0} ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}

/** "4°41'" with E/W (or מז׳/מע׳) */
export function angleText(v: number, lang: "he" | "en", seconds = false) {
  const a = Math.abs(v);
  let d = Math.floor(a), m = Math.floor((a - d) * 60), s = Math.round(((a - d) * 60 - m) * 60);
  if (!seconds && s >= 30) m += 1;
  if (s === 60) { s = 0; m += 1; }
  if (m === 60) { m = 0; d += 1; }
  const side = v >= 0 ? (lang === "he" ? "מזרח" : "E") : (lang === "he" ? "מערב" : "W");
  const core = seconds ? `${d}°${String(m).padStart(2, "0")}'${String(s).padStart(2, "0")}"` : `${d}°${String(m).padStart(2, "0")}'`;
  return `${core} ${side}`;
}

function Star({ x, y, r }: { x: number; y: number; r: number }) {
  const p: string[] = [];
  for (let i = 0; i < 10; i++) {
    const rr = i % 2 ? r * 0.42 : r, a = (Math.PI / 5) * i;
    p.push(`${(x + rr * Math.sin(a)).toFixed(2)},${(y - rr * Math.cos(a)).toFixed(2)}`);
  }
  return <polygon points={p.join(" ")} fill="#111" />;
}

/** Three-norths symbol as an SVG (true north vertical, grid north at γ, magnetic north at D). */
const ThreeNorths = forwardRef<SVGSVGElement, NorthsDiagramProps>(function ThreeNorths({ D, gamma, annual, lang, toScale, title, place, date, source }, ref) {
  const he = lang === "he";
  const tx = (h: string, e: string) => (he ? h : e);
  const aT = 0, aG = drawAngle(gamma, toScale), aM = drawAngle(D, toScale);
  const gm = D - gamma;
  const [mx, my] = pt(aM, L), [gx, gy] = pt(aG, L - 40), [tnx, tny] = pt(aT, L);
  // half arrowhead on the magnetic line (on its east side)
  const hb = pt(aM, L - 30);
  const nx = Math.cos((aM * Math.PI) / 180), ny = Math.sin((aM * Math.PI) / 180);
  const halfHead = `M ${mx} ${my} L ${hb[0] + 9 * nx} ${hb[1] + 9 * ny} L ${hb[0]} ${hb[1]} Z`;
  const font = "Arial, 'Segoe UI', 'Noto Sans Hebrew', sans-serif";
  const anchorEnd = "start";   // with direction="rtl" the start of the text is its right edge
  const tX = he ? W - 24 : 24;
  const lines: [string, string][] = [
    [tx("דקלינציה מגנטית (D)", "Magnetic declination (D)"), angleText(D, "en")],
    [tx("התכנסות מרידיאנים (γ)", "Grid convergence (γ)"), angleText(gamma, "en", true)],
    [tx("זווית רשת-מגנטית (\u2066D − γ\u2069)", "Grid-magnetic angle (D − γ)"), angleText(gm, "en")],
  ];
  if (annual != null) lines.push([tx("שינוי שנתי", "Annual change"), `${annual >= 0 ? "+" : "−"}${Math.abs(annual).toFixed(1)}'/yr`]);
  /** label just outside the line at angle `a`, on its outer side */
  const lbl = (a: number, r: number, text: string, color = "#111") => {
    const side = a >= 0 ? 1 : -1;
    const [x, y] = pt(a + side * 1.5, r);
    return <text x={x + side * 4} y={y + 4} fontSize={12} fill={color} textAnchor={side > 0 ? "start" : "end"} fontFamily={font} direction="ltr">{text}</text>;
  };
  const outer = Math.abs(aM) >= Math.abs(aG) ? aM : aG;
  const gap = (a: number, b: number) => Math.abs(a - b) > 2.5;
  return (
    <svg ref={ref} xmlns="http://www.w3.org/2000/svg" width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ background: "#fff", maxWidth: "100%", height: "auto" }}>
      <rect x={0} y={0} width={W} height={H} fill="#fff" />
      {title && <text x={W / 2} y={28} fontSize={17} fontWeight={700} textAnchor="middle" fontFamily={font} direction={he ? "rtl" : "ltr"}>{title}</text>}
      {/* lines */}
      <line x1={OX} y1={OY} x2={tnx} y2={tny + 14} stroke="#111" strokeWidth={1.6} />
      <Star x={tnx} y={tny} r={11} />
      <line x1={OX} y1={OY} x2={gx} y2={gy} stroke="#1c7ed6" strokeWidth={1.6} />
      <text x={gx + (aG >= 0 ? 6 : -6)} y={gy - 4} fontSize={13} fontWeight={700} fill="#1c7ed6" textAnchor={aG >= 0 ? "start" : "end"} fontFamily={font}>{tx("צפון רשת", "GN")}</text>
      <line x1={OX} y1={OY} x2={mx} y2={my} stroke="#c92a2a" strokeWidth={1.6} />
      <path d={halfHead} fill="#c92a2a" />
      <text x={mx + (aM >= 0 ? 6 : -6)} y={my - 10} fontSize={13} fontWeight={700} fill="#c92a2a" textAnchor={aM >= 0 ? "start" : "end"} fontFamily={font}>{tx("צפון מגנטי", "MN")}</text>
      <text x={tnx} y={tny - 18} fontSize={13} fontWeight={700} textAnchor="middle" fontFamily={font}>{tx("צפון אמיתי", "TN")}</text>
      {/* angle arcs */}
      {gap(aT, aM) && <><path d={arc(aT, aM, 95)} fill="none" stroke="#c92a2a" strokeWidth={1} />{lbl(aM, 95, `D ${angleText(D, "en")}`, "#c92a2a")}</>}
      {gap(aT, aG) && <><path d={arc(aT, aG, 150)} fill="none" stroke="#1c7ed6" strokeWidth={1} />{lbl(aG, 150, `γ ${angleText(gamma, "en", true)}`, "#1c7ed6")}</>}
      {gap(aG, aM) && <><path d={arc(aG, aM, 205)} fill="none" stroke="#495057" strokeWidth={1} strokeDasharray="3 2" />{lbl(outer, 205, `GM ${angleText(gm, "en")}`, "#495057")}</>}
      <circle cx={OX} cy={OY} r={2.5} fill="#111" />
      {/* legend block */}
      <line x1={20} x2={W - 20} y1={OY + 22} y2={OY + 22} stroke="#dee2e6" />
      {lines.map(([k, v], i) => (
        <g key={k}>
          <text x={tX} y={OY + 48 + i * 22} fontSize={13} textAnchor={anchorEnd} fontFamily={font} direction={he ? "rtl" : "ltr"}>{k}</text>
          <text x={he ? 24 : W - 24} y={OY + 48 + i * 22} fontSize={13} fontWeight={700} textAnchor={he ? "start" : "end"} fontFamily={font} direction="ltr">{v}</text>
        </g>
      ))}
      <text x={tX} y={OY + 56 + lines.length * 22} fontSize={11} fill="#495057" textAnchor={anchorEnd} fontFamily={font} direction={he ? "rtl" : "ltr"}>
        {[date && tx(`נכון ל-${date}`, `Valid for ${date}`), place, source].filter(Boolean).join(" · ")}
      </text>
      <text x={tX} y={OY + 74 + lines.length * 22} fontSize={11} fill="#495057" textAnchor={anchorEnd} fontFamily={font} direction={he ? "rtl" : "ltr"}>
        {tx("רשת: רשת ישראל החדשה (ITM, EPSG:2039). אזימוט רשת = אזימוט מגנטי + (\u2066D − γ\u2069).", "Grid: Israeli TM (ITM, EPSG:2039). Grid bearing = magnetic bearing + (D − γ).")}
      </text>
      {!toScale && (
        <text x={tX} y={OY + 92 + lines.length * 22} fontSize={11} fill="#868e96" textAnchor={anchorEnd} fontFamily={font} direction={he ? "rtl" : "ltr"}>
          {tx("הזוויות בתרשים אינן בקנה מידה.", "Angles in the diagram are not to scale.")}
        </text>
      )}
    </svg>
  );
});
export default ThreeNorths;

/** Serialize an SVG element to a standalone file. */
export function svgString(el: SVGSVGElement) {
  const s = new XMLSerializer().serializeToString(el);
  return `<?xml version="1.0" encoding="UTF-8"?>\n${s}`;
}

function download(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export function downloadSvg(el: SVGSVGElement, name: string) {
  download(new Blob([svgString(el)], { type: "image/svg+xml" }), `${name}.svg`);
}

export async function downloadPng(el: SVGSVGElement, name: string, scale = 4) {
  const img = new Image();
  const url = URL.createObjectURL(new Blob([svgString(el)], { type: "image/svg+xml" }));
  await new Promise<void>((res, rej) => { img.onload = () => res(); img.onerror = () => rej(new Error("SVG render failed")); img.src = url; });
  const c = document.createElement("canvas");
  c.width = W * scale; c.height = H * scale;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(img, 0, 0, c.width, c.height);
  URL.revokeObjectURL(url);
  await new Promise<void>((res) => c.toBlob((b) => { if (b) download(b, `${name}.png`); res(); }, "image/png"));
}
