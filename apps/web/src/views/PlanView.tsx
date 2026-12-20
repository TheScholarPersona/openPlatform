"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { ConnectionBar } from "../components/ConnectionBar";
import { ResourceLane } from "../components/ResourceLane";
import { TimelineRow, type Scale } from "../components/TimelineRow";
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
    <div className="page stack" data-testid="plan-view">
      <header className="row">
        <h1>{snapshot.name}</h1>
        <span className="badge">{snapshot.mode === "rehearsal" ? t("mode.rehearsal") : planning ? t("mode.planning") : t("mode.live")}</span>
        <span className="muted">{t("live.revision")} {snapshot.revision}</span>
        <span className="spacer" />
        <ConnectionBar connection={connection} lastSync={lastSync} />
      </header>
      <nav className="row no-print" aria-label={t("plan.title")}>
        {coordinator && planning && <button type="button" className="primary" disabled={!writable} onClick={goLive}>{t("plan.goLive")}</button>}
        {coordinator && snapshot.mode === "live" && <button type="button" disabled={!writable} onClick={rehearse}>{t("plan.rehearse")}</button>}
        {onLive && !planning && <button type="button" className="primary" onClick={onLive}>{t("plan.openLive")}</button>}
        {coordinator && <a className="button" href={`/api/v1/events/${snapshot.eventId}/export.json`} download>{t("plan.exportJson")}</a>}
        <a className="button" href={`/api/v1/events/${snapshot.eventId}/export.csv`} download>{t("plan.exportCsv")}</a>
        <Link className="button" href={`/events/${snapshot.eventId}/print`}>{t("plan.print")}</Link>
        <label className="row">{t("plan.zoom")}
          <input type="range" min={1} max={6} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} />
        </label>
      </nav>
      {message && <p role="alert" className="panel">{message}</p>}
      {editing && (
        <form className="panel row" onSubmit={save} data-testid="edit-form" aria-label={`${t("plan.edit")}: ${editing.activity.title}`}>
          <strong>{editing.activity.title}</strong>
          <label>{t("plan.start")}<input type="datetime-local" value={editing.start} onChange={(e) => setEditing({ ...editing, start: e.target.value })} required /></label>
          <label>{t("plan.minutes")}<input type="number" min={1} max={1440} value={editing.minutes} onChange={(e) => setEditing({ ...editing, minutes: Number(e.target.value) })} /></label>
          <label className="row"><input type="checkbox" checked={editing.fixed} onChange={(e) => setEditing({ ...editing, fixed: e.target.checked })} />{t("fixed.badge")}</label>
          <button type="submit" className="primary" disabled={!writable}>{t("plan.save")}</button>
          <button type="button" onClick={() => setEditing(null)}>{t("plan.cancel")}</button>
        </form>
      )}
      <section className="panel scroll-x" aria-labelledby="timeline-h">
        <h2 id="timeline-h">{t("plan.timeline")}</h2>
        {snapshot.activities.length === 0 && <p className="muted">{t("state.empty")}</p>}
        {snapshot.activities.map((a) => (
          <TimelineRow key={a.key} activity={a} zone={zone} scale={scale} slack={slackOf(a, snapshot.activities)}
            onEdit={coordinator && planning ? (x) => edit(x) : undefined}
            onDragTo={coordinator && planning ? (x, delta) => edit(x, delta) : undefined} />
        ))}
      </section>
      <section className="panel scroll-x" aria-labelledby="matrix-h">
        <h2 id="matrix-h">{t("plan.resources")}</h2>
        {snapshot.resources.map((r) => (
          <ResourceLane key={r.id} name={r.name} capacity={r.capacity} zone={zone} scale={scale}
            activities={snapshot.activities.filter((a) => a.resources.some((x) => x.resourceId === r.id))} />
        ))}
      </section>
    </div>
  );
}
