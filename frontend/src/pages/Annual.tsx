import { Alert, Badge, Button, Grid, Group, Paper, ScrollArea, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { IconCheck, IconFileSpreadsheet } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef, useState } from "react";
import { annualApi } from "../api/client";
import { arcmin, dateHe, deg, dms } from "../api/format";
import { useQC } from "../api/qc";
import ExportBar from "../components/ExportBar";
import Plot from "../components/Plot";
import StatCard from "../components/StatCard";
import { ErrorBox, Loading } from "../components/States";
import { useLang } from "../i18n";
import { ReadingsTable } from "./field/Observations";

function YearPanel({ year }: { year: number }) {
  const { t, lang } = useLang();
  const { qc } = useQC();
  const qcl = useQueryClient();
  const q = useQuery({ queryKey: ["year", year, qc], queryFn: () => annualApi.year(year, qc) });
  const [by, setBy] = useState("");
  const [note, setNote] = useState("");
  const pub = useMutation({ mutationFn: () => annualApi.publish(year, qc, by, note), onSuccess: () => qcl.invalidateQueries() });
  const plotRef = useRef<HTMLElement | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const y = q.data!;
  const s = y.stats;
  const used = y.readings.filter((r) => r.use), rej = y.readings.filter((r) => !r.use);
  const traces: Data[] = [
    { type: "scatter", mode: "markers", name: t("קריאות", "Readings"), x: used.map((r) => r.datetime), y: used.map((r) => r.D_dd), marker: { size: 6, color: "#adb5bd" } },
    { type: "scatter", mode: "markers", name: t("נפסלו", "Rejected"), x: rej.map((r) => r.datetime), y: rej.map((r) => r.D_dd), marker: { size: 9, color: "#e03131", symbol: "x" },
      text: rej.map((r) => (lang === "he" ? r.flag_reason : r.flag_reason_en)), hovertemplate: "%{x|%d/%m}<br>%{y:.4f}°<br>%{text}<extra></extra>" },
    { type: "scatter", mode: "lines+markers", name: t("ממוצע יומי", "Daily mean"), x: y.daily.map((d) => d.date), y: y.daily.map((d) => d.D_dd), line: { color: "#1c7ed6" } },
    { type: "scatter", mode: "lines", name: t("ממוצע שנתי", "Annual mean"), x: [`${year}-01-01`, `${year}-12-31`], y: [s.D_mean, s.D_mean], line: { color: "#2b8a3e", width: 3 } },
  ];
  return (
    <Stack>
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
        <StatCard label={t(`ממוצע ${year}`, `Mean ${year}`)} value={dms(s.D_mean)} sub={`${deg(s.D_mean)} · ${t("לפרסום", "to publish")}: \u2066${s.D_dm}\u2069`} />
        <StatCard label={t("שינוי מהשנה הקודמת", "Change from previous year")} value={arcmin(s.rate_prev_arcmin)}
          sub={`${t("שיפוע תוך־שנתי", "In-year slope")} ${arcmin(s.rate_fit_arcmin)} · ${t("3 שנים", "3 years")} ${arcmin(s.rate_3y_arcmin)}`} />
        <StatCard label={t("ימי מדידה / קריאות", "Days / readings")} value={`${s.n_days} / ${s.n_readings}`}
          sub={`${t("ס\"ת", "std")} ${s.D_std === null ? "—" : arcmin(s.D_std * 60, 1)} · ${t("שגיאת ממוצע", "SEM")} ${s.sem_arcmin === null ? "—" : arcmin(s.sem_arcmin, 2)}`} />
        <StatCard label={t("מגמה + עונתיות (3 שנים)", "Trend + seasonal (3 years)")} value={y.trend ? arcmin(y.trend.rate_end_arcmin) : "—"}
          sub={y.trend ? t(`משרעת עונתית ${y.trend.seasonal_amp_arcmin.toFixed(1)}' · RMS ${y.trend.rms_arcmin.toFixed(1)}'`, `Seasonal amplitude ${y.trend.seasonal_amp_arcmin.toFixed(1)}' · RMS ${y.trend.rms_arcmin.toFixed(1)}'`) : ""} />
      </SimpleGrid>
      <Grid>
        <Grid.Col span={{ base: 12, lg: 8 }}>
          <Paper withBorder radius="md" p="xs">
            <Plot data={traces} onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
              layout={{ autosize: true, height: 380, margin: { l: 60, r: 20, t: 30, b: 40 }, yaxis: { title: { text: "D (°)" }, tickformat: ".3f" }, legend: { orientation: "h", y: 1.12 } }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
          </Paper>
          <Group justify="flex-end" mt="xs">
            <ExportBar filename={`AVG${year}`} plot={plotRef} sheets={[
              { name: `AVG${year}`, rows: y.readings.map((r) => ({ FILE: r.file_id, DATE: r.date, "JULIAN DAY": r.julian_day, D: r.D_d, M: r.D_m, S: r.D_s, DD: r.D_dd, Observer: r.observer, Notes: r.note, Used: r.use, "QC reason": r.flag_reason_en })) },
              { name: "Daily", rows: y.daily },
            ]} />
          </Group>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 4 }}>
          <Stack>
            <Paper withBorder radius="md" p="md">
              <Title order={6} mb="xs">{t("מודלים באמצע השנה", "Models at mid-year")}</Title>
              <Table>
                <Table.Thead><Table.Tr><Table.Th>{t("מודל", "Model")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("מודל − נמדד", "Model − measured")}</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>{y.models.map((m) => <Table.Tr key={m.model}><Table.Td>{m.model}</Table.Td><Table.Td className="ltr">{m.D.toFixed(4)}°</Table.Td><Table.Td className="ltr">{arcmin(m.delta_arcmin, 1)}</Table.Td></Table.Tr>)}</Table.Tbody>
              </Table>
            </Paper>
            <Paper withBorder radius="md" p="md">
              <Title order={6} mb="xs">{t("פרסום הערך השנתי", "Publish the annual value")}</Title>
              {y.published?.published ? (
                <Alert color="teal" icon={<IconCheck />} py="xs">
                  {t("פורסם", "Published")} {y.published.published_on ? dateHe(y.published.published_on) : ""} · {y.published.approved_by} · <span className="ltr">{y.published.D_mean.toFixed(4)}°</span>
                  {Math.abs(y.published.D_mean - s.D_mean) > 1e-6 && <Text size="xs" c="orange">{t("הערך הנוכחי שונה מהערך שפורסם (שונו נתונים או סינון).", "The current value differs from the published one (data or filter changed).")}</Text>}
                </Alert>
              ) : <Text size="sm" c="dimmed">{t("הערך עדיין לא פורסם. פרסום שומר את הממוצע והקצב הנוכחיים במסד.", "Not published yet. Publishing stores the current mean and rate in the DB.")}</Text>}
              <Group mt="xs" align="flex-end" grow>
                <TextInput size="xs" label={t("מאשר", "Approved by")} value={by} onChange={(e) => setBy(e.currentTarget.value)} />
                <TextInput size="xs" label={t("הערה", "Note")} value={note} onChange={(e) => setNote(e.currentTarget.value)} />
              </Group>
              {pub.error && <ErrorBox error={pub.error} hint={false} />}
              <Button size="xs" mt="xs" disabled={!by} loading={pub.isPending} onClick={() => pub.mutate()}>
                {y.published?.published ? t("פרסם מחדש", "Publish again") : t("פרסם", "Publish")}
              </Button>
            </Paper>
          </Stack>
        </Grid.Col>
      </Grid>
      <ReadingsTable fixedYear={year} height={420} />
    </Stack>
  );
}

