import { Alert, Paper, Stack, Table, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { ErrorBox, Loading } from "../components/States";
import { useLang } from "../i18n";
import ImportData from "./system/ImportData";

export default function System() {
  const { t, locale } = useLang();
  const q = useQuery({ queryKey: ["health"], queryFn: api.health });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const h = q.data!;
  const rows: [string, string][] = [
    [t("גרסה", "Version"), h.version],
    ["config.ini", h.db_configured ? t("נמצא", "found") : t("חסר", "missing")],
    [t("חיבור ל-PostgreSQL", "PostgreSQL connection"), h.db_ok ? t("תקין", "OK") : t("נכשל", "failed")],
    [t("קריאות במסד", "Readings in DB"), String(h.readings ?? "—")],
    [t("קבצי שטח (.in) שמורים", "Stored field files (.in)"), String(h.raw_files ?? "—")],
    [t("נקודות שדה", "Field points"), String(h.points ?? "—")],
    [t("ייבוא אחרון", "Last import"), h.last_import ? new Date(h.last_import * 1000).toLocaleString(locale) : "—"],
  ];
  return (
    <Stack maw={900}>
      <Title order={3}>{t("מערכת", "System")}</Title>
      {h.db_error && <Alert color="red" title={t("שגיאת מסד נתונים", "Database error")}>{h.db_error}</Alert>}
      <Paper withBorder radius="md">
        <Table>
          <Table.Tbody>{rows.map(([k, v]) => <Table.Tr key={k}><Table.Td fw={600}>{k}</Table.Td><Table.Td>{v}</Table.Td></Table.Tr>)}</Table.Tbody>
        </Table>
      </Paper>
      <Alert color="gray" title={t("גישה", "Access")}>
        {t("אין כניסה במשתמש: כל מי שמגיע לכתובת הדשבורד יכול לצפות ולעדכן. ברירת המחדל היא השרת עצמו בלבד (127.0.0.1). פתיחה לרשת מפ\"י: server\\open_to_org_network.bat (פורט אחד בחומת האש), ובמחשב של עמוס קיצור דרך GeoMag.url.",
          "No login: anyone who reaches the dashboard address can view and change data. By default only the server itself (127.0.0.1). To open it to the Survey of Israel network run server\\open_to_org_network.bat (one firewall port); Amos gets the GeoMag.url shortcut.")}
      </Alert>
      <Title order={4} mt="md">{t("ייבוא נתונים", "Import data")}</Title>
      <ImportData />
    </Stack>
  );
}
