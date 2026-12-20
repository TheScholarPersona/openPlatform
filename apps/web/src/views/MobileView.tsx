"use client";

import { CheckCheck, ListPlus, OctagonAlert, Play, Send } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { AckList } from "../components/AckList";
import { ConnectionBar } from "../components/ConnectionBar";
import { FixedBadge } from "../components/FixedBadge";
import { Alert } from "../components/ui/alert";
import { Button } from "../components/ui/button";
import { Card, CardTitle } from "../components/ui/card";
import { Checkbox } from "../components/ui/checkbox";
import { Input, NativeSelect } from "../components/ui/input";
import { Label } from "../components/ui/label";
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
  const [error, setError] = useState<string | null>(null);
  const [pendingEnd, setPendingEnd] = useState<{ remaining: number; end: string; key: string } | null>(null);
  const [custom, setCustom] = useState("");
  const mine = useMemo(() => snapshot.activities.filter((a) => a.assignedToMe && a.state !== "DONE" && a.state !== "CANCELLED")
    .sort((a, b) => (a.state === "ACTIVE" ? -1 : b.state === "ACTIVE" ? 1
      : (a.published?.start ?? "9") < (b.published?.start ?? "9") ? -1 : 1)), [snapshot]);
  const [current, next] = mine;

  const act = async (path: string, body: unknown, key = newKey()) => {
    const r = await post(path, body, key);
    setError(r.ok ? null : tError(r.error?.code));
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
    <div className="mx-auto flex max-w-[520px] flex-col gap-3 p-3" data-testid="mobile-view">
      <ConnectionBar connection={connection} lastSync={lastSync} />
      {error && <Alert variant="destructive" role="alert"><OctagonAlert aria-hidden="true" />{error}</Alert>}
      <AckList notifications={instructions} zone={zone} onAck={ack} disabled={!writable} />
      <Card className="space-y-3" role="region" aria-labelledby="now-h">
        <CardTitle id="now-h">{t("mobile.current")}</CardTitle>
        {!current && <p className="text-muted-foreground">{t("mobile.none")}</p>}
        {current && (
          <div className="space-y-3" data-testid="current" data-key={current.key} data-state={current.state}>
            <div className="flex flex-wrap items-center gap-2"><strong className="text-2xl">{current.title}</strong><FixedBadge fixed={current.fixed} /></div>
            <div className="text-muted-foreground">
              {hhmm(current.actual?.start ?? current.published?.start, zone)}–{hhmm(latestEnd(current), zone)}
              {current.zone ? ` · ${current.zone}` : ""}
            </div>
            {current.state !== "ACTIVE" && (
              <Button type="button" variant="default" size="lg" className="w-full" disabled={!writable}
                onClick={() => act(`/events/${snapshot.eventId}/orders/${current.orderId}/start`, { orderVersion: current.orderVersion })}>
                <Play aria-hidden="true" />{t("mobile.start")}
              </Button>
            )}
            {current.state === "ACTIVE" && (
              <>
                <div className="grid grid-cols-3 gap-2">
                  {[5, 15, 30].map((n) => (
                    <Button key={n} type="button" size="lg" className="px-2" disabled={!writable}
                      onClick={() => propose(current, minutesBetween(now, latestEnd(current)) + n)}>
                      {t("mobile.add", { count: n })}
                    </Button>
                  ))}
                </div>
                <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (custom !== "") propose(current, Number(custom)); }}>
                  <Label className="flex-1">{t("mobile.custom")}
                    <Input type="number" inputMode="numeric" min={0} max={1440} value={custom}
                      onChange={(e) => setCustom(e.target.value)} />
                  </Label>
                  <Button type="submit" size="lg" disabled={!writable || custom === ""}>{t("mobile.confirm")}</Button>
                </form>
                {pendingEnd && (
                  <div className="flex flex-wrap items-center gap-2 rounded-lg border-2 border-gold bg-highlight p-3" role="status" data-testid="pending-end">
                    <span className="w-full text-lg font-medium">{t("mobile.resultEnd", { time: hhmm(pendingEnd.end, zone) })}</span>
                    <Button type="button" variant="default" size="lg" className="flex-1" disabled={!writable}
                      onClick={() => act(`/events/${snapshot.eventId}/orders/${current.orderId}/forecast`,
                        { orderVersion: current.orderVersion, remainingMinutes: pendingEnd.remaining }, pendingEnd.key)}>
                      {t("mobile.confirm")}
                    </Button>
                    <Button type="button" variant="outline" size="lg" className="flex-1" onClick={() => setPendingEnd(null)}>{t("plan.cancel")}</Button>
                  </div>
                )}
                <Button type="button" variant="default" size="lg" className="w-full" disabled={!writable}
                  onClick={() => act(`/events/${snapshot.eventId}/orders/${current.orderId}/complete`, { orderVersion: current.orderVersion })}>
                  <CheckCheck aria-hidden="true" />{t("mobile.done")}
                </Button>
              </>
            )}
          </div>
        )}
      </Card>
      {next && (
        <Card className="space-y-1" role="region" aria-labelledby="next-h" data-testid="next">
          <CardTitle id="next-h" className="text-xl">{t("mobile.next")}</CardTitle>
          <div className="flex flex-wrap items-center gap-2"><strong>{next.title}</strong><FixedBadge fixed={next.fixed} /></div>
          <div className="text-muted-foreground">{hhmm(next.published?.start, zone)}–{hhmm(next.published?.end, zone)}{next.zone ? ` · ${next.zone}` : ""}</div>
        </Card>
      )}
      <RequestForm snapshot={snapshot} writable={writable}
        onSent={(m, ok) => { if (ok) { setError(null); toast.success(m); } else setError(m); void refresh(); }} />
    </div>
  );
}

