import { Alert, Group, Paper, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { IconInfoCircle } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { api } from "../api/client";
import { arcmin, dateHe, deg, dms } from "../api/format";
import { useQC } from "../api/qc";
import Plot from "../components/Plot";
import StatCard from "../components/StatCard";
import { ErrorBox, Loading } from "../components/States";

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
  const q = useQuery({ queryKey: ["overview", qc], queryFn: () => api.overview(qc) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const o = q.data!;
  if (o.empty) return <Alert icon={<IconInfoCircle />} title="אין עדיין נתונים">טענו את MEAS למסד הנתונים (load_to_postgres.py) או סנכרנו קבצי שטח.</Alert>;
  const k = o.kpi;

  const used = o.readings.filter((r) => r.use);
  const rejected = o.readings.filter((r) => !r.use);
  const traces: Data[] = [
    { type: "scatter", mode: "markers", name: "קריאות", x: used.map((r) => r.datetime), y: used.map((r) => r.D_dd),
      marker: { size: 5, color: "#adb5bd" }, hovertemplate: "%{x|%d/%m/%Y %H:%M}<br>%{y:.4f}°<extra></extra>" },
    { type: "scatter", mode: "markers", name: "נפסלו", x: rejected.map((r) => r.datetime), y: rejected.map((r) => r.D_dd),
      text: rejected.map((r) => r.flag_reason), marker: { size: 8, color: "#e03131", symbol: "x" },
      hovertemplate: "%{x|%d/%m/%Y}<br>%{y:.4f}°<br>%{text}<extra></extra>" },
    { type: "scatter", mode: "lines+markers", name: "ממוצע יומי", x: o.daily.map((d) => d.date), y: o.daily.map((d) => d.D_dd),
      line: { color: "#1c7ed6", width: 1.5 }, marker: { size: 5 }, hovertemplate: "%{x|%d/%m/%Y}<br>%{y:.4f}°<extra></extra>" },
    { type: "scatter", mode: "lines", name: "ממוצע שנתי", line: { color: "#2b8a3e", width: 3, shape: "hv" },
      x: o.annual.flatMap((a) => [`${a.year}-01-01`, `${a.year}-12-31`, null]) as (string | null)[],
      y: o.annual.flatMap((a) => [a.D_mean, a.D_mean, null]) as (number | null)[], hovertemplate: "%{y:.4f}°<extra>ממוצע שנתי</extra>" },
    ...Object.entries(o.models).map(([m, pts]): Data => ({
      type: "scatter", mode: "lines", name: `מודל ${m}`, visible: "legendonly", x: pts.map((p) => fromDecimalYear(p.t)), y: pts.map((p) => p.D),
      line: { color: MODEL_COLORS[m], dash: "dash" }, hovertemplate: `%{x|%m/%Y}<br>%{y:.4f}°<extra>${m}</extra>`,
    })),
  ];

  const rateWarn = k.rate_arcmin !== null && Math.abs(k.rate_arcmin) > (o.tolerances.ANNUAL_CHANGE_MAX ?? 99) * 60;

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={3}>סקירה · {o.station.name} ({o.station.code})</Title>
        <Text c="dimmed" size="sm">מדידה אחרונה: {dateHe(k.last_date)}</Text>
      </Group>

      <SimpleGrid cols={{ base: 1, xs: 2, lg: 5 }}>
        <StatCard label={`ממוצע שנתי ${k.year}`} value={dms(k.D_mean)} sub={`${deg(k.D_mean)} · ${k.n_days} ימי מדידה`} />
        <StatCard label={`קצב שינוי ${k.prev_year}→${k.year}`} value={arcmin(k.rate_arcmin)} color={rateWarn ? "red" : undefined}
          sub={`שנה קודמת: ${arcmin(k.prev_rate_arcmin)} לשנה`} />
        <StatCard label="ממוצע יומי אחרון" value={dms(k.last_daily_D)} sub={`${dateHe(k.last_date)} · ${arcmin((k.last_daily_D - k.D_mean) * 60)} מהממוצע השנתי`} />
        <StatCard label={`מודל ${k.model_today.model} היום`} value={dms(k.model_today.D)}
          sub={`${arcmin(k.model_today.delta_arcmin, 1)} מעל הנמדד · אי־ודאות ±${(k.model_today.uD * 60).toFixed(0)}'`} />
        <StatCard label="קריאות שנפסלו" value={`${k.n_rejected} / ${k.n_readings}`} color={k.n_rejected ? "orange" : undefined}
          sub={`שיטה: ${qc.method === "none" ? "ללא סינון" : qc.method === "mad" ? `MAD k=${qc.k}` : "מגמה"}`} />
      </SimpleGrid>

      <Paper withBorder radius="md" p="xs">
        <Plot
          data={traces}
          layout={{
            autosize: true, height: 460, margin: { l: 60, r: 20, t: 30, b: 40 },
            yaxis: { title: { text: "D (מעלות)" }, tickformat: ".3f" },
            xaxis: { rangeslider: { thickness: 0.06 } },
            legend: { orientation: "h", y: 1.08, x: 1, xanchor: "right" },
            hovermode: "closest", font: { family: "inherit" },
          }}
          config={{ responsive: true, displaylogo: false, toImageButtonOptions: { filename: "declination_bgy", scale: 2 } }}
          style={{ width: "100%" }}
          useResizeHandler
        />
        <Text size="xs" c="dimmed" px="sm">לחיצה על שם סדרה במקרא מציגה/מסתירה אותה. המודלים מוסתרים כברירת מחדל כי הם גבוהים מהנמדד בכ-17'.</Text>
      </Paper>

      <Paper withBorder radius="md" p="md">
        <Title order={5} mb="xs">ממוצעים שנתיים</Title>
        <Table striped highlightOnHover>
          <Table.Thead>
            <Table.Tr><Table.Th>שנה</Table.Th><Table.Th>ממוצע (מעלות)</Table.Th><Table.Th>מעלות־דקות־שניות</Table.Th><Table.Th>שינוי משנה קודמת</Table.Th><Table.Th>ימי מדידה</Table.Th></Table.Tr>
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
        <Alert color="yellow" title="הערות טעינה">
          <ul style={{ margin: 0 }}>{o.issues.map((i) => <li key={i}>{i}</li>)}</ul>
        </Alert>
      )}
    </Stack>
  );
}
