import { Group, NumberInput, Paper, Select, Stack, Tabs, Text, Title } from "@mantine/core";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import type { KrigeParams, MapParams, ModelKey } from "../api/client";
import ModelSelect from "../components/calc/ModelSelect";
import { useLang } from "../i18n";
import Kriging from "./map/Kriging";
import LayerImport from "./map/LayerImport";
import MapView from "./map/MapView";
import SurveyPlan from "./map/SurveyPlan";

const nowEpoch = () => {
  const d = new Date();
  return Math.round((d.getFullYear() + (d.getMonth() + 0.5) / 12) * 10) / 10;
};

export type KrigeOpts = Omit<KrigeParams, keyof MapParams>;
export const DEFAULT_KRIGE: KrigeOpts = { variogram: "spherical", step: 0.05, max_dist_km: 35, detrend: "model" };

export default function MapPage() {
  const { t } = useLang();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "map";
  const [p, setP] = useState<MapParams>({ epoch: nowEpoch(), reduce: "bgy", model: "WMMHR" });
  const [k, setK] = useState<KrigeOpts>(DEFAULT_KRIGE);
  return (
    <Stack>
      <Title order={3}>{t("מפה, שכבת QGIS וקריגינג", "Map, QGIS layer & kriging")}</Title>
      <Paper withBorder radius="md" p="sm">
        <Group align="end" wrap="wrap">
          <NumberInput label={t("אפוקה (שנה עשרונית)", "Epoch (decimal year)")} value={p.epoch} min={1900} max={2030} step={0.1} decimalScale={2} w={170}
            onChange={(v) => typeof v === "number" && v >= 1900 && v <= 2030 && setP({ ...p, epoch: v })} />
          <Select w={300} label={t("העברת ערכי הנקודות לאפוקה", "Carry point values to the epoch")} allowDeselect={false} value={p.reduce}
            onChange={(v) => v && setP({ ...p, reduce: v as MapParams["reduce"] })}
            data={[
              { value: "bgy", label: t("לפי השינוי בבר גיורא (D + ΔD BGY)", "By the Bar Giora change (D + ΔD BGY)") },
              { value: "model", label: t("לפי השינוי החילוני ב-IGRF בכל נקודה", "By the IGRF secular change at each point") },
              { value: "none", label: t("בלי העברה (ערך כפי שנמדד)", "No reduction (value as measured)") },
            ]} />
          <div style={{ width: 300 }}><ModelSelect value={p.model as ModelKey} onChange={(m) => setP({ ...p, model: m })} /></div>
        </Group>
        <Text size="xs" c="dimmed" mt={6}>
          {t("ערכי הנקודות נמדדו באפוקה שלהן (למשל 2024.5). לצורך מפה באפוקה אחרת מוסיפים להן את השינוי בממוצע השנתי של בר גיורא, ואם חסר ממוצע שנתי משתמשים ב-IGRF.",
            "Point values were measured at their own epoch (e.g. 2024.5). For a map at another epoch the change in the Bar Giora annual mean is added; IGRF is used where an annual mean is missing.")}
        </Text>
      </Paper>
      <Tabs value={tab} onChange={(v) => v && setSp({ tab: v }, { replace: true })} keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="map">{t("מפה והשוואת נקודות", "Map & point comparison")}</Tabs.Tab>
          <Tabs.Tab value="krige">{t("קריגינג ודלתא מודל", "Kriging & model delta")}</Tabs.Tab>
          <Tabs.Tab value="plan">{t("אי-ודאות ותכנון מדידה חוזרת", "Uncertainty & re-survey plan")}</Tabs.Tab>
          <Tabs.Tab value="layer">{t("שכבת QGIS", "QGIS layer")}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="map" pt="md"><MapView p={p} k={k} /></Tabs.Panel>
        <Tabs.Panel value="krige" pt="md"><Kriging p={p} k={k} setK={setK} /></Tabs.Panel>
        <Tabs.Panel value="plan" pt="md"><SurveyPlan p={p} k={k} /></Tabs.Panel>
        <Tabs.Panel value="layer" pt="md"><LayerImport p={p} /></Tabs.Panel>
      </Tabs>
    </Stack>
  );
}
