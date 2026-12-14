// Hebrew / English. Strings live next to the code as pairs: t("סקירה", "Overview").
// The choice is kept in localStorage and flips the page direction (RTL / LTR).
import { useDirection } from "@mantine/core";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export type Lang = "he" | "en";
const KEY = "geomag.lang";

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: "he", setLang: () => {} });

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => (localStorage.getItem(KEY) === "en" ? "en" : "he"));
  const { setDirection } = useDirection();
  useEffect(() => {
    const dir = lang === "he" ? "rtl" : "ltr";
    document.documentElement.lang = lang;
    document.documentElement.dir = dir;
    setDirection(dir);
    document.title = lang === "he" ? 'דקלינציה מגנטית · מפ"י' : "Magnetic declination · Survey of Israel";
  }, [lang, setDirection]);
  const setLang = (l: Lang) => { localStorage.setItem(KEY, l); setLangState(l); };
  return <Ctx.Provider value={{ lang, setLang }}>{children}</Ctx.Provider>;
}

export function useLang() {
  const { lang, setLang } = useContext(Ctx);
  const t = useCallback((he: string, en: string) => (lang === "he" ? he : en), [lang]);
  const locale = lang === "he" ? "he-IL" : "en-GB";
  return { lang, setLang, t, locale };
}

export const initialDirection = (): "rtl" | "ltr" => (localStorage.getItem(KEY) === "en" ? "ltr" : "rtl");
