import { Badge, Grid, Paper, ScrollArea, Table, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { observations } from "../../api/client";
import { dateHe, dms } from "../../api/format";
import { RestoreButton, actionLabel } from "../../components/Decision";
import { ErrorBox, Loading } from "../../components/States";
import { useLang } from "../../i18n";

const COLORS: Record<string, string> = { use: "teal", exclude: "orange", auto: "gray", remove: "red", restore: "blue", excel_update: "grape" };

export default function RemovedLog() {
  const { t } = useLang();
  const rm = useQuery({ queryKey: ["removed"], queryFn: observations.removed });
  const log = useQuery({ queryKey: ["decision-log"], queryFn: () => observations.log() });
  return (
    <Grid>
      <Grid.Col span={{ base: 12, lg: 5 }}>
        <Paper withBorder p="md" radius="md">
          <Title order={5} mb="xs">{t("קריאות שהוסרו מהמסד", "Readings removed from the database")}</Title>
          <Text size="xs" c="dimmed" mb="xs">{t("לא נכנסות לשום חישוב, גרף או ייצוא. שחזור מחזיר אותן כמו שהיו.", "Left out of every calculation, chart and export. Restore brings them back as they were.")}</Text>
          {rm.isLoading ? <Loading h={120} /> : rm.error ? <ErrorBox error={rm.error} /> : !rm.data?.length ? <Text c="dimmed" size="sm">{t("אין.", "None.")}</Text> : (
            <ScrollArea h={520}>
              <Table striped stickyHeader verticalSpacing={4}>
                <Table.Thead><Table.Tr><Table.Th>{t("תאריך", "Date")}</Table.Th><Table.Th>{t("קובץ", "File")}</Table.Th><Table.Th>D</Table.Th><Table.Th>{t("סיבה", "Reason")}</Table.Th><Table.Th /></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {rm.data.map((r) => (
                    <Table.Tr key={r.obs_id}>
                      <Table.Td>{dateHe(r.datetime)}</Table.Td><Table.Td className="ltr">{r.file_id}</Table.Td>
                      <Table.Td className="ltr">{r.D_dms}</Table.Td><Table.Td><Text size="xs">{r.reason ?? ""}</Text></Table.Td>
                      <Table.Td><RestoreButton ids={[r.obs_id]} /></Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          )}
        </Paper>
      </Grid.Col>
      <Grid.Col span={{ base: 12, lg: 7 }}>
        <Paper withBorder p="md" radius="md">
          <Title order={5} mb="xs">{t("יומן החלטות", "Decision log")}</Title>
          <Text size="xs" c="dimmed" mb="xs">{t("כל כלול / פסול / הסרה / שחזור מהדשבורד, וכל שינוי שנקלט מקובץ MEAS שיובא מחדש. נכלל גם בייצוא MEAS (גיליון DECISION_LOG).",
            "Every use / exclude / remove / restore made in the dashboard, and every change taken over from a re-imported MEAS. Also in the MEAS export (DECISION_LOG sheet).")}</Text>
          {log.isLoading ? <Loading h={120} /> : log.error ? <ErrorBox error={log.error} /> : !log.data?.length ? <Text c="dimmed" size="sm">{t("היומן ריק.", "The log is empty.")}</Text> : (
            <ScrollArea h={520}>
              <Table striped stickyHeader verticalSpacing={4} miw={640}>
                <Table.Thead><Table.Tr><Table.Th>{t("מתי", "When")}</Table.Th><Table.Th>{t("פעולה", "Action")}</Table.Th><Table.Th>{t("קריאה", "Reading")}</Table.Th><Table.Th>{t("סיבה", "Reason")}</Table.Th><Table.Th>{t("מחשב", "PC")}</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {log.data.map((r) => (
                    <Table.Tr key={r.log_id}>
                      <Table.Td className="ltr"><Text size="xs">{r.at}</Text></Table.Td>
                      <Table.Td><Badge size="sm" variant="light" color={COLORS[r.action] ?? "gray"}>{actionLabel(r.action, t)}</Badge>
                        {r.old && r.new && r.action !== "excel_update" && <Text span size="xs" c="dimmed"> {actionLabel(r.old, t)} → {actionLabel(r.new, t)}</Text>}</Table.Td>
                      <Table.Td><Text size="xs">{r.date ? dateHe(r.date) : ""} <span className="ltr">{r.file_id ?? ""} {r.D_dd !== null ? dms(r.D_dd) : ""}</span></Text></Table.Td>
                      <Table.Td><Text size="xs">{r.action === "excel_update" ? `${r.old ?? ""} → ${r.new ?? ""}` : r.reason ?? ""}</Text></Table.Td>
                      <Table.Td className="ltr"><Text size="xs">{r.client ?? ""}</Text></Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          )}
        </Paper>
      </Grid.Col>
    </Grid>
  );
}
