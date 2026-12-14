import { Alert, Badge, Button, Grid, Group, Paper, ScrollArea, SegmentedControl, Select, Stack, Table, Text, TextInput } from "@mantine/core";
import { IconPhoto, IconX } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { Map as MLMap, NavigationControl, Popup, ScaleControl, setWorkerUrl, type GeoJSONSource, type ImageSource, type MapMouseEvent } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// MapLibre finds its worker next to its own module; after bundling that path is gone, so point it at the copied file.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useEffect, useMemo, useRef, useState } from "react";
import { mapApi, type FieldPoint, type KrigeRes, type MapParams } from "../../api/client";
import { arcmin, deg } from "../../api/format";
import { useQC } from "../../api/qc";
import ExportBar from "../../components/ExportBar";
import { color, css, gridImage, range, type Scale } from "../../components/map/colors";
import Legend from "../../components/map/Legend";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";
import type { KrigeOpts } from "../MapPage";

setWorkerUrl(workerUrl);

type Overlay = "none" | "krig" | "model" | "delta_arcmin" | "sigma_arcmin";
type ColorBy = "D_epoch" | "resid_arcmin" | "krig_minus_meas_arcmin";
type Feat = { type: "Feature"; geometry: { type: "Point" | "LineString"; coordinates: number[] | number[][] }; properties: Record<string, unknown> };
interface Sel { lat: number; lon: number; value: number | null; label: string }

const STATION_NAMES: Record<string, [string, string]> = { BGY: ["בר גיורא", "Bar Giora"], EILAT: ["אילת", "Eilat"], HERMON: ["חרמון", "Hermon"], AMATZIA: ["אמציה", "Amatzia"] };

