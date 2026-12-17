import { Alert, Group, NumberInput, Paper, Select, SimpleGrid, Stack, Switch, Table, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef, useState } from "react";
import { sqApi, type SqParams } from "../../api/client";
import { arcmin } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import StatCard from "../../components/StatCard";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

const CURVE_COLORS: Record<string, string> = { summer: "#e8590c", equinox: "#2b8a3e", winter: "#1c7ed6", mean: "#868e96" };

export default function SqModel() {
  const { t } = useLang();
  const { qc } = useQC();
  const [p, setP] = useState<SqParams>({ degree: 1, seasonal: 2, diurnal: 1, modulation: false, ridge: "auto", ref_hour: 2, from_year: 2020 });
  const curves = useQuery({ queryKey: ["sq-curves"], queryFn: sqApi.curves });
  const q = useQuery({ queryKey: ["sq", p, qc], queryFn: () => sqApi.fit(p, qc) });
  const r1 = useRef<HTMLElement | null>(null);
  const r2 = useRef<HTMLElement | null>(null);
  const r = q.data;
  const cl = (k: string) => ({ summer: t("קיץ", "Summer"), equinox: t("אביב/סתיו", "Equinox"), winter: t("חורף", "Winter"), mean: t("ממוצע", "Mean") })[k] ?? k;
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        {t("המודל המשולב מגיליון Mathematical Modelling: סחיפה חילונית + גל עונתי (365.25 יום) + גל יממתי Sq בשעון שמש מקומי. כל קריאה מנורמלת לשעת ייחוס קבועה: D_norm = D − [Sq(שעת המדידה) − Sq(שעת הייחוס)].",
          "The combined model from the Mathematical Modelling sheet: secular drift + seasonal wave (365.25 d) + diurnal Sq wave in solar local time. Each reading is normalized to a fixed reference hour: D_norm = D − [Sq(reading time) − Sq(reference time)].")}
      </Text>
      <Group align="flex-end" wrap="wrap">
        <Select w={130} label={t("סחיפה (דרגה)", "Drift (degree)")} data={["1", "2"]} value={String(p.degree)} onChange={(v) => v && setP({ ...p, degree: Number(v) })} allowDeselect={false} />
        <Select w={140} label={t("הרמוניות עונתיות", "Seasonal harmonics")} data={["0", "1", "2", "3"]} value={String(p.seasonal)} onChange={(v) => v && setP({ ...p, seasonal: Number(v) })} allowDeselect={false} />
        <Select w={140} label={t("הרמוניות יממתיות", "Diurnal harmonics")} data={["1", "2", "3"]} value={String(p.diurnal)} onChange={(v) => v && setP({ ...p, diurnal: Number(v) })} allowDeselect={false} disabled={!!p.curve} />
        <NumberInput w={150} label={t("שעת ייחוס (מקומית)", "Reference hour (local)")} min={0} max={23.5} step={0.5} decimalScale={1} value={p.ref_hour} onChange={(v) => setP({ ...p, ref_hour: Number(v) || 0 })} />
        <NumberInput w={110} label={t("משנה", "From year")} min={1984} max={2100} value={p.from_year} onChange={(v) => setP({ ...p, from_year: Number(v) || 2020 })} />
        <Select w={260} label={t("עקומת Sq", "Sq curve")} clearable placeholder={t("מתאים מהקריאות", "fitted from the readings")}
          data={(curves.data ?? []).map((c) => ({ value: c.source, label: c.source }))} value={p.curve ?? null} onChange={(v) => setP({ ...p, curve: v ?? undefined })} />
        <Switch label={t("אפנון עונתי של Sq", "Seasonal Sq modulation")} checked={p.modulation} onChange={(e) => setP({ ...p, modulation: e.currentTarget.checked })} disabled={!!p.curve} />
      </Group>
      {q.isLoading ? <Loading /> : q.error ? <ErrorBox error={q.error} hint={false} /> : r && (
        <>
          {r.warnings.includes("lt_coverage") && (
            <Alert color="yellow" title={t("הגל היממתי מוגדר רק בחלקו", "The diurnal wave is only partly determined")}>
              {t(`הקריאות מכסות רק ${r.lt_span_h.toFixed(1)} שעות של שעון שמש (${r.lt_min.toFixed(1)}–${r.lt_max.toFixed(1)}), ולכן הגל היממתי מחוץ לחלון הזה הוא הערכה. ההתאמה מרוסנת (ridge=${r.ridge}) והסטייה התקנית של כל תיקון מוצגת. עם עקומת Sq ממצפה ייחוס (INTERMAGNET) התיקון לשעות הלילה מדויק יותר.`,
                `The readings cover only ${r.lt_span_h.toFixed(1)} h of solar time (${r.lt_min.toFixed(1)}–${r.lt_max.toFixed(1)}), so the diurnal wave outside that window is an estimate. The fit is regularized (ridge=${r.ridge}) and the standard error of each correction is shown. With an Sq curve from a reference observatory (INTERMAGNET) the night-time correction is more accurate.`)}
            </Alert>
          )}
          <SimpleGrid cols={{ base: 2, md: 5 }}>
            <StatCard label={t("קצב חילוני", "Secular rate")} value={arcmin(r.rate_arcmin_yr)} sub={t("דקות קשת לשנה", "arcmin per year")} />
            <StatCard label={t("משרעת עונתית", "Seasonal amplitude")} value={`${r.seasonal_amp_arcmin.toFixed(2)}'`} sub={t("חצי טווח", "half range")} />
            <StatCard label={p.modulation || p.curve ? t("משרעת יממתית (קיץ)", "Diurnal amplitude (summer)") : t("משרעת יממתית", "Diurnal amplitude")} value={`${r.diurnal_amp_summer_arcmin.toFixed(2)}'`} sub={t("חצי טווח", "half range")} />
            <StatCard label={t("RMS שארית", "Residual RMS")} value={`${r.rms_arcmin.toFixed(2)}'`} sub={t(`${r.n} קריאות עם שעה`, `${r.n} timed readings`)} />
            <StatCard label={t("כיסוי שעות", "Hour coverage")} value={`${r.lt_span_h.toFixed(1)} h`} sub={<>{t("שעון שמש", "solar time")} <span className="ltr">{r.lt_min.toFixed(1)}–{r.lt_max.toFixed(1)}</span></>} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, lg: 2 }}>
            <Paper withBorder radius="md" p="xs">
              <Title order={6} px="xs">{t("גל יממתי Sq מול שעון שמש מקומי", "Diurnal Sq wave vs solar local time")}</Title>
              <Plot onInitialized={(_, el) => (r1.current = el)} onUpdate={(_, el) => (r1.current = el)}
                data={[
                  { type: "scatter", mode: "markers", name: t("קריאות (בלי סחיפה ועונה)", "Readings (drift and season removed)"), x: r.readings.map((x) => x.lt_solar), y: r.readings.map((x) => x.partial_diurnal_arcmin),
                    marker: { size: 5, color: "#adb5bd" }, hovertemplate: "LT %{x:.2f}<br>%{y:.2f}'<extra></extra>" },
                  ...Object.entries(r.sq_curve).map(([k, v]): Data => ({ type: "scatter", mode: "lines", name: Object.keys(r.sq_curve).length === 1 ? t("מודל Sq", "Sq model") : cl(k), x: r.lt_grid, y: v, line: { color: CURVE_COLORS[k], width: 2 } })),
                ]}
                layout={{ height: 360, margin: { l: 50, r: 10, t: 10, b: 40 }, xaxis: { title: { text: t("שעון שמש מקומי (שעות)", "Solar local time (h)") }, range: [0, 24], dtick: 3 },
                  yaxis: { title: { text: "ΔD (')" } }, legend: { orientation: "h", y: -0.25 },
                  shapes: [{ type: "line", x0: r.ref_lt_solar, x1: r.ref_lt_solar, yref: "paper", y0: 0, y1: 1, line: { dash: "dot", color: "#212529" } },
                    { type: "rect", x0: r.lt_min, x1: r.lt_max, yref: "paper", y0: 0, y1: 1, fillcolor: "#1c7ed6", opacity: 0.06, line: { width: 0 } }] }}
                config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
              <Text size="xs" c="dimmed" px="xs">{t("קו מקווקו: שעת הייחוס. רקע כחול: טווח השעות שבו נמדד.", "Dotted line: reference hour. Blue band: hours that were measured.")}</Text>
            </Paper>
            <Paper withBorder radius="md" p="xs">
              <Title order={6} px="xs">{t("השפעת שעת המדידה (בלי מודל)", "Effect of the measuring hour (model-free)")}</Title>
              <Plot data={[{ type: "bar", x: r.hour_effect.map((x) => x.local_hour), y: r.hour_effect.map((x) => x.mean_resid_arcmin), text: r.hour_effect.map((x) => `n=${x.n}`),
                error_y: { type: "data", array: r.hour_effect.map((x) => (x.std_arcmin ?? 0) / Math.sqrt(Math.max(x.n, 1))), visible: true }, marker: { color: "#7048e8" },
                hovertemplate: "%{x}:00 · %{y:.2f}' · %{text}<extra></extra>" }]}
                layout={{ height: 360, margin: { l: 50, r: 10, t: 10, b: 40 }, xaxis: { title: { text: t("שעה מקומית (חצאי שעה)", "Local hour (half-hour bins)") } }, yaxis: { title: { text: t("סטייה מחציון 90 יום (')", "Deviation from 90-day median (')") } } }}
                config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
              <Text size="xs" c="dimmed" px="xs">{t("ממוצע הסטייה של קריאות מכל חצי שעה מהחציון הנע. מראה ישירות אם קריאות של 09:00 שונות מקריאות של 06:00.", "Mean deviation of readings in each half hour from the rolling median. Shows directly whether 09:00 readings differ from 06:00 readings.")}</Text>
            </Paper>
          </SimpleGrid>
          <Paper withBorder radius="md" p="xs">
            <Plot onInitialized={(_, el) => (r2.current = el)} onUpdate={(_, el) => (r2.current = el)}
              data={[
                { type: "scatter", mode: "markers", name: t("ממוצע יומי", "Daily mean"), x: r.daily.map((x) => x.date), y: r.daily.map((x) => x.D), marker: { size: 5, color: "#adb5bd" } },
                { type: "scatter", mode: "markers", name: t(`מנורמל ל-${p.ref_hour}:00`, `Normalized to ${p.ref_hour}:00`), x: r.daily.map((x) => x.date), y: r.daily.map((x) => x.D_norm), marker: { size: 5, color: "#1c7ed6" } },
              ]}
              layout={{ height: 360, margin: { l: 60, r: 10, t: 10, b: 40 }, yaxis: { title: { text: "D (°)" }, tickformat: ".3f" }, legend: { orientation: "h", y: 1.1 } }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
          </Paper>
          <Paper withBorder radius="md" p="md">
            <Title order={6} mb="xs">{t("ממוצע שנתי: רגיל מול מנורמל", "Annual mean: plain vs normalized")}</Title>
            <Table striped verticalSpacing={4}>
              <Table.Thead><Table.Tr><Table.Th>{t("שנה", "Year")}</Table.Th><Table.Th>{t("ימים", "Days")}</Table.Th><Table.Th>{t("ממוצע", "Mean")}</Table.Th><Table.Th>{t("מנורמל", "Normalized")}</Table.Th>
                <Table.Th>{t("הפרש", "Difference")}</Table.Th><Table.Th>{t("קצב", "Rate")}</Table.Th><Table.Th>{t("קצב מנורמל", "Normalized rate")}</Table.Th></Table.Tr></Table.Thead>
              <Table.Tbody>
                {r.annual.map((a) => (
                  <Table.Tr key={a.year}>
                    <Table.Td>{a.year}</Table.Td><Table.Td>{a.n_days}</Table.Td><Table.Td className="ltr">{a.D_mean.toFixed(4)}°</Table.Td><Table.Td className="ltr">{a.D_norm_mean.toFixed(4)}°</Table.Td>
                    <Table.Td className="ltr">{arcmin(a.diff_arcmin)}</Table.Td><Table.Td className="ltr">{arcmin(a.rate_arcmin)}</Table.Td><Table.Td className="ltr">{arcmin(a.rate_norm_arcmin)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
            <Text size="xs" c="dimmed" mt="xs">{t("רק קריאות עם שעת מדידה נכללות (קריאה שהוקלדה ב-MEAS בלי שעה לא ניתנת לנרמול).", "Only readings with a time of day are included (a reading typed into MEAS without a time cannot be normalized).")}</Text>
          </Paper>
          <Group justify="space-between">
            <Text size="xs" c="dimmed">{t(`מקדמים: ${r.coef.length}, דרגות חופש אפקטיביות ${r.edf.toFixed(1)}, ridge=${r.ridge}`, `Coefficients: ${r.coef.length}, effective dof ${r.edf.toFixed(1)}, ridge=${r.ridge}`)}</Text>
            <ExportBar filename="sq_model" plot={r1} sheets={[{ name: "Readings normalized", rows: r.readings }, { name: "Daily", rows: r.daily }, { name: "Annual", rows: r.annual },
              { name: "Coefficients", rows: r.coef }, { name: "Hour effect", rows: r.hour_effect }]} />
          </Group>
        </>
      )}
    </Stack>
  );
}
