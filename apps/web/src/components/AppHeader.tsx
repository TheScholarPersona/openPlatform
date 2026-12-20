"use client";

import { CalendarClock, Languages, LogOut } from "lucide-react";
import Link from "next/link";
import { useT } from "../i18n";
import { useSession } from "../lib/session";
import { Button } from "./ui/button";
import { NativeSelect } from "./ui/input";

export function AppHeader() {
  const { t, locale } = useT();
  const { session, logout, setLocale } = useSession();
  return (
    <header className="no-print flex flex-wrap items-center gap-2 border-b bg-card px-4 py-2 max-sm:px-2">
      <Link href="/" className="inline-flex min-h-11 items-center gap-2 font-bold tracking-[0.08em] text-ink no-underline">
        <CalendarClock className="size-5" aria-hidden="true" />{t("app.title")}
      </Link>
      <span className="flex-1" />
      <label className="flex items-center gap-2 text-sm">
        <Languages className="size-4 max-sm:hidden" aria-hidden="true" /><span className="max-sm:sr-only">{t("nav.language")}</span>
        <NativeSelect className="max-sm:px-2" value={locale} onChange={(e) => void setLocale(e.target.value as "en" | "de")} data-testid="locale">
          <option value="en">English</option>
          <option value="de">Deutsch</option>
        </NativeSelect>
      </label>
      {session && <span className="text-sm text-muted-foreground max-sm:hidden">{session.displayName}</span>}
      {session && (
        <Button type="button" variant="outline" className="max-sm:px-3" onClick={() => void logout()}>
          <LogOut aria-hidden="true" /><span className="max-sm:sr-only">{t("nav.logout")}</span>
        </Button>
      )}
    </header>
  );
}
