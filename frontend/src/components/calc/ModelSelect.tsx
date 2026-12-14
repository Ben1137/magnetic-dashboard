import { Select } from "@mantine/core";
import type { ModelKey } from "../../api/client";
import { useLang } from "../../i18n";

export const MODEL_LABELS: Record<ModelKey, [string, string]> = {
  WMMHR: ["WMMHR-2025 (רזולוציה גבוהה, 2025–2030)", "WMMHR-2025 (high resolution, 2025–2030)"],
  WMM: ["WMM-2025 (2025–2030)", "WMM-2025 (2025–2030)"],
  IGRF: ["IGRF-14 (1900–2030)", "IGRF-14 (1900–2030)"],
  WMM2020: ["WMM-2020 (2020–2025, היסטורי)", "WMM-2020 (2020–2025, historic)"],
};

export default function ModelSelect({ value, onChange, only }: { value: ModelKey; onChange: (m: ModelKey) => void; only?: ModelKey[] }) {
  const { t } = useLang();
  const data = (Object.keys(MODEL_LABELS) as ModelKey[]).filter((k) => !only || only.includes(k)).map((k) => ({ value: k, label: t(...MODEL_LABELS[k]) }));
  return <Select label={t("מודל", "Model")} data={data} value={value} allowDeselect={false} onChange={(v) => v && onChange(v as ModelKey)} />;
}