function RequestForm({ snapshot, writable, onSent }: {
  snapshot: Snapshot; writable: boolean; onSent: (message: string, ok: boolean) => void;
}) {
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
    return (
      <Button type="button" size="lg" className="w-full" disabled={!writable} onClick={() => setOpen(true)}>
        <ListPlus aria-hidden="true" />{t("mobile.request")}
      </Button>
    );
  }
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await post(`/events/${snapshot.eventId}/requests`, {
      title, durationMinutes: Number(minutes), resourceIds: resources,
      predecessorIds: after ? [after] : [], successorIds: before ? [before] : [],
    }, key);
    if (r.ok) { setOpen(false); onSent(t("mobile.requestSent"), true); } else onSent(tError(r.error?.code), false);
  };
  return (
    <Card>
      <form className="space-y-3" onSubmit={submit} data-testid="request-form">
        <CardTitle>{t("mobile.request")}</CardTitle>
        <Label>{t("mobile.requestTitle")}
          <Input value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={200} />
        </Label>
        <Label>{t("mobile.requestMinutes")}
          <Input type="number" min={1} max={600} value={minutes} onChange={(e) => setMinutes(e.target.value)} required />
        </Label>
        <Label>{t("mobile.requestAfter")}
          <NativeSelect className="w-full" value={after} onChange={(e) => setAfter(e.target.value)}>
            <option value="">–</option>
            {pending.map((a) => <option key={a.activityId} value={a.activityId}>{a.title}</option>)}
          </NativeSelect>
        </Label>
        <Label>{t("mobile.requestBefore")}
          <NativeSelect className="w-full" value={before} onChange={(e) => setBefore(e.target.value)}>
            <option value="">–</option>
            {pending.filter((a) => a.state !== "ACTIVE").map((a) => <option key={a.activityId} value={a.activityId}>{a.title}</option>)}
          </NativeSelect>
        </Label>
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-medium">{t("plan.resources")}</legend>
          {snapshot.resources.map((r) => (
            <div key={r.id} className="flex min-h-11 items-center gap-3">
              <Checkbox id={`res-${r.id}`} checked={resources.includes(r.id)}
                onCheckedChange={(v) => setResources(v === true ? [...resources, r.id] : resources.filter((x) => x !== r.id))} />
              <Label htmlFor={`res-${r.id}`} className="text-base font-normal">{r.name}</Label>
            </div>
          ))}
        </fieldset>
        <Button type="submit" variant="default" size="lg" className="w-full" disabled={!writable || !title || resources.length === 0}>
          <Send aria-hidden="true" />{t("mobile.requestSend")}
        </Button>
      </form>
    </Card>
  );
}
