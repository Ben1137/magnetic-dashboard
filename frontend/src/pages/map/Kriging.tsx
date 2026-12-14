import { Alert, Anchor, Button, Group, NumberInput, Paper, ScrollArea, SegmentedControl, Select, SimpleGrid, Stack, Table, Text } from "@mantine/core";
import { IconDatabase, IconDownload } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Data } from "plotly.js";
import { useRef, useState } from "react";
import { mapApi, type KrigeParams, type MapParams, type Stat } from "../../api/client";
import { arcmin } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import Plot from "../../components/Plot";
import StatCard from "../../components/StatCard";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";
import type { KrigeOpts } from "../MapPage";

type Layer = "krig" | "model" | "delta_arcmin" | "sigma_arcmin";

export default function Kriging({ p, k, setK }: { p: MapParams; k: KrigeOpts; setK: (k: KrigeOpts) => void }) {
  const { t } = useLang();
  const { qc } = useQC();
  const qcl = useQueryClient();
  const [draft, setDraft] = useState<KrigeOpts>(k);
  const [layer, setLayer] = useState<Layer>("delta_arcmin");
  const params: KrigeParams = { ...p, ...k };
  const q = useQuery({ queryKey: ["krige", p, k, qc], queryFn: () => mapApi.krige(params, qc), retry: false });
  const [cvOn, setCvOn] = useState(false);
  const cv = useQuery({ queryKey: ["krigecv", p, k, qc], queryFn: () => mapApi.cv(params, qc), enabled: cvOn, retry: false });
  const grids = useQuery({ queryKey: ["grids"], queryFn: mapApi.grids });
  const save = useMutation({ mutationFn: () => mapApi.save(params, qc), onSuccess: () => qcl.invalidateQueries({ queryKey: ["grids"] }) });
  const plotRef = useRef<HTMLElement | null>(null);

  const LAYER: Record<Layer, string> = {
    krig: t("קריגינג D (°)", "Kriging D (°)"), model: `${t("מודל", "Model")} ${q.data?.info.model ?? p.model} D (°)`,
    delta_arcmin: t("מודל − קריגינג (')", "Model − kriging (')"), sigma_arcmin: t("אי-ודאות קריגינג σ (')", "Kriging σ (')"),
  };
  const fmtStat = (s: Stat | undefined, unit: string, d: number) =>
    !s || !s.n ? "—" : `${s.mean!.toFixed(d)}${unit} (${s.min!.toFixed(d)} … ${s.max!.toFixed(d)})`;

  return (
    <Stack>
      <Paper withBorder radius="md" p="sm">
        <Group align="end" wrap="wrap">
          <Select w={160} label={t("וריוגרמה", "Variogram")} value={draft.variogram} allowDeselect={false}
            onChange={(v) => v && setDraft({ ...draft, variogram: v })}
            data={[{ value: "spherical", label: t("כדורית", "Spherical") }, { value: "exponential", label: t("מעריכית", "Exponential") },
              { value: "gaussian", label: t("גאוסית", "Gaussian") }, { value: "linear", label: t("ליניארית", "Linear") }]} />
          <NumberInput w={130} label={t("צעד רשת (°)", "Grid step (°)")} value={draft.step} min={0.01} max={0.5} step={0.01} decimalScale={3}
            onChange={(v) => typeof v === "number" && setDraft({ ...draft, step: v })} />
          <NumberInput w={170} label={t("מרחק מרבי מנקודה (ק\"מ)", "Max distance to a point (km)")} value={draft.max_dist_km} min={5} max={500}
            onChange={(v) => typeof v === "number" && setDraft({ ...draft, max_dist_km: v })} />
          <Select w={260} label={t("שיטה", "Method")} value={draft.detrend} allowDeselect={false}
            onChange={(v) => v && setDraft({ ...draft, detrend: v as KrigeOpts["detrend"] })}
            data={[{ value: "model", label: t("קריגינג של השארית ממודל (מומלץ)", "Krige residuals from the model (recommended)") },
              { value: "none", label: t("קריגינג ישיר של D", "Krige D directly") }]} />
          <Button onClick={() => { setK(draft); setCvOn(false); }} disabled={JSON.stringify(draft) === JSON.stringify(k)}>{t("חשב", "Compute")}</Button>
        </Group>
        <Text size="xs" c="dimmed" mt={6}>
          {t("ברירת המחדל מחסירה את המודל מכל נקודה, מבצעת קריגינג לשארית ומחזירה את המודל. כך המודל נושא את השיפוע האזורי והקריגינג רק את האנומליה המקומית. נקודות הרשת שרחוקות מכל נקודת מדידה מעבר למרחק המרבי לא מוצגות, כי שם אין נתונים.",
            "By default the model is subtracted from each point, the residual is kriged and the model is added back, so the model carries the regional gradient and kriging only the local anomaly. Grid nodes farther than the max distance from every point are left empty, since there is no data there.")}
        </Text>
      </Paper>

      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} hint={false} />}
      {q.data && (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }}>
            <StatCard label={t("קריגינג D (ממוצע, טווח)", "Kriging D (mean, range)")} value={fmtStat(q.data.stats.krig, "°", 3)} sub={`${q.data.stats.krig.n} ${t("צמתים", "nodes")}`} />
            <StatCard label={t("מודל − קריגינג", "Model − kriging")} value={fmtStat(q.data.stats.delta_arcmin, "'", 1)} sub={`RMS ${q.data.stats.delta_arcmin.rms?.toFixed(1)}'`} />
            <StatCard label={t("אי-ודאות σ", "Uncertainty σ")} value={fmtStat(q.data.stats.sigma_arcmin, "'", 1)} />
            <StatCard label={t("וריוגרמה", "Variogram")} value={q.data.variogram}
              sub={q.data.variogram_params.length === 3
                ? `${t("סף", "sill")} ${q.data.variogram_params[0].toFixed(3)} · ${t("טווח", "range")} ${q.data.variogram_params[1].toFixed(0)} km · nugget ${q.data.variogram_params[2].toFixed(3)} (${q.data.variogram_units})`
                : q.data.variogram_params.map((x) => x.toFixed(3)).join(", ")} />
          </SimpleGrid>

          <Paper withBorder radius="md" p="xs">
            <Group justify="space-between" mb="xs" wrap="wrap">
              <SegmentedControl size="xs" value={layer} onChange={(v) => setLayer(v as Layer)} data={(Object.keys(LAYER) as Layer[]).map((v) => ({ value: v, label: LAYER[v] }))} />
              <ExportBar filename={`grid_${p.epoch}_${layer}`} plot={plotRef} />
            </Group>
            <Plot onInitialized={(_, el) => (plotRef.current = el)} onUpdate={(_, el) => (plotRef.current = el)}
              data={[
                { type: "contour", x: q.data.lon, y: q.data.lat, z: q.data[layer] as number[][], colorscale: layer === "delta_arcmin" ? "RdBu" : "Viridis", reversescale: layer === "delta_arcmin",
                  zmid: layer === "delta_arcmin" ? 0 : undefined, contours: { coloring: "heatmap", showlabels: true, labelfont: { size: 10, color: "#fff" } },
                  colorbar: { title: { text: LAYER[layer] } }, connectgaps: false, hovertemplate: "%{y:.3f}N %{x:.3f}E<br>%{z:.4f}<extra></extra>" } as Data,
                { type: "scatter", mode: "markers", x: q.data.points.map((x) => x.lon), y: q.data.points.map((x) => x.lat), text: q.data.points.map((x) => `${x.name}: ${x.D_epoch.toFixed(4)}°`),
                  marker: { size: 5, color: "#000", line: { color: "#fff", width: 0.6 } }, name: t("נקודות", "Points"), hoverinfo: "text" },
              ]}
              layout={{ autosize: true, height: 720, margin: { l: 50, r: 20, t: 10, b: 40 }, showlegend: false,
                xaxis: { title: { text: "lon (°E)" }, range: [Math.min(...q.data.lon) - 0.05, Math.max(...q.data.lon) + 0.05], constrain: "domain" },
                yaxis: { title: { text: "lat (°N)" }, range: [Math.min(...q.data.lat) - 0.05, Math.max(...q.data.lat) + 0.05], scaleanchor: "x", scaleratio: 1 / Math.cos((31.5 * Math.PI) / 180), constrain: "domain" } }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
            <Group gap="xs" mt="xs" wrap="wrap">
              <Text size="sm">{t("הורדה:", "Download:")}</Text>
              <Button component="a" href={mapApi.krigeUrl("xlsx", layer, params, qc)} size="xs" variant="light" leftSection={<IconDownload size={14} />}>{t("Excel (רשת + נקודות)", "Excel (grid + points)")}</Button>
              <Button component="a" href={mapApi.krigeUrl("tif", layer === "delta_arcmin" ? "delta" : layer === "sigma_arcmin" ? "sigma" : layer, params, qc)} size="xs" variant="light" leftSection={<IconDownload size={14} />}>GeoTIFF ({LAYER[layer]})</Button>
              <Button component="a" href={mapApi.krigeUrl("csv", layer, params, qc)} size="xs" variant="light" leftSection={<IconDownload size={14} />}>CSV</Button>
              <Button size="xs" variant="light" color="teal" leftSection={<IconDatabase size={14} />} loading={save.isPending} onClick={() => save.mutate()}>{t("שמור את הרשתות במסד", "Save grids to the DB")}</Button>
              {save.data && <Text size="xs" c="teal">{t("נשמר", "Saved")}: run {Object.values(save.data.run_ids).join(", ")} · {save.data.nodes} {t("צמתים", "nodes")}</Text>}
              {save.error && <Text size="xs" c="red">{(save.error as Error).message}</Text>}
            </Group>
          </Paper>

          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <Paper withBorder radius="md" p="sm">
              <Group justify="space-between" mb={6}>
                <Text fw={600}>{t("אימות צולב (השמטת נקודה אחת)", "Cross-validation (leave one out)")}</Text>
                {!cvOn && <Button size="xs" variant="light" onClick={() => setCvOn(true)}>{t("הרץ", "Run")}</Button>}
              </Group>
              {cv.isFetching && <Loading h={120} />}
              {cv.error && <Alert color="red">{(cv.error as Error).message}</Alert>}
              {cv.data && (
                <>
                  <Text size="sm">RMS {cv.data.stats.rms?.toFixed(2)}' · {t("ממוצע", "mean")} {arcmin(cv.data.stats.mean, 2)} · {t("טווח", "range")} {arcmin(cv.data.stats.min, 1)} … {arcmin(cv.data.stats.max, 1)} · n={cv.data.stats.n}</Text>
                  <Text size="xs" c="dimmed" mb={6}>{t("השגיאה בכל נקודה כשהיא מושמטת וערכה מנובא משאר הנקודות.", "The error at each point when it is left out and predicted from the others.")}</Text>
                  <ScrollArea h={240}>
                    <Table striped stickyHeader fz="xs">
                      <Table.Thead><Table.Tr><Table.Th>{t("נקודה", "Point")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("שגיאה", "Error")}</Table.Th></Table.Tr></Table.Thead>
                      <Table.Tbody>{[...cv.data.rows].sort((a, b) => Math.abs(b.loo_error_arcmin) - Math.abs(a.loo_error_arcmin)).map((r, i) => (
                        <Table.Tr key={i}><Table.Td>{r.name}</Table.Td><Table.Td className="ltr">{r.measured.toFixed(4)}°</Table.Td><Table.Td className="ltr">{arcmin(r.loo_error_arcmin, 1)}</Table.Td></Table.Tr>
                      ))}</Table.Tbody>
                    </Table>
                  </ScrollArea>
                  <Group justify="flex-end" mt={4}><ExportBar filename={`kriging_cv_${p.epoch}`} sheets={[{ name: "CV", rows: cv.data.rows }]} /></Group>
                </>
              )}
            </Paper>
            <Paper withBorder radius="md" p="sm">
              <Text fw={600} mb={6}>{t("מול רשת GRID_KRIG שב-MEAS", "Against the GRID_KRIG grid in MEAS")}</Text>
              {!q.data.official.length ? <Text size="sm" c="dimmed">{t("אין רשת GRID_KRIG במסד.", "No GRID_KRIG grid in the DB.")}</Text> : (() => {
                const o = q.data.official;
                const mo = o.map((x) => x.model_minus_official_arcmin);
                const ko = o.map((x) => x.krig_minus_official_arcmin).filter((x): x is number => x !== null);
                const avg = (a: number[]) => a.reduce((s, x) => s + x, 0) / a.length;
                return (
                  <>
                    <Text size="sm">{t("עמודה", "Column")}: {o[0].column} · {o.length} {t("צמתים", "nodes")}</Text>
                    <Text size="sm">{t("מודל − GRID_KRIG", "Model − GRID_KRIG")}: {arcmin(avg(mo), 2)} ({arcmin(Math.min(...mo), 2)} … {arcmin(Math.max(...mo), 2)})</Text>
                    {ko.length > 0 && <Text size="sm">{t("קריגינג − GRID_KRIG", "Kriging − GRID_KRIG")}: {arcmin(avg(ko), 1)} ({arcmin(Math.min(...ko), 1)} … {arcmin(Math.max(...ko), 1)}), {ko.length} {t("צמתים בתוך אזור הנתונים", "nodes inside the data area")}</Text>}
                    {Math.max(...mo.map(Math.abs)) < 1 && (
                      <Alert color="yellow" mt="xs" p="xs">
                        {t("רשת GRID_KRIG כמעט זהה למודל (הפרש קטן מדקה אחת בכל הצמתים), ולכן נראה שהיא חושבה מהמודל ולא מקריגינג של נקודות המדידה. כדאי לבדוק עם עמוס.",
                          "GRID_KRIG is almost identical to the model (less than 1' at every node), so it looks computed from the model rather than kriged from the field points. Worth checking with Amos.")}
                      </Alert>
                    )}
                    <ScrollArea h={170} mt={6}>
                      <Table striped stickyHeader fz="xs">
                        <Table.Thead><Table.Tr><Table.Th>#</Table.Th><Table.Th>lat, lon</Table.Th><Table.Th>GRID_KRIG</Table.Th><Table.Th>{t("קריגינג", "Kriging")}</Table.Th><Table.Th>{t("מודל", "Model")}</Table.Th></Table.Tr></Table.Thead>
                        <Table.Tbody>{o.map((x) => (
                          <Table.Tr key={x.node}><Table.Td>{x.node}</Table.Td><Table.Td className="ltr">{x.lat.toFixed(2)}, {x.lon.toFixed(2)}</Table.Td><Table.Td className="ltr">{x.official.toFixed(4)}</Table.Td>
                            <Table.Td className="ltr">{x.krig === null ? "—" : x.krig.toFixed(4)}</Table.Td><Table.Td className="ltr">{x.model.toFixed(4)}</Table.Td></Table.Tr>
                        ))}</Table.Tbody>
                      </Table>
                    </ScrollArea>
                  </>
                );
              })()}
            </Paper>
          </SimpleGrid>
        </>
      )}

      <Paper withBorder radius="md" p="sm">
        <Text fw={600} mb={6}>{t("רשתות שמורות במסד", "Grids saved in the DB")}</Text>
        <Text size="xs" c="dimmed" mb={6}>
          {t("ב-QGIS: הוסיפו שכבת PostGIS מהטבלה geomag.grid_node (סננו לפי run_id), או טענו את קובץ ה-GeoTIFF.", "In QGIS: add a PostGIS layer from geomag.grid_node (filter by run_id), or load the GeoTIFF file.")}
        </Text>
        {grids.data && grids.data.length ? (
          <ScrollArea h={180}>
            <Table striped stickyHeader fz="xs">
              <Table.Thead><Table.Tr><Table.Th>run_id</Table.Th><Table.Th>{t("נוצר", "Created")}</Table.Th><Table.Th>{t("אפוקה", "Epoch")}</Table.Th><Table.Th>{t("סוג", "Kind")}</Table.Th><Table.Th>{t("מודל", "Model")}</Table.Th><Table.Th>{t("צמתים", "Nodes")}</Table.Th></Table.Tr></Table.Thead>
              <Table.Tbody>{grids.data.map((g) => (
                <Table.Tr key={g.run_id}><Table.Td>{g.run_id}</Table.Td><Table.Td className="ltr">{g.created_at?.slice(0, 16).replace("T", " ")}</Table.Td><Table.Td>{g.epoch}</Table.Td>
                  <Table.Td>{g.kind}{g.note ? ` · ${g.note}` : ""}</Table.Td><Table.Td>{g.model_name ?? g.variogram ?? "—"}</Table.Td><Table.Td>{g.nodes}</Table.Td></Table.Tr>
              ))}</Table.Tbody>
            </Table>
          </ScrollArea>
        ) : <Text size="sm" c="dimmed">—</Text>}
        <Anchor size="xs" href={mapApi.pointsUrl("geojson", p, qc)}>{t("הורדת נקודות השדה כ-GeoJSON לאפוקה הנבחרת", "Download the field points as GeoJSON for the chosen epoch")}</Anchor>
      </Paper>
    </Stack>
  );
}
