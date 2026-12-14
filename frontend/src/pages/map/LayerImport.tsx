import { Alert, Button, FileInput, Group, NumberInput, Paper, ScrollArea, SegmentedControl, Select, SimpleGrid, Stack, Table, Text, TextInput } from "@mantine/core";
import { IconDownload, IconUpload } from "@tabler/icons-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { mapApi, type LayerCheck, type MapParams } from "../../api/client";
import { useQC } from "../../api/qc";
import { useLang } from "../../i18n";

export default function LayerImport({ p }: { p: MapParams }) {
  const { t } = useLang();
  const { qc } = useQC();
  const qcl = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [chk, setChk] = useState<LayerCheck | null>(null);
  const [f, setF] = useState({ name: "", number: "", value: "", kind: "D_dd" as "D_dd" | "delta", epoch: 2024.5, source: "QGIS layer" });
  const check = useMutation({
    mutationFn: (layer?: string) => mapApi.layerCheck(file!, layer),
    onSuccess: (r) => {
      setChk(r);
      const value = r.guess.value ?? r.guess.delta ?? r.numeric_fields[0] ?? "";
      setF((o) => ({ ...o, name: r.guess.name ?? r.fields[0] ?? "", number: r.guess.number ?? "", value, kind: !r.guess.value && r.guess.delta ? "delta" : "D_dd",
        source: r.file.replace(/\.[^.]+$/, "").slice(0, 80) }));
    },
  });
  const commit = useMutation({
    mutationFn: () => mapApi.layerCommit({ layer_id: chk!.layer_id, name_field: f.name, number_field: f.number || null, value_field: f.value, value_kind: f.kind, epoch: f.epoch, source: f.source }, qc),
    onSuccess: () => { setChk(null); qcl.invalidateQueries({ queryKey: ["mappoints"] }); qcl.invalidateQueries({ queryKey: ["krige"] }); },
  });
  const cols = chk ? Object.keys(chk.preview[0] ?? {}).filter((c) => !["itm_e", "itm_n"].includes(c)) : [];

  return (
    <Stack>
      <Paper withBorder radius="md" p="sm">
        <Text fw={600} mb={4}>{t("טעינת שכבת נקודות מ-QGIS", "Load a point layer from QGIS")}</Text>
        <Text size="sm" c="dimmed" mb="sm">
          {t("GeoPackage, Shapefile מכווץ ב-ZIP, GeoJSON, KML, או CSV/Excel עם עמודות E,N (רשת ישראל החדשה) או lon,lat. מערכת הקואורדינטות נקראת מהקובץ; אם אין, מספרים גדולים נחשבים ITM.",
            "GeoPackage, zipped Shapefile, GeoJSON, KML, or CSV/Excel with E,N (Israeli TM) or lon,lat columns. The CRS is read from the file; without one, large numbers are taken as ITM.")}
        </Text>
        <Group align="end">
          <FileInput w={360} label={t("קובץ שכבה", "Layer file")} value={file} onChange={(x) => { setFile(x); setChk(null); commit.reset(); }}
            accept=".gpkg,.zip,.geojson,.json,.kml,.csv,.xlsx" placeholder={t("בחרו קובץ", "Choose a file")} clearable />
          <Button leftSection={<IconUpload size={16} />} disabled={!file} loading={check.isPending} onClick={() => check.mutate(undefined)}>{t("בדוק", "Check")}</Button>
        </Group>
        {check.error && <Alert color="red" mt="sm">{(check.error as Error).message}</Alert>}
        {commit.data && <Alert color="teal" mt="sm">{t("נשמרו", "Saved")} {commit.data.saved} {t("נקודות", "points")}{commit.data.skipped ? ` · ${t("דולגו", "skipped")} ${commit.data.skipped} ${t("(בלי ערך או מחוץ לטווח 0–15°)", "(no value or outside 0–15°)")}` : ""}. {t("הן מופיעות עכשיו במפה ובקריגינג.", "They now appear on the map and in kriging.")}</Alert>}
      </Paper>

      {chk && (
        <Paper withBorder radius="md" p="sm">
          <Group justify="space-between" mb="xs">
            <Text fw={600}>{chk.file} · {chk.n} {t("נקודות", "points")}</Text>
            <Text size="xs" c="dimmed" className="ltr">{chk.bbox.map((x) => x.toFixed(3)).join(", ")}</Text>
          </Group>
          {chk.layers.length > 1 && (
            <Select w={300} mb="sm" label={t("שכבה בקובץ", "Layer in file")} data={chk.layers} placeholder={chk.layers[0]} onChange={(v) => v && check.mutate(v)} />
          )}
          <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
            <Select label={t("שדה שם", "Name field")} data={chk.fields} value={f.name} onChange={(v) => setF({ ...f, name: v ?? "" })} allowDeselect={false} />
            <Select label={t("שדה מספר (רשות)", "Number field (optional)")} data={chk.fields} value={f.number || null} onChange={(v) => setF({ ...f, number: v ?? "" })} clearable />
            <Select label={t("שדה ערך", "Value field")} data={chk.numeric_fields} value={f.value || null} onChange={(v) => setF({ ...f, value: v ?? "" })} allowDeselect={false} />
            <div>
              <Text size="sm" fw={500} mb={4}>{t("הערך הוא", "The value is")}</Text>
              <SegmentedControl fullWidth value={f.kind} onChange={(v) => setF({ ...f, kind: v as "D_dd" | "delta" })}
                data={[{ value: "D_dd", label: t("דקלינציה (°)", "Declination (°)") }, { value: "delta", label: t("הפרש מבר גיורא (°)", "Delta from Bar Giora (°)") }]} />
            </div>
            <NumberInput label={t("אפוקת המדידה", "Measurement epoch")} value={f.epoch} min={1900} max={2030} step={0.5} decimalScale={2} onChange={(v) => typeof v === "number" && setF({ ...f, epoch: v })} />
            <TextInput label={t("מקור (שם במסד)", "Source (name in DB)")} value={f.source} maxLength={80} onChange={(e) => setF({ ...f, source: e.currentTarget.value })} />
          </SimpleGrid>
          <Text size="xs" c="dimmed" mt={6}>
            {f.kind === "delta"
              ? t("D של כל נקודה = הממוצע השנתי של בר גיורא באפוקה + ההפרש.", "Each point's D = the Bar Giora annual mean at the epoch + the delta.")
              : t("ההפרש מבר גיורא יחושב מהממוצע השנתי באפוקה. נקודה עם אותו שם ומספר מתעדכנת.", "The delta from Bar Giora is computed from the annual mean at the epoch. A point with the same name and number is updated.")}
          </Text>
          <ScrollArea h={260} mt="sm">
            <Table striped stickyHeader fz="xs">
              <Table.Thead><Table.Tr>{cols.map((c) => <Table.Th key={c}>{c}</Table.Th>)}</Table.Tr></Table.Thead>
              <Table.Tbody>{chk.preview.slice(0, 200).map((r, i) => (
                <Table.Tr key={i}>{cols.map((c) => { const v = r[c]; return <Table.Td key={c} className={typeof v === "number" ? "ltr" : undefined}>{typeof v === "number" ? (Number.isInteger(v) ? v : v.toFixed(5)) : String(v ?? "")}</Table.Td>; })}</Table.Tr>
              ))}</Table.Tbody>
            </Table>
          </ScrollArea>
          <Group justify="flex-end" mt="sm">
            {commit.error && <Text size="sm" c="red">{(commit.error as Error).message}</Text>}
            <Button color="teal" disabled={!f.name || !f.value} loading={commit.isPending} onClick={() => commit.mutate()}>{t(`שמור ${chk.n} נקודות במסד`, `Save ${chk.n} points to the DB`)}</Button>
          </Group>
        </Paper>
      )}

      <Paper withBorder radius="md" p="sm">
        <Text fw={600} mb={4}>{t("ייצוא נקודות השדה ל-QGIS", "Export the field points to QGIS")}</Text>
        <Text size="sm" c="dimmed" mb="xs">{t(`הערכים מועברים לאפוקה ${p.epoch} ולמודל שנבחרו למעלה.`, `Values are carried to epoch ${p.epoch} and the model chosen above.`)}</Text>
        <Group gap="xs">
          {(["geojson", "csv", "xlsx"] as const).map((fmt) => (
            <Button key={fmt} component="a" href={mapApi.pointsUrl(fmt, p, qc)} size="xs" variant="light" leftSection={<IconDownload size={14} />}>{fmt === "xlsx" ? "Excel" : fmt.toUpperCase()}</Button>
          ))}
        </Group>
      </Paper>
    </Stack>
  );
}
