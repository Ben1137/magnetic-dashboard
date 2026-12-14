import { Group, Paper, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef } from "react";
import { compareApi } from "../../api/client";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

export default function History() {
  const { t } = useLang();
  const { qc } = useQC();
  const q = useQuery({ queryKey: ["history", qc], queryFn: () => compareApi.history(qc) });
  const ref = useRef<HTMLElement | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const r = q.data!;
  const h = r.history;
  const traces: Data[] = [
    { type: "scatter", mode: "lines+markers", name: t("מצפה BGY (היסטורי)", "BGY observatory (historic)"), x: h.map((x) => x.year), y: h.map((x) => x.obs_observatory), line: { color: "#495057" } },
    { type: "scatter", mode: "lines+markers", name: t("סוכה BGY (היסטורי)", "BGY hut (historic)"), x: h.map((x) => x.year), y: h.map((x) => x.obs_sukka), line: { color: "#74c0fc" } },
    { type: "scatter", mode: "lines", name: t("IGRF (מהגיליון)", "IGRF (from the sheet)"), x: h.map((x) => x.year), y: h.map((x) => x.model_igrf), line: { dash: "dot", color: "#9775fa" } },
    { type: "scatter", mode: "lines+markers", name: t("סוכה – ממוצעים מחושבים", "Hut – computed annual means"), x: r.annual.map((x) => x.year + 0.5), y: r.annual.map((x) => x.D_mean), line: { color: "#e8590c", width: 3 } },
    { type: "scatter", mode: "lines", name: t("IGRF-14 (חישוב מקומי)", "IGRF-14 (computed here)"), x: r.igrf.map((x) => x.t), y: r.igrf.map((x) => x.D), line: { dash: "dash", color: "#7048e8" } },
  ];
  const c = r.combined.filter((x) => x.rate_prev_arcmin !== null);
  return (
    <Stack>
      <Paper withBorder radius="md" p="xs">
        <Plot data={traces} onInitialized={(_, el) => (ref.current = el)} onUpdate={(_, el) => (ref.current = el)}
          layout={{ autosize: true, height: 480, margin: { l: 60, r: 20, t: 20, b: 40 }, xaxis: { title: { text: t("שנה", "Year") } }, yaxis: { title: { text: "D (°)" } }, legend: { orientation: "h", y: 1.12 } }}
          config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
        <Plot data={[{ type: "bar", x: c.map((x) => x.year), y: c.map((x) => x.rate_prev_arcmin), marker: { color: c.map((x) => (x.source === "history" ? "#adb5bd" : "#e8590c")) } }]}
          layout={{ autosize: true, height: 240, margin: { l: 60, r: 20, t: 10, b: 30 }, yaxis: { title: { text: t("שינוי שנתי (')", "Annual change (')") } }, showlegend: false }}
          config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
      </Paper>
      <Group justify="space-between">
        <Text size="xs" c="dimmed">{t("קצב השינוי ירד מ-4'–6' לשנה בשנות ה-80 עד 2000 ל-0'–2' לשנה בשנים האחרונות.", "The rate fell from 4'–6' per year (1980s–2000s) to 0'–2' per year in recent years.")}</Text>
        <ExportBar filename="history_vs_current" plot={ref} sheets={[{ name: "History 1984-2019", rows: r.history }, { name: "Combined annual", rows: r.combined }]} />
      </Group>
    </Stack>
  );
}
