import { Lock } from "lucide-react";
import { useT } from "../i18n";
import { Badge } from "./ui/badge";

/** Padlock plus label: never color alone. */
export function FixedBadge({ fixed }: { fixed: boolean }) {
  const { t } = useT();
  if (!fixed) return null;
  return <Badge variant="fixed" data-testid="fixed-badge"><Lock aria-hidden="true" />{t("fixed.badge")}</Badge>;
}
