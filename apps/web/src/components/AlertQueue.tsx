import { useT, type MessageKey } from "../i18n";
import { hhmm } from "../lib/time";
import type { Alert } from "../lib/types";

/** Unresolved alerts, most severe first, each with a direct path to the proposal comparison. */
export function AlertQueue({ alerts, zone, onReview }: { alerts: Alert[]; zone: string; onReview?: () => void }) {
  const { t } = useT();
  if (!alerts.length) return <p className="muted">{t("live.noAlerts")}</p>;
  const order = { critical: 0, warning: 1, info: 2 } as Record<string, number>;
  const sorted = [...alerts].sort((a, b) => (order[a.severity] ?? 3) - (order[b.severity] ?? 3));
  return (
    <ul className="alerts" data-testid="alerts">
      {sorted.map((a) => {
        const key = `alert.${a.kind}` as MessageKey;
        const params = Object.fromEntries(Object.entries(a.params).map(([k, v]) => [k, String(v)]));
        return (
          <li key={a.id} className={`alert ${a.severity}`} data-kind={a.kind}>
            <span aria-hidden="true">{a.severity === "critical" ? "⛔" : "⚠"}</span>
            <span>{t(key, params)}</span>
            <span className="muted small">{hhmm(a.createdAt, zone)}</span>
            {onReview && <button type="button" onClick={onReview}>{t("live.review")}</button>}
          </li>
        );
      })}
    </ul>
  );
}
