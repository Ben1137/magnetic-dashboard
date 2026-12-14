import { Group, Paper, ScrollArea, Stack, Table, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef } from "react";
import { compareApi } from "../../api/client";
import { arcmin } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

const COLORS: Record<string, string> = { WMMHR: "#e8590c", WMM: "#f59f00", IGRF: "#7048e8", WMM2020: "#1098ad" };

export default function ModelVsMeasured() {
  const { t } = useLang();
  const { qc } = useQC();
  const q = useQuery({ queryKey: ["mvm", qc], queryFn: () => compareApi.mvm(qc) });
  const ref = useRef<HTMLElement | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const r = q.data!;
  const traces: Data[] = r.models.map((m) => {
    const pts = r.daily.filter((x) => x[`delta_${m}`] !== null);
    return { type: "scatter", mode: "markers", name: m, x: pts.map((x) => x.date as string), y: pts.map((x) => x[`delta_${m}`] as number), marker: { size: 5, color: COLORS[m] } };
  });
  return (
    <Stack>
      <Text size="sm" c="dimmed">{t("מודל פחות נמדד בבר גיורא, לכל ממוצע יומי. הרצועה האפורה = אי־הוודאות של המודל (±18').", "Model minus measured at Bar Giora, for each daily mean. Grey band = model uncertainty (±18').")}</Text>
      <Paper withBorder radius="md" p="xs">
        <Plot data={traces} onInitialized={(_, el) => (ref.current = el)} onUpdate={(_, el) => (ref.current = el)}
          layout={{ autosize: true, height: 420, margin: { l: 60, r: 20, t: 20, b: 40 }, yaxis: { title: { text: t("מודל − נמדד (')", "Model − measured (')") } },
            shapes: [{ type: "rect", xref: "paper", x0: 0, x1: 1, y0: -18, y1: 18, fillcolor: "gray", opacity: 0.08, line: { width: 0 } }], legend: { orientation: "h", y: 1.1 } }}
          config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
      </Paper>
      <Paper withBorder radius="md" p="md">
        <ScrollArea>
          <Table striped>
            <Table.Thead><Table.Tr><Table.Th>{t("שנה", "Year")}</Table.Th>{r.models.map((m) => <Table.Th key={m}>{m}</Table.Th>)}</Table.Tr></Table.Thead>
            <Table.Tbody>
              {r.yearly.map((y) => (
                <Table.Tr key={y.year}><Table.Td>{y.year}</Table.Td>{r.models.map((m) => <Table.Td key={m} className="ltr">{y[`delta_${m}`] === null ? "—" : arcmin(y[`delta_${m}`], 1)}</Table.Td>)}</Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </ScrollArea>
      </Paper>
      <Group justify="flex-end"><ExportBar filename="model_vs_measured" plot={ref} sheets={[{ name: "Daily", rows: r.daily }, { name: "Yearly mean delta (arcmin)", rows: r.yearly }]} /></Group>
    </Stack>
  );
}
