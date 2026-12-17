import { ActionIcon, Button, NumberInput, Popover, SegmentedControl, Stack, Text, Tooltip } from "@mantine/core";
import { IconAdjustments } from "@tabler/icons-react";
import { useState } from "react";
import { DEFAULT_QC, useQC } from "../api/qc";
import type { QC } from "../api/client";
import { useLang } from "../i18n";

// Outlier-filter parameters. Applied to every page that shows measurements.
export default function QCSettings() {
  const { qc, setQc } = useQC();
  const { t } = useLang();
  const [draft, setDraft] = useState<QC>(qc);
  return (
    <Popover width={300} position="bottom-end" shadow="md" onOpen={() => setDraft(qc)}>
      <Popover.Target>
        <Tooltip label={t("הגדרות סינון חריגים", "Outlier filter settings")}>
          <ActionIcon variant="light" size="lg" aria-label={t("הגדרות סינון חריגים", "Outlier filter settings")}><IconAdjustments size={20} /></ActionIcon>
        </Tooltip>
      </Popover.Target>
      <Popover.Dropdown>
        <Stack gap="xs">
          <Text fw={600} size="sm">{t("סינון רעשים וחריגים", "Noise and outlier filter")}</Text>
          <SegmentedControl
            size="xs"
            value={draft.method}
            onChange={(v) => setDraft({ ...draft, method: v as QC["method"] })}
            data={[{ value: "mad", label: t("חציון נע (MAD)", "Rolling median (MAD)") }, { value: "trend", label: t("מגמה", "Trend") }, { value: "none", label: t("ללא", "None") }]}
          />
          <NumberInput size="xs" label={t("סף (k × MAD)", "Threshold (k × MAD)")} min={1} max={10} step={0.5} decimalScale={1} value={draft.k}
            onChange={(v) => setDraft({ ...draft, k: Number(v) || DEFAULT_QC.k })} />
          <NumberInput size="xs" label={t("חלון (ימים)", "Window (days)")} min={15} max={720} step={15} value={draft.window_days}
            onChange={(v) => setDraft({ ...draft, window_days: Number(v) || DEFAULT_QC.window_days })} />
          <NumberInput size="xs" label={t("פיזור יומי מרבי (מעלות)", "Max daily spread (degrees)")} min={0.005} max={0.2} step={0.005} decimalScale={3} value={draft.daily_delta}
            description={`${(draft.daily_delta * 60).toFixed(2)}' ${t("דקות קשת", "arcmin")}`}
            onChange={(v) => setDraft({ ...draft, daily_delta: Number(v) || DEFAULT_QC.daily_delta })} />
          <NumberInput size="xs" label={t("סינון סערות: לא לכלול קריאות ב-Kp ≥", "Storm filter: leave out readings at Kp ≥")} min={0} max={9} step={1} decimalScale={2}
            value={draft.kp_max} description={draft.kp_max ? t("קריאה ידנית \"כלול\" גוברת על הסינון", "A manual \"Use\" overrides the filter") : t("0 = כבוי (ברירת מחדל)", "0 = off (default)")}
            onChange={(v) => setDraft({ ...draft, kp_max: Number(v) || 0 })} />
          <Button size="xs" onClick={() => setQc(draft)}>{t("החל", "Apply")}</Button>
          <Button size="xs" variant="subtle" onClick={() => { setDraft(DEFAULT_QC); setQc(DEFAULT_QC); }}>{t("ברירת מחדל", "Defaults")}</Button>
        </Stack>
      </Popover.Dropdown>
    </Popover>
  );
}
