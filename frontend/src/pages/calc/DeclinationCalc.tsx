import { Alert, Grid, Group, Paper, SimpleGrid, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { calc, type Loc, type ModelKey } from "../../api/client";
import { arcmin, deg, dms } from "../../api/format";
import ExportBar from "../../components/ExportBar";
import LocationInput, { BGY_LOC } from "../../components/calc/LocationInput";
import ModelSelect from "../../components/calc/ModelSelect";
import ValidityAlert from "../../components/calc/ValidityAlert";
import { CalcForm, DateField, today } from "../../components/calc/common";
import StatCard from "../../components/StatCard";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

export default function DeclinationCalc() {
  const { t } = useLang();
  const [loc, setLoc] = useState<Loc>(BGY_LOC);
  const [date, setDate] = useState(today());
  const [model, setModel] = useState<ModelKey>("WMMHR");
  const [params, setParams] = useState<Record<string, string | number> | null>(null);
  const q = useQuery({ queryKey: ["decl", params], queryFn: () => calc.declination(params!), enabled: !!params });
  const r = q.data;

  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 5 }}>
        <CalcForm title={t("דקלינציה מגנטית", "Magnetic declination")} loading={q.isFetching}
          onSubmit={() => setParams({ ...loc, date, model })}>
          <LocationInput value={loc} onChange={setLoc} withAlt />
          <DateField value={date} onChange={setDate} />
          <ModelSelect value={model} onChange={setModel} />
        </CalcForm>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 7 }}>
        {q.error && <ErrorBox error={q.error} hint={false} />}
        {r && (
          <Stack>
            <ValidityAlert v={r.validity} />
            <Alert color="teal" title={t("תוצאה", "Result")}>
              <Text fw={700} fz="lg" className="ltr">Declination = {r.summary}</Text>
            </Alert>
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <StatCard label="D" value={deg(r.D, 4)} sub={dms(r.D)} />
              <StatCard label={t("שינוי שנתי", "Annual change")} value={arcmin(r.dD)} sub={t("דקות קשת לשנה (+ מזרחה)", "arcmin per year (+ east)")} />
              <StatCard label={t("אי־ודאות", "Uncertainty")} value={`±${r.uD.toFixed(2)}°`} sub={`±${(r.uD * 60).toFixed(0)}'`} />
              <StatCard label={t("מיקום", "Location")} value={<span style={{ fontSize: 16 }}>{r.lat.toFixed(5)}, {r.lon.toFixed(5)}</span>}
                sub={`${r.date} · ${r.validity.model}`} />
            </SimpleGrid>
            {r.bgy_correction && (
              <Paper withBorder p="md" radius="md" bg="var(--mantine-color-blue-light)">
                <Text fw={600}>{t("תיקון אמפירי לפי מדידות BGY", "Empirical correction from BGY measurements")}</Text>
                <Text size="sm">
                  {t(`ב-${r.bgy_correction.year} המודל ${r.bgy_correction.model} גבוה מהנמדד בבר גיורא ב-`,
                    `In ${r.bgy_correction.year} the ${r.bgy_correction.model} model is above the Bar Giora measurement by `)}
                  {arcmin(r.bgy_correction.offset_arcmin, 1)}.
                </Text>
                <Text fw={700} mt={4}>
                  {t("דקלינציה מתוקנת", "Corrected declination")} ≈ {deg(r.bgy_correction.D_corrected)} (<span className="ltr">{r.bgy_correction.D_corrected_dm}</span>)
                </Text>
              </Paper>
            )}
            <Group justify="flex-end">
              <ExportBar filename={`declination_${r.date}`} sheets={[{
                name: "Declination",
                rows: [{ Date: r.date, Model: r.validity.model, Latitude: r.lat, Longitude: r.lon, Elevation_km: r.alt_km,
                  Declination_deg: r.D, Declination_DM: r.D_dm, SV_arcmin_per_yr: r.dD, Uncertainty_deg: r.uD,
                  BGY_corrected_deg: r.bgy_correction?.D_corrected ?? null }],
              }]} />
            </Group>
          </Stack>
        )}
      </Grid.Col>
    </Grid>
  );
}
