import { AlertTriangle, OctagonAlert } from "lucide-react";
import { useT, type MessageKey } from "../i18n";
import { hhmm } from "../lib/time";
import type { Alert as AlertItem } from "../lib/types";
import { Alert } from "./ui/alert";
import { Button } from "./ui/button";

/** Unresolved alerts, most severe first, each with a direct path to the proposal comparison. */
export function AlertQueue({ alerts, zone, onReview }: { alerts: AlertItem[]; zone: string; onReview?: () => void }) {
  const { t } = useT();
  if (!alerts.length) return <p className="text-muted-foreground">{t("live.noAlerts")}</p>;
  const order = { critical: 0, warning: 1, info: 2 } as Record<string, number>;
  const sorted = [...alerts].sort((a, b) => (order[a.severity] ?? 3) - (order[b.severity] ?? 3));
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0" data-testid="alerts">
      {sorted.map((a) => {
        const key = `alert.${a.kind}` as MessageKey;
        const params = Object.fromEntries(Object.entries(a.params).map(([k, v]) => [k, String(v)]));
        const Icon = a.severity === "critical" ? OctagonAlert : AlertTriangle;
        return (
          <li key={a.id} data-kind={a.kind}>
            <Alert variant={a.severity === "critical" ? "destructive" : "default"}>
              <Icon aria-hidden="true" />
              <span className="flex-1">{t(key, params)}</span>
              <span className="text-sm text-muted-foreground">{hhmm(a.createdAt, zone)}</span>
              {onReview && <Button type="button" size="sm" onClick={onReview}>{t("live.review")}</Button>}
            </Alert>
          </li>
        );
      })}
    </ul>
  );
}
