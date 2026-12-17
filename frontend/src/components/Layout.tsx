import { Alert, AppShell, Badge, Burger, Group, NavLink, ScrollArea, SegmentedControl, Text, Title, Tooltip } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useQuery } from "@tanstack/react-query";
import { Link, Outlet, useLocation } from "react-router-dom";
import { api } from "../api/client";
import { useLang, type Lang } from "../i18n";
import { SECTIONS } from "../sections";
import QCSettings from "./QCSettings";

export default function Layout() {
  const [opened, { toggle, close }] = useDisclosure();
  const { pathname } = useLocation();
  const { t, lang, setLang } = useLang();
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
        {!!health.data?.schema_missing?.length && (
          <Alert color="orange" mb="md" title={t("צריך לעדכן את טבלאות המסד", "The database tables need an update")}>
            {t("הגרסה הזו משתמשת בטבלאות/עמודות שעוד אין במסד. הריצו פעם אחת בשרת את server\\update_schema.bat (סיסמת geomag_admin). חסר: ",
              "This version uses tables/columns the database does not have yet. Run server\\update_schema.bat once on the server (geomag_admin password). Missing: ")}
            <span className="ltr">{health.data.schema_missing.join(", ")}</span>
          </Alert>
        )}
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
