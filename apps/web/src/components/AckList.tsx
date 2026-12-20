import { BellRing, CheckCircle2 } from "lucide-react";
import { useT } from "../i18n";
import { hhmm } from "../lib/time";
import type { Notification } from "../lib/types";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";

/** Instructions for the signed-in person; acknowledgement has its own button. */
export function AckList({ notifications, zone, onAck, disabled }: {
  notifications: Notification[]; zone: string; onAck: (n: Notification) => void; disabled: boolean;
}) {
  const { t } = useT();
  if (!notifications.length) return null;
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0" data-testid="instructions">
      {notifications.map((n) => (
        <li key={n.notificationId} data-testid={`instruction-${n.key}`} data-status={n.status}
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border-2 border-gold bg-card p-3">
          <span className="inline-flex items-center gap-2">
            <BellRing className="size-5 shrink-0" aria-hidden="true" />
            {t("mobile.change", { title: n.title, old: hhmm(n.old.start, zone), new: hhmm(n.new.start, zone) })}
          </span>
          {n.status === "SENT" ? (
            <Button type="button" variant="default" size="lg" disabled={disabled} onClick={() => onAck(n)}>{t("mobile.ack")}</Button>
          ) : (
            <Badge variant="ok"><CheckCircle2 aria-hidden="true" />{t("mobile.acked")}</Badge>
          )}
        </li>
      ))}
    </ul>
  );
}
