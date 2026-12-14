import { Checkbox, Group, MultiSelect, Paper, Stack } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useMemo, useRef, useState } from "react";
import { annualApi, compareApi } from "../../api/client";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

export default function YearOverYear() {
  const { t } = useLang();
  const { qc } = useQC();
  const d = useQuery({ queryKey: ["daily", qc], queryFn: () => compareApi.daily(qc) });
  const a = useQuery({ queryKey: ["annual", qc], queryFn: () => annualApi.product(qc) });
  const years = useMemo(() => [...new Set((d.data ?? []).map((x) => x.year))].sort().map(String), [d.data]);
  const [sel, setSel] = useState<string[] | null>(null);
  const [rel, setRel] = useState(false);
  const plotRef = useRef<HTMLElement | null>(null);
  if (d.isLoading || a.isLoading) return <Loading />;
  if (d.error || a.error) return <ErrorBox error={d.error ?? a.error} />;
  const chosen = sel ?? years.slice(-4);
  const mean = Object.fromEntries(a.data!.annual.map((x) => [x.year, x.D_mean]));
  const doy = (s: string) => { const dt = new Date(s); return Math.floor((dt.getTime() - Date.UTC(dt.getUTCFullYear(), 0, 1)) / 86400000) + 1; };
  const traces: Data[] = chosen.map((y) => {
    const pts = d.data!.filter((x) => String(x.year) === y);
    return { type: "scatter", mode: "lines+markers", name: y, x: pts.map((p) => doy(p.date)), y: pts.map((p) => (rel ? (p.D_dd - mean[p.year]) * 60 : p.D_dd)) };
  });
  return (
    <Stack>
      <Group align="flex-end">
        <MultiSelect w={420} label={t("שנים", "Years")} data={years} value={chosen} onChange={setSel} />
        <Checkbox label={t("ביחס לממוצע השנתי (דקות קשת)", "Relative to the annual mean (arcmin)")} checked={rel} onChange={(e) => setRel(e.currentTarget.checked)} />
      </Group>
      <Paper withBorder radius="md" p="xs">
        <Plot data={traces} onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
          layout={{ autosize: true, height: 460, margin: { l: 60, r: 20, t: 20, b: 50 }, xaxis: { title: { text: t("יום בשנה", "Day of year") }, range: [1, 366] },
            yaxis: { title: { text: rel ? t("הפרש מהממוצע (')", "Difference from mean (')") : "D (°)" } }, legend: { orientation: "h", y: 1.1 } }}
          config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
      </Paper>
      <Group justify="flex-end"><ExportBar filename="year_over_year" plot={plotRef} /></Group>
    </Stack>
  );
}
