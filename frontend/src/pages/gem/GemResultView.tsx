import { Badge, Button, Group, Paper, ScrollArea, SimpleGrid, Stack, Table, Text } from "@mantine/core";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { Data, Shape } from "plotly.js";
import { useRef, useState } from "react";
import { observations, type GemResult, type GemStatus } from "../../api/client";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import StatCard from "../../components/StatCard";
import { useLang } from "../../i18n";

export const STATUS_COLOR: Record<GemStatus | "no_gem", string> = { ok: "teal", marginal: "yellow", disturbed: "red", no_gem: "gray" };

export function StatusBadge({ s }: { s: GemStatus | "no_gem" }) {
  const { t } = useLang();
  const L: Record<GemStatus | "no_gem", [string, string]> = {
    ok: ["תקין", "OK"], marginal: ["גבולי", "Marginal"], disturbed: ["מופרע", "Disturbed"], no_gem: ["אין נתוני GEM", "No GEM data"],
  };
  return <Badge color={STATUS_COLOR[s]} variant="light">{t(...L[s])}</Badge>;
}

const L = (s: string) => `\u2066${s}\u2069`;   // keep numbers + units left-to-right inside Hebrew text
const hms = (s: number) => {
  const x = Math.round(s);
  return `${String(Math.floor(x / 3600)).padStart(2, "0")}:${String(Math.floor(x / 60) % 60).padStart(2, "0")}:${String(x % 60).padStart(2, "0")}`;
};
const toSec = (hhmmss: string) => { const [h, m, s] = hhmmss.split(":").map(Number); return h * 3600 + m * 60 + (s || 0); };

