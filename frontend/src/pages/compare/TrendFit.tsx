import { Group, NumberInput, Paper, Select, SimpleGrid, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { compareApi } from "../../api/client";
import { arcmin } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import StatCard from "../../components/StatCard";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

export default function TrendFit() {
  const { t } = useLang();
  const { qc } = useQC();
  const [p, setP] = useState({ degree: 2, harmonics: 1, from_year: 2020, forecast_years: 0.5 });
  const q = useQuery({ queryKey: ["trend", p, qc], queryFn: () => compareApi.trend(p, qc) });
  const ref1 = useRef<HTMLElement | null>(null);
  const r = q.data;
  return (
    <Stack>
      <Group align="flex-end">
        <Select w={180} label={t("דרגת פולינום", "Polynomial degree")} data={["1", "2", "3"]} value={String(p.degree)} onChange={(v) => v && setP({ ...p, degree: Number(v) })} allowDeselect={false} />
        <Select w={180} label={t("הרמוניות עונתיות", "Seasonal harmonics")} data={["0", "1", "2", "3"]} value={String(p.harmonics)} onChange={(v) => v && setP({ ...p, harmonics: Number(v) })} allowDeselect={false} />
        <NumberInput w={120} label={t("משנה", "From year")} value={p.from_year} min={1984} max={2100} onChange={(v) => setP({ ...p, from_year: Number(v) || 2020 })} />
        <NumberInput w={150} label={t("תחזית (שנים)", "Forecast (years)")} value={p.forecast_years} min={0} max={3} step={0.25} decimalScale={2} onChange={(v) => setP({ ...p, forecast_years: Number(v) || 0 })} />
      </Group>
      {q.isLoading ? <Loading /> : q.error ? <ErrorBox error={q.error} hint={false} /> : r && (
        <>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <StatCard label={t("קצב בסוף התקופה", "Rate at the end")} value={arcmin(r.rate_end_arcmin)} sub={t("דקות קשת לשנה", "arcmin per year")} />
            <StatCard label={t("משרעת עונתית", "Seasonal amplitude")} value={r.seasonal_amp_arcmin.length ? r.seasonal_amp_arcmin.map((a) => `${a.toFixed(2)}'`).join(" / ") : "—"} />
            <StatCard label={t("RMS שארית", "Residual RMS")} value={`${r.rms_arcmin.toFixed(2)}'`} sub={t(`${r.n} ממוצעים יומיים`, `${r.n} daily means`)} />
          </SimpleGrid>
          <Paper withBorder radius="md" p="xs">
            <Plot onInitialized={(_, el) => (ref1.current = el)} onUpdate={(_, el) => (ref1.current = el)}
              data={[
                { type: "scatter", mode: "markers", name: t("ממוצע יומי", "Daily mean"), x: r.daily.map((x) => x.date), y: r.daily.map((x) => x.D), marker: { size: 5, color: "#1c7ed6" } },
                { type: "scatter", mode: "lines", name: t("מגמה + עונתיות", "Trend + seasonal"), x: r.fit.map((x) => x.date), y: r.fit.map((x) => x.D), line: { color: "#2b8a3e", width: 2 } },
                { type: "scatter", mode: "lines", name: t("תחזית", "Forecast"), x: r.forecast.map((x) => x.date), y: r.forecast.map((x) => x.D), line: { color: "#e8590c", width: 2, dash: "dash" } },
              ]}
              layout={{ autosize: true, height: 420, margin: { l: 60, r: 20, t: 20, b: 40 }, yaxis: { title: { text: "D (°)" }, tickformat: ".3f" }, legend: { orientation: "h", y: 1.1 } }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
            <Plot data={[{ type: "scatter", mode: "markers", x: r.daily.map((x) => x.date), y: r.daily.map((x) => x.resid_arcmin), marker: { size: 4, color: "#868e96" }, name: t("שארית", "Residual") }]}
              layout={{ autosize: true, height: 220, margin: { l: 60, r: 20, t: 10, b: 30 }, yaxis: { title: { text: t("שארית (')", "Residual (')") }, zeroline: true }, showlegend: false }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
          </Paper>
          <Group justify="space-between">
            <Text size="xs" c="dimmed">D(t) = {t("פולינום", "polynomial")}(t) + Σ [a·cos(2πkt) + b·sin(2πkt)]</Text>
            <ExportBar filename="trend_fit" plot={ref1} sheets={[{ name: "Daily + residual", rows: r.daily }, { name: "Fit", rows: r.fit }, { name: "Forecast", rows: r.forecast }]} />
          </Group>
        </>
      )}
    </Stack>
  );
}
