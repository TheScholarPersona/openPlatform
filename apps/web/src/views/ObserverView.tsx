import { ConnectionBar } from "../components/ConnectionBar";
import { FixedBadge } from "../components/FixedBadge";
import { Card } from "../components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../components/ui/table";
import { useT } from "../i18n";
import type { Connection } from "../lib/live";
import { hhmm } from "../lib/time";
import type { Snapshot } from "../lib/types";

/** Published, redacted schedule only. */
export function ObserverView({ snapshot, connection, lastSync }: { snapshot: Snapshot; connection: Connection; lastSync: Date | null }) {
  const { t } = useT();
  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4" data-testid="observer-view">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="m-0">{snapshot.name} · {t("observer.title")}</h1>
        <ConnectionBar connection={connection} lastSync={lastSync} />
      </div>
      <Card>
        <Table>
          <TableHeader>
            <TableRow><TableHead scope="col">{t("plan.start")}</TableHead><TableHead scope="col">{t("plan.title")}</TableHead>
              <TableHead scope="col">{t("plan.resources")}</TableHead></TableRow>
          </TableHeader>
          <TableBody>
            {snapshot.activities.filter((a) => a.published).map((a) => (
              <TableRow key={a.key} data-testid={`obs-${a.key}`}>
                <TableCell className="whitespace-nowrap">{hhmm(a.published?.start, snapshot.timezone)}–{hhmm(a.published?.end, snapshot.timezone)}</TableCell>
                <TableCell><span className="inline-flex flex-wrap items-center gap-2">{a.title} <FixedBadge fixed={a.fixed} />
                  {a.zone ? <span className="text-muted-foreground">· {a.zone}</span> : null}</span></TableCell>
                <TableCell>{a.resources.map((r) => r.name).join(", ")}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </div>
  );
}
