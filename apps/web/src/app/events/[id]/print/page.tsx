"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Printer } from "lucide-react";
import { Button } from "../../../../components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "../../../../components/ui/table";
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
  if (!snapshot) return <p className="p-4">{t("state.loading")}</p>;
  const zone = snapshot.timezone;
  return (
    <div className="print-sheet mx-auto max-w-[1000px] space-y-2 bg-white p-4 text-ink" data-testid="run-sheet">
      <div className="no-print">
        <Button type="button" variant="default" onClick={() => window.print()}><Printer aria-hidden="true" />{t("plan.print")}</Button>
      </div>
      <h1>{snapshot.name} · {t("print.title")}</h1>
      <p className="text-muted-foreground">{full(snapshot.window.start, zone, locale)} · {zone}</p>
      <p className="text-sm">{t("print.printed", { time: new Date().toLocaleString(locale), revision: snapshot.revision })}</p>
      <Table className="border">
        <TableHeader>
          <TableRow><TableHead scope="col">{t("plan.start")}</TableHead><TableHead scope="col">{t("plan.title")}</TableHead>
            <TableHead scope="col">{t("plan.resources")}</TableHead><TableHead scope="col">✓</TableHead></TableRow>
        </TableHeader>
        <TableBody>
          {snapshot.activities.filter((a) => a.published && a.state !== "CANCELLED").map((a) => (
            <TableRow key={a.key}>
              <TableCell className="whitespace-nowrap">{hhmm(a.published?.start, zone)}–{hhmm(a.published?.end, zone)}</TableCell>
              <TableCell>{a.title}{a.fixed ? ` 🔒 ${t("fixed.badge")}` : ""}{a.zone ? ` · ${a.zone}` : ""}</TableCell>
              <TableCell>{a.resources.map((r) => r.name).join(", ")}</TableCell>
              <TableCell>☐</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
