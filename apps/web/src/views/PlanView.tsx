"use client";

import { FileJson, FileSpreadsheet, FlaskConical, MonitorPlay, OctagonAlert, Printer, Radio, Save, ZoomIn } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { ConnectionBar } from "../components/ConnectionBar";
import { ResourceLane } from "../components/ResourceLane";
import { TimelineRow, type Scale } from "../components/TimelineRow";
import { Alert } from "../components/ui/alert";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardTitle } from "../components/ui/card";
import { Checkbox } from "../components/ui/checkbox";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { useT } from "../i18n";
import { post, put } from "../lib/api";
import type { Connection } from "../lib/live";
import { addMinutes, minutesBetween } from "../lib/time";
import type { Activity, Snapshot } from "../lib/types";

/** Local "YYYY-MM-DDTHH:MM" of an instant in the event zone (the API interprets it in that zone). */
function localInput(iso: string, zone: string): string {
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-CA", {
    timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

function slackOf(a: Activity, all: Activity[]): number | null {
  if (!a.published?.end) return null;
  const mine = new Set(a.resources.map((r) => r.resourceId));
  const gaps = all.filter((b) => b.key !== a.key && b.published?.start && b.published.start >= a.published!.end!
    && b.resources.some((r) => mine.has(r.resourceId)))
    .map((b) => minutesBetween(a.published!.end!, b.published!.start!));
  return gaps.length ? Math.min(...gaps) : null;
}

export function PlanView({ snapshot, connection, lastSync, writable, refresh, onLive }: {
  snapshot: Snapshot; connection: Connection; lastSync: Date | null; writable: boolean;
  refresh: () => Promise<boolean>; onLive?: () => void;
}) {
  const { t, tError } = useT();
  const router = useRouter();
  const [zoom, setZoom] = useState(3);
  const [editing, setEditing] = useState<{ activity: Activity; start: string; minutes: number; fixed: boolean } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const zone = snapshot.timezone;
  const scale: Scale = useMemo(() => ({
    start: snapshot.window.start!, minutes: minutesBetween(snapshot.window.start!, snapshot.window.end!), pxPerMinute: zoom,
  }), [snapshot.window, zoom]);
  const coordinator = snapshot.role === "coordinator";
  const planning = snapshot.runStatus === "planning";

  const edit = (a: Activity, delta = 0) => setEditing({
    activity: a, start: localInput(addMinutes(a.published?.start ?? snapshot.window.start!, delta), zone),
    minutes: a.minutes, fixed: a.fixed,
  });

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    const a = editing.activity;
    const r = await put(`/events/${snapshot.eventId}/activities/${a.activityId}`, {
      key: a.key, title: a.title, start: editing.start, minutes: editing.minutes, minMinutes: Math.min(a.minMinutes ?? editing.minutes, editing.minutes),
      fixed: editing.fixed, optional: a.optional ?? false, zone: a.zone, notes: a.notes ?? "",
      resources: a.resources.map((x) => ({ resourceId: x.resourceId, units: x.units ?? 1 })),
      after: a.predecessors.map((p) => ({ activityId: p.activityId, lagMinutes: p.lag })),
    });
    if (r.ok) { setEditing(null); setMessage(null); await refresh(); }
    else setMessage(r.error?.fields && Object.keys(r.error.fields).length
      ? `${tError(r.error.code)} ${Object.values(r.error.fields).join("; ")}` : tError(r.error?.code));
  };

  const goLive = async () => {
    const r = await post(`/events/${snapshot.eventId}/go-live`, {});
    setMessage(r.ok ? null : tError(r.error?.code));
    await refresh();
  };
  const rehearse = async () => {
    const r = await post<{ eventId: string }>(`/events/${snapshot.eventId}/rehearsals`, {});
    if (r.ok && r.data) router.push(`/events/${r.data.eventId}`); else setMessage(tError(r.error?.code));
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4" data-testid="plan-view">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="m-0">{snapshot.name}</h1>
        <Badge variant="muted">{snapshot.mode === "rehearsal" ? t("mode.rehearsal") : planning ? t("mode.planning") : t("mode.live")}</Badge>
        <span className="text-muted-foreground">{t("live.revision")} {snapshot.revision}</span>
        <span className="flex-1" />
        <ConnectionBar connection={connection} lastSync={lastSync} />
      </header>
      <nav className="no-print flex flex-wrap items-center gap-2" aria-label={t("plan.title")}>
        {coordinator && planning && (
          <Button type="button" variant="default" disabled={!writable} onClick={goLive}><Radio aria-hidden="true" />{t("plan.goLive")}</Button>
        )}
        {coordinator && snapshot.mode === "live" && (
          <Button type="button" disabled={!writable} onClick={rehearse}><FlaskConical aria-hidden="true" />{t("plan.rehearse")}</Button>
        )}
        {onLive && !planning && (
          <Button type="button" variant="default" onClick={onLive}><MonitorPlay aria-hidden="true" />{t("plan.openLive")}</Button>
        )}
        {coordinator && (
          <Button asChild variant="outline">
            <a href={`/api/v1/events/${snapshot.eventId}/export.json`} download><FileJson aria-hidden="true" />{t("plan.exportJson")}</a>
          </Button>
        )}
        <Button asChild variant="outline">
          <a href={`/api/v1/events/${snapshot.eventId}/export.csv`} download><FileSpreadsheet aria-hidden="true" />{t("plan.exportCsv")}</a>
        </Button>
        <Button asChild variant="outline">
          <Link href={`/events/${snapshot.eventId}/print`}><Printer aria-hidden="true" />{t("plan.print")}</Link>
        </Button>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <ZoomIn className="size-4" aria-hidden="true" />{t("plan.zoom")}
          <input type="range" min={1} max={6} value={zoom} className="accent-[#1f6f5c]" onChange={(e) => setZoom(Number(e.target.value))} />
        </label>
      </nav>
      {message && <Alert variant="destructive" role="alert"><OctagonAlert aria-hidden="true" />{message}</Alert>}
      {editing && (
        <Card>
          <form className="flex flex-wrap items-end gap-3" onSubmit={save} data-testid="edit-form" aria-label={`${t("plan.edit")}: ${editing.activity.title}`}>
            <strong className="self-center">{editing.activity.title}</strong>
            <Label>{t("plan.start")}
              <Input type="datetime-local" value={editing.start} onChange={(e) => setEditing({ ...editing, start: e.target.value })} required />
            </Label>
            <Label>{t("plan.minutes")}
              <Input type="number" min={1} max={1440} value={editing.minutes} onChange={(e) => setEditing({ ...editing, minutes: Number(e.target.value) })} />
            </Label>
            <div className="flex min-h-11 items-center gap-2">
              <Checkbox id="edit-fixed" checked={editing.fixed} onCheckedChange={(v) => setEditing({ ...editing, fixed: v === true })} />
              <Label htmlFor="edit-fixed" className="text-base">{t("fixed.badge")}</Label>
            </div>
            <Button type="submit" variant="default" disabled={!writable}><Save aria-hidden="true" />{t("plan.save")}</Button>
            <Button type="button" variant="ghost" onClick={() => setEditing(null)}>{t("plan.cancel")}</Button>
          </form>
        </Card>
      )}
      <Card className="overflow-x-auto" role="region" aria-labelledby="timeline-h">
        <CardTitle id="timeline-h" className="mb-2">{t("plan.timeline")}</CardTitle>
        {snapshot.activities.length === 0 && <p className="text-muted-foreground">{t("state.empty")}</p>}
        {snapshot.activities.map((a) => (
          <TimelineRow key={a.key} activity={a} zone={zone} scale={scale} slack={slackOf(a, snapshot.activities)}
            onEdit={coordinator && planning ? (x) => edit(x) : undefined}
            onDragTo={coordinator && planning ? (x, delta) => edit(x, delta) : undefined} />
        ))}
      </Card>
      <Card className="overflow-x-auto" role="region" aria-labelledby="matrix-h">
        <CardTitle id="matrix-h" className="mb-2">{t("plan.resources")}</CardTitle>
        {snapshot.resources.map((r) => (
          <ResourceLane key={r.id} name={r.name} capacity={r.capacity} zone={zone} scale={scale}
            activities={snapshot.activities.filter((a) => a.resources.some((x) => x.resourceId === r.id))} />
        ))}
      </Card>
    </div>
  );
}
