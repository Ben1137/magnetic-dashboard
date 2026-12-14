import { Alert, List, Paper, Stack, Title } from "@mantine/core";
import { IconTools } from "@tabler/icons-react";
import { useLang } from "../i18n";
import type { Section } from "../sections";

// Placeholder for sections whose real page arrives in a later PR.
export default function Planned({ section }: { section: Section }) {
  const { t } = useLang();
  return (
    <Stack maw={760}>
      <Title order={3}>{t(...section.label)}</Title>
      <Alert icon={<IconTools />} color="blue" title={t(`יתווסף בשלב ${section.stage}`, `Coming in stage ${section.stage}`)}>
        {t("המסך הזה ייבנה ב-PR נפרד. החישובים עצמם כבר קיימים בצד השרת (backend/core).",
          "This screen will be built in a separate PR. The calculations already exist on the server side (backend/core).")}
      </Alert>
      <Paper withBorder p="md" radius="md">
        <Title order={5} mb="xs">{t("מה יהיה כאן", "What will be here")}</Title>
        <List spacing={4}>{section.planned.map((p) => <List.Item key={p[1]}>{t(...p)}</List.Item>)}</List>
      </Paper>
    </Stack>
  );
}
