import { ConnectionBar } from "../components/ConnectionBar";
import { FixedBadge } from "../components/FixedBadge";
import { useT } from "../i18n";
import type { Connection } from "../lib/live";
import { hhmm } from "../lib/time";
import type { Snapshot } from "../lib/types";

/** Published, redacted schedule only. */
export function ObserverView({ snapshot, connection, lastSync }: { snapshot: Snapshot; connection: Connection; lastSync: Date | null }) {
  const { t } = useT();
  return (
    <div className="page stack" data-testid="observer-view">
      <h1>{snapshot.name} · {t("observer.title")}</h1>
      <ConnectionBar connection={connection} lastSync={lastSync} />
      <table>
        <thead><tr><th scope="col">{t("plan.start")}</th><th scope="col">{t("plan.title")}</th><th scope="col">{t("plan.resources")}</th></tr></thead>
        <tbody>
          {snapshot.activities.filter((a) => a.published).map((a) => (
            <tr key={a.key} data-testid={`obs-${a.key}`}>
              <td className="mono">{hhmm(a.published?.start, snapshot.timezone)}–{hhmm(a.published?.end, snapshot.timezone)}</td>
              <td>{a.title} <FixedBadge fixed={a.fixed} />{a.zone ? <span className="muted"> · {a.zone}</span> : null}</td>
              <td>{a.resources.map((r) => r.name).join(", ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
