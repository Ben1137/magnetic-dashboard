import { Stack, Tabs, Text, Title } from "@mantine/core";
import { useSearchParams } from "react-router-dom";
import { useLang } from "../i18n";
import CompassCalc from "./calc/CompassCalc";
import CoordsCalc from "./calc/CoordsCalc";
import DeclinationCalc from "./calc/DeclinationCalc";
import FieldCalc from "./calc/FieldCalc";
import GridCalc from "./calc/GridCalc";
import HistoricCalc from "./calc/HistoricCalc";
import NorthsCalc from "./calc/NorthsCalc";

const TABS = [
  { key: "declination", label: ["דקלינציה", "Declination"], el: <DeclinationCalc /> },
  { key: "historic", label: ["דקלינציה היסטורית", "Historic declination"], el: <HistoricCalc /> },
  { key: "field", label: ["שדה מגנטי", "Magnetic field"], el: <FieldCalc /> },
  { key: "grid", label: ["רשת רכיבים", "Component grid"], el: <GridCalc /> },
  { key: "compass", label: ["תיקון מצפן", "Correct my compass"], el: <CompassCalc /> },
  { key: "norths", label: ["שלושת הצפונים", "Three norths"], el: <NorthsCalc /> },
  { key: "coords", label: ["קואורדינטות", "Coordinates"], el: <CoordsCalc /> },
] as const;

export default function Calculators() {
  const { t } = useLang();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "declination";
  return (
    <Stack>
      <div>
        <Title order={3}>{t("מחשבוני שדה מגנטי", "Magnetic field calculators")}</Title>
        <Text c="dimmed" size="sm">
          {t("חישוב מקומי ממקדמי WMM-2025, WMMHR-2025 ו-IGRF-14 הרשמיים, בלי חיבור ל-NOAA. התוצאות נבדקו מול הקוד של NOAA.",
            "Computed locally from the official WMM-2025, WMMHR-2025 and IGRF-14 coefficients, with no connection to NOAA. Results are checked against NOAA's code.")}
        </Text>
      </div>
      <Tabs value={tab} onChange={(v) => v && setSp({ tab: v }, { replace: true })} keepMounted={false}>
        <Tabs.List>{TABS.map((x) => <Tabs.Tab key={x.key} value={x.key}>{t(x.label[0], x.label[1])}</Tabs.Tab>)}</Tabs.List>
        {TABS.map((x) => <Tabs.Panel key={x.key} value={x.key} pt="md">{x.el}</Tabs.Panel>)}
      </Tabs>
    </Stack>
  );
}
