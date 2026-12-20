import { useT } from "../i18n";
import { hhmm } from "../lib/time";
import type { Notification } from "../lib/types";

/** Instructions for the signed-in person; acknowledgement has its own button. */
export function AckList({ notifications, zone, onAck, disabled }: {
  notifications: Notification[]; zone: string; onAck: (n: Notification) => void; disabled: boolean;
}) {
  const { t } = useT();
  if (!notifications.length) return null;
  return (
    <ul className="acklist" data-testid="instructions">
      {notifications.map((n) => (
        <li key={n.notificationId} data-testid={`instruction-${n.key}`} data-status={n.status}>
          <span>{t("mobile.change", { title: n.title, old: hhmm(n.old.start, zone), new: hhmm(n.new.start, zone) })}</span>
          {n.status === "SENT" ? (
            <button type="button" className="primary" disabled={disabled} onClick={() => onAck(n)}>{t("mobile.ack")}</button>
          ) : (
            <span className="badge ok"><span aria-hidden="true">✓</span>{t("mobile.acked")}</span>
          )}
        </li>
      ))}
    </ul>
  );
}
