import { Accordion, ActionIcon, Alert, Anchor, Button, Checkbox, FileInput, Group, NumberInput, Paper, ScrollArea, Stack, Table, Tabs, Text, TextInput, Title } from "@mantine/core";
import { IconDownload, IconTrash, IconUpload } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { gemApi, type GemFile, type GemParams } from "../api/client";
import { ErrorBox, Loading } from "../components/States";
import { useLang } from "../i18n";
import SiteCheck from "./gem/SiteCheck";
import GemResultView, { StatusBadge } from "./gem/GemResultView";

const DEFAULT: GemParams = { tol_nT: 10, window_min: 10, min_quality: null, time_offset_h: 0, station: "BGY" };

function Settings({ p, setP }: { p: GemParams; setP: (p: GemParams) => void }) {
  const { t } = useLang();
  return (
    <Group align="end" wrap="wrap">
      <NumberInput w={130} label={t("סף (nT)", "Tolerance (nT)")} value={p.tol_nT} min={1} max={200} onChange={(v) => typeof v === "number" && setP({ ...p, tol_nT: v })} />
      <NumberInput w={150} label={t("חלון נע (דקות)", "Moving window (min)")} value={p.window_min} min={0.5} max={240} step={1} onChange={(v) => typeof v === "number" && setP({ ...p, window_min: v })} />
      <NumberInput w={160} label={t("איכות אות מינ' (sq)", "Min signal quality (sq)")} value={p.min_quality ?? ""} min={0} max={99} placeholder={t("ללא", "none")}
        onChange={(v) => setP({ ...p, min_quality: typeof v === "number" ? v : null })} />
      <NumberInput w={200} label={t("הפרש שעון GEM → שעה מקומית (ש')", "GEM clock → local time (h)")} value={p.time_offset_h} min={-12} max={12} step={1}
        onChange={(v) => typeof v === "number" && setP({ ...p, time_offset_h: v })} />
    </Group>
  );
}

