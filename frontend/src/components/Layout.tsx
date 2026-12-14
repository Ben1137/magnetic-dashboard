import { AppShell, Badge, Burger, Group, NavLink, ScrollArea, Text, Title, Tooltip } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useLocation } from "react-router-dom";
import { api } from "../api/client";
import { SECTIONS } from "../sections";
import QCSettings from "./QCSettings";

export default function Layout() {
  const [opened, { toggle, close }] = useDisclosure();
  const { pathname } = useLocation();
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 60_000 });

  const dbBadge = health.isLoading ? (
    <Badge color="gray" variant="light">בודק…</Badge>
  ) : health.data?.db_ok ? (
    <Tooltip label={`${health.data.readings ?? 0} קריאות במסד`}><Badge color="teal" variant="light">מסד נתונים מחובר</Badge></Tooltip>
  ) : (
    <Tooltip label={health.data?.db_error ?? health.error?.message ?? ""}><Badge color="red" variant="light">אין חיבור למסד</Badge></Tooltip>
  );

  return (
    <AppShell header={{ height: 60 }} navbar={{ width: 250, breakpoint: "sm", collapsed: { mobile: !opened } }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <Title order={4}>דקלינציה מגנטית</Title>
            <Text c="dimmed" size="sm" visibleFrom="md">המרכז למיפוי ישראל · תחנת בר גיורא</Text>
          </Group>
          <Group gap="xs" wrap="nowrap">
            {dbBadge}
            <QCSettings />
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar p="xs">
        <ScrollArea>
          {SECTIONS.map((s) => (
            <NavLink
              key={s.path}
              component={Link}
              to={s.path}
              label={s.label}
              leftSection={<s.icon size={18} stroke={1.6} />}
              rightSection={s.stage > 1 ? <Badge size="xs" variant="outline" color="gray">שלב {s.stage}</Badge> : null}
              active={s.path === "/" ? pathname === "/" : pathname.startsWith(s.path)}
              onClick={close}
            />
          ))}
        </ScrollArea>
        <Text size="xs" c="dimmed" mt="auto" pt="sm">גרסה {health.data?.version ?? "—"}</Text>
      </AppShell.Navbar>
      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
