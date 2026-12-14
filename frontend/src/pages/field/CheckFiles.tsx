import { Alert, Badge, Button, Checkbox, Code, FileButton, Group, Paper, ScrollArea, SimpleGrid, Stack, Table, Text, TextInput, Tooltip } from "@mantine/core";
import { IconFolderSearch, IconRefresh, IconUpload } from "@tabler/icons-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { raw, type RawBatch, type RawFile, type SyncRes } from "../../api/client";
import { arcmin, dateHe } from "../../api/format";
import StatCard from "../../components/StatCard";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

const STATUS: Record<string, { he: string; en: string; color: string }> = {
  new: { he: "חדש", en: "New", color: "teal" },
  new_set: { he: "מערכה חדשה לתאריך קיים", en: "New set, date exists", color: "teal" },
  exists: { he: "כבר במסד", en: "Already in DB", color: "gray" },
  exists_diff: { he: "במסד בערך שונה", en: "In DB with another value", color: "orange" },
  renamed_twin: { he: "במסד בשם אחר", en: "In DB under another name", color: "red" },
};

// default selection: new files without a blocking warning
const defaultPick = (f: RawFile) => !f.error && !f.blocking && !!f.date && (f.status === "new" || f.status === "new_set" || f.status === null);

export default function CheckFiles() {
  const { t, lang } = useLang();
  const qcl = useQueryClient();
  const [batch, setBatch] = useState<RawBatch | null>(null);
  const [pick, setPick] = useState<Set<number>>(new Set());
  const [dates, setDates] = useState<Record<number, string>>({});
  const [observer, setObserver] = useState("");
  const [saved, setSaved] = useState<string | null>(null);
  const [syncRes, setSyncRes] = useState<SyncRes | null>(null);

  const load = (b: RawBatch) => {
    setBatch(b); setDates({}); setSaved(null); setSyncRes(null);
    setPick(new Set(b.files.filter(defaultPick).map((f) => f.idx)));
  };
  const check = useMutation({ mutationFn: raw.check, onSuccess: load });
  const scan = useMutation({ mutationFn: raw.scanFolder, onSuccess: load });
  const sync = useMutation({ mutationFn: raw.sync, onSuccess: (r) => { setSyncRes(r); setBatch(null); qcl.invalidateQueries(); } });
  const commit = useMutation({
    mutationFn: () => raw.commit(batch!.batch_id, [...pick], Object.fromEntries(Object.entries(dates).filter(([, v]) => v)), observer || null),
    onSuccess: (r) => {
      setSaved(t(`נשמרו ${r.saved_files} קבצים, ${r.new_readings} קריאות חדשות במסד.`, `Saved ${r.saved_files} files, ${r.new_readings} new readings in the DB.`));
      setBatch(null); qcl.invalidateQueries();
    },
  });
  const busy = check.isPending || scan.isPending || sync.isPending;
  const err = check.error ?? scan.error ?? sync.error ?? commit.error;
  const toggle = (i: number) => setPick((p) => { const n = new Set(p); if (n.has(i)) n.delete(i); else n.add(i); return n; });

  return (
    <Stack>
      <Paper withBorder p="md" radius="md">
        <Group justify="space-between" wrap="wrap">
          <Text size="sm" c="dimmed" maw={640}>
            {t("בחרו קבצי bgyDDMMYY.inN.xlsx (או ZIP של תיקיות שנה/תאריך), או סרקו את תיקיית המדידות שמוגדרת ב-config.ini. הקבצים נבדקים לפני שמירה. שום דבר לא נשמר עד שלוחצים \"שמור\".",
              "Pick bgyDDMMYY.inN.xlsx files (or a ZIP of year/date folders), or scan the measurement folder set in config.ini. Files are checked first; nothing is saved until you press \"Save\".")}
          </Text>
          <Group gap="xs">
            <FileButton multiple accept=".xlsx,.xlsm,.zip" onChange={(f) => f.length && check.mutate(f)}>
              {(props) => <Button {...props} leftSection={<IconUpload size={16} />} loading={check.isPending} disabled={busy}>{t("בחירת קבצים", "Choose files")}</Button>}
            </FileButton>
            <Button variant="light" leftSection={<IconFolderSearch size={16} />} loading={scan.isPending} disabled={busy} onClick={() => scan.mutate()}>
              {t("סריקת תיקיית המדידות", "Scan measurement folder")}
            </Button>
            <Tooltip label={t("כמו בהפעלה מה-bat: שומר קבצים תקינים ומעכב חשודים", "Same as the .bat start-up: saves clean files, holds suspicious ones")}>
              <Button variant="default" leftSection={<IconRefresh size={16} />} loading={sync.isPending} disabled={busy} onClick={() => sync.mutate()}>
                {t("סנכרון אוטומטי", "Auto sync")}
              </Button>
            </Tooltip>
          </Group>
        </Group>
      </Paper>

      {err && <ErrorBox error={err} hint={false} />}
      {saved && <Alert color="teal">{saved}</Alert>}
      {syncRes && (
        <Alert color={syncRes.held ? "orange" : "teal"} title={t("סנכרון הסתיים", "Sync finished")}>
          {t(`${syncRes.files} קבצים בתיקייה · ${syncRes.new_files} נשמרו · ${syncRes.new_readings} קריאות חדשות · ${syncRes.held} מעוכבים`,
            `${syncRes.files} files in folder · ${syncRes.new_files} saved · ${syncRes.new_readings} new readings · ${syncRes.held} held`)}
          {syncRes.held > 0 && <Text size="sm" mt={4}>{t("את הקבצים המעוכבים בודקים ב\"סריקת תיקיית המדידות\" ומאשרים ידנית.", "Review held files with \"Scan measurement folder\" and approve them manually.")}</Text>}
          {syncRes.log.length > 0 && <Code block mt="xs" className="ltr">{syncRes.log.join("\n")}</Code>}
        </Alert>
      )}

      {batch && batch.files.length === 0 && (
        <Alert color="gray">{t(`אין קבצים חדשים בתיקייה (${batch.files_in_folder ?? 0} קבצים כבר במסד).`, `No new files in the folder (${batch.files_in_folder ?? 0} already in the DB).`)}</Alert>
      )}

      {batch && batch.files.length > 0 && (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
            {batch.daily.map((d) => (
              <StatCard key={d.date} label={`${dateHe(d.date)} · ${t("ממוצע יומי", "daily mean")}`} value={d.D_dms || "—"}
                sub={t(`${d.n_used ?? 0} מתוך ${d.n_files} מערכות · פיזור ${d.spread_arcmin?.toFixed(2) ?? "—"}'`, `${d.n_used ?? 0} of ${d.n_files} sets · spread ${d.spread_arcmin?.toFixed(2) ?? "—"}'`)} />
            ))}
          </SimpleGrid>
          <Paper withBorder radius="md">
            <ScrollArea>
              <Table striped highlightOnHover verticalSpacing="xs" miw={1100}>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th />
                    <Table.Th>{t("קובץ", "File")}</Table.Th>
                    <Table.Th>{t("תאריך", "Date")}</Table.Th>
                    <Table.Th>{t("שעה", "Time")}</Table.Th>
                    <Table.Th>D</Table.Th>
                    <Table.Th>{t("סטייה מהיום", "Off day median")}</Table.Th>
                    <Table.Th>{t("מצב", "Status")}</Table.Th>
                    <Table.Th>{t("הערות ובדיקות", "Checks")}</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {batch.files.map((f) => {
                    const st = f.status ? STATUS[f.status] : null;
                    return (
                      <Table.Tr key={f.idx} bg={f.blocking ? "var(--mantine-color-red-light)" : undefined}>
                        <Table.Td><Checkbox checked={pick.has(f.idx)} disabled={!!f.error} onChange={() => toggle(f.idx)} aria-label={f.file} /></Table.Td>
                        <Table.Td>
                          <Text size="sm" className="ltr">{f.file}</Text>
                          {f.folder && <Text size="xs" c="dimmed" className="ltr">{f.folder}</Text>}
                        </Table.Td>
                        <Table.Td>
                          <TextInput size="xs" type="date" className="ltr" w={150} value={dates[f.idx] ?? f.date ?? ""}
                            onChange={(e) => setDates({ ...dates, [f.idx]: e.currentTarget.value })}
                            error={!f.date && !dates[f.idx] ? t("חסר תאריך", "No date") : undefined} />
                          {dates[f.idx] && dates[f.idx] !== f.date && <Text size="xs" c="orange">{t("תאריך תוקן ידנית", "Date fixed manually")}</Text>}
                        </Table.Td>
                        <Table.Td className="ltr">{f.t_first ?? "—"}</Table.Td>
                        <Table.Td className="ltr">{f.D_dms ?? "—"}<Text size="xs" c="dimmed">{f.D_dd?.toFixed(5)}</Text></Table.Td>
                        <Table.Td>
                          {f.dev_arcmin === null ? "—" : <Badge color={f.use ? "teal" : "red"} variant="light">{arcmin(f.dev_arcmin)}</Badge>}
                          {!f.use && f.date && <Text size="xs" c="red">{t("לא ייכלל בממוצע", "Excluded from mean")}</Text>}
                        </Table.Td>
                        <Table.Td>{st ? <Badge color={st.color} variant="light">{lang === "he" ? st.he : st.en}</Badge> : "—"}</Table.Td>
                        <Table.Td>
                          {f.error && <Text size="xs" c="red">{f.error}</Text>}
                          {f.warnings.map((w, i) => (
                            <Text key={i} size="xs" c={["folder_mismatch", "identical", "renamed_twin", "no_date"].includes(w.code) ? "red" : "orange"}>• {lang === "he" ? w.he : w.en}</Text>
                          ))}
                        </Table.Td>
                      </Table.Tr>
                    );
                  })}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          </Paper>
          <Group justify="space-between">
            <Text size="sm" c="dimmed">
              {t("שורות באדום חשודות בשם קובץ שגוי או בכפילות, ולכן לא נבחרו. אפשר לתקן תאריך ולבחור אותן ידנית.",
                "Red rows look like a wrong file name or a duplicate, so they are not selected. You can fix the date and select them manually.")}
            </Text>
            <Group>
              <TextInput placeholder={t("שם המודד", "Observer name")} value={observer} onChange={(e) => setObserver(e.currentTarget.value)} />
              <Button disabled={pick.size === 0} loading={commit.isPending} onClick={() => commit.mutate()}>
                {t(`שמור ${pick.size} קבצים`, `Save ${pick.size} files`)}
              </Button>
            </Group>
          </Group>
        </>
      )}
    </Stack>
  );
}
