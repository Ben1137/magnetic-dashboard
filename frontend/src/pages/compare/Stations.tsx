import { Alert, Badge, Group, Paper, ScrollArea, Stack, Table, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef } from "react";
import { Link } from "react-router-dom";
import { compareApi } from "../../api/client";
import { arcmin } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

const NAMES: Record<string, [string, string]> = { BGY: ["בר גיורא", "Bar Giora"], EILAT: ["אילת", "Eilat"], HERMON: ["חרמון", "Hermon"], AMATZIA: ["אמציה", "Amatzia"] };
const COLORS = ["#e8590c", "#1c7ed6", "#2b8a3e", "#ae3ec9", "#f59f00"];

export default function Stations() {
  const { t } = useLang();
  const { qc } = useQC();
  const q = useQuery({ queryKey: ["stations", qc], queryFn: () => compareApi.stations(qc) });
  const ref = useRef<HTMLElement | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const st = q.data!;
  const name = (c: string) => (NAMES[c] ? t(...NAMES[c]) : c);
  const withData = st.filter((s) => s.annual.length);
  const traces: Data[] = withData.flatMap((s, i): Data[] => [
    { type: "scatter", mode: "lines+markers", name: name(s.code), x: s.annual.map((a) => a.year + 0.5), y: s.annual.map((a) => a.D_mean), line: { color: COLORS[i % 5] } },
    { type: "scatter", mode: "lines", name: `IGRF · ${name(s.code)}`, x: s.annual.map((a) => a.year + 0.5), y: s.annual.map((a) => a.igrf), line: { color: COLORS[i % 5], dash: "dot" }, visible: "legendonly" },
  ]);
  return (
    <Stack>
      <Paper withBorder radius="md" p="md">
        <Table>
          <Table.Thead><Table.Tr><Table.Th>{t("תחנה", "Station")}</Table.Th><Table.Th>{t("מיקום", "Location")}</Table.Th><Table.Th>{t("קריאות במסד", "Readings in DB")}</Table.Th><Table.Th>{t("שנים", "Years")}</Table.Th><Table.Th>{t("תחנה − IGRF (ממוצע)", "Station − IGRF (mean)")}</Table.Th></Table.Tr></Table.Thead>
          <Table.Tbody>
            {st.map((s) => {
              const off = s.annual.length ? s.annual.reduce((a, b) => a + b.station_minus_igrf_arcmin, 0) / s.annual.length : null;
              return (
                <Table.Tr key={s.code}>
                  <Table.Td fw={600}>{name(s.code)} <Text span size="xs" c="dimmed">{s.code}</Text></Table.Td>
                  <Table.Td className="ltr">{s.lat.toFixed(4)}, {s.lon.toFixed(4)}</Table.Td>
                  <Table.Td>{s.n_readings ? s.n_readings : <Badge color="gray" variant="light">{t("אין נתונים", "no data")}</Badge>}</Table.Td>
                  <Table.Td>{s.annual.length ? `${s.annual[0].year}–${s.annual[s.annual.length - 1].year}` : "—"}</Table.Td>
                  <Table.Td className="ltr">{off === null ? "—" : arcmin(off, 1)}</Table.Td>
                </Table.Tr>
              );
            })}
          </Table.Tbody>
        </Table>
      </Paper>
      {st.some((s) => !s.n_readings) && (
        <Alert color="blue">
          {t("לתחנות שנסגרו אין עדיין נתונים במסד. אפשר לטעון טבלת מדידות (Excel/CSV עם עמודות תאריך ו-D) במסך ", "Closed stations have no data in the DB yet. Load a measurement table (Excel/CSV with date and D columns) on the ")}
          <Link to="/system">{t("מערכת ← ייבוא נתונים", "System → Import data")}</Link>
          {t(" ולבחור את התחנה.", " page and pick the station.")}
        </Alert>
      )}
      {withData.length > 0 && (
        <Paper withBorder radius="md" p="xs">
          <Plot data={traces} onInitialized={(_, el) => (ref.current = el)} onUpdate={(_, el) => (ref.current = el)}
            layout={{ autosize: true, height: 420, margin: { l: 60, r: 20, t: 20, b: 40 }, yaxis: { title: { text: t("ממוצע שנתי D (°)", "Annual mean D (°)") } }, legend: { orientation: "h", y: 1.12 } }}
            config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
          <ScrollArea h={220}>
            <Table striped stickyHeader>
              <Table.Thead><Table.Tr><Table.Th>{t("תחנה", "Station")}</Table.Th><Table.Th>{t("שנה", "Year")}</Table.Th><Table.Th>D</Table.Th><Table.Th>IGRF</Table.Th><Table.Th>{t("תחנה − IGRF", "Station − IGRF")}</Table.Th><Table.Th>{t("תחנה − BGY", "Station − BGY")}</Table.Th></Table.Tr></Table.Thead>
              <Table.Tbody>
                {withData.flatMap((s) => s.annual.map((a) => (
                  <Table.Tr key={`${s.code}${a.year}`}><Table.Td>{name(s.code)}</Table.Td><Table.Td>{a.year}</Table.Td><Table.Td className="ltr">{a.D_mean.toFixed(4)}°</Table.Td>
                    <Table.Td className="ltr">{a.igrf.toFixed(4)}°</Table.Td><Table.Td className="ltr">{arcmin(a.station_minus_igrf_arcmin, 1)}</Table.Td>
                    <Table.Td className="ltr">{a.minus_bgy_arcmin === null || a.minus_bgy_arcmin === undefined ? "—" : arcmin(a.minus_bgy_arcmin, 1)}</Table.Td></Table.Tr>
                )))}
              </Table.Tbody>
            </Table>
          </ScrollArea>
          <Group justify="flex-end" mt="xs">
            <ExportBar filename="stations" plot={ref} sheets={withData.map((s) => ({ name: s.code, rows: s.annual }))} />
          </Group>
        </Paper>
      )}
    </Stack>
  );
}
