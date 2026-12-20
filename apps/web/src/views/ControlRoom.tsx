"use client";

import { useState } from "react";
import { AlertQueue } from "../components/AlertQueue";
import { ConnectionBar } from "../components/ConnectionBar";
import { DecisionDrawer } from "../components/DecisionDrawer";
import { FixedBadge } from "../components/FixedBadge";
import { ForecastChip } from "../components/ForecastChip";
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
  const [message, setMessage] = useState<string | null>(null);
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
    setMessage(r.ok ? t("live.computing") : tError(r.error?.code));
    void refresh();
  };

  return (
    <div className="live min-h" data-testid="control-room">
      <div className="page stack">
        <header className="panel live-header">
          <div><div className="label muted">{t("live.localTime")}</div><div className="big" data-testid="local-time">{hhmm(now, zone)}</div></div>
          <div><div className="label muted">{t("live.lastSync")}</div><div>{lastSync ? lastSync.toLocaleTimeString(locale) : "–"}</div></div>
          <div><div className="label muted">{t("live.revision")}</div><div className="big" data-testid="revision">{snapshot.revision}</div></div>
          <div><div className="label muted">{t("live.nextFixed")}</div><div className="big">{hhmm(snapshot.nextFixedStart, zone)}</div></div>
          <div className="row">
            <ConnectionBar connection={connection} lastSync={lastSync} />
            <button type="button" onClick={onPlanView}>{t("plan.openPlan")}</button>
          </div>
        </header>
        {snapshot.dispatchPaused && (
          <p role="alert" className="panel" data-testid="dispatch-paused">
            <span className="badge warn">{t("live.dispatchPaused")}</span> {t("live.dispatchPausedHint")}
          </p>
        )}
        {message && <p role="status" className="panel">{message}</p>}
        <div className="grid-2">
          <section className="panel" aria-labelledby="active-h">
            <h2 id="active-h">{t("live.active")}</h2>
            {active.length === 0 && <p className="muted">{t("state.empty")}</p>}
            <ul className="plain">
              {active.map((a) => (
                <li key={a.key} data-testid={`active-${a.key}`}>
                  <strong>{a.title}</strong> <ForecastChip activity={a} />
                  <div className="muted">{t("live.estimatedEnd", { time: hhmm(a.forecastEnd ?? a.forecast?.end ?? a.published?.end, zone) })}</div>
                </li>
              ))}
            </ul>
            <h2>{t("live.upcoming")}</h2>
            <ul className="plain">
              {upcoming.map((a) => (
                <li key={a.key} data-testid={`upcoming-${a.key}`}>
                  <span className="mono">{when(a.published?.start, zone, snapshot.window.start!, locale)}</span>{" "}
                  <strong>{a.title}</strong> <FixedBadge fixed={a.fixed} /> <ForecastChip activity={a} />
                  {a.forecast && a.forecast.delayMinutes > 0 && <span className="muted"> → {hhmm(a.forecast.start, zone)}</span>}
                </li>
              ))}
            </ul>
          </section>
          <section className="panel" aria-labelledby="alerts-h">
            <h2 id="alerts-h">{t("live.alerts")}</h2>
            <AlertQueue alerts={snapshot.alerts ?? []} zone={zone} onReview={() => setDrawer(true)} />
            {(snapshot.acknowledgements ?? []).length > 0 && (
              <>
                <h2 id="acks-h">{t("live.acks", { revision: snapshot.revision })}</h2>
                <ul className="plain" aria-labelledby="acks-h" data-testid="acks">
                  {(snapshot.acknowledgements ?? []).map((a) => {
                    const title = snapshot.activities.find((x) => x.key === a.key)?.title ?? a.key;
                    return (
                      <li key={a.notificationId} data-testid={`ack-${a.key}`} data-status={a.status}>
                        {a.status === "ACKNOWLEDGED"
                          ? <span className="badge ok"><span aria-hidden="true">✓</span>{t("mobile.acked")}</span>
                          : <span className={`badge ${a.escalated ? "danger" : "warn"}`}>{t("live.ackOpen")}</span>}{" "}
                        {a.recipient} · {title}
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
            <h2>{t("live.workflow")}</h2>
            <div data-testid="workflow" data-state={wf?.state ?? "NONE"}>
              {wf?.state === "SOLVING" || wf?.state === "RECEIVED" ? <p>{t("live.computing")}</p> : null}
              {wf?.state === "BLOCKED" && (
                <Blocked snapshot={snapshot} explanation={snapshot.lastJob?.explanation ?? []} writable={writable}
                  onChanged={() => { setMessage(t("live.computing")); void refresh(); }} />
              )}
              {pending.length > 0 && (
                <button type="button" className="primary" data-testid="review" onClick={() => setDrawer(true)}>
                  {t("live.review")} ({pending.length})
                </button>
              )}
              <button type="button" disabled={!writable} onClick={recompute}>{t("live.recompute")}</button>
            </div>
            {(snapshot.requests ?? []).length > 0 && (
              <>
                <h2>{t("live.requests")}</h2>
                <ul className="plain" data-testid="requests">
                  {(snapshot.requests ?? []).map((r) => <li key={r.requestId}>{r.payload.title} ({r.payload.durationMinutes} min)</li>)}
                </ul>
              </>
            )}
          </section>
        </div>
      </div>
      {drawer && (
        <DecisionDrawer snapshot={snapshot} writable={writable} onClose={() => setDrawer(false)}
          onDone={(m) => { setDrawer(false); setMessage(m); void refresh(); }} />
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
    <div className="stack" data-testid="blocked">
      <p role="alert"><strong>{t("live.blocked")}</strong></p>
      <ul>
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
          <form key={id} className="row" onSubmit={(ev) => { ev.preventDefault(); void change(before, after, Number(lag[id] ?? 0)); }}>
            <span>{t("live.rule")}: {title(before)} → {title(after)}</span>
            <label>{t("live.ruleLag")}
              <input type="number" min={0} max={600} value={lag[id] ?? "0"} onChange={(ev) => setLag({ ...lag, [id]: ev.target.value })} />
            </label>
            <button type="submit" disabled={!writable}>{t("live.rule")}</button>
            <button type="button" disabled={!writable} onClick={() => void change(before, after, null)}>{t("live.ruleRemove")}</button>
          </form>
        );
      })}
      {rules.length > 0 && (
        <label>{t("live.ruleReason")} <input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></label>
      )}
      {error && <p role="alert" className="badge danger">{error}</p>}
    </div>
  );
}
