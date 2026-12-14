import { Badge, Button, Group, Paper, SimpleGrid, Stack, Text, TextInput } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { compareApi } from "../../api/client";
import { arcmin, deg } from "../../api/format";
import { useQC } from "../../api/qc";
import Plot from "../../components/Plot";
import StatCard from "../../components/StatCard";
import { ErrorBox } from "../../components/States";
import { useLang } from "../../i18n";

export default function Periods() {
  const { t } = useLang();
  const { qc } = useQC();
  const y = new Date().getFullYear();
  const [f, setF] = useState({ a_start: `${y - 2}-01-01`, a_end: `${y - 2}-12-31`, b_start: `${y - 1}-01-01`, b_end: `${y - 1}-12-31` });
  const [p, setP] = useState(f);
  const q = useQuery({ queryKey: ["periods", p, qc], queryFn: () => compareApi.periods(p, qc) });
  const r = q.data;
  const field = (k: keyof typeof f, label: string) => <TextInput type="date" className="ltr" label={label} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.currentTarget.value })} />;
  return (
    <Stack>
      <Group align="flex-end" wrap="wrap">
        <Paper withBorder p="xs" radius="md"><Text fw={600} size="sm">{t("תקופה A", "Period A")}</Text><Group>{field("a_start", t("מ-", "From"))}{field("a_end", t("עד", "To"))}</Group></Paper>
        <Paper withBorder p="xs" radius="md"><Text fw={600} size="sm">{t("תקופה B", "Period B")}</Text><Group>{field("b_start", t("מ-", "From"))}{field("b_end", t("עד", "To"))}</Group></Paper>
        <Button onClick={() => setP(f)}>{t("השווה", "Compare")}</Button>
      </Group>
      {q.error && <ErrorBox error={q.error} hint={false} />}
      {r && (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
            <StatCard label={t("ממוצע A", "Mean A")} value={deg(r.a.mean)} sub={`n=${r.a.n} · σ ${r.a.std_arcmin.toFixed(2)}'`} />
            <StatCard label={t("ממוצע B", "Mean B")} value={deg(r.b.mean)} sub={`n=${r.b.n} · σ ${r.b.std_arcmin.toFixed(2)}'`} />
            <StatCard label={t("הפרש B−A", "Difference B−A")} value={arcmin(r.diff_arcmin)} sub={r.rate_arcmin_per_year === null ? "" : `${arcmin(r.rate_arcmin_per_year)} ${t("לשנה", "per year")}`} />
            <StatCard label={t("מובהקות (Welch t)", "Significance (Welch t)")} value={`p = ${r.p.toFixed(3)}`}
              sub={<Badge color={r.p < 0.05 ? "teal" : "gray"} variant="light">{r.p < 0.05 ? t("מובהק", "significant") : t("לא מובהק", "not significant")}</Badge>} />
          </SimpleGrid>
          <Paper withBorder radius="md" p="xs">
            <Plot data={[
              { type: "box", name: "A", y: r.a.values.map((v) => v.D), boxpoints: "all", jitter: 0.4 },
              { type: "box", name: "B", y: r.b.values.map((v) => v.D), boxpoints: "all", jitter: 0.4 },
            ]} layout={{ autosize: true, height: 380, margin: { l: 60, r: 20, t: 20, b: 30 }, yaxis: { title: { text: "D (°)" } }, showlegend: false }}
              config={{ responsive: true, displaylogo: false }} style={{ width: "100%" }} useResizeHandler />
          </Paper>
        </>
      )}
    </Stack>
  );
}
