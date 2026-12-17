import { Alert, Button, Grid, Group, NumberInput, Paper, SegmentedControl, Select, SimpleGrid, Stack, Switch, Text, TextInput } from "@mantine/core";
import { IconDownload } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { northsApi, type Loc, type ModelKey, type NorthSource } from "../../api/client";
import { useQC } from "../../api/qc";
import LocationInput, { BGY_LOC } from "../../components/calc/LocationInput";
import ModelSelect from "../../components/calc/ModelSelect";
import { CalcForm, DateField, today } from "../../components/calc/common";
import ThreeNorths, { angleText, downloadPng, downloadSvg } from "../../components/norths/ThreeNorths";
import StatCard from "../../components/StatCard";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

const dmy = (iso: string) => iso.split("-").reverse().join("/");

export default function NorthsCalc() {
  const { t, lang } = useLang();
  const { qc } = useQC();
  const [loc, setLoc] = useState<Loc>(BGY_LOC);
  const [date, setDate] = useState(today());
  const [model, setModel] = useState<ModelKey>("WMMHR");
  const [source, setSource] = useState<NorthSource>("kriging");
  const [manualD, setManualD] = useState<number>(4.68);
  const [params, setParams] = useState<Parameters<typeof northsApi.point>[0] | null>(null);
  const [dLang, setDLang] = useState<"he" | "en">(lang);
  const [toScale, setToScale] = useState(false);
  const [title, setTitle] = useState("");
  const svg = useRef<SVGSVGElement>(null);
  const q = useQuery({ queryKey: ["norths", params, qc], queryFn: () => northsApi.point(params!, qc), enabled: !!params });
  const r = q.data;
  const srcLabel = (s: NorthSource) => ({
    kriging: t("קריגינג מנקודות השדה", "Kriging of the field points"),
    bgy: t("נמדד בבר גיורא + הפרש מודל", "Measured at Bar Giora + model difference"),
    model: t("מודל בלבד", "Model only"),
    manual: t("ערך ידני", "Manual value"),
  })[s];
  const name = r ? `three_norths_${Math.round(r.e)}_${Math.round(r.n)}_${r.date}` : "three_norths";
  return (
    <Grid>
      <Grid.Col span={{ base: 12, md: 5 }}>
        <CalcForm title={t("שלושת הצפונים", "Three norths")} loading={q.isFetching}
          onSubmit={() => setParams({ lat: loc.lat, lon: loc.lon, date, source, model, D: source === "manual" ? manualD : undefined })}>
          <LocationInput value={loc} onChange={setLoc} />
          <DateField value={date} onChange={setDate} />
          <Select label={t("מקור הדקלינציה", "Declination source")} allowDeselect={false} value={source} onChange={(v) => v && setSource(v as NorthSource)}
            data={(["kriging", "bgy", "model", "manual"] as NorthSource[]).map((s) => ({ value: s, label: srcLabel(s) }))} />
          {source === "manual" && <NumberInput label={t("D (מעלות עשרוניות, מזרח חיובי)", "D (decimal degrees, east positive)")} decimalScale={5} step={0.01} value={manualD} onChange={(v) => setManualD(Number(v) || 0)} />}
          <ModelSelect value={model} onChange={setModel} />
          <Text size="xs" c="dimmed">
            {t("קריגינג: אותו חישוב כמו בדף המפה (נקודות שדה מועברות לתאריך לפי בר גיורא, הסרת מודל וקריגינג של השארית). רחוק מנקודות (מעל 35 ק\"מ) עוברים אוטומטית ל\"בר גיורא + הפרש מודל\".",
              "Kriging: the same computation as the Map page (field points carried to the date with Bar Giora, model removed, residual kriged). Far from points (over 35 km) it falls back to \"Bar Giora + model difference\".")}
          </Text>
        </CalcForm>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 7 }}>
        {q.error && <ErrorBox error={q.error} hint={false} />}
        {!r && !q.error && <Alert color="gray">{t("בחרו נקודה ותאריך ולחצו חשב.", "Pick a point and a date and press Calculate.")}</Alert>}
        {r && (
          <Stack>
            {r.source_used !== r.source && (
              <Alert color="yellow">{t(`לא ניתן היה להשתמש ב"${srcLabel(r.source)}" (${r.note}); הוצג "${srcLabel(r.source_used)}".`, `Could not use "${srcLabel(r.source)}" (${r.note}); showing "${srcLabel(r.source_used)}".`)}</Alert>
            )}
            <SimpleGrid cols={{ base: 2, md: 4 }}>
              <StatCard label={t("דקלינציה D", "Declination D")} value={<span className="ltr">{angleText(r.D, "en")}</span>}
                sub={r.sigma_arcmin != null ? `± ${r.sigma_arcmin.toFixed(1)}' (kriging σ)` : srcLabel(r.source_used)} />
              <StatCard label={t("התכנסות γ", "Convergence γ")} value={<span className="ltr">{angleText(r.gamma, "en", true)}</span>} sub={t("אזימוט אמיתי של צפון הרשת", "true azimuth of grid north")} />
              <StatCard label={t("זווית רשת-מגנטית", "Grid-magnetic angle")} value={<span className="ltr">{angleText(r.gm_angle, "en")}</span>} sub="D − γ" />
              <StatCard label={t("שינוי שנתי", "Annual change")} value={r.annual_change_arcmin == null ? "—" : `${r.annual_change_arcmin.toFixed(2)}'`}
                sub={r.annual_change_source === "model" ? t(`לפי ${r.model}`, `from ${r.model}`) : t(`נמדד: ${r.annual_change_source}`, `measured: ${r.annual_change_source}`)} />
            </SimpleGrid>
            <Text size="sm" c="dimmed" className="ltr" ta={lang === "he" ? "right" : "left"}>
              E {Math.round(r.e)} · N {Math.round(r.n)} · {r.lat.toFixed(5)}°, {r.lon.toFixed(5)}° · {r.model} D = {r.D_model.toFixed(4)}° ({t("הפרש", "diff")} {r.D_minus_model_arcmin.toFixed(1)}')
            </Text>
            <Paper withBorder radius="md" p="md">
              <Group align="flex-end" mb="sm" wrap="wrap">
                <SegmentedControl size="xs" value={dLang} onChange={(v) => setDLang(v as "he" | "en")} data={[{ value: "he", label: "עברית" }, { value: "en", label: "English" }]} />
                <Switch label={t("בקנה מידה", "To scale")} checked={toScale} onChange={(e) => setToScale(e.currentTarget.checked)} />
                <TextInput size="xs" w={220} placeholder={t("כותרת (לא חובה)", "Title (optional)")} value={title} onChange={(e) => setTitle(e.currentTarget.value)} />
                <Button size="xs" variant="light" leftSection={<IconDownload size={14} />} onClick={() => svg.current && downloadSvg(svg.current, name)}>SVG</Button>
                <Button size="xs" variant="light" leftSection={<IconDownload size={14} />} onClick={() => svg.current && downloadPng(svg.current, name)}>PNG</Button>
              </Group>
              <div style={{ display: "flex", justifyContent: "center" }}>
                <ThreeNorths ref={svg} D={r.D} gamma={r.gamma} annual={r.annual_change_arcmin} lang={dLang} toScale={toScale} title={title || undefined}
                  date={dmy(r.date)} place={`E ${Math.round(r.e)}  N ${Math.round(r.n)}`}
                  source={dLang === "he" ? ({ kriging: "קריגינג", bgy: "בר גיורא + מודל", model: r.model, manual: "ידני" })[r.source_used] : ({ kriging: "kriging", bgy: "Bar Giora + model", model: r.model, manual: "manual" })[r.source_used]} />
              </div>
            </Paper>
          </Stack>
        )}
      </Grid.Col>
    </Grid>
  );
}
