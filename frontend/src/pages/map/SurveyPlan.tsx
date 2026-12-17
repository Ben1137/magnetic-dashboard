import { Alert, Badge, Button, Group, NumberInput, Paper, ScrollArea, SegmentedControl, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef, useState } from "react";
import { designApi, type DesignOpts, type KrigeParams, type MapParams } from "../../api/client";
import { arcmin } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import StatCard from "../../components/StatCard";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";
import type { KrigeOpts } from "../MapPage";

const REASON_COLOR: Record<string, string> = { disagrees: "red", old: "orange", key: "blue", duplicate: "grape" };

export default function SurveyPlan({ p, k }: { p: MapParams; k: KrigeOpts }) {
  const { t } = useLang();
  const { qc } = useQC();
  const [draft, setDraft] = useState<DesignOpts>({ n_new: 10, min_sep_km: 8, z_limit: 2.5, old_years: 10 });
  const [o, setO] = useState<DesignOpts>(draft);
  const [only, setOnly] = useState<"flagged" | "all">("flagged");
  const params: KrigeParams = { ...p, ...k };
  const q = useQuery({ queryKey: ["krige-design", p, k, o, qc], queryFn: () => designApi.run(params, o, qc), retry: false });
  const plotRef = useRef<HTMLElement | null>(null);
  const r = q.data;
  const reasonLabel = (x: string) => ({
    disagrees: t("לא מתיישבת עם השכנות", "Disagrees with neighbours"), old: t("מדידה ישנה", "Old measurement"),
    key: t("תחנת מפתח (מבודדת)", "Key station (isolated)"), duplicate: t("מיקום כפול", "Duplicate location"),
  })[x] ?? x;
  const stations = (r?.points ?? []).filter((s) => only === "all" || s.reasons);
  return (
    <Stack>
      <Text size="sm" c="dimmed">
        {t("אי-הוודאות של הקריגינג (σ) תלויה רק במיקום הנקודות ובווריוגרמה, לא בערכים. לכן אפשר לחשב מראש היכן נקודה חדשה תקטין אותה הכי הרבה. LOOCV: כל נקודה מנובאת משאר הנקודות באותה וריוגרמה; z = שגיאה / σ. במודל תקין, ממוצע z קרוב ל-0 ו-RMS של z קרוב ל-1.",
          "Kriging uncertainty (σ) depends only on where the points are and on the variogram, not on their values, so it can be computed in advance where a new point would reduce it most. LOOCV: each point is predicted from the others with the same variogram; z = error / σ. In a sound model mean z ≈ 0 and RMS z ≈ 1.")}
      </Text>
      <Paper withBorder radius="md" p="sm">
        <Group align="end" wrap="wrap">
          <NumberInput w={150} label={t("נקודות חדשות להציע", "New sites to suggest")} min={0} max={40} value={draft.n_new} onChange={(v) => setDraft({ ...draft, n_new: Number(v) || 0 })} />
          <NumberInput w={170} label={t("מרחק מזערי ביניהן (ק\"מ)", "Min spacing (km)")} min={1} max={100} value={draft.min_sep_km} onChange={(v) => setDraft({ ...draft, min_sep_km: Number(v) || 8 })} />
          <NumberInput w={150} label={t("סף |z| לחריגה", "|z| limit")} min={1} max={6} step={0.5} decimalScale={1} value={draft.z_limit} onChange={(v) => setDraft({ ...draft, z_limit: Number(v) || 2.5 })} />
          <NumberInput w={170} label={t("מדידה ישנה מעל (שנים)", "Old after (years)")} min={1} max={60} value={draft.old_years} onChange={(v) => setDraft({ ...draft, old_years: Number(v) || 10 })} />
          <Button onClick={() => setO(draft)} disabled={JSON.stringify(draft) === JSON.stringify(o)}>{t("חשב", "Compute")}</Button>
        </Group>
        <Text size="xs" c="dimmed" mt={6}>{t("פרמטרי הקריגינג (וריוגרמה, צעד, מרחק מרבי) נלקחים מלשונית הקריגינג.", "Kriging parameters (variogram, step, max distance) come from the Kriging tab.")}</Text>
      </Paper>
      {q.isLoading ? <Loading /> : q.error ? <ErrorBox error={q.error} hint={false} /> : r && (
        <>
          <SimpleGrid cols={{ base: 2, md: 5 }}>
            <StatCard label="LOOCV RMSE" value={`${r.cv_stats.rmse.toFixed(2)}'`} sub={t(`${r.cv_stats.n} נקודות · ממוצע ${r.cv_stats.me.toFixed(2)}'`, `${r.cv_stats.n} points · mean ${r.cv_stats.me.toFixed(2)}'`)} />
            <StatCard label={t("ממוצע z / RMS z", "Mean z / RMS z")} value={`${r.cv_stats.mean_z?.toFixed(2) ?? "—"} / ${r.cv_stats.rms_z?.toFixed(2) ?? "—"}`} sub={t("אידאלי: 0 / 1", "ideal: 0 / 1")} />
            <StatCard label={t("נקודות חריגות", "Disagreeing points")} value={String(r.cv_stats.n_outliers)} sub={`|z| > ${o.z_limit}`} />
            <StatCard label={t("σ קריגינג", "Kriging σ")} value={r.sigma_stats.n ? `${r.sigma_stats.mean!.toFixed(1)}'` : "—"} sub={r.sigma_stats.n ? `${r.sigma_stats.min!.toFixed(1)}' … ${r.sigma_stats.max!.toFixed(1)}'` : ""} />
            <StatCard label={t("וריוגרמה", "Variogram")} value={r.variogram} sub={<span className="ltr">{r.variogram_params.map((x) => x.toFixed(1)).join(" / ")} ({t("סף/טווח ק\"מ/נאגט", "sill/range km/nugget")})</span>} />
          </SimpleGrid>
          {r.variogram_params.length === 3 && r.variogram_params[2] > r.variogram_params[0] && (
            <Alert color="yellow" title={t("רוב השונות היא 'נאגט'", "Most of the variance is nugget")}>
              {t(`הנאגט (${r.variogram_params[2].toFixed(0)} ${r.variogram_units}) גדול מהשונות המרחבית (${r.variogram_params[0].toFixed(0)}). כלומר רוב הפיזור בין נקודות שכנות הוא מקומי (אנומליה באתר, שגיאת מדידה או העברה לאפוקה), ולא שדה חלק. לכן σ כמעט אחיד (כ-√נאגט), ונקודה חדשה מקטינה אותו רק במעט. כדי להקטין את אי-הוודאות, כדאי קודם לבדוק את הנקודות החריגות והכפולות.`,
                `The nugget (${r.variogram_params[2].toFixed(0)} ${r.variogram_units}) is larger than the spatial variance (${r.variogram_params[0].toFixed(0)}): most of the scatter between neighbouring points is local (site anomaly, measurement or epoch-reduction error) rather than a smooth field. σ is therefore almost uniform (≈ √nugget) and a new site lowers it only a little. To reduce the uncertainty, check the disagreeing and duplicate points first.`)}
            </Alert>
          )}
          <Paper withBorder radius="md" p="xs">
            <Title order={6} px="xs">{t("מפת σ, תחנות לפי ציון ונקודות חדשות מוצעות", "σ map, stations by score and suggested new sites")}</Title>
            <Plot onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
              data={[
                { type: "contour", x: r.lon, y: r.lat, z: r.sigma_arcmin as number[][], colorscale: "YlOrRd", connectgaps: false, contours: { coloring: "heatmap", showlabels: true, labelfont: { size: 10 } },
                  colorbar: { title: { text: "σ (')" } }, hovertemplate: "%{y:.3f}N %{x:.3f}E<br>σ %{z:.2f}'<extra></extra>", name: "σ" } as Data,
                { type: "scatter", mode: "markers", name: t("תחנות", "Stations"), x: r.points.map((s) => s.lon), y: r.points.map((s) => s.lat),
                  text: r.points.map((s) => `${s.name}<br>z=${s.z.toFixed(2)} · ${t("ציון", "score")} ${s.score.toFixed(2)}${s.reasons ? "<br>" + s.reasons.split(",").map(reasonLabel).join(", ") : ""}`),
                  marker: { size: r.points.map((s) => (s.reasons ? 10 : 6)), color: r.points.map((s) => s.score), colorscale: "Blues", cmin: 0, cmax: 0.6, line: { width: 1, color: "#212529" }, showscale: false },
                  hovertemplate: "%{text}<extra></extra>" },
                { type: "scatter", mode: "text+markers", name: t("נקודה חדשה מוצעת", "Suggested new site"), x: r.new_sites.map((s) => s.lon), y: r.new_sites.map((s) => s.lat),
                  text: r.new_sites.map((s) => String(s.rank)), textposition: "top center", marker: { symbol: "star", size: 15, color: "#2b8a3e", line: { width: 1, color: "#fff" } },
                  hovertemplate: "#%{text}<br>%{y:.3f}N %{x:.3f}E<extra></extra>" },
              ]}
              layout={{ height: 640, margin: { l: 50, r: 10, t: 10, b: 40 }, xaxis: { title: { text: "Lon" }, range: [Math.min(...r.lon), Math.max(...r.lon)], constrain: "domain" }, yaxis: { title: { text: "Lat" }, range: [Math.min(...r.lat), Math.max(...r.lat)], scaleanchor: "x", scaleratio: 1.18, constrain: "domain" }, legend: { orientation: "h", y: -0.08 } }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
          </Paper>
          <Paper withBorder radius="md" p="md">
            <Group justify="space-between" mb="xs">
              <Title order={6}>{t("תחנות מומלצות למדידה חוזרת", "Stations recommended for re-survey")}</Title>
              <SegmentedControl size="xs" value={only} onChange={(v) => setOnly(v as "flagged" | "all")}
                data={[{ value: "flagged", label: t("רק עם סיבה", "Only with a reason") }, { value: "all", label: t("כולן לפי ציון", "All by score") }]} />
            </Group>
            <ScrollArea h={380}>
              <Table striped stickyHeader verticalSpacing={4} fz="sm">
                <Table.Thead><Table.Tr><Table.Th>{t("תחנה", "Station")}</Table.Th><Table.Th>{t("סיבות", "Reasons")}</Table.Th><Table.Th>{t("ציון", "Score")}</Table.Th>
                  <Table.Th>{t("שגיאת LOO", "LOO error")}</Table.Th><Table.Th>z</Table.Th><Table.Th>{t("σ בלעדיה", "σ without it")}</Table.Th><Table.Th>{t("נמדדה", "Measured")}</Table.Th>
                  <Table.Th>{t("שכנה קרובה", "Nearest")}</Table.Th><Table.Th>ITM</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {stations.map((s) => (
                    <Table.Tr key={s.point_id}>
                      <Table.Td>{s.name}</Table.Td>
                      <Table.Td>{s.reasons ? s.reasons.split(",").map((x) => <Badge key={x} size="xs" mr={4} color={REASON_COLOR[x]} variant="light">{reasonLabel(x)}</Badge>) : "—"}</Table.Td>
                      <Table.Td>{s.score.toFixed(2)}</Table.Td>
                      <Table.Td className="ltr">{arcmin(s.loo_error_arcmin, 1)}</Table.Td><Table.Td className="ltr">{s.z.toFixed(2)}</Table.Td>
                      <Table.Td className="ltr">{s.loo_sigma_arcmin.toFixed(1)}'</Table.Td><Table.Td>{s.epoch}</Table.Td>
                      <Table.Td>{s.nearest_station} <Text span size="xs" c="dimmed">({s.nearest_km < 1 ? `${Math.round(s.nearest_km * 1000)} m` : `${s.nearest_km.toFixed(1)} km`})</Text></Table.Td>
                      <Table.Td className="ltr" fz="xs">{Math.round(s.itm_e)} / {Math.round(s.itm_n)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
            <Text size="xs" c="dimmed" mt="xs">
              {t("ציון = 0.5·(|z| ביחס לסף) + 0.3·(גיל המדידה) + 0.2·(בידוד). \"מיקום כפול\": שתי תחנות במרחק של פחות מ-50 מ'. אם הערכים שלהן שונים מאוד, כנראה יש טעות בקואורדינטות או בערך.",
                "Score = 0.5·(|z| vs limit) + 0.3·(age) + 0.2·(isolation). \"Duplicate location\": two stations less than 50 m apart. If their values differ a lot, a coordinate or value is probably wrong.")}
            </Text>
          </Paper>
          <Paper withBorder radius="md" p="md">
            <Title order={6} mb="xs">{t("נקודות חדשות מוצעות (לפי הקטנת σ)", "Suggested new sites (by σ reduction)")}</Title>
            {r.new_sites.length === 0 ? <Text size="sm" c="dimmed">{t("לא התבקשו נקודות חדשות.", "No new sites requested.")}</Text> : (
              <Table striped verticalSpacing={4} fz="sm">
                <Table.Thead><Table.Tr><Table.Th>#</Table.Th><Table.Th>ITM E / N</Table.Th><Table.Th>Lat / Lon</Table.Th><Table.Th>{t("σ במקום", "σ there")}</Table.Th>
                  <Table.Th>{t("תחנה קרובה", "Nearest station")}</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {r.new_sites.map((s) => (
                    <Table.Tr key={s.rank}><Table.Td>{s.rank}</Table.Td><Table.Td className="ltr">{s.itm_e} / {s.itm_n}</Table.Td><Table.Td className="ltr">{s.lat.toFixed(4)}, {s.lon.toFixed(4)}</Table.Td>
                      <Table.Td className="ltr">{s.sigma_before.toFixed(2)}'</Table.Td><Table.Td>{s.nearest_station} ({s.nearest_km.toFixed(1)} km)</Table.Td></Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
            {r.new_sites.length > 0 && (
              <Text size="xs" c="dimmed" mt="xs">
                {t(`σ ממוצע ברשת: ${r.new_sites[0].mean_sigma_before.toFixed(2)}' עכשיו, ${r.new_sites[0].mean_sigma_after_all.toFixed(2)}' אחרי כל ההצעות. σ מרבי: ${r.new_sites[0].max_sigma_before.toFixed(2)}' → ${r.new_sites[0].max_sigma_after_all.toFixed(2)}'. מועמדות: ${r.candidates} נקודות רשת בתוך המעטפת של התחנות (כך ההצעות לא נופלות בים או מחוץ לגבול). יש לבדוק נגישות בשטח.`,
                  `Mean grid σ: ${r.new_sites[0].mean_sigma_before.toFixed(2)}' now, ${r.new_sites[0].mean_sigma_after_all.toFixed(2)}' after all suggestions. Max σ: ${r.new_sites[0].max_sigma_before.toFixed(2)}' → ${r.new_sites[0].max_sigma_after_all.toFixed(2)}'. Candidates: ${r.candidates} grid nodes inside the stations' hull (keeps suggestions off the sea and out of other countries). Check access in the field.`)}
              </Text>
            )}
          </Paper>
          <Group justify="flex-end">
            <ExportBar filename={`survey_plan_${p.epoch}`} plot={plotRef} sheets={[{ name: "Stations", rows: r.points }, { name: "New sites", rows: r.new_sites },
              { name: "LOOCV stats", rows: [{ ...r.cv_stats, variogram: r.variogram, params: r.variogram_params.join(" / "), units: r.variogram_units, sigma_mean: r.sigma_stats.mean, sigma_max: r.sigma_stats.max }] }]} />
          </Group>
        </>
      )}
    </Stack>
  );
}
