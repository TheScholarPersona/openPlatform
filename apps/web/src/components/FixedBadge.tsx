import { useT } from "../i18n";

/** Padlock plus label: never color alone. */
export function FixedBadge({ fixed }: { fixed: boolean }) {
  const { t } = useT();
  if (!fixed) return null;
  return <span className="badge fixed" data-testid="fixed-badge"><span aria-hidden="true">🔒</span>{t("fixed.badge")}</span>;
}
