"use client";

import { CalendarRange, CheckCircle2, Clock, GitCompare, Loader2, OctagonAlert, PauseCircle, RefreshCw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { AlertQueue } from "../components/AlertQueue";
import { ConnectionBar } from "../components/ConnectionBar";
import { DecisionDrawer } from "../components/DecisionDrawer";
import { FixedBadge } from "../components/FixedBadge";
import { ForecastChip } from "../components/ForecastChip";
import { Alert } from "../components/ui/alert";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardTitle } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { useT, type MessageKey } from "../i18n";
import { post, put } from "../lib/api";
import { useRunNow } from "../lib/clock";
import type { Connection } from "../lib/live";
import { hhmm, when } from "../lib/time";
import type { Explanation, Snapshot } from "../lib/types";

export function ControlRoom({ snapshot, connection, lastSync, writable, refresh, onPlanView }: {
  snapshot: Snapshot; connection: Connection; lastSync: Date | null; writable: boolean;
  refresh: () => Promise<boolean>; onPlanView: () => void;
}) {
  const { t, tError, locale } = useT();
  const [drawer, setDrawer] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const now = useRunNow(snapshot, lastSync);
  const zone = snapshot.timezone;
  const acts = snapshot.activities;
  const active = acts.filter((a) => a.state === "ACTIVE");
  const upcoming = acts.filter((a) => ["PLANNED", "READY", "HOLD"].includes(a.state))
    .sort((a, b) => ((a.forecast?.start ?? a.published?.start ?? "") < (b.forecast?.start ?? b.published?.start ?? "") ? -1 : 1))
    .slice(0, 6);
  const wf = snapshot.workflow;
  const pending = snapshot.pendingApprovals ?? [];

  const recompute = async () => {
    const r = await post(`/events/${snapshot.eventId}/proposals`, {
      baseRevision: snapshot.revision, factsVersion: snapshot.factsVersion,
      requestIds: (snapshot.requests ?? []).map((x) => x.requestId),
    });
    if (r.ok) { setError(null); toast(t("live.computing")); } else setError(tError(r.error?.code));
    void refresh();
  };

  const stat = (label: string, value: React.ReactNode, testId?: string) => (
    <div>
      <div className="text-sm text-muted-foreground">{label}</div>
      <div className="text-2xl font-semibold" data-testid={testId}>{value}</div>
    </div>
  );

  return (
    <div className="live min-h-[calc(100vh-62px)]" data-testid="control-room">
      <div className="mx-auto max-w-[1440px] space-y-4 p-4">
        <Card className="flex flex-wrap items-end gap-6">
          {stat(t("live.localTime"), hhmm(now, zone), "local-time")}
          <div>
            <div className="text-sm text-muted-foreground">{t("live.lastSync")}</div>
            <div>{lastSync ? lastSync.toLocaleTimeString(locale) : "–"}</div>
          </div>
          {stat(t("live.revision"), snapshot.revision, "revision")}
          {stat(t("live.nextFixed"), hhmm(snapshot.nextFixedStart, zone))}
          <div className="flex flex-wrap items-center gap-2">
            <ConnectionBar connection={connection} lastSync={lastSync} />
            <Button type="button" onClick={onPlanView}><CalendarRange aria-hidden="true" />{t("plan.openPlan")}</Button>
          </div>
        </Card>
        {snapshot.dispatchPaused && (
          <Alert role="alert" data-testid="dispatch-paused">
            <PauseCircle aria-hidden="true" />
            <Badge variant="warn">{t("live.dispatchPaused")}</Badge> {t("live.dispatchPausedHint")}
          </Alert>
        )}
        {error && <Alert variant="destructive" role="alert"><OctagonAlert aria-hidden="true" />{error}</Alert>}
        <div className="grid grid-cols-[repeat(auto-fit,minmax(320px,1fr))] gap-4">
          <Card role="region" aria-labelledby="active-h">
            <CardTitle id="active-h">{t("live.active")}</CardTitle>
            {active.length === 0 && <p className="text-muted-foreground">{t("state.empty")}</p>}
            <ul className="m-0 list-none space-y-3 p-0">
              {active.map((a) => (
                <li key={a.key} data-testid={`active-${a.key}`}>
                  <span className="inline-flex flex-wrap items-center gap-2"><strong>{a.title}</strong> <ForecastChip activity={a} /></span>
                  <div className="text-muted-foreground">{t("live.estimatedEnd", { time: hhmm(a.forecastEnd ?? a.forecast?.end ?? a.published?.end, zone) })}</div>
                </li>
              ))}
            </ul>
            <h2>{t("live.upcoming")}</h2>
            <ul className="m-0 list-none space-y-2 p-0">
              {upcoming.map((a) => (
                <li key={a.key} data-testid={`upcoming-${a.key}`} className="flex flex-wrap items-center gap-2">
                  <span>{when(a.published?.start, zone, snapshot.window.start!, locale)}</span>
                  <strong>{a.title}</strong> <FixedBadge fixed={a.fixed} /> <ForecastChip activity={a} />
                  {a.forecast && a.forecast.delayMinutes > 0 && <span className="text-muted-foreground">→ {hhmm(a.forecast.start, zone)}</span>}
                </li>
              ))}
            </ul>
          </Card>
          <Card role="region" aria-labelledby="alerts-h">
            <CardTitle id="alerts-h">{t("live.alerts")}</CardTitle>
            <AlertQueue alerts={snapshot.alerts ?? []} zone={zone} onReview={() => setDrawer(true)} />
            {(snapshot.acknowledgements ?? []).length > 0 && (
              <>
                <h2 id="acks-h">{t("live.acks", { revision: snapshot.revision })}</h2>
                <ul className="m-0 list-none space-y-2 p-0" aria-labelledby="acks-h" data-testid="acks">
                  {(snapshot.acknowledgements ?? []).map((a) => {
                    const title = snapshot.activities.find((x) => x.key === a.key)?.title ?? a.key;
                    return (
                      <li key={a.notificationId} data-testid={`ack-${a.key}`} data-status={a.status} className="flex flex-wrap items-center gap-2">
                        {a.status === "ACKNOWLEDGED"
                          ? <Badge variant="ok"><CheckCircle2 aria-hidden="true" />{t("mobile.acked")}</Badge>
                          : <Badge variant={a.escalated ? "danger" : "warn"}><Clock aria-hidden="true" />{t("live.ackOpen")}</Badge>}
                        <span>{a.recipient} · {title}</span>
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
            <h2>{t("live.workflow")}</h2>
            <div className="flex flex-wrap items-center gap-2" data-testid="workflow" data-state={wf?.state ?? "NONE"}>
              {wf?.state === "SOLVING" || wf?.state === "RECEIVED"
                ? <p className="m-0 inline-flex w-full items-center gap-2"><Loader2 className="size-4 animate-spin" aria-hidden="true" />{t("live.computing")}</p>
                : null}
              {wf?.state === "BLOCKED" && (
                <Blocked snapshot={snapshot} explanation={snapshot.lastJob?.explanation ?? []} writable={writable}
                  onChanged={() => { toast(t("live.computing")); void refresh(); }} />
              )}
              {pending.length > 0 && (
                <Button type="button" variant="default" data-testid="review" onClick={() => setDrawer(true)}>
                  <GitCompare aria-hidden="true" />{t("live.review")} ({pending.length})
                </Button>
              )}
              <Button type="button" disabled={!writable} onClick={recompute}><RefreshCw aria-hidden="true" />{t("live.recompute")}</Button>
            </div>
            {(snapshot.requests ?? []).length > 0 && (
              <>
                <h2>{t("live.requests")}</h2>
                <ul className="m-0 list-none space-y-1 p-0" data-testid="requests">
                  {(snapshot.requests ?? []).map((r) => <li key={r.requestId}>{r.payload.title} ({r.payload.durationMinutes} min)</li>)}
                </ul>
              </>
            )}
          </Card>
        </div>
      </div>
      {drawer && (
        <DecisionDrawer snapshot={snapshot} writable={writable} dark onClose={() => setDrawer(false)}
          onDone={(m) => { setDrawer(false); setError(null); toast.success(m); void refresh(); }} />
      )}
    </div>
  );
}

const EXPLAINED = new Set(["FIXED_START", "ACTIVE_FORECAST", "MIN_DURATION", "NOW_BOUND", "HORIZON", "DEADLINE",
  "EARLIEST", "TRAVEL", "REQUEST"]);

function Blocked({ snapshot, explanation, writable, onChanged }: {
  snapshot: Snapshot; explanation: Explanation[]; writable: boolean; onChanged: () => void;
}) {
  const { t, tError } = useT();
  const byKey = new Map(snapshot.activities.map((a) => [a.key, a]));
  const title = (k: string) => byKey.get(k)?.title ?? k;
  const rules = explanation.filter((e) => e.code === "PRECEDENCE");
  const [lag, setLag] = useState<Record<string, string>>({});
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const change = async (before: string, after: string, lagMinutes: number | null) => {
    const r = await put(`/events/${snapshot.eventId}/dependencies`, {
      beforeId: byKey.get(before)?.activityId, afterId: byKey.get(after)?.activityId, lagMinutes,
      reason: reason || "Changed during the event",
    });
    if (r.ok) onChanged(); else setError(tError(r.error?.code));
  };

  return (
    <div className="w-full space-y-3" data-testid="blocked">
      <Alert variant="destructive" role="alert"><OctagonAlert aria-hidden="true" /><strong>{t("live.blocked")}</strong></Alert>
      <ul className="m-0 list-disc pl-6">
        {explanation.map((e, i) => {
          const key = `explain.${e.code}` as MessageKey;
          const [a = "", b = ""] = e.refs;
          const text = e.code === "PRECEDENCE"
            ? t("explain.PRECEDENCE", { before: title(a), after: title(b), lag: Number(e.data?.lagMinutes ?? 0) })
            : EXPLAINED.has(e.code) ? t(key, { title: title(a) }) : t("explain.other", { code: e.code });
          return <li key={i}>{text}</li>;
        })}
      </ul>
      {rules.map((e) => {
        const [before = "", after = ""] = e.refs;
        const id = `${before}>${after}`;
        return (
          <form key={id} className="flex flex-wrap items-end gap-2" onSubmit={(ev) => { ev.preventDefault(); void change(before, after, Number(lag[id] ?? 0)); }}>
            <span className="w-full">{t("live.rule")}: {title(before)} → {title(after)}</span>
            <Label>{t("live.ruleLag")}
              <Input type="number" min={0} max={600} className="w-28" value={lag[id] ?? "0"} onChange={(ev) => setLag({ ...lag, [id]: ev.target.value })} />
            </Label>
            <Button type="submit" disabled={!writable}>{t("live.rule")}</Button>
            <Button type="button" variant="outline" disabled={!writable} onClick={() => void change(before, after, null)}>{t("live.ruleRemove")}</Button>
          </form>
        );
      })}
      {rules.length > 0 && (
        <Label>{t("live.ruleReason")} <Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></Label>
      )}
      {error && <Alert variant="destructive" role="alert"><OctagonAlert aria-hidden="true" />{error}</Alert>}
    </div>
  );
}
