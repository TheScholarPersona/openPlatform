"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { I18nProvider, type Locale } from "../i18n";
import { call, setCsrf } from "./api";
import type { Session } from "./types";

interface SessionState {
  session: Session | null;
  loading: boolean;
  setSession: (s: Session | null) => void;
  logout: () => Promise<void>;
  setLocale: (l: Locale) => Promise<void>;
}

const Ctx = createContext<SessionState | null>(null);
const PUBLIC = ["/login", "/join"];

function browserLocale(): Locale {
  return typeof navigator !== "undefined" && navigator.language.toLowerCase().startsWith("de") ? "de" : "en";
}

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [session, setSessionState] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [fallbackLocale, setFallbackLocale] = useState<Locale>("en");
  // a language chosen while the session is still loading must win over the stored one, not be overwritten by it
  const chosenWhileLoading = useRef<Locale | null>(null);
  const router = useRouter();
  const path = usePathname();

  const setSession = useCallback((s: Session | null) => {
    setCsrf(s?.csrfToken ?? "");
    setSessionState(s);
  }, []);

  useEffect(() => {
    let alive = true;
    call<Session>("GET", "/session").then((r) => {
      if (!alive) return;
      const chosen = chosenWhileLoading.current;
      chosenWhileLoading.current = null;
      setFallbackLocale(chosen ?? browserLocale());
      if (r.ok && r.data) {
        const loaded = r.data;
        setSession(chosen && chosen !== loaded.locale ? { ...loaded, locale: chosen } : loaded);
        if (chosen && chosen !== loaded.locale) void call("PUT", "/session/locale", { locale: chosen });
      }
      else if (!PUBLIC.some((p) => path.startsWith(p))) router.replace(`/login?next=${encodeURIComponent(path)}`);
      setLoading(false);
    });
    return () => { alive = false; };
    // the session is loaded once per page load; navigation keeps it in memory
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const logout = useCallback(async () => {
    await call("DELETE", "/session");
    setSession(null);
    router.replace("/login");
  }, [router, setSession]);

  const setLocale = useCallback(async (locale: Locale) => {
    if (!session) {
      setFallbackLocale(locale);
      if (loading) chosenWhileLoading.current = locale;
      return;
    }
    const r = await call("PUT", "/session/locale", { locale });
    if (r.ok) setSessionState({ ...session, locale });
  }, [session, loading]);

  const locale = session?.locale ?? fallbackLocale;
  return (
    <Ctx.Provider value={{ session, loading, setSession, logout, setLocale }}>
      <I18nProvider locale={locale}>
        <div lang={locale}>{children}</div>
      </I18nProvider>
    </Ctx.Provider>
  );
}

export function useSession(): SessionState {
  const v = useContext(Ctx);
  if (!v) throw new Error("SessionProvider missing");
  return v;
}
