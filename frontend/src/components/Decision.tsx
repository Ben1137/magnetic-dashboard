// Shared controls for the use / exclude / remove decisions that are stored in the DB (with a log).
import { ActionIcon, Button, Group, Modal, SegmentedControl, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconArrowBackUp, IconTrash } from "@tabler/icons-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { observations, type DecisionAction } from "../api/client";
import { useLang } from "../i18n";
import { ErrorBox } from "./States";

export function useDecide() {
  const qcl = useQueryClient();
  return useMutation({
    mutationFn: (a: { ids: number[]; action: DecisionAction; reason?: string }) => observations.decide(a.ids, a.action, a.reason),
    onSuccess: () => qcl.invalidateQueries(),
  });
}

export const overrideValue = (u: boolean | null | undefined) => (u === null || u === undefined ? "auto" : u ? "use" : "exclude");

/** Auto / Use / Exclude for one reading. `reason` is stored with the decision. */
export function UseSwitch({ obsId, value, reason, disabled }: { obsId: number; value: boolean | null; reason?: string; disabled?: boolean }) {
  const { t } = useLang();
  const m = useDecide();
  return (
    <SegmentedControl size="xs" value={overrideValue(value)} disabled={disabled || m.isPending}
      onChange={(v) => m.mutate({ ids: [obsId], action: v as DecisionAction, reason })}
      data={[{ value: "auto", label: t("אוטומטי", "Auto") }, { value: "use", label: t("כלול", "Use") }, { value: "exclude", label: t("פסול", "Exclude") }]} />
  );
}

/** Remove from the DB (restorable) – asks for a reason in a small dialog first. */
export function RemoveButton({ ids, label, onDone }: { ids: number[]; label?: string; onDone?: () => void }) {
  const { t } = useLang();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const m = useDecide();
  return (
    <>
      {label ? (
        <Button size="xs" variant="light" color="red" leftSection={<IconTrash size={14} />} disabled={!ids.length} onClick={() => setOpen(true)}>{label}</Button>
      ) : (
        <Tooltip label={t("הסרה מהמסד (אפשר לשחזר)", "Remove from the DB (can be restored)")}>
          <ActionIcon variant="subtle" color="red" aria-label={t("הסרה", "Remove")} onClick={() => setOpen(true)}><IconTrash size={16} /></ActionIcon>
        </Tooltip>
      )}
      <Modal opened={open} onClose={() => setOpen(false)} title={t("הסרת קריאות מהמסד", "Remove readings from the database")} centered>
        <Stack>
          <Text size="sm">
            {t(`${ids.length} קריאות יוסתרו מכל החישובים, הגרפים והייצוא. הן נשארות במסד ואפשר לשחזר אותן בלשונית "הוסרו ויומן".`,
              `${ids.length} reading(s) will be hidden from every calculation, chart and export. They stay in the DB and can be restored in the "Removed & log" tab.`)}
          </Text>
          <TextInput label={t("סיבה", "Reason")} placeholder={t("למשל: קובץ כפול, סערה G4, טעות הקלדה", "e.g. duplicate file, G4 storm, typo")}
            value={reason} onChange={(e) => setReason(e.currentTarget.value)} data-autofocus />
          {m.error && <ErrorBox error={m.error} hint={false} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setOpen(false)}>{t("ביטול", "Cancel")}</Button>
            <Button color="red" loading={m.isPending}
              onClick={() => m.mutate({ ids, action: "remove", reason }, { onSuccess: () => { setOpen(false); setReason(""); onDone?.(); } })}>
              {t("הסרה", "Remove")}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}

export function RestoreButton({ ids }: { ids: number[] }) {
  const { t } = useLang();
  const m = useDecide();
  return (
    <Tooltip label={t("שחזור: הקריאה חוזרת לחישובים", "Restore: the reading is used in calculations again")}>
      <ActionIcon variant="subtle" color="teal" loading={m.isPending} aria-label={t("שחזור", "Restore")}
        onClick={() => m.mutate({ ids, action: "restore" })}><IconArrowBackUp size={16} /></ActionIcon>
    </Tooltip>
  );
}

export const actionLabel = (a: string, t: (he: string, en: string) => string) =>
  ({
    auto: t("אוטומטי", "Auto"), use: t("כלול", "Use"), exclude: t("פסול", "Exclude"), remove: t("הוסר", "Removed"),
    restore: t("שוחזר", "Restored"), excel_update: t("עדכון מאקסל", "Excel update"),
  })[a] ?? a;
