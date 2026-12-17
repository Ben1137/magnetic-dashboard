import { Alert, Badge, Button, Group, Paper, ScrollArea, Select, SimpleGrid, Stack, Table, Text, Title, Tooltip } from "@mantine/core";
import { IconRefresh } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Data, Layout } from "plotly.js";
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { spaceWeather, type KpPoint } from "../api/client";
import { dateHe, dms } from "../api/format";
import { useQC } from "../api/qc";
import { useDecide, UseSwitch } from "../components/Decision";
import ExportBar from "../components/ExportBar";
import Plot from "../components/Plot";
import StatCard from "../components/StatCard";
import { ErrorBox, Loading } from "../components/States";
import { useLang } from "../i18n";

export const kpColor = (k: number | null | undefined, warn = 4, severe = 6) =>
  k === null || k === undefined ? "#adb5bd" : k >= severe ? "#e03131" : k >= 5 ? "#f76707" : k >= warn ? "#f59f00" : "#37b24d";

const ADVICE = {
  go: { color: "teal", he: "מתאים למדידה", en: "Good for field work" },
  caution: { color: "yellow", he: "להיזהר: פעילות מוגברת", en: "Caution: active field" },
  no_go: { color: "red", he: "לא לצאת למדידה (סערה)", en: "Do not measure (storm)" },
} as const;

function kpBars(series: KpPoint[], warn: number, severe: number, t: (he: string, en: string) => string): Data[] {
  const pred = (p: KpPoint) => p.kind === "predicted" || p.kind === "estimated";
  const mk = (sel: (p: KpPoint) => boolean, name: string, opacity: number): Data => {
    const s = series.filter(sel);
    return { type: "bar", name, x: s.map((p) => p.t_utc), y: s.map((p) => p.Kp), marker: { color: s.map((p) => kpColor(p.Kp, warn, severe)), opacity },
      hovertemplate: "%{x|%d/%m %H:%M} UTC<br>Kp %{y:.2f}<extra>" + name + "</extra>", offset: 0, width: 3 * 3600 * 1000 * 0.92 } as Data;
  };
  return [mk((p) => !pred(p), t("נמדד", "Observed"), 1), mk(pred, t("תחזית", "Forecast"), 0.45)];
}

const kpLayout = (warn: number, severe: number, extra: Partial<Layout> = {}): Partial<Layout> => ({
  height: 300, margin: { t: 10, r: 10, b: 40, l: 45 }, bargap: 0, yaxis: { title: { text: "Kp" }, range: [0, 9] },
  shapes: [warn, severe].map((y, i) => ({ type: "line", xref: "paper", x0: 0, x1: 1, y0: y, y1: y, line: { dash: "dot", width: 1, color: i ? "#e03131" : "#f59f00" } })),
  legend: { orientation: "h", y: 1.12 }, ...extra,
});

