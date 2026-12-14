import { ActionIcon, Paper, ScrollArea, Table, Text, TextInput, Tooltip } from "@mantine/core";
import { IconDownload } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { raw } from "../../api/client";
import { dateHe, dms } from "../../api/format";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

export default function StoredFiles() {
  const { t } = useLang();
  const q = useQuery({ queryKey: ["raw-stored"], queryFn: raw.stored });
  const [filter, setFilter] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const rows = (q.data ?? []).filter((r) => !filter || `${r.file_name} ${r.folder} ${r.set_date}`.toLowerCase().includes(filter.toLowerCase()));
  return (
    <Paper withBorder radius="md" p="sm">
      <TextInput mb="sm" maw={320} placeholder={t("חיפוש קובץ / תיקייה / תאריך", "Search file / folder / date")} value={filter} onChange={(e) => setFilter(e.currentTarget.value)} />
      {rows.length === 0 ? <Text c="dimmed">{t("אין עדיין קבצים שמורים.", "No stored files yet.")}</Text> : (
        <ScrollArea h={560}>
          <Table striped stickyHeader verticalSpacing="xs" miw={900}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("תאריך", "Date")}</Table.Th><Table.Th>{t("קובץ", "File")}</Table.Th><Table.Th>{t("תיקייה", "Folder")}</Table.Th>
                <Table.Th>{t("שעה", "Time")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("הערות", "Notes")}</Table.Th>
                <Table.Th>{t("נשמר", "Stored")}</Table.Th><Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r) => (
                <Table.Tr key={r.raw_id}>
                  <Table.Td>{r.set_date ? dateHe(r.set_date) : "—"}</Table.Td>
                  <Table.Td className="ltr">{r.file_name}</Table.Td>
                  <Table.Td className="ltr">{r.folder ?? ""}</Table.Td>
                  <Table.Td className="ltr">{r.t_first ?? ""}</Table.Td>
                  <Table.Td className="ltr">{r.D_dd === null ? "—" : dms(r.D_dd)}</Table.Td>
                  <Table.Td><Text size="xs">{r.warnings}</Text></Table.Td>
                  <Table.Td className="ltr"><Text size="xs">{r.imported_at}</Text></Table.Td>
                  <Table.Td>
                    {r.has_file && (
                      <Tooltip label={t("הורדת הקובץ המקורי", "Download the original file")}>
                        <ActionIcon variant="subtle" component="a" href={`/api/raw/stored/${r.raw_id}/file`}><IconDownload size={16} /></ActionIcon>
                      </Tooltip>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </ScrollArea>
      )}
    </Paper>
  );
}