export default function MapView({ p, k }: { p: MapParams; k: KrigeOpts }) {
  const { t, lang } = useLang();
  const { qc } = useQC();
  const [overlay, setOverlay] = useState<Overlay>("none");
  const [colorBy, setColorBy] = useState<ColorBy>("D_epoch");
  const [sel, setSel] = useState<Sel[]>([]);
  const [filter, setFilter] = useState("");
  const cfg = useQuery({ queryKey: ["mapcfg"], queryFn: mapApi.config, staleTime: Infinity });
  const pts = useQuery({ queryKey: ["mappoints", p, qc], queryFn: () => mapApi.points(p, qc) });
  const needKrige = overlay !== "none" || colorBy === "krig_minus_meas_arcmin";
  const kr = useQuery({ queryKey: ["krige", p, k, qc], queryFn: () => mapApi.krige({ ...p, ...k }, qc), enabled: needKrige, retry: false });
  const cmp = useQuery({
    queryKey: ["mapcmp", sel, p.model, p.epoch],
    queryFn: () => mapApi.compare({ a: sel[0], b: sel[1], model: p.model, epoch: p.epoch }),
    enabled: sel.length === 2,
  });

  const points: FieldPoint[] = useMemo(() => {
    const base = pts.data?.points ?? [];
    if (colorBy !== "krig_minus_meas_arcmin" || !kr.data) return base;
    const byId = new Map(kr.data.points.map((x) => [x.point_id, x]));
    return base.map((x) => ({ ...x, ...byId.get(x.point_id) }));
  }, [pts.data, kr.data, colorBy]);

  const scaleFor = (c: ColorBy): Scale => (c === "D_epoch" ? "seq" : "div");
  const ptRange = useMemo(() => range(points.map((x) => (x[colorBy] as number) ?? NaN), scaleFor(colorBy)), [points, colorBy]);
  const ovScale: Scale = overlay === "delta_arcmin" ? "div" : "seq";
  const ovRange = useMemo<[number, number] | null>(() => {
    if (overlay === "none" || !kr.data) return null;
    return range((kr.data[overlay] as (number | null)[][]).flat().map((v) => v ?? NaN), ovScale);
  }, [overlay, kr.data, ovScale]);

  // ---------------------------------------------------------------- map setup
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<MLMap | null>(null);
  const [ready, setReady] = useState(false);
  const clickRef = useRef<(e: MapMouseEvent) => void>(() => {});

  useEffect(() => {
    if (!box.current || !cfg.data || map.current) return;
    const c = cfg.data;
    const m = new MLMap({
      container: box.current,
      style: {
        version: 8,
        sources: c.tiles ? { base: { type: "raster", tiles: [c.tiles], tileSize: 256, attribution: c.attribution, maxzoom: 19 } } : {},
        layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef1f4" } },
          ...(c.tiles ? [{ id: "base", type: "raster" as const, source: "base" }] : [])],
      },
      bounds: [[c.bbox[0], c.bbox[1]], [c.bbox[2], c.bbox[3]]],
      fitBoundsOptions: { padding: 20 },
      canvasContextAttributes: { preserveDrawingBuffer: true },
    });
    m.addControl(new NavigationControl({ showCompass: false }), "top-left");
    m.addControl(new ScaleControl({ unit: "metric" }), "bottom-left");
    m.on("load", () => {
      m.addSource("pts", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addSource("stations", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addSource("sel", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      m.addLayer({ id: "pts", type: "circle", source: "pts", paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, 4.5, 10, 8], "circle-color": ["get", "color"],
        "circle-stroke-color": "#222", "circle-stroke-width": 0.8 } });
      m.addLayer({ id: "stations", type: "circle", source: "stations", paint: {
        "circle-radius": 8, "circle-color": "#e8590c", "circle-stroke-color": "#fff", "circle-stroke-width": 2.5 } });
      m.addLayer({ id: "sel-line", type: "line", source: "sel", filter: ["==", ["geometry-type"], "LineString"], paint: { "line-color": "#c2255c", "line-width": 2, "line-dasharray": [2, 1] } });
      m.addLayer({ id: "sel", type: "circle", source: "sel", filter: ["==", ["geometry-type"], "Point"], paint: {
        "circle-radius": 11, "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": "#c2255c", "circle-stroke-width": 3 } });
      m.addLayer({ id: "sel-label", type: "symbol", source: "sel", filter: ["==", ["geometry-type"], "Point"],
        layout: { "text-field": ["get", "tag"], "text-size": 13, "text-offset": [0, -1.6], "text-font": [] },
        paint: { "text-color": "#c2255c", "text-halo-color": "#fff", "text-halo-width": 2 } });
      setReady(true);
    });
    const popup = new Popup({ closeButton: false, closeOnClick: false, offset: 10 });
    m.on("mousemove", "pts", (e) => {
      m.getCanvas().style.cursor = "pointer";
      const f = e.features?.[0];
      if (f) popup.setLngLat(e.lngLat).setHTML(String(f.properties.html)).addTo(m);
    });
    m.on("mouseleave", "pts", () => { m.getCanvas().style.cursor = ""; popup.remove(); });
    m.on("click", (e: MapMouseEvent) => clickRef.current(e));
    map.current = m;
    return () => { m.remove(); map.current = null; setReady(false); };
  }, [cfg.data]);

  clickRef.current = (e) => {
    const m = map.current!;
    const f = m.queryRenderedFeatures(e.point, { layers: ["pts", "stations"] })[0];
    let s: Sel;
    if (f && f.layer.id === "pts") {
      const pt = points.find((x) => x.point_id === f.properties.point_id)!;
      s = { lat: pt.lat, lon: pt.lon, value: pt.D_epoch, label: pt.name };
    } else if (f) {
      const code = f.properties.code as string;
      const c = (f.geometry as unknown as { coordinates: [number, number] }).coordinates;
      s = { lat: c[1], lon: c[0], value: null, label: STATION_NAMES[code] ? t(...STATION_NAMES[code]) : code };
    } else {
      s = { lat: e.lngLat.lat, lon: e.lngLat.lng, value: null, label: `${e.lngLat.lat.toFixed(4)}, ${e.lngLat.lng.toFixed(4)}` };
    }
    setSel((old) => (old.length >= 2 ? [s] : [...old, s]));
  };

  // points
  useEffect(() => {
    if (!ready || !map.current) return;
    const [lo, hi] = ptRange;
    const sc = scaleFor(colorBy);
    const fmt = (v: number | null | undefined, d = 4) => (v === null || v === undefined ? "—" : v.toFixed(d));
    (map.current.getSource("pts") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: points.map((x) => {
        const v = x[colorBy] as number | undefined;
        return {
          type: "Feature", geometry: { type: "Point", coordinates: [x.lon, x.lat] },
          properties: {
            point_id: x.point_id,
            color: v === undefined || v === null || !Number.isFinite(v) ? "#999" : css(color(sc, (v - lo) / (hi - lo))),
            html: `<div dir="${lang === "he" ? "rtl" : "ltr"}" style="font-size:12px"><b>${esc(x.name)}</b> #${x.number ?? ""}<br/>` +
              `${t("נמדד", "Measured")} (${x.epoch}): ${fmt(x.D_meas)}°<br/>${t("באפוקה", "At epoch")}: ${fmt(x.D_epoch)}°<br/>` +
              `${t("מודל", "Model")}: ${fmt(x.model_D)}°<br/>${t("נמדד − מודל", "Measured − model")}: ${fmt(x.resid_arcmin, 1)}'` +
              (x.krig_minus_meas_arcmin !== undefined ? `<br/>${t("קריגינג − נמדד", "Kriging − measured")}: ${fmt(x.krig_minus_meas_arcmin, 1)}'` : "") + "</div>",
          },
        };
      }),
    });
  }, [ready, points, colorBy, ptRange, lang, t]);

  // stations
  useEffect(() => {
    if (!ready || !map.current || !pts.data) return;
    (map.current.getSource("stations") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: pts.data.stations.filter((s) => s.code === "BGY" || s.n > 0).map((s) => ({
        type: "Feature", geometry: { type: "Point", coordinates: [s.lon, s.lat] }, properties: { code: s.code } })),
    });
  }, [ready, pts.data]);

  // selection
  useEffect(() => {
    if (!ready || !map.current) return;
    const feats: Feat[] = sel.map((s, i) => ({ type: "Feature", geometry: { type: "Point", coordinates: [s.lon, s.lat] }, properties: { tag: i ? "B" : "A" } }));
    if (sel.length === 2) feats.push({ type: "Feature", geometry: { type: "LineString", coordinates: sel.map((s) => [s.lon, s.lat]) }, properties: {} });
    (map.current.getSource("sel") as GeoJSONSource).setData({ type: "FeatureCollection", features: feats } as never);
  }, [ready, sel]);

  // grid overlay
  useEffect(() => {
    const m = map.current;
    if (!ready || !m) return;
    const has = !!m.getSource("grid");
    if (overlay === "none" || !kr.data || !ovRange) {
      if (has) { m.removeLayer("grid"); m.removeSource("grid"); }
      return;
    }
    const d = kr.data as KrigeRes;
    const img = gridImage(d.lon, d.lat, d[overlay], ovScale, ovRange);
    if (has) (m.getSource("grid") as ImageSource).updateImage(img);
    else {
      m.addSource("grid", { type: "image", ...img });
      m.addLayer({ id: "grid", type: "raster", source: "grid", paint: { "raster-opacity": 0.85, "raster-resampling": "linear" } }, "pts");
    }
  }, [ready, overlay, kr.data, ovRange, ovScale]);

  const flyTo = (x: FieldPoint) => {
    map.current?.flyTo({ center: [x.lon, x.lat], zoom: Math.max(map.current.getZoom(), 8) });
    setSel((old) => { const s = { lat: x.lat, lon: x.lon, value: x.D_epoch, label: x.name }; return old.length >= 2 ? [s] : [...old, s]; });
  };

  if (cfg.error) return <ErrorBox error={cfg.error} />;
  const OV_LABEL: Record<Overlay, string> = {
    none: t("ללא", "None"), krig: t("קריגינג D", "Kriging D"), model: t("מודל D", "Model D"),
    delta_arcmin: t("מודל − קריגינג", "Model − kriging"), sigma_arcmin: t("אי-ודאות קריגינג", "Kriging σ"),
  };
  const CB_LABEL: Record<ColorBy, string> = { D_epoch: t("D באפוקה", "D at epoch"), resid_arcmin: t("נמדד − מודל", "Measured − model"), krig_minus_meas_arcmin: t("קריגינג − נמדד", "Kriging − measured") };
  const shown = points.filter((x) => !filter || x.name.toLowerCase().includes(filter.toLowerCase()) || String(x.number) === filter);
  const unit = (o: Overlay | ColorBy) => (o === "krig" || o === "model" || o === "D_epoch" ? "°" : "'");

  return (
    <Grid>
      <Grid.Col span={{ base: 12, lg: 8 }}>
        <Paper withBorder radius="md" p="xs">
          <Group justify="space-between" mb="xs" wrap="wrap">
            <Group gap="xs" wrap="wrap">
              <Text size="sm">{t("שכבת רשת:", "Grid layer:")}</Text>
              <SegmentedControl size="xs" value={overlay} onChange={(v) => setOverlay(v as Overlay)}
                data={(Object.keys(OV_LABEL) as Overlay[]).map((v) => ({ value: v, label: OV_LABEL[v] }))} />
            </Group>
            <Group gap="xs">
              <Select size="xs" w={180} value={colorBy} allowDeselect={false} onChange={(v) => v && setColorBy(v as ColorBy)}
                data={(Object.keys(CB_LABEL) as ColorBy[]).map((v) => ({ value: v, label: `${t("צבע נקודות", "Points")}: ${CB_LABEL[v]}` }))} />
              <Button size="xs" variant="light" leftSection={<IconPhoto size={16} />}
                onClick={() => { const a = document.createElement("a"); a.href = map.current!.getCanvas().toDataURL("image/png"); a.download = `map_${p.epoch}.png`; a.click(); }}>PNG</Button>
            </Group>
          </Group>
          <div style={{ position: "relative" }}>
            <div ref={box} style={{ height: 620, borderRadius: 6, overflow: "hidden" }} dir="ltr" />
            {(pts.isLoading || (needKrige && kr.isFetching)) && <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", pointerEvents: "none" }}><Loading h={80} /></div>}
            <div style={{ position: "absolute", bottom: 28, right: 8, display: "flex", flexDirection: "column", gap: 6 }}>
              {ovRange && <Legend title={OV_LABEL[overlay]} scale={ovScale} range={ovRange} unit={unit(overlay)} />}
              <Legend title={`${t("נקודות", "Points")}: ${CB_LABEL[colorBy]}`} scale={scaleFor(colorBy)} range={ptRange} unit={unit(colorBy)} />
            </div>
          </div>
          {!cfg.data?.tiles && <Text size="xs" c="dimmed" mt={4}>{t("מפת רקע כבויה (config.ini → [map] tiles_url).", "Base map is off (config.ini → [map] tiles_url).")}</Text>}
          {needKrige && kr.error && <Alert color="red" mt="xs">{(kr.error as Error).message}</Alert>}
          {pts.error && <ErrorBox error={pts.error} />}
        </Paper>
      </Grid.Col>
      <Grid.Col span={{ base: 12, lg: 4 }}>
        <Stack>
          <Paper withBorder radius="md" p="sm">
            <Group justify="space-between" mb={6}>
              <Text fw={600}>{t("השוואת שתי נקודות", "Compare two points")}</Text>
              {sel.length > 0 && <Button size="compact-xs" variant="subtle" leftSection={<IconX size={14} />} onClick={() => setSel([])}>{t("נקה", "Clear")}</Button>}
            </Group>
            {sel.length < 2 && <Text size="sm" c="dimmed">{t("לחצו על נקודה (או על כל מקום במפה) לבחירת A ואחר כך B.", "Click a point (or anywhere on the map) to pick A, then B.")}</Text>}
            {sel.map((s, i) => (
              <Text key={i} size="sm"><Badge size="sm" color="pink" mr={6}>{i ? "B" : "A"}</Badge>{s.label}{s.value !== null && <> · {deg(s.value)}</>}</Text>
            ))}
            {cmp.data && (
              <Table mt="xs" withRowBorders={false} verticalSpacing={2} fz="sm">
                <Table.Tbody>
                  <Row k={t("מרחק", "Distance")} v={`${cmp.data.distance_km.toFixed(2)} km`} />
                  <Row k={t("אזימוט A→B", "Azimuth A→B")} v={`${cmp.data.azimuth_deg.toFixed(1)}°`} />
                  {cmp.data.value_diff_arcmin !== undefined && <Row k={t("הפרש נמדד B−A", "Measured diff B−A")} v={arcmin(cmp.data.value_diff_arcmin, 2)} />}
                  <Row k={`${t("מודל", "Model")} ${cmp.data.model} A / B`} v={`${cmp.data.model_a.toFixed(4)}° / ${cmp.data.model_b.toFixed(4)}°`} />
                  <Row k={t("הפרש מודל B−A", "Model diff B−A")} v={arcmin(cmp.data.model_diff_arcmin, 2)} />
                  {cmp.data.resid_a_arcmin !== undefined && <Row k={t("נמדד − מודל A", "Measured − model A")} v={arcmin(cmp.data.resid_a_arcmin, 1)} />}
                  {cmp.data.resid_b_arcmin !== undefined && <Row k={t("נמדד − מודל B", "Measured − model B")} v={arcmin(cmp.data.resid_b_arcmin, 1)} />}
                  {cmp.data.gradient_arcmin_per_km !== undefined && <Row k={t("גרדיאנט נמדד", "Measured gradient")} v={`${cmp.data.gradient_arcmin_per_km.toFixed(3)} '/km`} />}
                </Table.Tbody>
              </Table>
            )}
            {cmp.data && (
              <Group justify="flex-end" mt={6}>
                <ExportBar filename="point_compare" sheets={[{ name: "COMPARE", rows: [{ A: sel[0].label, A_lat: sel[0].lat, A_lon: sel[0].lon, B: sel[1].label, B_lat: sel[1].lat, B_lon: sel[1].lon, epoch: p.epoch, ...cmp.data }] }]} />
              </Group>
            )}
          </Paper>
          <Paper withBorder radius="md" p="sm">
            <Group justify="space-between" mb={6}>
              <Text fw={600}>{t("נקודות שדה", "Field points")} <Text span c="dimmed" size="sm">({points.length})</Text></Text>
              <ExportBar filename={`field_points_${p.epoch}`} sheets={[{ name: "POINTS", rows: points as unknown as Record<string, unknown>[] }]} />
            </Group>
            <TextInput size="xs" placeholder={t("חיפוש לפי שם או מספר", "Search by name or number")} value={filter} onChange={(e) => setFilter(e.currentTarget.value)} mb={6} />
            <ScrollArea h={330}>
              <Table striped highlightOnHover stickyHeader fz="xs">
                <Table.Thead><Table.Tr><Table.Th>#</Table.Th><Table.Th>{t("שם", "Name")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("−מודל", "−model")}</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {shown.map((x) => (
                    <Table.Tr key={x.point_id} style={{ cursor: "pointer" }} onClick={() => flyTo(x)}>
                      <Table.Td>{x.number}</Table.Td><Table.Td>{x.name}</Table.Td>
                      <Table.Td className="ltr">{x.D_epoch.toFixed(4)}°</Table.Td><Table.Td className="ltr">{arcmin(x.resid_arcmin, 1)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          </Paper>
        </Stack>
      </Grid.Col>
    </Grid>
  );
}

const esc = (v: unknown) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

const Row = ({ k, v }: { k: string; v: string }) => (
  <Table.Tr><Table.Td c="dimmed">{k}</Table.Td><Table.Td className="ltr" fw={500}>{v}</Table.Td></Table.Tr>
);
