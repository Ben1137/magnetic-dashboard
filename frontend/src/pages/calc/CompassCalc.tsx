import { Alert, Grid, NumberInput, Paper, SimpleGrid, Stack, Text } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { calc, type Loc, type ModelKey } from "../../api/client";
import { deg, dms } from "../../api/format";
import LocationInput, { BGY_LOC } from "../../components/calc/LocationInput";
import ModelSelect from "../../components/calc/ModelSelect";
import ValidityAlert from "../../components/calc/ValidityAlert";
import { CalcForm, DateField, today } from "../../components/calc/common";
import StatCard from "../../components/StatCard";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

export default function CompassCalc() {
  const { t } = useLang();
  const [bearing, setBearing] = useState(0);
  const [loc, setLoc] = useState<Loc>(BGY_LOC);
  const [date, setDate] = useState(today());
  const [model, setModel] = useState<ModelKey>("WMMHR");
  const [params, setParams] = useState<Record<string, string | number> | null>(null);
  const q = useQuery({ queryKey: ["compass", params], queryFn: () => calc.compass(params!), enabled: !!params });
  const r = q.data;

  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 5 }}>
        <CalcForm title={t("תיקון מצפן", "Correct my compass")} loading={q.isFetching}
          onSubmit={() => setParams({ bearing, lat: loc.lat, lon: loc.lon, alt_km: loc.alt_km, date, model })}>
          <NumberInput label={t("אזימוט מצפן (מעלות)", "Compass bearing (degrees)")} min={0} max={360} step={1} decimalScale={3} value={bearing} onChange={(v) => setBearing(Number(v) || 0)} />
          <LocationInput value={loc} onChange={setLoc} />
          <DateField value={date} onChange={setDate} />
          <ModelSelect value={model} onChange={setModel} />
        </CalcForm>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 7 }}>
        {q.error && <ErrorBox error={q.error} hint={false} />}
        {r && (
          <Stack>
            <ValidityAlert v={r.validity} />
            <Alert color="teal" title={t("אזימוט אמיתי", "True bearing")}>
              <Text fw={700} fz="xl" className="ltr">{r.true_bearing.toFixed(2)}° ({r.true_bearing_dms})</Text>
            </Alert>
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <StatCard label={t("דקלינציה (מודל)", "Declination (model)")} value={dms(r.D)} sub={`${r.D_dm} · ±${r.uD.toFixed(2)}°`} />
              <StatCard label={t("אזימוט גריד ITM", "ITM grid bearing")} value={r.grid_bearing === null ? "—" : deg(r.grid_bearing, 2)}
                sub={r.convergence === null ? t("מחוץ לתחום ITM", "outside the ITM area") : `${t("התכנסות מרידיאנים", "Grid convergence")} γ = ${r.convergence.toFixed(4)}°`} />
            </SimpleGrid>
            {r.measured && (
              <Paper withBorder p="md" radius="md" bg="var(--mantine-color-blue-light)">
                <Text fw={600}>{t(`לפי הדקלינציה הנמדדת בבר גיורא (${r.measured.year}: ${r.measured.D.toFixed(4)}°)`, `With the measured Bar Giora declination (${r.measured.year}: ${r.measured.D.toFixed(4)}°)`)}</Text>
                <Text>
                  {t("אזימוט אמיתי", "True bearing")} = <b>{deg(r.measured.true_bearing, 2)}</b>
                  {r.measured.grid_bearing !== null && <> · {t("אזימוט גריד", "Grid bearing")} = <b>{deg(r.measured.grid_bearing, 2)}</b></>}
                </Text>
              </Paper>
            )}
            <Text size="sm" c="dimmed">
              {t("אזימוט אמיתי = אזימוט מצפן + דקלינציה (מזרח חיובי). אזימוט גריד = אזימוט אמיתי − γ.",
                "True bearing = compass bearing + declination (east positive). Grid bearing = true bearing − γ.")}
            </Text>
          </Stack>
        )}
      </Grid.Col>
    </Grid>
  );
}
