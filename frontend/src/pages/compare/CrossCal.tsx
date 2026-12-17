import { Alert, Badge, Button, Group, NumberInput, Paper, Select, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef, useState } from "react";
import { crossCalApi } from "../../api/client";
import { arcmin } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import StatCard from "../../components/StatCard";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

const COLORS = ["#1c7ed6", "#e8590c", "#2b8a3e", "#7048e8", "#c2255c", "#0c8599", "#5c940d", "#868e96"];

function Transfer() {
  const { t } = useLang();
  const { qc } = useQC();
  const [ref, setRef] = useState("BGY hut");
  const q = useQuery({ queryKey: ["crosscal-transfer", ref, qc], queryFn: () => crossCalApi.transfer(ref, qc) });
  const plot = useRef<HTMLElement | null>(null);
  const r = q.data;
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} hint={false} />;
  if (!r) return null;
  const names = Object.keys(r.series);
  const color = (n: string) => COLORS[names.indexOf(n) % COLORS.length];
  const traces: Data[] = names.flatMap((n): Data[] => {
    const m = r.merged.filter((x) => x.series === n);
    return [
      { type: "scatter", mode: "markers", name: `${n} (${t("גולמי", "raw")})`, x: r.series[n].map((x) => x.epoch), y: r.series[n].map((x) => x.D), marker: { size: 5, color: color(n), opacity: 0.35 }, legendgroup: n, showlegend: false },
      { type: "scatter", mode: "lines+markers", name: n, x: m.map((x) => x.epoch), y: m.map((x) => x.D_at_reference), marker: { size: 6, color: color(n) }, line: { color: color(n), width: 1.5 }, legendgroup: n },
    ];
  });
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        {t("לכל זוג מצפים מחושב ההפרש החציוני בשנים המשותפות (חציון, כך ששנה חריגה אחת לא מזיזה את ההעברה), הפיזור, והסחיפה של ההפרש. כל סדרה מועברת למצפה הייחוס בשרשרת עם אי-הוודאות הקטנה ביותר, ונוצרת סדרה רציפה אחת. נקודות שקופות: הערך הגולמי.",
          "For every pair of observatories: the median difference over common years (median, so one odd year does not move the transfer), its scatter and the drift of the difference. Each series is carried to the reference through the chain with the smallest uncertainty, giving one continuous series. Faint points: raw values.")}
      </Text>
      <Group align="flex-end">
        <Select w={220} label={t("מצפה ייחוס", "Reference")} data={names} value={r.reference} onChange={(v) => v && setRef(v)} allowDeselect={false} />
        {r.unlinked.length > 0 && <Alert color="yellow" py={6}>{t("אין שנים משותפות עם: ", "No common years with: ")}{r.unlinked.join(", ")}</Alert>}
      </Group>
      <Paper withBorder radius="md" p="xs">
        <Title order={6} px="xs">{t(`סדרה משולבת, מועברת אל ${r.reference}`, `Merged series, carried to ${r.reference}`)}</Title>
        <Plot onInitialized={(_, el) => (plot.current = el)} onUpdate={(_, el) => (plot.current = el)} data={traces}
          layout={{ height: 420, margin: { l: 60, r: 10, t: 10, b: 40 }, xaxis: { title: { text: t("שנה", "Year") } }, yaxis: { title: { text: "D (°)" }, tickformat: ".3f" }, legend: { orientation: "h", y: -0.15 } }}
          config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
      </Paper>
      <SimpleGrid cols={{ base: 1, lg: 2 }}>
        <Paper withBorder radius="md" p="md">
          <Title order={6} mb="xs">{t("פונקציות מעבר (ב פחות א)", "Transfer functions (b minus a)")}</Title>
          <Table striped verticalSpacing={4} fz="sm">
            <Table.Thead><Table.Tr><Table.Th>{t("א", "a")}</Table.Th><Table.Th>{t("ב", "b")}</Table.Th><Table.Th>n</Table.Th><Table.Th>{t("הפרש", "Offset")}</Table.Th>
              <Table.Th>±</Table.Th><Table.Th>{t("פיזור", "Scatter")}</Table.Th><Table.Th>{t("סחיפה/שנה", "Drift/yr")}</Table.Th><Table.Th>{t("שנים חריגות", "Odd years")}</Table.Th></Table.Tr></Table.Thead>
            <Table.Tbody>
              {r.pairs.map((p) => (
                <Table.Tr key={p.a + p.b}>
                  <Table.Td>{p.a}</Table.Td><Table.Td>{p.b}</Table.Td><Table.Td>{p.n}</Table.Td>
                  <Table.Td className="ltr"><b>{arcmin(p.offset_arcmin)}</b></Table.Td><Table.Td className="ltr">{p.sem_arcmin.toFixed(2)}'</Table.Td>
                  <Table.Td className="ltr">{p.robust_std_arcmin.toFixed(2)}'</Table.Td><Table.Td className="ltr">{p.drift_arcmin_yr == null ? "—" : arcmin(p.drift_arcmin_yr, 3)}</Table.Td>
                  <Table.Td className="ltr">{p.outlier_epochs.join(", ") || "—"}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed" mt="xs">{t("± היא שגיאת התקן של ההפרש; פיזור = סטיית תקן חסינה (MAD).", "± is the standard error of the offset; scatter = robust standard deviation (MAD).")}</Text>
        </Paper>
        <Paper withBorder radius="md" p="md">
          <Title order={6} mb="xs">{t("הזזה לכל סדרה", "Shift per series")}</Title>
          <Table striped verticalSpacing={4} fz="sm">
            <Table.Thead><Table.Tr><Table.Th>{t("סדרה", "Series")}</Table.Th><Table.Th>{t("להוסיף", "Add")}</Table.Th><Table.Th>±</Table.Th><Table.Th>{t("דרך", "Path")}</Table.Th></Table.Tr></Table.Thead>
            <Table.Tbody>
              {Object.entries(r.shifts).map(([n, s]) => (
                <Table.Tr key={n}><Table.Td><Badge color={color(n)} variant="light">{n}</Badge></Table.Td><Table.Td className="ltr">{arcmin(s.shift_arcmin)}</Table.Td>
                  <Table.Td className="ltr">{s.sigma_arcmin.toFixed(2)}'</Table.Td><Table.Td className="ltr" fz="xs">{s.path.join(" → ")}</Table.Td></Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Text size="xs" c="dimmed" mt="xs">{t("אמציה, אילת וחרמון נקראים מגיליון ההיסטוריה ב-MEAS. אם אמציה חסר, יש לייבא מחדש את MEAS (מערכת ← ייבוא).", "Amatzia, Eilat and Hermon are read from the history sheet in MEAS. If Amatzia is missing, re-import MEAS (System → Import).")}</Text>
        </Paper>
      </SimpleGrid>
      <Group justify="flex-end">
        <ExportBar filename="transfer_observatories" plot={plot} sheets={[{ name: "Pairs", rows: r.pairs.map((p) => ({ ...p, outlier_epochs: p.outlier_epochs.join(", ") })) },
          { name: "Merged", rows: r.merged }, { name: "Shifts", rows: Object.entries(r.shifts).map(([n, s]) => ({ series: n, shift_arcmin: s.shift_arcmin, sigma_arcmin: s.sigma_arcmin, path: s.path.join(" > ") })) }]} />
      </Group>
    </Stack>
  );
}

function Reference() {
  const { t } = useLang();
  const { qc } = useQC();
  const qcl = useQueryClient();
  const obs = useQuery({ queryKey: ["crosscal-obs"], queryFn: crossCalApi.observatories });
  const [code, setCode] = useState<string | null>(null);
  const [fromYear, setFromYear] = useState(2020);
  const [k, setK] = useState<number | undefined>(undefined);
  const c = code ?? obs.data?.default ?? "IZN";
  const red = useQuery({ queryKey: ["crosscal-reduce", c, fromYear, k, qc], queryFn: () => crossCalApi.reduce(c, fromYear, k, qc) });
  const sync = useMutation({ mutationFn: () => crossCalApi.sync(c, fromYear, qc), onSuccess: () => qcl.invalidateQueries({ queryKey: ["crosscal-reduce"] }).then(() => qcl.invalidateQueries({ queryKey: ["crosscal-obs"] })) });
  const sq = useMutation({ mutationFn: () => crossCalApi.sqCurve(c), onSuccess: () => qcl.invalidateQueries({ queryKey: ["sq-curves"] }) });
  const plot = useRef<HTMLElement | null>(null);
  const r = red.data;
  const rows = (r?.rows ?? []).filter((x) => x.dD_ref_arcmin != null);
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        {t("כל קריאה עם שעה מתוקנת בשינוי של D במצפה INTERMAGNET באותה דקה, ביחס לבסיס הלילה שלו (00:00–03:00 שעון שמש בבר גיורא): D_מתוקן = D − k·ΔD_ייחוס. כך ההפרעות היומיות והמגנטיות מוסרות, ונשאר הערך של שעת הלילה. אותם נתונים משמשים לבניית עקומת Sq חודשית מימים שקטים (Kp ≤ 2) למודל ה-Sq.",
          "Each timed reading is corrected by the change of D at the INTERMAGNET observatory in the same minute, relative to its night base (00:00–03:00 solar time at Bar Giora): D_reduced = D − k·ΔD_ref. Daily and magnetic disturbances are removed and the night-time value remains. The same data builds a monthly Sq curve from quiet days (Kp ≤ 2) for the Sq model.")}
      </Text>
      {obs.data && !obs.data.internet && <Alert color="gray">{t("גישה לאינטרנט כבויה בהגדרות ([internet] enabled), לכן אין הורדה. אפשר לעבוד עם נתונים שכבר במסד.", "Internet access is off in the settings ([internet] enabled), so nothing is downloaded. Data already in the DB can be used.")}</Alert>}
      <Group align="flex-end" wrap="wrap">
        <Select w={260} label={t("מצפה ייחוס INTERMAGNET", "INTERMAGNET reference")} allowDeselect={false} value={c} onChange={(v) => v && setCode(v)}
          data={(obs.data?.list ?? []).map((o) => ({ value: o.code, label: `${o.code} · ${o.name}${o.days_ok ? ` (${o.days_ok} ${t("ימים", "days")})` : ""}` }))} />
        <NumberInput w={110} label={t("משנה", "From year")} min={1990} max={2100} value={fromYear} onChange={(v) => setFromYear(Number(v) || 2020)} />
        <NumberInput w={130} label={t("מקדם k", "Factor k")} placeholder="1" min={0} max={3} step={0.05} decimalScale={2} value={k ?? ""} onChange={(v) => setK(v === "" ? undefined : Number(v))} />
        <Button onClick={() => sync.mutate()} loading={sync.isPending} disabled={!obs.data?.internet}>{t("הורד נתוני מצפה לימי המדידה", "Download observatory data for measuring days")}</Button>
        <Button variant="light" onClick={() => sq.mutate()} loading={sq.isPending} disabled={!obs.data?.internet}>{t("בנה עקומת Sq מימים שקטים", "Build Sq curve from quiet days")}</Button>
      </Group>
      {sync.data && <Alert color={sync.data.errors.length ? "yellow" : "green"}>{t(`הורדו ${sync.data.days_fetched} ימים (${sync.data.minutes.toLocaleString()} דקות). נותרו ${sync.data.days_left} ימים, לחצו שוב להמשך.`, `Downloaded ${sync.data.days_fetched} days (${sync.data.minutes.toLocaleString()} minutes). ${sync.data.days_left} days left, press again to continue.`)}{sync.data.errors.slice(0, 3).map((e) => <div key={e} className="ltr">{e}</div>)}</Alert>}
      {sync.error && <ErrorBox error={sync.error} hint={false} />}
      {sq.data && <Alert color="green">{t(`נשמרה עקומה "${sq.data.source}" (${sq.data.quiet_days} ימים שקטים, ${sq.data.months} חודשים). בחרו אותה בלשונית Sq.`, `Saved curve "${sq.data.source}" (${sq.data.quiet_days} quiet days, ${sq.data.months} months). Pick it in the Sq tab.`)}</Alert>}
      {sq.error && <ErrorBox error={sq.error} hint={false} />}
      {red.isLoading ? <Loading /> : red.error ? <ErrorBox error={red.error} hint={false} /> : r && (
        r.n === 0 ? (
          <Alert color="blue">{t(`אין עדיין נתוני ${c} לימי המדידה (${r.days_needed} ימים עם קריאות מתוזמנות). לחצו "הורד".`, `No ${c} data for the measuring days yet (${r.days_needed} days with timed readings). Press "Download".`)}</Alert>
        ) : (
          <>
            <SimpleGrid cols={{ base: 2, md: 5 }}>
              <StatCard label={t("קריאות עם ייחוס", "Readings with reference")} value={String(r.stats.n_with_ref ?? 0)} sub={t(`${r.days_with_ref} מתוך ${r.days_needed} ימים`, `${r.days_with_ref} of ${r.days_needed} days`)} />
              <StatCard label={t("RMS שארית לפני", "Residual RMS before")} value={r.stats.resid_rms_before == null ? "—" : `${r.stats.resid_rms_before.toFixed(2)}'`} sub={t("מול חציון 90 יום", "vs 90-day median")} />
              <StatCard label={t("RMS שארית אחרי", "Residual RMS after")} value={r.stats.resid_rms_after == null ? "—" : `${r.stats.resid_rms_after.toFixed(2)}'`} sub={`k = ${r.scale ?? 1}`} />
              <StatCard label={t("פיזור יומי לפני/אחרי", "Daily spread before/after")} value={`${(r.stats.daily_spread_mean_before ?? 0).toFixed(2)}' / ${(r.stats.daily_spread_mean_after ?? 0).toFixed(2)}'`} sub={t("ממוצע טווח הקריאות ביום", "mean range of a day's readings")} />
              <StatCard label={t("k משוערך", "Estimated k")} value={r.k_estimate.k == null ? "—" : r.k_estimate.k.toFixed(2)} sub={r.k_estimate.r == null ? "" : `r = ${r.k_estimate.r.toFixed(2)}`} />
            </SimpleGrid>
            <Paper withBorder radius="md" p="xs">
              <Plot onInitialized={(_, el) => (plot.current = el)} onUpdate={(_, el) => (plot.current = el)}
                data={[
                  { type: "scatter", mode: "markers", name: t("D נמדד", "Measured D"), x: rows.map((x) => x.datetime), y: rows.map((x) => x.D_dd), marker: { size: 5, color: "#adb5bd" } },
                  { type: "scatter", mode: "markers", name: t("D מתוקן לפי מצפה הייחוס", "D reduced by the reference"), x: rows.map((x) => x.datetime), y: rows.map((x) => x.D_reduced), marker: { size: 5, color: "#1c7ed6" } },
                ]}
                layout={{ height: 380, margin: { l: 60, r: 10, t: 10, b: 40 }, yaxis: { title: { text: "D (°)" }, tickformat: ".3f" }, legend: { orientation: "h", y: 1.1 } }}
                config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
            </Paper>
            <Text size="xs" c="dimmed">{t("k משוערך = שיפוע השארית מול ΔD של המצפה. ערך קרוב ל-1 מראה שההפרעה זהה בשני האתרים; את k עצמו קובעים בשדה, ברירת המחדל 1.", "Estimated k = slope of the residual vs the observatory ΔD. A value near 1 means the disturbance is the same at both sites; k itself is set in the field, default 1.")}</Text>
            <Group justify="flex-end"><ExportBar filename={`reduced_${c}`} plot={plot} sheets={[{ name: "Reduced readings", rows: r.rows }]} /></Group>
          </>
        )
      )}
    </Stack>
  );
}

export default function CrossCal() {
  const { t } = useLang();
  return (
    <Stack gap="xl">
      <div><Title order={4} mb="xs">{t("מעבר בין מצפים (בר גיורא, אמציה, אילת, חרמון)", "Transfer between observatories (Bar Giora, Amatzia, Eilat, Hermon)")}</Title><Transfer /></div>
      <div><Title order={4} mb="xs">{t("כיול צולב מול מצפה INTERMAGNET", "Cross-calibration against an INTERMAGNET observatory")}</Title><Reference /></div>
    </Stack>
  );
}
