import { Grid, Group, NumberInput, Paper, Select, SimpleGrid, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { calc, type ModelKey } from "../../api/client";
import ExportBar from "../../components/ExportBar";
import ModelSelect from "../../components/calc/ModelSelect";
import ValidityAlert from "../../components/calc/ValidityAlert";
import { CalcForm, DateField, today } from "../../components/calc/common";
import Plot from "../../components/Plot";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

const COMP_LABELS: Record<string, [string, string]> = {
  D: ["דקלינציה (°)", "Declination (°)"], I: ["אינקלינציה (°)", "Inclination (°)"], F: ["שדה כולל (nT)", "Total field (nT)"],
  H: ["רכיב אופקי (nT)", "Horizontal (nT)"], X: ["רכיב צפוני (nT)", "North X (nT)"], Y: ["רכיב מזרחי (nT)", "East Y (nT)"], Z: ["רכיב אנכי (nT)", "Vertical Z (nT)"],
  dD: ["שינוי דקלינציה ('/שנה)", "Declination SV ('/yr)"], dI: ["שינוי אינקלינציה ('/שנה)", "Inclination SV ('/yr)"],
  dF: ["שינוי שדה כולל (nT/שנה)", "Total field SV (nT/yr)"], dH: ["שינוי אופקי (nT/שנה)", "Horizontal SV (nT/yr)"],
  dX: ["שינוי X (nT/שנה)", "X SV (nT/yr)"], dY: ["שינוי Y (nT/שנה)", "Y SV (nT/yr)"], dZ: ["שינוי Z (nT/שנה)", "Z SV (nT/yr)"],
};

export default function GridCalc() {
  const { t } = useLang();
  const [b, setB] = useState({ south: 29.5, north: 33.5, west: 34.0, east: 36.0, lat_step: 0.1, lon_step: 0.1, alt_km: 0 });
  const [date, setDate] = useState(today());
  const [model, setModel] = useState<ModelKey>("WMMHR");
  const [component, setComponent] = useState("D");
  const [params, setParams] = useState<Record<string, string | number> | null>(null);
  const q = useQuery({ queryKey: ["grid", params], queryFn: () => calc.grid(params!), enabled: !!params });
  const plotRef = useRef<HTMLElement | null>(null);
  const r = q.data;
  const nodes = (Math.floor((b.north - b.south) / b.lat_step + 1e-9) + 1) * (Math.floor((b.east - b.west) / b.lon_step + 1e-9) + 1);
  const num = (k: keyof typeof b, label: string, step: number) => (
    <NumberInput label={label} value={b[k]} step={step} decimalScale={3} onChange={(v) => setB({ ...b, [k]: Number(v) })} />
  );
  const compLabel = t(...COMP_LABELS[r?.component ?? component]);

  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 4 }}>
        <CalcForm title={t("רשת רכיבים", "Component grid")} loading={q.isFetching}
          onSubmit={() => setParams({ ...b, date, model, component })}>
          <SimpleGrid cols={2}>
            {num("north", t("קו רוחב צפוני", "Northern lat"), 0.5)}
            {num("south", t("קו רוחב דרומי", "Southern lat"), 0.5)}
            {num("west", t("קו אורך מערבי", "Western lon"), 0.5)}
            {num("east", t("קו אורך מזרחי", "Eastern lon"), 0.5)}
            {num("lat_step", t("צעד רוחב (°)", "Lat step (°)"), 0.05)}
            {num("lon_step", t("צעד אורך (°)", "Lon step (°)"), 0.05)}
          </SimpleGrid>
          <Group grow>
            {num("alt_km", t("גובה (ק\"מ)", "Elevation (km)"), 0.1)}
            <DateField value={date} onChange={setDate} />
          </Group>
          <Select label={t("רכיב", "Component")} value={component} allowDeselect={false} onChange={(v) => v && setComponent(v)}
            data={Object.keys(COMP_LABELS).map((k) => ({ value: k, label: t(...COMP_LABELS[k]) }))} />
          <ModelSelect value={model} onChange={setModel} />
          <Text size="xs" c={nodes > (model === "WMMHR" ? 10000 : 40000) ? "red" : "dimmed"}>
            {t(`${nodes.toLocaleString()} צמתים (מקסימום ${model === "WMMHR" ? "10,000" : "40,000"})`, `${nodes.toLocaleString()} nodes (max ${model === "WMMHR" ? "10,000" : "40,000"})`)}
          </Text>
        </CalcForm>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 8 }}>
        {q.error && <ErrorBox error={q.error} hint={false} />}
        {r && (
          <Stack>
            <ValidityAlert v={r.validity} />
            <Paper withBorder radius="md" p="xs">
              <Plot
                data={[{ type: "contour", x: r.lon, y: r.lat, z: r.z, colorscale: "Portland", contours: { showlabels: true, labelfont: { color: "white" } },
                  colorbar: { title: { text: r.component } }, hovertemplate: "lat %{y:.3f}<br>lon %{x:.3f}<br>%{z:.4f}<extra></extra>" }]}
                onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
                layout={{ autosize: true, height: 620, margin: { l: 60, r: 20, t: 40, b: 50 }, title: { text: `${compLabel} · ${r.validity.model} · ${r.date}` },
                  xaxis: { title: { text: t("קו אורך", "Longitude") } },
                  yaxis: { title: { text: t("קו רוחב", "Latitude") }, scaleanchor: "x", scaleratio: 1 / Math.cos((((r.lat[0] + r.lat[r.lat.length - 1]) / 2) * Math.PI) / 180) } }}
                config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
            </Paper>
            <Group justify="flex-end">
              <ExportBar filename={`grid_${r.component}_${r.validity.model}_${r.date}`} plot={plotRef}
                sheets={[{ name: `Grid ${r.component}`, rows: r.lat.flatMap((la, i) => r.lon.map((lo, j) => ({ Date: r.date, Model: r.validity.model, Latitude: la, Longitude: lo, [r.component]: r.z[i][j] }))) }]} />
            </Group>
          </Stack>
        )}
      </Grid.Col>
    </Grid>
  );
}
