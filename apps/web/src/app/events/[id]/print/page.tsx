"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useT } from "../../../../i18n";
import { get } from "../../../../lib/api";
import { full, hhmm } from "../../../../lib/time";
import type { Snapshot } from "../../../../lib/types";

/** Printable run sheet for venue connectivity failures. */
export default function PrintPage() {
  const { id } = useParams<{ id: string }>();
  const { t, locale } = useT();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  useEffect(() => { get<Snapshot>(`/events/${id}/snapshot`).then((r) => r.ok && r.data && setSnapshot(r.data)); }, [id]);
  if (!snapshot) return <p className="page">{t("state.loading")}</p>;
  const zone = snapshot.timezone;
  return (
    <div className="page print-sheet" data-testid="run-sheet">
      <div className="row no-print"><button type="button" className="primary" onClick={() => window.print()}>{t("plan.print")}</button></div>
      <h1>{snapshot.name} · {t("print.title")}</h1>
      <p className="muted">{full(snapshot.window.start, zone, locale)} · {zone}</p>
      <p className="small">{t("print.printed", { time: new Date().toLocaleString(locale), revision: snapshot.revision })}</p>
      <table>
        <thead><tr><th scope="col">{t("plan.start")}</th><th scope="col">{t("plan.title")}</th><th scope="col">{t("plan.resources")}</th><th scope="col">✓</th></tr></thead>
        <tbody>
          {snapshot.activities.filter((a) => a.published && a.state !== "CANCELLED").map((a) => (
            <tr key={a.key}>
              <td className="mono">{hhmm(a.published?.start, zone)}–{hhmm(a.published?.end, zone)}</td>
              <td>{a.title}{a.fixed ? ` 🔒 ${t("fixed.badge")}` : ""}{a.zone ? ` · ${a.zone}` : ""}</td>
              <td>{a.resources.map((r) => r.name).join(", ")}</td>
              <td>☐</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
