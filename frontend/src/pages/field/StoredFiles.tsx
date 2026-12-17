import { ActionIcon, Badge, Button, Checkbox, Group, Paper, ScrollArea, SegmentedControl, Table, Text, TextInput, Tooltip } from "@mantine/core";
import { IconDownload } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { raw } from "../../api/client";
import { dateHe, dms } from "../../api/format";
import { useQC } from "../../api/qc";
import { RemoveButton, RestoreButton, UseSwitch, useDecide } from "../../components/Decision";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

export default function StoredFiles() {
  const { t, lang } = useLang();
  const { qc } = useQC();
  const q = useQuery({ queryKey: ["raw-stored", qc], queryFn: () => raw.stored(qc) });
  const [filter, setFilter] = useState("");
  const [show, setShow] = useState("active");
  const [reason, setReason] = useState("");
  const [sel, setSel] = useState<Set<number>>(new Set());
  const bulk = useDecide();
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const rows = (q.data ?? [])
    .filter((r) => (show === "all" ? true : show === "removed" ? r.removed : !r.removed))
    .filter((r) => !filter || `${r.file_name} ${r.folder} ${r.set_date}`.toLowerCase().includes(filter.toLowerCase()));
  const selIds = rows.filter((r) => r.obs_id !== null && sel.has(r.obs_id)).map((r) => r.obs_id!) ;
  const toggle = (id: number) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const allOn = rows.length > 0 && rows.every((r) => r.obs_id === null || sel.has(r.obs_id));
  return (
    <Paper withBorder radius="md" p="sm">
      <Group mb="sm" align="flex-end" wrap="wrap">
        <TextInput maw={260} placeholder={t("חיפוש קובץ / תיקייה / תאריך", "Search file / folder / date")} value={filter} onChange={(e) => setFilter(e.currentTarget.value)} />
        <SegmentedControl size="xs" value={show} onChange={setShow}
          data={[{ value: "active", label: t("בשימוש", "Active") }, { value: "removed", label: t("הוסרו", "Removed") }, { value: "all", label: t("הכל", "All") }]} />
        <TextInput w={260} size="xs" label={t("סיבה להחלטה (נשמרת ביומן)", "Reason for the decision (kept in the log)")}
          placeholder={t("למשל: סערה Kp 7", "e.g. storm Kp 7")} value={reason} onChange={(e) => setReason(e.currentTarget.value)} />
      </Group>
      <Text size="xs" c="dimmed" mb="xs">
        {t("לכל קובץ: \"אוטומטי\" = לפי בקרת האיכות; \"כלול\" / \"פסול\" = החלטה שלך שגוברת על הבקרה; פח = הסרה מהמסד (לא נכנס לשום חישוב, אפשר לשחזר). כל החלטה נרשמת ביומן.",
          "Per file: \"Auto\" = by QC; \"Use\" / \"Exclude\" = your decision, overrides QC; bin = remove from the DB (left out of everything, restorable). Every decision is logged.")}
      </Text>
      {selIds.length > 0 && (
        <Group mb="xs" gap="xs">
          <Text size="sm" fw={600}>{t(`${selIds.length} נבחרו:`, `${selIds.length} selected:`)}</Text>
          <Button size="xs" variant="light" color="teal" loading={bulk.isPending} onClick={() => bulk.mutate({ ids: selIds, action: "use", reason })}>{t("כלול", "Use")}</Button>
          <Button size="xs" variant="light" color="orange" loading={bulk.isPending} onClick={() => bulk.mutate({ ids: selIds, action: "exclude", reason })}>{t("פסול", "Exclude")}</Button>
          <Button size="xs" variant="light" color="gray" loading={bulk.isPending} onClick={() => bulk.mutate({ ids: selIds, action: "auto", reason })}>{t("אוטומטי", "Auto")}</Button>
          <RemoveButton ids={selIds} label={t("הסרה מהמסד", "Remove from DB")} onDone={() => setSel(new Set())} />
          {show !== "active" && <Button size="xs" variant="light" onClick={() => bulk.mutate({ ids: selIds, action: "restore" })}>{t("שחזור", "Restore")}</Button>}
        </Group>
      )}
      {bulk.error && <ErrorBox error={bulk.error} hint={false} />}
      {rows.length === 0 ? <Text c="dimmed">{t("אין קבצים להצגה.", "No files to show.")}</Text> : (
        <ScrollArea h={560}>
          <Table striped stickyHeader verticalSpacing="xs" miw={1150}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th><Checkbox size="xs" checked={allOn} onChange={() => setSel(allOn ? new Set() : new Set(rows.filter((r) => r.obs_id !== null).map((r) => r.obs_id!)))} aria-label="all" /></Table.Th>
                <Table.Th>{t("תאריך", "Date")}</Table.Th><Table.Th>{t("קובץ", "File")}</Table.Th><Table.Th>{t("תיקייה", "Folder")}</Table.Th>
                <Table.Th>{t("שעה", "Time")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("בממוצע", "In mean")}</Table.Th>
                <Table.Th>{t("החלטה", "Decision")}</Table.Th><Table.Th>{t("הערות", "Notes")}</Table.Th><Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r) => {
                const why = (lang === "he" ? r.flag_reason : r.flag_reason_en) || r.decision_note || "";
                return (
                  <Table.Tr key={r.raw_id} opacity={r.removed ? 0.55 : 1}>
                    <Table.Td>{r.obs_id !== null && <Checkbox size="xs" checked={sel.has(r.obs_id)} onChange={() => toggle(r.obs_id!)} aria-label={r.file_name} />}</Table.Td>
                    <Table.Td>{r.set_date ? dateHe(r.set_date) : "—"}</Table.Td>
                    <Table.Td className="ltr">{r.file_name}</Table.Td>
                    <Table.Td className="ltr">{r.folder ?? ""}</Table.Td>
                    <Table.Td className="ltr">{r.t_first ?? ""}</Table.Td>
                    <Table.Td className="ltr" style={{ whiteSpace: "nowrap" }}>{r.D_dd === null ? "—" : dms(r.D_dd)}</Table.Td>
                    <Table.Td>
                      {r.removed ? <Text size="sm" c="dimmed">{t("הוסר", "Removed")}</Text> : r.in_mean === null ? "—" : (
                        <Tooltip label={why || t("תקין", "OK")} disabled={!why}>
                          <Badge color={r.in_mean ? "teal" : "red"} variant="light">{r.in_mean ? t("כן", "Yes") : t("לא", "No")}</Badge>
                        </Tooltip>
                      )}
                    </Table.Td>
                    <Table.Td>{r.obs_id !== null && !r.removed && <UseSwitch obsId={r.obs_id} value={r.use_override} reason={reason} />}</Table.Td>
                    <Table.Td><Text size="xs">{r.warnings}</Text></Table.Td>
                    <Table.Td>
                      <Group gap={2} wrap="nowrap">
                        {r.obs_id !== null && (r.removed ? <RestoreButton ids={[r.obs_id]} /> : <RemoveButton ids={[r.obs_id]} />)}
                        {r.has_file && (
                          <Tooltip label={t("הורדת הקובץ המקורי", "Download the original file")}>
                            <ActionIcon variant="subtle" component="a" href={`/api/raw/stored/${r.raw_id}/file`}><IconDownload size={16} /></ActionIcon>
                          </Tooltip>
                        )}
                      </Group>
                    </Table.Td>
                  </Table.Tr>
                );
              })}
            </Table.Tbody>
          </Table>
        </ScrollArea>
      )}
    </Paper>
  );
}
