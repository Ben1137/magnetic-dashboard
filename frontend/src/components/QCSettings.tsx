import { ActionIcon, Button, NumberInput, Popover, SegmentedControl, Stack, Text, Tooltip } from "@mantine/core";
import { IconAdjustments } from "@tabler/icons-react";
import { useState } from "react";
import { DEFAULT_QC, useQC } from "../api/qc";
import type { QC } from "../api/client";

// Outlier-filter parameters. Applied to every page that shows measurements.
export default function QCSettings() {
  const { qc, setQc } = useQC();
  const [draft, setDraft] = useState<QC>(qc);
  return (
    <Popover width={300} position="bottom-end" shadow="md" onOpen={() => setDraft(qc)}>
      <Popover.Target>
        <Tooltip label="הגדרות סינון חריגים">
          <ActionIcon variant="light" size="lg" aria-label="הגדרות סינון חריגים"><IconAdjustments size={20} /></ActionIcon>
        </Tooltip>
      </Popover.Target>
      <Popover.Dropdown>
        <Stack gap="xs">
          <Text fw={600} size="sm">סינון רעשים וחריגים</Text>
          <SegmentedControl
            size="xs"
            value={draft.method}
            onChange={(v) => setDraft({ ...draft, method: v as QC["method"] })}
            data={[{ value: "mad", label: "חציון נע (MAD)" }, { value: "trend", label: "מגמה" }, { value: "none", label: "ללא" }]}
          />
          <NumberInput size="xs" label="סף (k × MAD)" min={1} max={10} step={0.5} decimalScale={1} value={draft.k}
            onChange={(v) => setDraft({ ...draft, k: Number(v) || DEFAULT_QC.k })} />
          <NumberInput size="xs" label="חלון (ימים)" min={15} max={720} step={15} value={draft.window_days}
            onChange={(v) => setDraft({ ...draft, window_days: Number(v) || DEFAULT_QC.window_days })} />
          <NumberInput size="xs" label="פיזור יומי מרבי (מעלות)" min={0.005} max={0.2} step={0.005} decimalScale={3} value={draft.daily_delta}
            description={`${(draft.daily_delta * 60).toFixed(2)}' דקות קשת`}
            onChange={(v) => setDraft({ ...draft, daily_delta: Number(v) || DEFAULT_QC.daily_delta })} />
          <Button size="xs" onClick={() => setQc(draft)}>החל</Button>
          <Button size="xs" variant="subtle" onClick={() => { setDraft(DEFAULT_QC); setQc(DEFAULT_QC); }}>ברירת מחדל</Button>
        </Stack>
      </Popover.Dropdown>
    </Popover>
  );
}
