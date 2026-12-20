import { AlertTriangle, CheckCircle2, Timer } from "lucide-react";
import { useT } from "../i18n";
import type { Activity } from "../lib/types";
import { Badge } from "./ui/badge";

export function ForecastChip({ activity }: { activity: Activity }) {
  const { t } = useT();
  const f = activity.forecast;
  if (!f || activity.state === "DONE" || activity.state === "CANCELLED") return null;
  if (activity.state === "ACTIVE" && activity.forecastEnd && activity.published?.end) {
    // running work: compare the reported end with the published end
    const over = Math.round((new Date(activity.forecastEnd).getTime() - new Date(activity.published.end).getTime()) / 60000);
    if (over > 0) return <Badge variant="warn"><Timer aria-hidden="true" />{t("live.overrun", { count: over })}</Badge>;
  }
  if (f.fixedAtRisk) return <Badge variant="danger"><AlertTriangle aria-hidden="true" />{t("forecast.atRisk")}</Badge>;
  if (f.delayMinutes > 0) {
    return <Badge variant="warn"><Timer aria-hidden="true" />{t("live.delay", { count: f.delayMinutes })}</Badge>;
  }
  return <Badge variant="ok"><CheckCircle2 aria-hidden="true" />{t("forecast.onTime")}</Badge>;
}
