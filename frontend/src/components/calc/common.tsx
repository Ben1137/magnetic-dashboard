import { Button, Paper, Stack, TextInput, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { useLang } from "../../i18n";

export const today = () => new Date().toISOString().slice(0, 10);

export function DateField({ label, value, onChange }: { label?: string; value: string; onChange: (v: string) => void }) {
  const { t } = useLang();
  return <TextInput type="date" className="ltr" label={label ?? t("תאריך", "Date")} value={value} onChange={(e) => onChange(e.currentTarget.value)} />;
}

/** Input card on one side, results on the other. */
export function CalcForm({ title, children, onSubmit, loading }: { title: string; children: ReactNode; onSubmit: () => void; loading?: boolean }) {
  const { t } = useLang();
  return (
    <Paper withBorder p="md" radius="md">
      <form onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
        <Stack gap="sm">
          <Title order={5}>{title}</Title>
          {children}
          <Button type="submit" loading={loading}>{t("חשב", "Calculate")}</Button>
        </Stack>
      </form>
    </Paper>
  );
}

export const fmtNum = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : v.toFixed(d));
export const signed = (v: number, d = 2) => `${v >= 0 ? "+" : ""}${v.toFixed(d)}`;
