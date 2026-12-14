import { Code, Grid, Group, NumberInput, Paper, Stack, Text, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { calc } from "../../api/client";
import { BGY_LOC } from "../../components/calc/LocationInput";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

export default function CoordsCalc() {
  const { t } = useLang();
  const [ll, setLl] = useState({ lat: BGY_LOC.lat, lon: BGY_LOC.lon });
  const [en, setEn] = useState({ e: 208600, n: 625800 });
  const [dll] = useDebouncedValue(ll, 300);
  const [den] = useDebouncedValue(en, 300);
  const a = useQuery({ queryKey: ["coords", dll], queryFn: () => calc.coords(dll) });
  const b = useQuery({ queryKey: ["coords", den], queryFn: () => calc.coords(den) });
  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 6 }}>
        <Paper withBorder p="md" radius="md">
          <Stack gap="sm">
            <Title order={5}>WGS84 → ITM</Title>
            <Group grow>
              <NumberInput label="Lat" decimalScale={7} step={0.001} value={ll.lat} onChange={(v) => setLl({ ...ll, lat: Number(v) })} />
              <NumberInput label="Lon" decimalScale={7} step={0.001} value={ll.lon} onChange={(v) => setLl({ ...ll, lon: Number(v) })} />
            </Group>
            {a.error ? <ErrorBox error={a.error} hint={false} /> : a.data && (
              <Code block className="ltr">{`E = ${a.data.e.toFixed(2)}\nN = ${a.data.n.toFixed(2)}\nγ = ${a.data.convergence?.toFixed(4) ?? "—"}°`}</Code>
            )}
          </Stack>
        </Paper>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 6 }}>
        <Paper withBorder p="md" radius="md">
          <Stack gap="sm">
            <Title order={5}>ITM → WGS84</Title>
            <Group grow>
              <NumberInput label="E" step={10} value={en.e} onChange={(v) => setEn({ ...en, e: Number(v) })} />
              <NumberInput label="N" step={10} value={en.n} onChange={(v) => setEn({ ...en, n: Number(v) })} />
            </Group>
            {b.error ? <ErrorBox error={b.error} hint={false} /> : b.data && (
              <Code block className="ltr">{`Lat = ${b.data.lat.toFixed(7)}  (${b.data.lat_dms})\nLon = ${b.data.lon.toFixed(7)}  (${b.data.lon_dms})\nγ = ${b.data.convergence?.toFixed(4) ?? "—"}°`}</Code>
            )}
          </Stack>
        </Paper>
      </Grid.Col>
      <Grid.Col span={12}>
        <Text size="sm" c="dimmed">
          {t("ITM = רשת ישראל החדשה (EPSG:2039). γ = התכנסות מרידיאנים: אזימוט גריד = אזימוט אמיתי − γ. זווית הצפון המגנטי מול צפון הגריד ≈ D − γ.",
            "ITM = Israeli Transverse Mercator (EPSG:2039). γ = grid convergence: grid bearing = true bearing − γ. Magnetic north vs grid north ≈ D − γ.")}
        </Text>
      </Grid.Col>
    </Grid>
  );
}