function ForecastPanel() {
  const { t, lang } = useLang();
  const q = useQuery({ queryKey: ["sw-forecast"], queryFn: spaceWeather.forecast, refetchInterval: 30 * 60_000 });
  const ref = useRef<HTMLElement | null>(null);
  if (q.isLoading) return <Loading h={200} />;
  if (q.error) return <ErrorBox error={q.error} />;
  const f = q.data!;
  return (
    <Paper withBorder p="md" radius="md">
      <Group justify="space-between" mb="xs">
        <Title order={5}>{t("תחזית סערות מגנטיות ל-3 ימים (NOAA SWPC)", "3-day geomagnetic storm forecast (NOAA SWPC)")}</Title>
        <Text size="xs" c="dimmed">{f.fetched_at ? t(`עודכן ${f.fetched_at} UTC`, `Updated ${f.fetched_at} UTC`) : t("עוד לא נמשכה תחזית", "No forecast fetched yet")}</Text>
      </Group>
      {f.error && !f.series.length && <Alert color="orange" mb="sm">{t("לא הצלחתי למשוך תחזית: ", "Could not fetch the forecast: ")}{f.error}</Alert>}
      <SimpleGrid cols={{ base: 2, md: 4 }} mb="sm">
        {f.upcoming.slice(0, 4).map((d) => {
          const a = ADVICE[d.advice];
          return (
            <Paper key={d.date} withBorder p="sm" radius="md" style={{ borderColor: `var(--mantine-color-${a.color}-5)` }}>
              <Text size="sm" fw={600}>{dateHe(d.date)}</Text>
              <Group gap={6} mt={4}>
                <Text fz={22} fw={700} c={kpColor(d.kp_max, f.kp_warn, f.kp_severe)} className="ltr">Kp {d.kp_max.toFixed(1)}</Text>
                {d.noaa_scale && <Badge color="red">{d.noaa_scale}</Badge>}
              </Group>
              {d.kp_morning_max !== null && <Text size="xs" c="dimmed">{t("בוקר", "Morning")} <span className="ltr">(03–12)</span>: <span className="ltr">Kp {d.kp_morning_max.toFixed(1)}</span></Text>}
              <Badge mt={6} color={a.color} variant="light">{lang === "he" ? a.he : a.en}</Badge>
            </Paper>
          );
        })}
      </SimpleGrid>
      {f.series.length > 0 && (
        <>
          <Plot onInitialized={(_, el) => (ref.current = el)} onUpdate={(_, el) => (ref.current = el)}
            data={kpBars(f.series, f.kp_warn, f.kp_severe, t)} layout={kpLayout(f.kp_warn, f.kp_severe)} config={{ displaylogo: false, responsive: true }} style={{ width: "100%" }} />
          <Group justify="space-between">
            <Text size="xs" c="dimmed">{t(`זמני UTC. ימים לפי שעון ישראל. קו כתום: Kp ${f.kp_warn} (סימון), קו אדום: Kp ${f.kp_severe} (הצעה לפסילה).`,
              `UTC times; days in Israel time. Orange line: Kp ${f.kp_warn} (flag), red line: Kp ${f.kp_severe} (suggest exclusion).`)}</Text>
            <ExportBar filename="kp_forecast" plot={ref} sheets={[{ name: "Kp forecast", rows: f.series as never }, { name: "Days", rows: f.days as never }]} />
          </Group>
        </>
      )}
    </Paper>
  );
}

