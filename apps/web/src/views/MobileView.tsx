"use client";

import { useMemo, useState } from "react";
import { AckList } from "../components/AckList";
import { ConnectionBar } from "../components/ConnectionBar";
import { FixedBadge } from "../components/FixedBadge";
import { useT } from "../i18n";
import { newKey, post } from "../lib/api";
import { useRunNow } from "../lib/clock";
import type { Connection } from "../lib/live";
import { addMinutes, hhmm, minutesBetween } from "../lib/time";
import type { Activity, Notification, Snapshot } from "../lib/types";

/** One current assignment and the next, big one-hand targets, acknowledgement on its own button. */
export function MobileView({ snapshot, connection, lastSync, writable, refresh }: {
  snapshot: Snapshot; connection: Connection; lastSync: Date | null; writable: boolean; refresh: () => Promise<boolean>;
}) {
  const { t, tError } = useT();
  const now = useRunNow(snapshot, lastSync) ?? snapshot.clock.now;
  const zone = snapshot.timezone;
  const [message, setMessage] = useState<string | null>(null);
  const [pendingEnd, setPendingEnd] = useState<{ remaining: number; end: string; key: string } | null>(null);
  const [custom, setCustom] = useState("");
  const mine = useMemo(() => snapshot.activities.filter((a) => a.assignedToMe && a.state !== "DONE" && a.state !== "CANCELLED")
    .sort((a, b) => (a.state === "ACTIVE" ? -1 : b.state === "ACTIVE" ? 1
      : (a.published?.start ?? "9") < (b.published?.start ?? "9") ? -1 : 1)), [snapshot]);
  const [current, next] = mine;

  const act = async (path: string, body: unknown, key = newKey()) => {
    const r = await post(path, body, key);
    if (!r.ok) setMessage(tError(r.error?.code));
    else setMessage(null);
    setPendingEnd(null);
    await refresh();
  };

  const latestEnd = (a: Activity) => a.forecastEnd ?? a.forecast?.end ?? a.published?.end ?? now;
  const propose = (a: Activity, remaining: number) => {
    const clamped = Math.max(0, remaining);
    setPendingEnd({ remaining: clamped, end: addMinutes(now, clamped), key: newKey() });
  };

  const ack = (n: Notification) => act(`/events/${snapshot.eventId}/notifications/${n.notificationId}/ack`, {});
  const instructions = (snapshot.notifications ?? []).filter((n) => n.status !== "SUPERSEDED");

  return (
    <div className="mobile" data-testid="mobile-view">
      <ConnectionBar connection={connection} lastSync={lastSync} />
      {message && <p role="alert" className="panel">{message}</p>}
      <AckList notifications={instructions} zone={zone} onAck={ack} disabled={!writable} />
      <section className="panel stack" aria-labelledby="now-h">
        <h2 id="now-h">{t("mobile.current")}</h2>
        {!current && <p>{t("mobile.none")}</p>}
        {current && (
          <div className="stack" data-testid="current" data-key={current.key} data-state={current.state}>
            <div className="row"><strong className="big">{current.title}</strong><FixedBadge fixed={current.fixed} /></div>
            <div className="muted">
              {hhmm(current.actual?.start ?? current.published?.start, zone)}–{hhmm(latestEnd(current), zone)}
              {current.zone ? ` · ${current.zone}` : ""}
            </div>
            {current.state !== "ACTIVE" && (
              <button type="button" className="primary wide" disabled={!writable}
                onClick={() => act(`/events/${snapshot.eventId}/orders/${current.orderId}/start`, { orderVersion: current.orderVersion })}>
                {t("mobile.start")}
              </button>
            )}
            {current.state === "ACTIVE" && (
              <>
                <div className="row wrap-3">
                  {[5, 15, 30].map((n) => (
                    <button key={n} type="button" disabled={!writable}
                      onClick={() => propose(current, minutesBetween(now, latestEnd(current)) + n)}>
                      {t("mobile.add", { count: n })}
                    </button>
                  ))}
                </div>
                <form className="row" onSubmit={(e) => { e.preventDefault(); if (custom !== "") propose(current, Number(custom)); }}>
                  <label>{t("mobile.custom")}
                    <input type="number" inputMode="numeric" min={0} max={1440} value={custom}
                      onChange={(e) => setCustom(e.target.value)} />
                  </label>
                  <button type="submit" disabled={!writable || custom === ""}>{t("mobile.confirm")}</button>
                </form>
                {pendingEnd && (
                  <div className="panel row" role="status" data-testid="pending-end">
                    <span>{t("mobile.resultEnd", { time: hhmm(pendingEnd.end, zone) })}</span>
                    <button type="button" className="primary" disabled={!writable}
                      onClick={() => act(`/events/${snapshot.eventId}/orders/${current.orderId}/forecast`,
                        { orderVersion: current.orderVersion, remainingMinutes: pendingEnd.remaining }, pendingEnd.key)}>
                      {t("mobile.confirm")}
                    </button>
                    <button type="button" onClick={() => setPendingEnd(null)}>{t("plan.cancel")}</button>
                  </div>
                )}
                <button type="button" className="primary wide" disabled={!writable}
                  onClick={() => act(`/events/${snapshot.eventId}/orders/${current.orderId}/complete`, { orderVersion: current.orderVersion })}>
                  {t("mobile.done")}
                </button>
              </>
            )}
          </div>
        )}
      </section>
      {next && (
        <section className="panel" aria-labelledby="next-h" data-testid="next">
          <h2 id="next-h">{t("mobile.next")}</h2>
          <div className="row"><strong>{next.title}</strong><FixedBadge fixed={next.fixed} /></div>
          <div className="muted">{hhmm(next.published?.start, zone)}–{hhmm(next.published?.end, zone)}{next.zone ? ` · ${next.zone}` : ""}</div>
        </section>
      )}
      <RequestForm snapshot={snapshot} writable={writable} onSent={(m) => { setMessage(m); void refresh(); }} />
    </div>
  );
}