export default function Annual() {
  const { t } = useLang();
  const { qc } = useQC();
  const q = useQuery({ queryKey: ["annual", qc], queryFn: () => annualApi.product(qc) });
  const [year, setYear] = useState<string | null>(null);
  const plotRef = useRef<HTMLElement | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const p = q.data!;
  const years = p.annual.map((a) => String(a.year)).reverse();
  const sel = year ?? years[0];
  const h = p.with_history;
  const hist = h.filter((x) => x.source === "history"), meas = h.filter((x) => x.source === "measured");
  return (
    <Stack>
      <Group justify="space-between">
        <div>
          <Title order={3}>{t("מוצר שנתי ובקרת איכות", "Annual product and quality control")}</Title>
          <Text c="dimmed" size="sm">{t("ממוצע שנתי = ממוצע הממוצעים היומיים אחרי סינון. קצב = הפרש ממוצעים שנתיים עוקבים. הסינון נקבע בכפתור ההגדרות למעלה.",
            "Annual mean = mean of daily means after filtering. Rate = difference of consecutive annual means. The filter is set with the settings button at the top.")}</Text>
        </div>
        <Button component="a" href={annualApi.measUrl(qc)} variant="light" leftSection={<IconFileSpreadsheet size={16} />}>
          {t("ייצוא קובץ MEAS מעודכן", "Export updated MEAS file")}
        </Button>
      </Group>
      <Grid>
        <Grid.Col span={{ base: 12, lg: 7 }}>
          <Paper withBorder radius="md" p="xs">
            <Plot onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
              data={[
                { type: "scatter", mode: "lines+markers", name: t("מצפה BGY 1984–2019", "BGY observatory 1984–2019"), x: hist.map((x) => x.year), y: hist.map((x) => x.D_mean), line: { color: "#868e96" } },
                { type: "scatter", mode: "lines+markers", name: t("סוכה (מחושב)", "Hut (computed)"), x: meas.map((x) => x.year), y: meas.map((x) => x.D_mean), line: { color: "#e8590c", width: 3 } },
                { type: "bar", name: t("שינוי שנתי (')", "Annual change (')"), x: h.map((x) => x.year), y: h.map((x) => x.rate_prev_arcmin), yaxis: "y2", opacity: 0.35, marker: { color: "#1c7ed6" } },
              ]}
              layout={{ autosize: true, height: 360, margin: { l: 60, r: 60, t: 30, b: 40 }, legend: { orientation: "h", y: 1.15 },
                yaxis: { title: { text: "D (°)" } }, yaxis2: { title: { text: t("דקות קשת לשנה", "arcmin / year") }, overlaying: "y", side: "right", showgrid: false } }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
          </Paper>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 5 }}>
          <Paper withBorder radius="md" p="xs">
            <ScrollArea h={360}>
              <Table striped highlightOnHover stickyHeader>
                <Table.Thead>
                  <Table.Tr><Table.Th>{t("שנה", "Year")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("שינוי", "Change")}</Table.Th><Table.Th>{t("ימים", "Days")}</Table.Th><Table.Th /></Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {[...p.annual].reverse().map((a) => (
                    <Table.Tr key={a.year} onClick={() => setYear(String(a.year))} style={{ cursor: "pointer" }} bg={String(a.year) === sel ? "var(--mantine-color-blue-light)" : undefined}>
                      <Table.Td>{a.year}</Table.Td>
                      <Table.Td className="ltr">{dms(a.D_mean)}<Text size="xs" c="dimmed">{a.D_mean.toFixed(4)}°</Text></Table.Td>
                      <Table.Td className="ltr">{arcmin(a.rate_prev_arcmin)}</Table.Td>
                      <Table.Td>{a.n_days}{!a.coverage_ok && <Badge ml={4} size="xs" color="orange">{t("מעט", "few")}</Badge>}</Table.Td>
                      <Table.Td>{p.published[String(a.year)]?.published && <Badge size="xs" color="teal">{t("פורסם", "published")}</Badge>}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          </Paper>
          <Group justify="flex-end" mt="xs">
            <ExportBar filename="annual_product" plot={plotRef} sheets={[{ name: "Annual product", rows: p.annual as unknown as Record<string, unknown>[] }, { name: "With history", rows: p.with_history }]} />
          </Group>
        </Grid.Col>
      </Grid>
      <Group>
        <Title order={4}>{t("שנה", "Year")}</Title>
        <Select w={110} data={years} value={sel} onChange={setYear} allowDeselect={false} />
      </Group>
      {sel && <YearPanel year={Number(sel)} />}
    </Stack>
  );
}
