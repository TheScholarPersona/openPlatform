"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { de } from "./de";
import { en, type MessageKey } from "./en";

export type Locale = "en" | "de";
const dictionaries: Record<Locale, Record<MessageKey, string>> = { en, de };

type Params = Record<string, string | number>;

/** Formats "{name}" placeholders and "{count, plural, one {...} other {...}}" with Intl.PluralRules. */
export function format(template: string, params: Params, locale: Locale): string {
  const plural = template.replace(/\{(\w+), plural, one \{([^}]*)\} other \{([^}]*)\}\}/g, (_m, name, one, other) => {
    const n = Number(params[name] ?? 0);
    const form = new Intl.PluralRules(locale).select(n) === "one" ? one : other;
    return form.replace(/#/g, String(n));
  });
  return plural.replace(/\{(\w+)\}/g, (_m, name) => (name in params ? String(params[name]) : `{${name}}`));
}

export function translate(locale: Locale, key: MessageKey, params: Params = {}): string {
  return format(dictionaries[locale][key] ?? en[key], params, locale);
}

const I18n = createContext<Locale>("en");

export function I18nProvider({ locale, children }: { locale: Locale; children: React.ReactNode }) {
  return <I18n.Provider value={locale}>{children}</I18n.Provider>;
}

export function useLocale(): Locale {
  return useContext(I18n);
}

export function useT() {
  const locale = useContext(I18n);
  const t = useCallback((key: MessageKey, params?: Params) => translate(locale, key, params), [locale]);
  /** Localized error message for an API error code. */
  const tError = useCallback((code: string | undefined) => {
    const key = `error.${code}` as MessageKey;
    return key in en ? translate(locale, key) : translate(locale, "error.generic", { code: code ?? "?" });
  }, [locale]);
  return useMemo(() => ({ t, tError, locale }), [t, tError, locale]);
}

export type { MessageKey };