function CheckFiles() {
  const { t } = useLang();
  const qcl = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [p, setP] = useState<GemParams>(DEFAULT);
  const [res, setRes] = useState<{ batch_id: string; files: GemFile[] } | null>(null);
  const [meta, setMeta] = useState<Record<number, { save: boolean; date: string; instrument: string; note: string }>>({});
  const check = useMutation({
    mutationFn: () => gemApi.check(files, p),
    onSuccess: (r) => {
      setRes(r);
      setMeta(Object.fromEntries(r.files.filter((f) => f.idx !== undefined).map((f) => [f.idx!, { save: !!f.date, date: f.date ?? "", instrument: "GSM-19", note: "" }])));
    },
  });
  const toSave = Object.entries(meta).filter(([, m]) => m.save && m.date);
  const commit = useMutation({
    mutationFn: () => gemApi.commit(res!.batch_id, toSave.map(([i, m]) => ({ idx: Number(i), date: m.date, instrument: m.instrument || null, note: m.note || null }))),
    onSuccess: () => qcl.invalidateQueries({ queryKey: ["gemsessions"] }),
  });
  return (
    <Stack>
      <Paper withBorder radius="md" p="sm">
        <Text size="sm" c="dimmed" mb="sm">
          {t("קבצי השדה הכולל של מגנטומטר GEM (GSM-19) בזמן המדידה. הכלל של עמוס: השינוי בשדה צריך להיות בספרה אחת של nT, ו-10 nT ≈ דקת קשת אחת בדקלינציה. כל קובץ נבדק כולו ובחלון נע, וקריאות הדקלינציה של אותו יום מותאמות לשעה שלהן.",
            "Total-field files from the GEM magnetometer (GSM-19) during the measurement. Amos' rule: the field may change by single-digit nT; 10 nT ≈ 1 arc-minute of declination. Each file is checked as a whole and with a moving window, and the same day's declination readings are matched by their time.")}
        </Text>
        <Settings p={p} setP={setP} />
        <Group align="end" mt="sm">
          <FileInput w={380} multiple label={t("קבצי GEM (txt / csv / xlsx)", "GEM files (txt / csv / xlsx)")} value={files} onChange={(f) => { setFiles(f); setRes(null); commit.reset(); }}
            accept=".txt,.csv,.dat,.xlsx,.xls" placeholder={t("בחרו קבצים", "Choose files")} clearable />
          <Button leftSection={<IconUpload size={16} />} disabled={!files.length} loading={check.isPending} onClick={() => check.mutate()}>{t("בדוק", "Check")}</Button>
        </Group>
        <Text size="xs" c="dimmed" mt={6}>
          {t("עדיין אין קובץ אמיתי מהמכשיר? ", "No real file from the unit yet? ")}
          <Anchor href={gemApi.sampleUrl(false)}>{t("קובץ הדגמה שקט", "quiet demo file")}</Anchor> · <Anchor href={gemApi.sampleUrl(true)}>{t("קובץ הדגמה מופרע", "disturbed demo file")}</Anchor>.{" "}
          {t("מבנה הקובץ של המכשיר עוד לא ידוע, והקורא סובלני. כשיגיע קובץ אמיתי כדאי לבדוק אותו כאן.", "The unit's export format is not known yet and the reader is tolerant; check a real file here when one arrives.")}
        </Text>
        {check.error && <Alert color="red" mt="sm">{(check.error as Error).message}</Alert>}
      </Paper>

      {res && (
        <>
          <Accordion multiple defaultValue={res.files.map((f) => f.file)} variant="separated">
            {res.files.map((f) => (
              <Accordion.Item key={f.file} value={f.file}>
                <Accordion.Control>
                  <Group gap="sm">
                    <Text fw={600}>{f.file}</Text>
                    {f.error ? <Text c="red" size="sm">{f.error}</Text> : <StatusBadge s={f.summary!.window_status} />}
                    {f.date && <Text size="sm" c="dimmed" className="ltr">{f.date}</Text>}
                  </Group>
                </Accordion.Control>
                <Accordion.Panel>
                  {!f.error && f.idx !== undefined && meta[f.idx] && (
                    <Stack>
                      <Group align="end" wrap="wrap">
                        <Checkbox label={t("לשמור במסד", "Save to DB")} checked={meta[f.idx].save} onChange={(e) => setMeta({ ...meta, [f.idx!]: { ...meta[f.idx!], save: e.currentTarget.checked } })} />
                        <TextInput type="date" w={170} label={t("תאריך המדידה", "Measurement date")} value={meta[f.idx].date} error={!meta[f.idx].date ? t("לא זוהה תאריך – הזינו", "No date found – enter it") : undefined}
                          onChange={(e) => setMeta({ ...meta, [f.idx!]: { ...meta[f.idx!], date: e.currentTarget.value } })} />
                        <TextInput w={160} label={t("מכשיר", "Instrument")} value={meta[f.idx].instrument} onChange={(e) => setMeta({ ...meta, [f.idx!]: { ...meta[f.idx!], instrument: e.currentTarget.value } })} />
                        <TextInput w={300} label={t("הערה", "Note")} value={meta[f.idx].note} onChange={(e) => setMeta({ ...meta, [f.idx!]: { ...meta[f.idx!], note: e.currentTarget.value } })} />
                      </Group>
                      <GemResultView r={f as Required<GemFile>} name={f.file} offsetH={p.time_offset_h} />
                    </Stack>
                  )}
                </Accordion.Panel>
              </Accordion.Item>
            ))}
          </Accordion>
          <Group justify="flex-end">
            {commit.error && <Text c="red" size="sm">{(commit.error as Error).message}</Text>}
            {commit.data && <Text c="teal" size="sm">{t("נשמרו", "Saved")} {commit.data.session_ids.length} {t("מפגשים", "sessions")}</Text>}
            <Button color="teal" disabled={!toSave.length || !!commit.data} loading={commit.isPending} onClick={() => commit.mutate()}>
              {t(`שמור ${toSave.length} קבצים במסד`, `Save ${toSave.length} files to the DB`)}
            </Button>
          </Group>
        </>
      )}
    </Stack>
  );
}

