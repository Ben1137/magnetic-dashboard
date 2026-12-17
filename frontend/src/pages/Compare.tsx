import { Stack, Tabs, Title } from "@mantine/core";
import { useSearchParams } from "react-router-dom";
import { useLang } from "../i18n";
import History from "./compare/History";
import ModelVsMeasured from "./compare/ModelVsMeasured";
import Periods from "./compare/Periods";
import SqModel from "./compare/SqModel";
import CrossCal from "./compare/CrossCal";
import Stations from "./compare/Stations";
import TrendFit from "./compare/TrendFit";
import YearOverYear from "./compare/YearOverYear";

const TABS: { key: string; label: [string, string]; el: React.ReactNode }[] = [
  { key: "yoy", label: ["שנה מול שנה", "Year vs year"], el: <YearOverYear /> },
  { key: "trend", label: ["מגמה ועונתיות", "Trend and seasonality"], el: <TrendFit /> },
  { key: "sq", label: ["נרמול יממתי ועונתי (Sq)", "Diurnal & seasonal normalization (Sq)"], el: <SqModel /> },
  { key: "crosscal", label: ["כיול צולב ומעבר בין מצפים", "Cross-calibration & observatory transfer"], el: <CrossCal /> },
  { key: "models", label: ["מודל מול נמדד", "Model vs measured"], el: <ModelVsMeasured /> },
  { key: "periods", label: ["השוואת תקופות", "Compare periods"], el: <Periods /> },
  { key: "history", label: ["היסטורי מול עדכני", "Historic vs current"], el: <History /> },
  { key: "stations", label: ["תחנות", "Stations"], el: <Stations /> },
];

export default function Compare() {
  const { t } = useLang();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "yoy";
  return (
    <Stack>
      <Title order={3}>{t("השוואות ומגמות", "Comparisons and trends")}</Title>
      <Tabs value={tab} onChange={(v) => v && setSp({ tab: v }, { replace: true })} keepMounted={false}>
        <Tabs.List>{TABS.map((x) => <Tabs.Tab key={x.key} value={x.key}>{t(x.label[0], x.label[1])}</Tabs.Tab>)}</Tabs.List>
        {TABS.map((x) => <Tabs.Panel key={x.key} value={x.key} pt="md">{x.el}</Tabs.Panel>)}
      </Tabs>
    </Stack>
  );
}