function ReadingsPanel() {
  const { t, lang } = useLang();
  const { qc } = useQC();
  const thisYear = new Date().getFullYear();
  const [year, setYear] = useState(String(thisYear));
  const q = useQuery({ queryKey: ["sw-readings", year, qc], queryFn: () => spaceWeather.readings(Number(year), qc) });
  const kq = useQuery({ queryKey: ["sw-kp", year, qc], queryFn: () => spaceWeather.kp(`${year}-01-01`, `${year}-12-31`, qc) });
  const decide = useDecide();
  const ref = useRef<HTMLElement | null>(null);
  const years = Array.from({ length: thisYear - 2019 }, (_, i) => String(thisYear - i));
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const flagged = d.rows.filter((r) => r.storm);
  const withKp = (kq.data?.readings ?? []).filter((r) => r.kp !== null);
  return (
    <Stack>
      <Group justify="space-between">
        <Title order={5}>{t("Kp בזמן כל מדידה", "Kp at the time of each reading")}</Title>
        <Select w={110} data={years} value={year} onChange={(v) => v && setYear(v)} allowDeselect={false} />
      </Group>
      <SimpleGrid cols={{ base: 2, md: 4 }}>
        <StatCard label={t("קריאות עם Kp", "Readings with Kp")} value={`${d.summary.with_kp} / ${d.summary.n}`} />
        <StatCard label={t("Kp ≥ 4 (סימון)", "Kp ≥ 4 (flag)")} value={d.summary.warn} color={d.summary.warn ? "yellow.8" : undefined} />
        <StatCard label={t("Kp ≥ 6 (סערה)", "Kp ≥ 6 (storm)")} value={d.summary.severe} color={d.summary.severe ? "red" : undefined} />
        <StatCard label={t("מוצע לפסילה", "Suggested to exclude")} value={d.summary.suggest_exclude}
          sub={t("בסערה, עדיין בממוצע, בלי החלטה ידנית", "in a storm, still in the mean, no manual decision")} />
      </SimpleGrid>
      {d.summary.suggest_exclude > 0 && (
        <Alert color="red" title={t("הצעה: לפסול קריאות שנמדדו בסערה חמורה", "Suggestion: exclude readings taken in a severe storm")}>
          <Group justify="space-between">
            <Text size="sm">{t(`${d.summary.suggest_exclude} קריאות נמדדו ב-Kp ≥ 6 ועדיין נכנסות לממוצע. הפסילה נרשמת ביומן עם ערך ה-Kp, ואפשר לבטל אותה בכל קריאה.`,
              `${d.summary.suggest_exclude} reading(s) were taken at Kp ≥ 6 and are still in the mean. The exclusion is logged with the Kp value and can be undone per reading.`)}</Text>
            <Button color="red" size="xs" loading={decide.isPending}
              onClick={() => decide.mutate({ ids: d.suggest_exclude, action: "exclude", reason: "סערה גיאומגנטית Kp≥6 / geomagnetic storm (Kp)" })}>
              {t("פסול את כולן", "Exclude them all")}
            </Button>
          </Group>
        </Alert>
      )}
      {decide.error && <ErrorBox error={decide.error} hint={false} />}
      <Paper withBorder p="md" radius="md">
        {kq.isLoading ? <Loading h={200} /> : kq.error ? <ErrorBox error={kq.error} /> : (
          <>
            <Plot onInitialized={(_, el) => (ref.current = el)} onUpdate={(_, el) => (ref.current = el)}
              data={[
                { type: "scatter", mode: "lines", name: "Kp", x: kq.data!.kp.map((p) => p.t_utc), y: kq.data!.kp.map((p) => p.Kp), line: { width: 0.7, color: "#868e96" }, hovertemplate: "%{x|%d/%m %H:%M} UTC<br>Kp %{y:.2f}<extra></extra>" },
                { type: "scatter", mode: "markers", name: t("מדידות", "Readings"), x: withKp.map((r) => r.t_utc), y: withKp.map((r) => r.kp),
                  text: withKp.map((r) => `${r.file_id ?? ""} ${dms(r.D_dd)}`), marker: { size: 9, color: withKp.map((r) => kpColor(r.kp)), line: { width: 1, color: "#212529" } },
                  hovertemplate: "%{x|%d/%m/%Y %H:%M} UTC<br>Kp %{y:.2f}<br>%{text}<extra></extra>" },
              ] as Data[]}
              layout={kpLayout(4, 6, { height: 320 })} config={{ displaylogo: false, responsive: true }} style={{ width: "100%" }} />
            <Group justify="flex-end"><ExportBar filename={`kp_${year}`} plot={ref} sheets={[{ name: "Kp 3h", rows: kq.data!.kp as never }, { name: "Readings with Kp", rows: d.rows as never }]} /></Group>
          </>
        )}
      </Paper>
      <Paper withBorder p="md" radius="md">
        <Text fw={600} mb="xs">{t("קריאות שנמדדו בפעילות מגנטית (Kp ≥ 4)", "Readings taken during magnetic activity (Kp ≥ 4)")}</Text>
        {!flagged.length ? <Text c="dimmed" size="sm">{t("אין בשנה הזו.", "None this year.")}</Text> : (
          <ScrollArea h={Math.min(420, 60 + flagged.length * 44)}>
            <Table striped verticalSpacing={4} miw={820}>
              <Table.Thead><Table.Tr>
                <Table.Th>{t("תאריך ושעה", "Date & time")}</Table.Th><Table.Th>{t("קובץ", "File")}</Table.Th><Table.Th>D</Table.Th>
                <Table.Th>Kp</Table.Th><Table.Th>{t("סולם", "Scale")}</Table.Th><Table.Th>{t("בממוצע", "In mean")}</Table.Th><Table.Th>{t("החלטה", "Decision")}</Table.Th>
              </Table.Tr></Table.Thead>
              <Table.Tbody>
                {flagged.map((r) => (
                  <Table.Tr key={r.obs_id}>
                    <Table.Td>{dateHe(r.datetime)} <Text span size="xs" c="dimmed" className="ltr">{r.datetime.slice(11, 16)}</Text></Table.Td>
                    <Table.Td className="ltr">{r.file_id ?? ""}</Table.Td>
                    <Table.Td className="ltr">{dms(r.D_dd)}</Table.Td>
                    <Table.Td><Tooltip label={r.kp_source === "day max" ? t("אין שעה בקריאה: מקסימום היום", "No time on the reading: day maximum") : t("מרווח 3 שעות UTC", "3-hour UTC interval")}>
                      <Badge color={r.storm === "severe" ? "red" : "yellow"} className="ltr">{r.kp?.toFixed(2)}</Badge></Tooltip></Table.Td>
                    <Table.Td>{r.noaa_scale ?? ""}</Table.Td>
                    <Table.Td><Tooltip label={(lang === "he" ? r.flag_reason : r.flag_reason_en) || t("תקין", "OK")}><Badge color={r.use ? "teal" : "red"} variant="light">{r.use ? t("כן", "Yes") : t("לא", "No")}</Badge></Tooltip></Table.Td>
                    <Table.Td><UseSwitch obsId={r.obs_id} value={r.use_override} reason={`Kp=${r.kp?.toFixed(1)}`} /></Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </ScrollArea>
        )}
      </Paper>
    </Stack>
  );
}

export default function SpaceWeather() {
  const { t } = useLang();
  const qcl = useQueryClient();
  const st = useQuery({ queryKey: ["sw-status"], queryFn: spaceWeather.status });
  const sync = useMutation({ mutationFn: spaceWeather.sync, onSuccess: () => qcl.invalidateQueries() });
  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={3}>{t("מזג אוויר חללי ומדד סערות (Kp / ap)", "Space weather and storm index (Kp / ap)")}</Title>
          <Text c="dimmed" size="sm">
            {t("Kp מ-GFZ Potsdam (סופי + עכשווי) ותחזית NOAA SWPC. לכל קריאה מוצמד ה-Kp של מרווח 3 השעות (UTC) שבו נמדדה. Kp ≥ 4 מסומן, Kp ≥ 6 מוצע לפסילה; סינון אוטומטי בהגדרות הסינון (סמל המחוונים למעלה).",
              "Kp from GFZ Potsdam (definitive + nowcast) and the NOAA SWPC forecast. Each reading gets the Kp of its 3-hour UTC interval. Kp ≥ 4 is flagged, Kp ≥ 6 is suggested for exclusion; automatic filtering in the filter settings (sliders icon at the top).")}
          </Text>
        </div>
        <Group gap="xs">
          {st.data && <Text size="xs" c="dimmed">{st.data.n ? t(`${st.data.n.toLocaleString()} ערכי Kp, עד ${st.data.last?.slice(0, 16)} UTC`, `${st.data.n.toLocaleString()} Kp values, up to ${st.data.last?.slice(0, 16)} UTC`) : t("אין עדיין ערכי Kp במסד", "No Kp values in the DB yet")}</Text>}
          <Button size="xs" leftSection={<IconRefresh size={14} />} loading={sync.isPending} onClick={() => sync.mutate()} disabled={st.data && !st.data.internet}>
            {t("סנכרון עכשיו", "Sync now")}
          </Button>
        </Group>
      </Group>
      {st.data && !st.data.internet && <Alert color="gray">{t("הגישה לאינטרנט כבויה ב-config.ini ([internet] enabled = no).", "Internet access is off in config.ini ([internet] enabled = no).")}</Alert>}
      {sync.error && <ErrorBox error={sync.error} hint={false} />}
      {sync.data && (
        <Alert color={sync.data.errors.length ? "orange" : "teal"} withCloseButton onClose={() => sync.reset()}>
          {t(`נשמרו ${sync.data.kp_values} ערכי Kp ו-${sync.data.forecast_values} ערכי תחזית.`, `Saved ${sync.data.kp_values} Kp values and ${sync.data.forecast_values} forecast values.`)}
          {sync.data.errors.map((e) => <div key={e} className="ltr">{e}</div>)}
        </Alert>
      )}
      <ForecastPanel />
      <ReadingsPanel />
    </Stack>
  );
}

/** Compact 3-day storm outlook for the Overview page. */
export function StormStrip() {
  const { t, lang } = useLang();
  const q = useQuery({ queryKey: ["sw-forecast"], queryFn: spaceWeather.forecast, refetchInterval: 30 * 60_000 });
  if (!q.data?.upcoming.length) return null;
  return (
    <Paper withBorder radius="md" p="sm">
      <Group gap="md" wrap="wrap">
        <Text size="sm" fw={600} component={Link} to="/space-weather" c="blue">{t("תחזית סערות (Kp):", "Storm outlook (Kp):")}</Text>
        {q.data.upcoming.slice(0, 4).map((d) => (
          <Group key={d.date} gap={6}>
            <Text size="sm">{dateHe(d.date).slice(0, 5)}</Text>
            <Badge color={ADVICE[d.advice].color} variant="light">
              <span className="ltr">Kp {d.kp_max.toFixed(1)}{d.noaa_scale ? ` ${d.noaa_scale}` : ""}</span> · {lang === "he" ? ADVICE[d.advice].he : ADVICE[d.advice].en}
            </Badge>
          </Group>
        ))}
      </Group>
    </Paper>
  );
}
