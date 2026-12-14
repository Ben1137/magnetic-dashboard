import { Alert, Center, Loader } from "@mantine/core";
import { IconAlertTriangle } from "@tabler/icons-react";

export const Loading = () => <Center h={300}><Loader /></Center>;

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <Alert color="red" icon={<IconAlertTriangle />} title="שגיאה בטעינת הנתונים">
      {msg}
      <br />
      אם השרת הופעל זה עתה, ודאו ש-PostgreSQL פועל ושקובץ config.ini מוגדר (ראו docs/SETUP_geophyse1.md).
    </Alert>
  );
}
