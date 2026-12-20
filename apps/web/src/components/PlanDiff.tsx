import { useT } from "../i18n";
import { hhmm } from "../lib/time";
import type { ProposalDetail, Snapshot } from "../lib/types";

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
    <div className="stack">
      <ul className="consequence" data-testid="consequence">
        {consequence(detail, snapshot, t).map((line) => <li key={line}>{line}</li>)}
      </ul>
      <table data-testid="plan-diff">
        <thead><tr><th scope="col"></th><th scope="col">{t("decision.before")}</th><th scope="col">{t("decision.after")}</th></tr></thead>
        <tbody>
          {detail.slots.map((s) => {
            const c = changed.get(s.key);
            const before = snapshot.activities.find((a) => a.key === s.key)?.published;
            return (
              <tr key={s.key} className={c ? "changed" : ""} data-testid={`diff-${s.key}`}>
                <th scope="row">{s.title}{s.fixed ? " 🔒" : ""}{c ? <span className="sr-only"> (changed)</span> : null}</th>
                <td>{before ? `${hhmm(before.start, zone)}–${hhmm(before.end, zone)}` : "–"}</td>
                <td>{s.present ? <strong>{`${hhmm(s.start, zone)}–${hhmm(s.end, zone)}`}</strong> : "–"}
                  {c ? <span aria-hidden="true"> ◀</span> : null}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {detail.impactedAssignments.length > 0 && (
        <div>
          <h3>{t("decision.affected")}</h3>
          <ul data-testid="affected">
            {detail.impactedAssignments.map((i) => <li key={i.userId}>{i.displayName}: {i.changes.join(", ")}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
