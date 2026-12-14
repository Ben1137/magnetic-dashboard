import { ActionIcon, AppShell, Badge, Burger, Group, NavLink, ScrollArea, SegmentedControl, Text, Title, Tooltip } from "@mantine/core";
import { IconLogout } from "@tabler/icons-react";
import { useDisclosure } from "@mantine/hooks";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useLocation } from "react-router-dom";
import { api } from "../api/client";
import { useLang, type Lang } from "../i18n";
import { SECTIONS } from "../sections";
import { useMe } from "./AuthGate";
import QCSettings from "./QCSettings";

export default function Layout() {
  const [opened, { toggle, close }] = useDisclosure();
  const { pathname } = useLocation();
  const { t, lang, setLang } = useLang();
  const { me, logout } = useMe();
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 60_000 });

  const dbBadge = health.isLoading ? (
    <Badge color="gray" variant="light">{t("בודק…", "Checking…")}</Badge>
  ) : health.data?.db_ok ? (
    <Tooltip label={t(`${health.data.readings ?? 0} קריאות במסד`, `${health.data.readings ?? 0} readings in the DB`)}>
      <Badge color="teal" variant="light">{t("מסד נתונים מחובר", "Database connected")}</Badge>
    </Tooltip>
  ) : (
    <Tooltip label={health.data?.db_error ?? health.error?.message ?? ""}>
      <Badge color="red" variant="light">{t("אין חיבור למסד", "No database connection")}</Badge>
    </Tooltip>
  );

  return (
    <AppShell header={{ height: 60 }} navbar={{ width: 260, breakpoint: "sm", collapsed: { mobile: !opened } }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <Title order={4}>{t("דקלינציה מגנטית", "Magnetic declination")}</Title>
            <Text c="dimmed" size="sm" visibleFrom="md">
              {t("המרכז למיפוי ישראל · תחנת בר גיורא", "Survey of Israel · Bar Giora station")}
            </Text>
          </Group>
          <Group gap="xs" wrap="nowrap">
            {me?.user && (
              <Group gap={4} wrap="nowrap">
                <Text size="sm" fw={500} className="ltr">{me.user}</Text>
                {me.role === "viewer" && <Badge size="xs" color="gray" variant="outline">{t("צפייה בלבד", "View only")}</Badge>}
                <Tooltip label={t("יציאה", "Sign out")}><ActionIcon variant="subtle" color="gray" onClick={logout} aria-label={t("יציאה", "Sign out")}><IconLogout size={18} /></ActionIcon></Tooltip>
              </Group>
            )}
            {dbBadge}
            <SegmentedControl size="xs" value={lang} onChange={(v) => setLang(v as Lang)}
              data={[{ value: "he", label: "עברית" }, { value: "en", label: "English" }]} aria-label="Language" />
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
              label={t(...s.label)}
              leftSection={<s.icon size={18} stroke={1.6} />}
              rightSection={!s.done ? <Badge size="xs" variant="outline" color="gray">{t(`שלב ${s.stage}`, `Stage ${s.stage}`)}</Badge> : null}
              active={s.path === "/" ? pathname === "/" : pathname.startsWith(s.path)}
              onClick={close}
            />
          ))}
        </ScrollArea>
        <Text size="xs" c="dimmed" mt="auto" pt="sm">{t("גרסה", "Version")} {health.data?.version ?? "—"}</Text>
      </AppShell.Navbar>
      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
