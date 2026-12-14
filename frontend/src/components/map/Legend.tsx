import { Paper, Text } from "@mantine/core";
import { gradientCss, type Scale } from "./colors";

/** Colour bar for the map (always left→right low→high, numbers kept LTR). */
export default function Legend({ title, scale, range, unit }: { title: string; scale: Scale; range: [number, number]; unit: string }) {
  const d = unit === "°" ? 3 : 1;
  return (
    <Paper shadow="xs" p={6} radius="sm" style={{ background: "rgba(255,255,255,0.92)", width: 210 }}>
      <Text size="xs" fw={600} mb={2}>{title}</Text>
      <div style={{ height: 10, borderRadius: 3, background: gradientCss(scale) }} />
      <div dir="ltr" style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
        <span>{range[0].toFixed(d)}{unit}</span>
        <span>{((range[0] + range[1]) / 2).toFixed(d)}{unit}</span>
        <span>{range[1].toFixed(d)}{unit}</span>
      </div>
    </Paper>
  );
}
