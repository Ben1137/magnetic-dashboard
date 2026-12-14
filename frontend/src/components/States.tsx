import { Alert, Center, Loader } from "@mantine/core";
import { IconAlertTriangle } from "@tabler/icons-react";
import { useLang } from "../i18n";

export const Loading = ({ h = 300 }: { h?: number }) => <Center h={h}><Loader /></Center>;

export function ErrorBox({ error, hint = true }: { error: unknown; hint?: boolean }) {
  const { t } = useLang();
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <Alert color="red" icon={<IconAlertTriangle />} title={t("שגיאה", "Error")}>
      {msg}
      {hint && (
        <>
          <br />
          {t("אם השרת הופעל זה עתה, ודאו ש-PostgreSQL פועל ושקובץ config.ini מוגדר (ראו docs/SETUP_geophyse1.md).",
            "If the server was just started, check that PostgreSQL is running and config.ini is set (see docs/SETUP_geophyse1.md).")}
        </>
      )}
    </Alert>
  );
}
