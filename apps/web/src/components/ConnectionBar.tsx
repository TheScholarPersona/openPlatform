import { useT } from "../i18n";
import type { Connection } from "../lib/live";

/** Connection state, announced politely; disconnected views keep a prominent timestamp. */
export function ConnectionBar({ connection, lastSync }: { connection: Connection; lastSync: Date | null }) {
  const { t, locale } = useT();
  const time = lastSync ? lastSync.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "–";
  const text = connection === "live" ? t("conn.live") : connection === "connecting" ? t("conn.connecting")
    : t("conn.disconnected", { time });
  return (
    <div role="status" aria-live="polite" data-testid="connection" data-state={connection}
      className={`connection ${connection}`}>
      <span aria-hidden="true">{connection === "live" ? "●" : connection === "connecting" ? "◌" : "✕"}</span> {text}
    </div>
  );
}
