import { Alert, Badge, Button, FileButton, Group, Paper, ScrollArea, Select, Stack, Table, Text, Title } from "@mantine/core";
import { IconFileImport } from "@tabler/icons-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { importApi, type TableCheck } from "../../api/client";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

export default function ImportData() {
  const { t } = useLang();
  const qcl = useQueryClient();
  const [station, setStation] = useState("BGY");
  const [check, setCheck] = useState<TableCheck | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const chk = useMutation({ mutationFn: (f: File) => importApi.tableCheck(f, station), onSuccess: (r) => { setCheck(r); setDone(null); } });
  const commit = useMutation({ mutationFn: () => importApi.tableCommit(check!.import_id), onSuccess: (r) => { setDone(t(`נוספו ${r.inserted} קריאות.`, `${r.inserted} readings added.`)); setCheck(null); qcl.invalidateQueries(); } });
  const meas = useMutation({ mutationFn: importApi.meas, onSuccess: () => qcl.invalidateQueries() });
  return (
    <Stack>
      <Paper withBorder radius="md" p="md">
        <Title order={5}>{t("טבלת מדידות (Excel / CSV)", "Measurement table (Excel / CSV)")}</Title>
        <Text size="sm" c="dimmed" mb="sm">
          {t("כל טבלה עם עמודת תאריך ועמודת דקלינציה (עשרוני, או D, M, S). אפשר גם עמודות שעה, מודד, תחנה והערה. שורות בלי עמודת תחנה ייכנסו לתחנה שנבחרה. כפילויות מדולגות.",
            "Any table with a date column and a declination column (decimal, or D, M, S). Optional time, observer, station and note columns. Rows without a station column go to the selected station. Duplicates are skipped.")}
        </Text>
        <Group align="flex-end">
          <Select w={180} label={t("תחנה", "Station")} value={station} onChange={(v) => v && setStation(v)} allowDeselect={false}
            data={[{ value: "BGY", label: t("בר גיורא", "Bar Giora") }, { value: "EILAT", label: t("אילת", "Eilat") }, { value: "HERMON", label: t("חרמון", "Hermon") }, { value: "AMATZIA", label: t("אמציה", "Amatzia") }]} />
          <FileButton accept=".xlsx,.xls,.xlsm,.csv" onChange={(f) => f && chk.mutate(f)}>
            {(p) => <Button {...p} leftSection={<IconFileImport size={16} />} loading={chk.isPending}>{t("בחירת קובץ", "Choose file")}</Button>}
          </FileButton>
        </Group>
        {(chk.error || commit.error) && <ErrorBox error={chk.error ?? commit.error} hint={false} />}
        {done && <Alert color="teal" mt="sm">{done}</Alert>}
        {check && (
          <Stack mt="sm" gap="xs">
            <Group gap="xs">
              {check.summary.map((s) => <Badge key={s.station} variant="light">{s.station}: {s.new} {t("חדשות מתוך", "new of")} {s.n} · {s.first.slice(0, 10)} – {s.last.slice(0, 10)}</Badge>)}
            </Group>
            <ScrollArea h={240}>
              <Table striped stickyHeader>
                <Table.Thead><Table.Tr><Table.Th>{t("תחנה", "Station")}</Table.Th><Table.Th>{t("זמן", "Time")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("מודד", "Observer")}</Table.Th><Table.Th /></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {check.preview.map((r, i) => (
                    <Table.Tr key={i}><Table.Td>{r.station}</Table.Td><Table.Td className="ltr">{r.datetime.replace("T", " ").slice(0, 16)}</Table.Td>
                      <Table.Td className="ltr">{r.D_dd.toFixed(5)}</Table.Td><Table.Td>{r.observer ?? ""}</Table.Td>
                      <Table.Td>{r.exists && <Badge size="xs" color="gray">{t("קיים", "exists")}</Badge>}</Table.Td></Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
            <Group><Button loading={commit.isPending} disabled={!check.summary.some((s) => s.new)} onClick={() => commit.mutate()}>{t("הוסף למסד", "Add to the database")}</Button></Group>
          </Stack>
        )}
      </Paper>
      <Paper withBorder radius="md" p="md">
        <Title order={5}>{t("קובץ MEAS שלם", "Whole MEAS workbook")}</Title>
        <Text size="sm" c="dimmed" mb="sm">{t("ייבוא ראשוני או עותק מעודכן של MEAS: קריאות, סדרה היסטורית, נקודות QGIS, רשתות וטולרנסים. ייבוא חוזר בטוח: קריאות חדשות נוספות, ושינויי \"פסול\" והערות שעשית באקסל בקריאות קיימות נקלטים למסד (updated_from_excel, ונרשמים ביומן). החלטות שקיבלת בדשבורד לא נדרסות.", "Initial migration or an updated MEAS copy: readings, historic series, QGIS points, grids and tolerances. Safe to repeat: new readings are added, and \"excluded\" flags and notes you changed in Excel for existing readings are taken over (updated_from_excel, logged). Decisions made in the dashboard are never overwritten.")}</Text>
        <FileButton accept=".xlsx,.xlsm" onChange={(f) => f && meas.mutate(f)}>
          {(p) => <Button {...p} variant="light" leftSection={<IconFileImport size={16} />} loading={meas.isPending}>{t("ייבוא MEAS", "Import MEAS")}</Button>}
        </FileButton>
        {meas.error && <ErrorBox error={meas.error} hint={false} />}
        {meas.data && (
          <Alert color="teal" mt="sm">
            {Object.entries(meas.data.result).map(([k, v]) => `${k}: ${v}`).join(" · ")}
            {meas.data.issues.length > 0 && <ul style={{ margin: "4px 0 0" }}>{meas.data.issues.map((i) => <li key={i}>{i}</li>)}</ul>}
          </Alert>
        )}
      </Paper>
    </Stack>
  );
}
