import { Alert, Grid, Group, NumberInput, Paper, ScrollArea, Stack, Table, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef, useState } from "react";
import { calc, type Loc } from "../../api/client";
import { arcmin } from "../../api/format";
import ExportBar from "../../components/ExportBar";
import LocationInput, { BGY_LOC } from "../../components/calc/LocationInput";
import { CalcForm } from "../../components/calc/common";
import Plot from "../../components/Plot";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

export default function HistoricCalc() {
  const { t } = useLang();
  const [loc, setLoc] = useState<Loc>(BGY_LOC);
  const [y0, setY0] = useState(1950);
  const [y1, setY1] = useState(new Date().getFullYear());
  const [params, setParams] = useState<Record<string, string | number> | null>(null);
  const q = useQuery({ queryKey: ["hist", params], queryFn: () => calc.historic(params!), enabled: !!params });
  const plotRef = useRef<HTMLElement | null>(null);
  const r = q.data;

  const traces: Data[] = r ? [
    { type: "scatter", mode: "lines+markers", name: "IGRF-14", x: r.rows.map((x) => x.year), y: r.rows.map((x) => x.D), marker: { size: 4 } },
    ...(r.measured ? [
      { type: "scatter", mode: "markers", name: t("נמדד – מצפה BGY", "Measured – BGY observatory"), x: r.measured.observatory.map((x) => x.year), y: r.measured.observatory.map((x) => x.D), marker: { size: 6, color: "#2b8a3e" } } as Data,
      { type: "scatter", mode: "markers", name: t("נמדד – סוכה BGY", "Measured – BGY hut"), x: r.measured.sukka.map((x) => x.year + 0.5), y: r.measured.sukka.map((x) => x.D), marker: { size: 8, color: "#e8590c", symbol: "diamond" } } as Data,
    ] : []),
  ] : [];

  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 4 }}>
        <CalcForm title={t("דקלינציה היסטורית", "Historic declination")} loading={q.isFetching}
          onSubmit={() => setParams({ lat: loc.lat, lon: loc.lon, alt_km: loc.alt_km, start_year: y0, end_year: y1 })}>
          <LocationInput value={loc} onChange={setLoc} />
          <Group grow>
            <NumberInput label={t("משנה", "From year")} min={1900} max={2030} value={y0} onChange={(v) => setY0(Number(v))} />
            <NumberInput label={t("עד שנה", "To year")} min={1900} max={2030} value={y1} onChange={(v) => setY1(Number(v))} />
          </Group>
          <Text size="xs" c="dimmed">
            {t("ב-NOAA המחשבון מוגבל לארה\"ב. כאן הוא מחושב לכל מקום לפי IGRF-14 (1900–2030), ל-1 בינואר של כל שנה.",
              "NOAA's calculator covers the USA only. Here it is computed anywhere from IGRF-14 (1900–2030), for 1 January of each year.")}
          </Text>
        </CalcForm>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 8 }}>
        {q.error && <ErrorBox error={q.error} hint={false} />}
        {r && (
          <Stack>
            {r.measured && <Alert color="blue" py="xs">{t("המיקום ליד בר גיורא: מוצגים גם הערכים הנמדדים.", "Location near Bar Giora: measured values are shown too.")}</Alert>}
            <Paper withBorder radius="md" p="xs">
              <Plot data={traces} onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
                layout={{ autosize: true, height: 400, margin: { l: 60, r: 20, t: 30, b: 40 }, xaxis: { title: { text: t("שנה", "Year") } },
                  yaxis: { title: { text: t("D (מעלות)", "D (degrees)") } }, legend: { orientation: "h", y: 1.1 } }}
                config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
            </Paper>
            <Group justify="flex-end">
              <ExportBar filename="historic_declination" plot={plotRef}
                sheets={[{ name: "Historic declination", rows: r.rows.map((x) => ({ Year: x.year, Declination_deg: x.D, Declination_DM: x.D_dm, Change_arcmin_per_yr: x.rate_arcmin, Model: "IGRF-14" })) }]} />
            </Group>
            <ScrollArea h={320}>
              <Table striped stickyHeader>
                <Table.Thead><Table.Tr><Table.Th>{t("שנה", "Year")}</Table.Th><Table.Th>D (°)</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("שינוי לשנה", "Change / yr")}</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {r.rows.map((x) => (
                    <Table.Tr key={x.year}><Table.Td>{x.year}</Table.Td><Table.Td className="ltr">{x.D?.toFixed(4)}</Table.Td>
                      <Table.Td className="ltr">{x.D_dm}</Table.Td><Table.Td className="ltr">{arcmin(x.rate_arcmin)}</Table.Td></Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          </Stack>
        )}
      </Grid.Col>
    </Grid>
  );
}
