import { Paper, Text } from "@mantine/core";
import type { ReactNode } from "react";

export default function StatCard({ label, value, sub, color }: { label: string; value: ReactNode; sub?: ReactNode; color?: string }) {
  return (
    <Paper withBorder p="md" radius="md">
      <Text size="xs" c="dimmed" fw={600}>{label}</Text>
      <Text fz={26} fw={700} c={color} className="ltr" mt={4}>{value}</Text>
      {sub ? <Text size="xs" c="dimmed" mt={4}>{sub}</Text> : null}
    </Paper>
  );
}