/** Chart + numbers + matched declination readings for one GEM file or saved session. */
export default function GemResultView({ r, name, offsetH }: { r: GemResult; name: string; offsetH: number }) {
  const { t } = useLang();
  const s = r.summary;
  const ref = useRef<HTMLElement | null>(null);
  const qcl = useQueryClient();
  const [done, setDone] = useState<Record<number, boolean | null>>({});
  const setUse = useMutation({
    mutationFn: ({ id, use }: { id: number; use: boolean | null }) => observations.setUse(id, use),
    onSuccess: (_, v) => { setDone((d) => ({ ...d, [v.id]: v.use })); qcl.invalidateQueries(); },
  });
  const x = r.series.t.map(hms);
  const shapes: Partial<Shape>[] = [
    ...r.intervals.map((i) => ({ type: "rect" as const, xref: "x" as const, yref: "paper" as const, x0: hms(i.start_s), x1: hms(i.end_s), y0: 0, y1: 1,
      fillcolor: "rgba(250,82,82,0.15)", line: { width: 0 } })),
    ...r.readings.filter((x) => x.status !== "no_gem").map((rd) => {
      const sec = toSec(rd.time) - offsetH * 3600;
      return { type: "line" as const, xref: "x" as const, yref: "paper" as const, x0: hms(sec), x1: hms(sec), y0: 0, y1: 1,
        line: { color: "#7048e8", width: 1, dash: "dot" as const } };
    }),
  ];
  const traces: Data[] = [
    { type: "scattergl", mode: "lines", x, y: r.series.F, name: t("שדה כולל F (nT)", "Total field F (nT)"), line: { color: "#1c7ed6", width: 1.2 } },
    { type: "scattergl", mode: "lines", x, y: r.series.F.map(() => s.F_median + s.tol_nT / 2), name: `${t("חציון", "median")} ± ${s.tol_nT / 2} nT`, line: { color: "#868e96", dash: "dash", width: 1 }, hoverinfo: "skip" },
    { type: "scattergl", mode: "lines", x, y: r.series.F.map(() => s.F_median - s.tol_nT / 2), showlegend: false, line: { color: "#868e96", dash: "dash", width: 1 }, hoverinfo: "skip" },
    { type: "scattergl", mode: "lines", x, y: r.series.win, name: `${t("טווח בחלון", "Window range")} ${s.window_min} ${t("דק'", "min")} (nT)`, yaxis: "y2", line: { color: "#e8590c", width: 1 } },
  ];
  return (
    <Stack gap="sm">
      <SimpleGrid cols={{ base: 2, md: 5 }}>
        <StatCard label={t("מצב (חלון נע)", "Status (moving window)")} value={<StatusBadge s={s.window_status} />}
          sub={`${t("טווח מרבי בחלון", "max window range")} ${L(`${s.max_window_range_nT.toFixed(1)} nT ≈ ${s.max_window_range_arcmin.toFixed(2)}'`)}`} />
        <StatCard label={t("טווח כל הקובץ", "Whole-file range")} value={`${s.F_range.toFixed(1)} nT`} sub={`${L(`≈ ${s.range_arcmin_equiv.toFixed(2)}'`)} · ${t("סף", "tolerance")} ${L(`${s.tol_nT} nT ≈ ${s.tol_arcmin.toFixed(2)}'`)}`} />
        <StatCard label={t("חציון F", "Median F")} value={`${s.F_median.toFixed(1)} nT`} sub={L(`σ ${s.F_std.toFixed(2)} nT · n=${s.n}`)} />
        <StatCard label={t("קפיצה מרבית", "Max jump")} value={`${s.max_jump.toFixed(1)} nT`} sub={t("בין שתי קריאות עוקבות", "between consecutive readings")} />
        <StatCard label="H (BGY)" value={`${Math.round(s.H_nT)} nT`} sub={t("להמרה nT → דקות קשת", "for nT → arc-minutes")} />
      </SimpleGrid>
      <Paper withBorder radius="md" p="xs">
        <Plot data={traces} onInitialized={(_, el) => (ref.current = el)} onUpdate={(_, el) => (ref.current = el)}
          layout={{ autosize: true, height: 380, margin: { l: 70, r: 60, t: 10, b: 40 }, shapes, legend: { orientation: "h", y: 1.12 },
            xaxis: { title: { text: s.has_clock ? t("שעה (שעון ה-GEM)", "Time (GEM clock)") : t("מספר קריאה", "Reading #") }, type: "category", nticks: 12 },
            yaxis: { title: { text: "F (nT)" }, tickformat: ".0f" },
            yaxis2: { title: { text: t("טווח בחלון (nT)", "Window range (nT)") }, overlaying: "y", side: "right", rangemode: "tozero", showgrid: false } }}
          config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
        <Group justify="space-between">
          <Text size="xs" c="dimmed">{t("אדום: קטעים שבהם הטווח בחלון עובר את הסף. קו סגול: שעת קריאת דקלינציה באותו יום.", "Red: spans where the window range exceeds the tolerance. Purple line: time of a declination reading that day.")}</Text>
          <ExportBar filename={name.replace(/\.[^.]+$/, "")} plot={ref}
            sheets={[{ name: "GEM", rows: r.series.t.map((tt, i) => ({ time: hms(tt), F_nT: r.series.F[i], window_range_nT: r.series.win[i] })) },
              { name: "INTERVALS", rows: r.intervals as unknown as Record<string, unknown>[] }, { name: "SUMMARY", rows: [s as unknown as Record<string, unknown>] }]} />
        </Group>
      </Paper>
      {r.intervals.length > 0 && (
        <Text size="sm">{t("קטעים מופרעים:", "Disturbed spans:")} <span className="ltr">{r.intervals.map((i) => `${i.start}–${i.end} (${i.max_range_nT.toFixed(1)} nT)`).join(" · ")}</span></Text>
      )}
      <Paper withBorder radius="md" p="sm">
        <Text fw={600} mb={4}>{t("קריאות דקלינציה באותו יום", "Declination readings on the same day")}</Text>
        {!r.readings.length ? <Text size="sm" c="dimmed">{t("אין במסד קריאות של התחנה בתאריך הזה.", "No readings of the station on this date in the DB.")}</Text> : (
          <ScrollArea.Autosize mah={260}>
            <Table striped fz="sm">
              <Table.Thead><Table.Tr><Table.Th>{t("שעה", "Time")}</Table.Th><Table.Th>{t("קובץ", "File")}</Table.Th><Table.Th>D</Table.Th>
                <Table.Th>{t("טווח GEM סביב הקריאה", "GEM range around the reading")}</Table.Th><Table.Th>{t("מצב", "Status")}</Table.Th><Table.Th /></Table.Tr></Table.Thead>
              <Table.Tbody>{r.readings.map((rd) => {
                const ov = rd.obs_id in done ? done[rd.obs_id] : rd.use_override;
                return (
                  <Table.Tr key={rd.obs_id}>
                    <Table.Td className="ltr">{rd.time}</Table.Td><Table.Td>{rd.file_id}</Table.Td><Table.Td className="ltr">{rd.D_dd.toFixed(4)}°</Table.Td>
                    <Table.Td className="ltr">{rd.gem_range_nT === null ? "—" : `${rd.gem_range_nT.toFixed(1)} nT`}</Table.Td>
                    <Table.Td><StatusBadge s={rd.status} /></Table.Td>
                    <Table.Td>
                      {ov === false
                        ? <Button size="compact-xs" variant="subtle" onClick={() => setUse.mutate({ id: rd.obs_id, use: null })}>{t("בטל פסילה", "Undo reject")}</Button>
                        : rd.status === "disturbed" || rd.status === "marginal"
                          ? <Button size="compact-xs" color="red" variant="light" loading={setUse.isPending} onClick={() => setUse.mutate({ id: rd.obs_id, use: false })}>{t("פסול קריאה", "Reject reading")}</Button>
                          : null}
                    </Table.Td>
                  </Table.Tr>
                );
              })}</Table.Tbody>
            </Table>
          </ScrollArea.Autosize>
        )}
      </Paper>
    </Stack>
  );
}
