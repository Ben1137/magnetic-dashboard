import { Alert } from "@mantine/core";
import { IconAlertTriangle } from "@tabler/icons-react";
import type { Validity } from "../../api/client";
import { useLang } from "../../i18n";

export default function ValidityAlert({ v }: { v?: Validity }) {
  const { t } = useLang();
  if (!v || v.in_validity) return null;
  return (
    <Alert color="orange" icon={<IconAlertTriangle />} py="xs">
      {t(`התאריך מחוץ לטווח התקף של ${v.model} (${v.start}–${v.end}). התוצאה היא אקסטרפולציה ואינה אמינה.`,
        `The date is outside the ${v.model} validity period (${v.start}–${v.end}). The result is an extrapolation and not reliable.`)}
    </Alert>
  );
}
