import { Loader2, Wifi, WifiOff } from "lucide-react";
import { useT } from "../i18n";
import type { Connection } from "../lib/live";
import { cn } from "../lib/utils";

/** Connection state, announced politely; disconnected views keep a prominent timestamp. */
export function ConnectionBar({ connection, lastSync }: { connection: Connection; lastSync: Date | null }) {
  const { t, locale } = useT();
  const time = lastSync ? lastSync.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "–";
  const text = connection === "live" ? t("conn.live") : connection === "connecting" ? t("conn.connecting")
    : t("conn.disconnected", { time });
  const Icon = connection === "live" ? Wifi : connection === "connecting" ? Loader2 : WifiOff;
  return (
    <div role="status" aria-live="polite" data-testid="connection" data-state={connection}
      className={cn("no-print inline-flex min-h-8 items-center gap-1.5 rounded-md px-2 py-1 text-sm",
        connection === "live" && "bg-mint text-ink",
        connection === "connecting" && "bg-gold text-ink",
        connection === "disconnected" && "bg-destructive font-semibold text-white")}>
      <Icon className={cn("size-4", connection === "connecting" && "animate-spin")} aria-hidden="true" /> {text}
    </div>
  );
}
