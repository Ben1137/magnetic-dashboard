import { Alert, Group, Paper, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { IconInfoCircle } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { api } from "../api/client";
import { arcmin, dateHe, deg, dms } from "../api/format";
import { useQC } from "../api/qc";
import { useLang } from "../i18n";
import Plot from "../components/Plot";
import StatCard from "../components/StatCard";
import { ErrorBox, Loading } from "../components/States";
import { StormStrip } from "./SpaceWeather";

// decimal year -> ISO date for a shared date axis
const fromDecimalYear = (t: number) => {
  const y = Math.floor(t);
  const start = Date.UTC(y, 0, 1);
  const end = Date.UTC(y + 1, 0, 1);
  return new Date(start + (t - y) * (end - start)).toISOString();
};

const MODEL_COLORS: Record<string, string> = { WMMHR: "#e8590c", IGRF: "#7048e8" };

export default function Overview() {
  const { qc } = useQC();
  const { t } = useLang();
  const q = useQuery({ queryKey: ["overview", qc], queryFn: () => api.overview(qc) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const o = q.data!;
  if (o.empty) return <Alert icon={<IconInfoCircle />} title={t("אין עדיין נתונים", "No data yet")}>{t("טענו את MEAS למסד הנתונים (load_to_postgres.py) או סנכרנו קבצי שטח.", "Load MEAS into the database (load_to_postgres.py) or sync field files.")}</Alert>;
  const k = o.kpi;

  const used = o.readings.filter((r) => r.use);
  const rejected = o.readings.filter((r) => !r.use);
  const traces: Data[] = [
    { type: "scatter", mode: "markers", name: t("קריאות", "Readings"), x: used.map((r) => r.datetime), y: used.map((r) => r.D_dd),
      marker: { size: 5, color: "#adb5bd" }, hovertemplate: "%{x|%d/%m/%Y %H:%M}<br>%{y:.4f}°<extra></extra>" },
    { type: "scatter", mode: "markers", name: t("נפסלו", "Rejected"), x: rejected.map((r) => r.datetime), y: rejected.map((r) => r.D_dd),
      text: rejected.map((r) => r.flag_reason), marker: { size: 8, color: "#e03131", symbol: "x" },
      hovertemplate: "%{x|%d/%m/%Y}<br>%{y:.4f}°<br>%{text}<extra></extra>" },
    { type: "scatter", mode: "lines+markers", name: t("ממוצע יומי", "Daily mean"), x: o.daily.map((d) => d.date), y: o.daily.map((d) => d.D_dd),
      line: { color: "#1c7ed6", width: 1.5 }, marker: { size: 5 }, hovertemplate: "%{x|%d/%m/%Y}<br>%{y:.4f}°<extra></extra>" },
    { type: "scatter", mode: "lines", name: t("ממוצע שנתי", "Annual mean"), line: { color: "#2b8a3e", width: 3, shape: "hv" },
      x: o.annual.flatMap((a) => [`${a.year}-01-01`, `${a.year}-12-31`, null]) as (string | null)[],
      y: o.annual.flatMap((a) => [a.D_mean, a.D_mean, null]) as (number | null)[], hovertemplate: `%{y:.4f}°<extra>${t("ממוצע שנתי", "Annual mean")}</extra>` },
    ...Object.entries(o.models).map(([m, pts]): Data => ({
      type: "scatter", mode: "lines", name: t(`מודל ${m}`, `${m} model`), visible: "legendonly", x: pts.map((p) => fromDecimalYear(p.t)), y: pts.map((p) => p.D),
      line: { color: MODEL_COLORS[m], dash: "dash" }, hovertemplate: `%{x|%m/%Y}<br>%{y:.4f}°<extra>${m}</extra>`,
    })),
  ];

  const rateWarn = k.rate_arcmin !== null && Math.abs(k.rate_arcmin) > (o.tolerances.ANNUAL_CHANGE_MAX ?? 99) * 60;

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={3}>{t("סקירה · בר גיורא", "Overview · Bar Giora")} ({o.station.code})</Title>
        <Text c="dimmed" size="sm">{t("מדידה אחרונה", "Last measurement")}: {dateHe(k.last_date)}</Text>
      </Group>

      <SimpleGrid cols={{ base: 1, xs: 2, lg: 5 }}>
        <StatCard label={t(`ממוצע שנתי ${k.year}`, `Annual mean ${k.year}`)} value={dms(k.D_mean)} sub={`${deg(k.D_mean)} · ${k.n_days} ${t("ימי מדידה", "measurement days")}`} />
        <StatCard label={t(`קצב שינוי ${k.prev_year}→${k.year}`, `Rate ${k.prev_year}→${k.year}`)} value={arcmin(k.rate_arcmin)} color={rateWarn ? "red" : undefined}
          sub={t(`שנה קודמת: ${arcmin(k.prev_rate_arcmin)} לשנה`, `Previous year: ${arcmin(k.prev_rate_arcmin)} per year`)} />
        <StatCard label={t("ממוצע יומי אחרון", "Last daily mean")} value={dms(k.last_daily_D)} sub={`${dateHe(k.last_date)} · ${arcmin((k.last_daily_D - k.D_mean) * 60)} ${t("מהממוצע השנתי", "from the annual mean")}`} />
        <StatCard label={t(`מודל ${k.model_today.model} היום`, `${k.model_today.model} model today`)} value={dms(k.model_today.D)}
          sub={t(`${arcmin(k.model_today.delta_arcmin, 1)} מעל הנמדד · אי־ודאות ±${(k.model_today.uD * 60).toFixed(0)}'`, `${arcmin(k.model_today.delta_arcmin, 1)} above measured · uncertainty ±${(k.model_today.uD * 60).toFixed(0)}'`)} />
        <StatCard label={t("קריאות שנפסלו", "Rejected readings")} value={`${k.n_rejected} / ${k.n_readings}`} color={k.n_rejected ? "orange" : undefined}
          sub={`${t("שיטה", "Method")}: ${qc.method === "none" ? t("ללא סינון", "no filter") : qc.method === "mad" ? `MAD k=${qc.k}` : t("מגמה", "trend")}`} />
      </SimpleGrid>

      <StormStrip />

      <Paper withBorder radius="md" p="xs">
        <Plot
          data={traces}
          layout={{
            autosize: true, height: 460, margin: { l: 60, r: 20, t: 30, b: 40 },
            yaxis: { title: { text: t("D (מעלות)", "D (degrees)") }, tickformat: ".3f" },
            xaxis: { rangeslider: { thickness: 0.06 } },
            legend: { orientation: "h", y: 1.08, x: 1, xanchor: "right" },
            hovermode: "closest", font: { family: "inherit" },
          }}
          config={{ responsive: true, displaylogo: false, toImageButtonOptions: { filename: "declination_bgy", scale: 2 } }}
          style={{ width: "100%" }}
          useResizeHandler
        />
        <Text size="xs" c="dimmed" px="sm">{t("לחיצה על שם סדרה במקרא מציגה/מסתירה אותה. המודלים מוסתרים כברירת מחדל כי הם גבוהים מהנמדד בכ-17'.", "Click a series in the legend to show/hide it. Models are hidden by default because they are about 17' above the measurements.")}</Text>
      </Paper>

      <Paper withBorder radius="md" p="md">
        <Title order={5} mb="xs">{t("ממוצעים שנתיים", "Annual means")}</Title>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr><Table.Th>{t("שנה", "Year")}</Table.Th><Table.Th>{t("ממוצע (מעלות)", "Mean (degrees)")}</Table.Th><Table.Th>{t("מעלות־דקות־שניות", "Deg-min-sec")}</Table.Th><Table.Th>{t("שינוי משנה קודמת", "Change from previous year")}</Table.Th><Table.Th>{t("ימי מדידה", "Days")}</Table.Th></Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {[...o.annual].reverse().map((a) => (
              <Table.Tr key={a.year}>
                <Table.Td>{a.year}</Table.Td>
                <Table.Td className="ltr">{a.D_mean.toFixed(4)}</Table.Td>
                <Table.Td className="ltr">{dms(a.D_mean)}</Table.Td>
                <Table.Td className="ltr">{arcmin(a.rate_prev_arcmin)}</Table.Td>
                <Table.Td>{a.n_days}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Paper>

      {o.issues.length > 0 && (
        <Alert color="yellow" title={t("הערות טעינה", "Load notes")}>
          <ul style={{ margin: 0 }}>{o.issues.map((i) => <li key={i}>{i}</li>)}</ul>
        </Alert>
      )}
    </Stack>
  );
}