function Sessions() {
  const { t } = useLang();
  const qcl = useQueryClient();
  const q = useQuery({ queryKey: ["gemsessions"], queryFn: gemApi.sessions });
  const [sel, setSel] = useState<number | null>(null);
  const [win, setWin] = useState(10);
  const [off, setOff] = useState(0);
  const det = useQuery({ queryKey: ["gemsession", sel, win, off], queryFn: () => gemApi.session(sel!, win, off), enabled: sel !== null });
  const del = useMutation({ mutationFn: (id: number) => gemApi.remove(id), onSuccess: (_, id) => { if (id === sel) setSel(null); qcl.invalidateQueries({ queryKey: ["gemsessions"] }); } });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const rows = q.data!;
  const days = new Set(rows.map((r) => r.session_date));
  const bad = new Set(rows.filter((r) => r.status === "disturbed").map((r) => r.session_date));
  return (
    <Stack>
      <Paper withBorder radius="md" p="sm">
        <Text size="sm" mb="xs">{rows.length} {t("מפגשים", "sessions")} · {days.size} {t("ימים", "days")} · <Text span c="red" fw={600}>{bad.size}</Text> {t("ימים מופרעים", "disturbed days")}</Text>
        {!rows.length ? <Text c="dimmed" size="sm">{t("עוד לא נשמרו קבצי GEM.", "No GEM files saved yet.")}</Text> : (
          <ScrollArea.Autosize mah={320}>
            <Table striped highlightOnHover stickyHeader fz="sm">
              <Table.Thead><Table.Tr><Table.Th>{t("תאריך", "Date")}</Table.Th><Table.Th>{t("אתר", "Site")}</Table.Th><Table.Th>{t("קובץ", "File")}</Table.Th>
                <Table.Th>n</Table.Th><Table.Th>{t("טווח", "Range")}</Table.Th><Table.Th>{t("מצב", "Status")}</Table.Th><Table.Th>{t("הערה", "Note")}</Table.Th><Table.Th /></Table.Tr></Table.Thead>
              <Table.Tbody>{rows.map((r) => (
                <Table.Tr key={r.session_id} style={{ cursor: "pointer", background: r.session_id === sel ? "var(--mantine-color-blue-light)" : undefined }} onClick={() => setSel(r.session_id)}>
                  <Table.Td className="ltr">{r.session_date}</Table.Td><Table.Td>{r.point_name ?? r.site}</Table.Td><Table.Td>{r.source_file}</Table.Td><Table.Td>{r.n}</Table.Td>
                  <Table.Td className="ltr">{r.f_range.toFixed(1)} nT</Table.Td><Table.Td><StatusBadge s={r.status} /></Table.Td><Table.Td>{r.note}</Table.Td>
                  <Table.Td onClick={(e) => e.stopPropagation()}>
                    <Group gap={4} wrap="nowrap">
                      <ActionIcon component="a" href={gemApi.exportUrl(r.session_id)} variant="subtle" aria-label="Excel"><IconDownload size={16} /></ActionIcon>
                      <ActionIcon variant="subtle" color="red" aria-label={t("מחק", "Delete")} loading={del.isPending && del.variables === r.session_id}
                        onClick={() => window.confirm(t("למחוק את המפגש?", "Delete this session?")) && del.mutate(r.session_id)}><IconTrash size={16} /></ActionIcon>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}</Table.Tbody>
            </Table>
          </ScrollArea.Autosize>
        )}
      </Paper>
      {sel !== null && (
        <Paper withBorder radius="md" p="sm">
          <Group align="end" mb="sm">
            <NumberInput w={150} label={t("חלון נע (דקות)", "Moving window (min)")} value={win} min={0.5} max={240} onChange={(v) => typeof v === "number" && setWin(v)} />
            <NumberInput w={200} label={t("הפרש שעון GEM → שעה מקומית (ש')", "GEM clock → local time (h)")} value={off} min={-12} max={12} onChange={(v) => typeof v === "number" && setOff(v)} />
          </Group>
          {det.isLoading && <Loading />}
          {det.error && <ErrorBox error={det.error} hint={false} />}
          {det.data && <GemResultView r={det.data} name={`gem_session_${sel}`} offsetH={off} />}
        </Paper>
      )}
    </Stack>
  );
}

export default function GemPage() {
  const { t } = useLang();
  const [sp, setSp] = useSearchParams();
  const tab = sp.get("tab") ?? "check";
  return (
    <Stack>
      <Title order={3}>{t("מגנטומטר GEM", "GEM magnetometer")}</Title>
      <Tabs value={tab} onChange={(v) => v && setSp({ tab: v }, { replace: true })} keepMounted={false}>
        <Tabs.List>
          <Tabs.Tab value="check">{t("בדיקת קבצים", "Check files")}</Tabs.Tab>
          <Tabs.Tab value="site">{t("בדיקת אתר ב-5 נקודות", "5-point site check")}</Tabs.Tab>
          <Tabs.Tab value="sessions">{t("מפגשים שמורים וימים מופרעים", "Saved sessions & disturbed days")}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="check" pt="md"><CheckFiles /></Tabs.Panel>
        <Tabs.Panel value="site" pt="md"><SiteCheck /></Tabs.Panel>
        <Tabs.Panel value="sessions" pt="md"><Sessions /></Tabs.Panel>
      </Tabs>
    </Stack>
  );
}