function RequestForm({ snapshot, writable, onSent }: { snapshot: Snapshot; writable: boolean; onSent: (m: string) => void }) {
  const { t, tError } = useT();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [minutes, setMinutes] = useState("10");
  const [after, setAfter] = useState("");
  const [before, setBefore] = useState("");
  const [resources, setResources] = useState<string[]>(snapshot.myResourceId ? [snapshot.myResourceId] : []);
  const [key] = useState(newKey());
  const pending = snapshot.activities.filter((a) => a.state !== "DONE" && a.state !== "CANCELLED");
  if (!open) {
    return <button type="button" className="wide" disabled={!writable} onClick={() => setOpen(true)}>{t("mobile.request")}</button>;
  }
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await post(`/events/${snapshot.eventId}/requests`, {
      title, durationMinutes: Number(minutes), resourceIds: resources,
      predecessorIds: after ? [after] : [], successorIds: before ? [before] : [],
    }, key);
    if (r.ok) { setOpen(false); onSent(t("mobile.requestSent")); } else onSent(tError(r.error?.code));
  };
  return (
    <form className="panel stack" onSubmit={submit} data-testid="request-form">
      <h2>{t("mobile.request")}</h2>
      <label>{t("mobile.requestTitle")}<input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} /></label>
      <label>{t("mobile.requestMinutes")}<input type="number" min={1} max={600} value={minutes} onChange={(e) => setMinutes(e.target.value)} required /></label>
      <label>{t("mobile.requestAfter")}
        <select value={after} onChange={(e) => setAfter(e.target.value)}>
          <option value="">–</option>
          {pending.map((a) => <option key={a.activityId} value={a.activityId}>{a.title}</option>)}
        </select>
      </label>
      <label>{t("mobile.requestBefore")}
        <select value={before} onChange={(e) => setBefore(e.target.value)}>
          <option value="">–</option>
          {pending.filter((a) => a.state !== "ACTIVE").map((a) => <option key={a.activityId} value={a.activityId}>{a.title}</option>)}
        </select>
      </label>
      <fieldset>
        <legend>{t("plan.resources")}</legend>
        {snapshot.resources.map((r) => (
          <label key={r.id} className="row">
            <input type="checkbox" checked={resources.includes(r.id)}
              onChange={(e) => setResources(e.target.checked ? [...resources, r.id] : resources.filter((x) => x !== r.id))} />
            {r.name}
          </label>
        ))}
      </fieldset>
      <button type="submit" className="primary" disabled={!writable || !title || resources.length === 0}>{t("mobile.requestSend")}</button>
    </form>
  );
}
