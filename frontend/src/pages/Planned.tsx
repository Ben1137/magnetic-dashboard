import { Alert, List, Paper, Stack, Title } from "@mantine/core";
import { IconTools } from "@tabler/icons-react";
import type { Section } from "../sections";

// Placeholder for sections whose real page arrives in a later PR.
export default function Planned({ section }: { section: Section }) {
  return (
    <Stack maw={760}>
      <Title order={3}>{section.label}</Title>
      <Alert icon={<IconTools />} color="blue" title={`יתווסף בשלב ${section.stage}`}>
        המסך הזה ייבנה ב-PR נפרד. החישובים עצמם כבר קיימים בצד השרת (backend/core) ונבדקו בגרסה הקודמת.
      </Alert>
      <Paper withBorder p="md" radius="md">
        <Title order={5} mb="xs">מה יהיה כאן</Title>
        <List spacing={4}>{section.planned.map((p) => <List.Item key={p}>{p}</List.Item>)}</List>
      </Paper>
    </Stack>
  );
}
