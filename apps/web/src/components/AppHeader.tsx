"use client";

import Link from "next/link";
import { useT } from "../i18n";
import { useSession } from "../lib/session";

export function AppHeader() {
  const { t, locale } = useT();
  const { session, logout, setLocale } = useSession();
  return (
    <header className="app-header no-print">
      <Link href="/" className="brand">{t("app.title")}</Link>
      <span className="spacer" />
      <label className="row small">{t("nav.language")}
        <select value={locale} onChange={(e) => void setLocale(e.target.value as "en" | "de")} data-testid="locale">
          <option value="en">English</option>
          <option value="de">Deutsch</option>
        </select>
      </label>
      {session && <span className="small muted">{session.displayName}</span>}
      {session && <button type="button" onClick={() => void logout()}>{t("nav.logout")}</button>}
    </header>
  );
}
