import { Grid, Group, NumberInput, Paper, ScrollArea, Select, Stack, Table } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { calc, type Comp, type Loc, type ModelKey } from "../../api/client";
import ExportBar from "../../components/ExportBar";
import LocationInput, { BGY_LOC } from "../../components/calc/LocationInput";
import ModelSelect from "../../components/calc/ModelSelect";
import ValidityAlert from "../../components/calc/ValidityAlert";
import { CalcForm, DateField, fmtNum, signed, today } from "../../components/calc/common";
import Plot from "../../components/Plot";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

const COMPS: Comp[] = ["D", "I", "H", "X", "Y", "Z", "F"];
const NAMES: Record<Comp, [string, string, string]> = {
  D: ["דקלינציה", "Declination (+E/−W)", "°"],
  I: ["אינקלינציה", "Inclination (+D/−U)", "°"],
  H: ["רכיב אופקי", "Horizontal intensity", "nT"],
  X: ["רכיב צפוני", "North comp (+N/−S)", "nT"],
  Y: ["רכיב מזרחי", "East comp (+E/−W)", "nT"],
  Z: ["רכיב אנכי", "Vertical comp (+D/−U)", "nT"],
  F: ["שדה כולל", "Total field", "nT"],
};

export default function FieldCalc() {
  const { t } = useLang();
  const [loc, setLoc] = useState<Loc>(BGY_LOC);
  const [start, setStart] = useState(today());
  const [end, setEnd] = useState(today());
  const [step, setStep] = useState(1);
  const [model, setModel] = useState<ModelKey>("WMMHR");
  const [comp, setComp] = useState<Comp>("D");
  const [params, setParams] = useState<Record<string, string | number> | null>(null);
  const q = useQuery({ queryKey: ["field", params], queryFn: () => calc.field(params!), enabled: !!params });
  const plotRef = useRef<HTMLElement | null>(null);
  const r = q.data;
  const name = (c: Comp) => `${t(NAMES[c][0], NAMES[c][1])} [${NAMES[c][2]}]`;
  const isAngle = (c: Comp) => c === "D" || c === "I";

  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 4 }}>
        <CalcForm title={t("שדה מגנטי", "Magnetic field")} loading={q.isFetching}
          onSubmit={() => setParams({ ...loc, start, end, step_years: step, model })}>
          <LocationInput value={loc} onChange={setLoc} withAlt />
          <Group grow>
            <DateField label={t("מתאריך", "Start date")} value={start} onChange={setStart} />
            <DateField label={t("עד תאריך", "End date")} value={end} onChange={setEnd} />
          </Group>
          <NumberInput label={t("צעד (שנים)", "Step size (years)")} min={0.01} step={0.25} decimalScale={2} value={step} onChange={(v) => setStep(Number(v) || 1)} />
          <ModelSelect value={model} onChange={setModel} />
        </CalcForm>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 8 }}>
        {q.error && <ErrorBox error={q.error} hint={false} />}
        {r && (
          <Stack>
            <ValidityAlert v={r.validity} />
            <ScrollArea>
              <Table striped withTableBorder>
                <Table.Thead>
                  <Table.Tr><Table.Th>{t("תאריך", "Date")}</Table.Th>{COMPS.map((c) => <Table.Th key={c}>{name(c)}</Table.Th>)}</Table.Tr>
                </Table.Thead>
                <Table.Tbody className="ltr">
                  {r.rows.slice(0, 200).map((row) => (
                    <Table.Tr key={row.decimal_year}>
                      <Table.Td>{row.decimal_year.toFixed(3)}</Table.Td>
                      {COMPS.map((c) => <Table.Td key={c}>{fmtNum(row[c], isAngle(c) ? 4 : 1)}</Table.Td>)}
                    </Table.Tr>
                  ))}
                  <Table.Tr fw={600}>
                    <Table.Td>{t("שינוי לשנה", "Change / year")}</Table.Td>
                    {COMPS.map((c) => <Table.Td key={c}>{isAngle(c) ? `${signed(r.change[c])}'` : `${signed(r.change[c], 1)} nT`}</Table.Td>)}
                  </Table.Tr>
                  <Table.Tr fw={600}>
                    <Table.Td>{t("אי־ודאות", "Uncertainty")}</Table.Td>
                    {COMPS.map((c) => <Table.Td key={c}>±{isAngle(c) ? `${r.uncertainty[c].toFixed(2)}°` : `${r.uncertainty[c].toFixed(0)} nT`}</Table.Td>)}
                  </Table.Tr>
                </Table.Tbody>
              </Table>
            </ScrollArea>
            {r.rows.length > 200 && <span style={{ fontSize: 12 }}>{t(`מוצגות 200 מתוך ${r.rows.length} שורות. הקובץ ב-Excel מלא.`, `Showing 200 of ${r.rows.length} rows. The Excel file is complete.`)}</span>}
            {r.rows.length > 1 && (
              <Paper withBorder radius="md" p="xs">
                <Select w={260} size="xs" value={comp} allowDeselect={false} onChange={(v) => v && setComp(v as Comp)}
                  data={COMPS.map((c) => ({ value: c, label: name(c) }))} />
                <Plot data={[{ type: "scatter", mode: "lines+markers", x: r.rows.map((x) => x.decimal_year), y: r.rows.map((x) => x[comp]), marker: { size: 4 } }]}
                  onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
                  layout={{ autosize: true, height: 360, margin: { l: 70, r: 20, t: 20, b: 40 }, yaxis: { title: { text: name(comp) } }, xaxis: { title: { text: t("שנה", "Year") } } }}
                  config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
              </Paper>
            )}
            <Group justify="flex-end">
              <ExportBar filename="magnetic_field" plot={r.rows.length > 1 ? plotRef : undefined} sheets={[
                { name: "Magnetic field", rows: r.rows.map((x) => ({ Date: x.decimal_year, "Declination [deg]": x.D, "Inclination [deg]": x.I, "Horizontal [nT]": x.H,
                  "North X [nT]": x.X, "East Y [nT]": x.Y, "Vertical Z [nT]": x.Z, "Total F [nT]": x.F })) },
                { name: "Change and uncertainty", rows: COMPS.map((c) => ({ Component: c, Change_per_year: r.change[c], Change_unit: isAngle(c) ? "arcmin/yr" : "nT/yr",
                  Uncertainty: r.uncertainty[c], Uncertainty_unit: isAngle(c) ? "deg" : "nT" })) },
              ]} />
            </Group>
          </Stack>
        )}
      </Grid.Col>
    </Grid>
  );
}
