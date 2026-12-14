import { Alert, Paper, Stack, Table, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { ErrorBox, Loading } from "../components/States";

export default function System() {
  const q = useQuery({ queryKey: ["health"], queryFn: api.health });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const h = q.data!;
  const rows: [string, string][] = [
    ["גרסה", h.version],
    ["config.ini", h.db_configured ? "נמצא" : "חסר"],
    ["חיבור ל-PostgreSQL", h.db_ok ? "תקין" : "נכשל"],
    ["קריאות במסד", String(h.readings ?? "—")],
    ["קבצי שטח (.in) שמורים", String(h.raw_files ?? "—")],
    ["נקודות שדה", String(h.points ?? "—")],
    ["ייבוא אחרון", h.last_import ? new Date(h.last_import * 1000).toLocaleString("he-IL") : "—"],
  ];
  return (
    <Stack maw={640}>
      <Title order={3}>מערכת</Title>
      {h.db_error && <Alert color="red" title="שגיאת מסד נתונים">{h.db_error}</Alert>}
      <Paper withBorder radius="md">
        <Table>
          <Table.Tbody>{rows.map(([k, v]) => <Table.Tr key={k}><Table.Td fw={600}>{k}</Table.Td><Table.Td>{v}</Table.Td></Table.Tr>)}</Table.Tbody>
        </Table>
      </Paper>
      <Alert color="gray" title="גישה">
        הדשבורד מאזין רק ל-127.0.0.1 (מתוך השרת עצמו). פתיחה לרשת הארגונית תיעשה בשלב 8, יחד עם כניסה במשתמש הארגוני.
      </Alert>
    </Stack>
  );
}
