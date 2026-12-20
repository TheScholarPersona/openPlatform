import { Lock } from "lucide-react";
import { useT } from "../i18n";
import { hhmm } from "../lib/time";
import type { ProposalDetail, Snapshot } from "../lib/types";
import { cn } from "../lib/utils";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./ui/table";

/** Operational consequence first, then before/after slots side by side. */
export function consequence(detail: ProposalDetail, snapshot: Snapshot, t: ReturnType<typeof useT>["t"]): string[] {
  const zone = snapshot.timezone;
  const titles = new Map(detail.slots.map((s) => [s.key, s.title]));
  const lines: string[] = [];
  for (const f of detail.headline.fixedStarts) {
    if (f.kept) lines.push(t("decision.keeps", { title: titles.get(f.key) ?? f.key, time: hhmm(f.start, zone) }));
  }
  for (const c of detail.changes) {
    if (c.reason === "REQUESTED") lines.push(t("decision.adds", { title: c.title, new: hhmm(c.new?.start, zone) }));
    else if (c.reason === "OMITTED") lines.push(t("decision.omits", { title: c.title }));
    else if (c.reason === "SHORTENED") lines.push(t("decision.shortens", { title: c.title }));
    else lines.push(t("decision.moves", { title: c.title, old: hhmm(c.old.start, zone), new: hhmm(c.new?.start, zone) }));
  }
  const last = [...detail.headline.fixedStarts].reverse().find((f) => f.slackMinutes != null);
  if (last) lines.push(t("decision.slack", { count: last.slackMinutes ?? 0, title: titles.get(last.key) ?? last.key }));
  return lines;
}

export function PlanDiff({ detail, snapshot }: { detail: ProposalDetail; snapshot: Snapshot }) {
  const { t } = useT();
  const zone = snapshot.timezone;
  const changed = new Map(detail.changes.map((c) => [c.key, c]));
  return (
    <div className="space-y-4">
      <ul className="m-0 list-disc space-y-1 pl-6 text-lg" data-testid="consequence">
        {consequence(detail, snapshot, t).map((line) => <li key={line}>{line}</li>)}
      </ul>
      <Table data-testid="plan-diff">
        <TableHeader>
          <TableRow><TableHead scope="col"><span className="sr-only">{t("plan.title")}</span></TableHead>
            <TableHead scope="col">{t("decision.before")}</TableHead><TableHead scope="col">{t("decision.after")}</TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {detail.slots.map((s) => {
            const c = changed.get(s.key);
            const before = snapshot.activities.find((a) => a.key === s.key)?.published;
            return (
              <TableRow key={s.key} data-testid={`diff-${s.key}`} data-changed={c ? "true" : undefined}
                className={cn(c && "bg-highlight shadow-[inset_4px_0_0_var(--gold)]")}>
                <TableHead scope="row">
                  <span className="inline-flex items-center gap-1">{s.title}
                    {s.fixed && <Lock className="size-3.5" aria-label={t("fixed.badge")} />}</span>
                  {c ? <span className="sr-only"> ({t("decision.changed")})</span> : null}
                </TableHead>
                <TableCell>{before ? `${hhmm(before.start, zone)}–${hhmm(before.end, zone)}` : "–"}</TableCell>
                <TableCell>{s.present ? <strong>{`${hhmm(s.start, zone)}–${hhmm(s.end, zone)}`}</strong> : "–"}
                  {c ? <span aria-hidden="true"> ◀</span> : null}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      {detail.impactedAssignments.length > 0 && (
        <div>
          <h3>{t("decision.affected")}</h3>
          <ul className="m-0 list-disc pl-6" data-testid="affected">
            {detail.impactedAssignments.map((i) => <li key={i.userId}>{i.displayName}: {i.changes.join(", ")}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
