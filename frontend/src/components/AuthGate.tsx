import { Alert, Button, Center, Paper, PasswordInput, SegmentedControl, Stack, Text, TextInput, Title } from "@mantine/core";
import { IconLock } from "@tabler/icons-react";
import { QueryClient, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { AUTH_EVENT, authApi, type Me } from "../api/client";
import { useLang, type Lang } from "../i18n";
import { Loading } from "./States";

/** Drop every cached result of the previous user, then ask the server who is signed in now. */
const resetSession = (qc: QueryClient) => {
  qc.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
  return qc.invalidateQueries({ queryKey: ["me"] });
};

const Ctx = createContext<{ me: Me | null; logout: () => void }>({ me: null, logout: () => {} });
export const useMe = () => useContext(Ctx);

/** Shows the login screen when the server requires a login and there is no valid session. */
export default function AuthGate({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ["me"], queryFn: authApi.me, staleTime: Infinity, retry: false });
  useEffect(() => {
    const h = () => qc.invalidateQueries({ queryKey: ["me"] });
    window.addEventListener(AUTH_EVENT, h);
    return () => window.removeEventListener(AUTH_EVENT, h);
  }, [qc]);
  const logout = async () => { try { await authApi.logout(); } finally { await resetSession(qc); } };
  if (me.isLoading) return <Loading h={400} />;
  if (me.data && me.data.mode !== "none" && !me.data.user) return <Login me={me.data} />;
  return <Ctx.Provider value={{ me: me.data ?? null, logout }}>{children}</Ctx.Provider>;
}

function Login({ me }: { me: Me }) {
  const { t, lang, setLang } = useLang();
  const qc = useQueryClient();
  const [user, setUser] = useState("");
  const [pw, setPw] = useState("");
  const m = useMutation({
    mutationFn: () => authApi.login(user, pw),
    onSuccess: () => { setPw(""); resetSession(qc); },
  });
  return (
    <Center mih="100vh" bg="var(--mantine-color-gray-0)">
      <Paper withBorder shadow="sm" radius="md" p="xl" w={380}>
        <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
          <Stack>
            <SegmentedControl size="xs" value={lang} onChange={(v) => setLang(v as Lang)} data={[{ value: "he", label: "עברית" }, { value: "en", label: "English" }]} style={{ alignSelf: "flex-end" }} />
            <Title order={3}>{t("דקלינציה מגנטית", "Magnetic declination")}</Title>
            <Text c="dimmed" size="sm">{t("המרכז למיפוי ישראל · כניסה למערכת", "Survey of Israel · sign in")}</Text>
            <TextInput label={me.mode === "ldap" ? t("משתמש ארגוני", "Org user name") : t("שם משתמש", "User name")} value={user}
              onChange={(e) => setUser(e.currentTarget.value)} autoComplete="username" autoFocus required dir="ltr"
              description={me.mode === "ldap" && me.ldap_domain ? t(`אותו משתמש כמו בכניסה למחשב (${me.ldap_domain})`, `Same as your computer login (${me.ldap_domain})`) : undefined} />
            <PasswordInput label={t("סיסמה", "Password")} value={pw} onChange={(e) => setPw(e.currentTarget.value)} autoComplete="current-password" required dir="ltr" />
            {m.error && <Alert color="red" p="xs">{(m.error as Error).message}</Alert>}
            <Button type="submit" loading={m.isPending} leftSection={<IconLock size={16} />}>{t("כניסה", "Sign in")}</Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}
