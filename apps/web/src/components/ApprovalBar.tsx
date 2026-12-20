"use client";

import { useState } from "react";
import { useT } from "../i18n";
import { hhmm } from "../lib/time";
import type { ProposalDetail } from "../lib/types";

/** Separate Preview, Publish and Reject. Stale approvals are disabled; consent is explicit. */
export function ApprovalBar({ detail, zone, stale, busy, writable, onPublish, onReject, onPreview }: {
  detail: ProposalDetail; zone: string; stale: boolean; busy: boolean; writable: boolean;
  onPublish: (consents: string[]) => void; onReject: (reason: string) => void; onPreview: () => void;
}) {
  const { t } = useT();
  const [consents, setConsents] = useState<string[]>([]);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const titles = new Map(detail.slots.map((s) => [s.key, s.title]));
  const missing = detail.requiresConsent.some((c) => !consents.includes(c.ref));
  const disabled = stale || busy || !writable;
  return (
    <div className="approval stack" data-testid="approval-bar">
      <p className="muted small">{t("decision.expires", { time: hhmm(detail.expiresAt, zone) })}</p>
      {stale && <p role="alert" className="badge danger">{t("decision.stale")}</p>}
      {detail.requiresConsent.map((c) => (
        <label key={c.ref} className="row">
          <input type="checkbox" checked={consents.includes(c.ref)}
            onChange={(e) => setConsents(e.target.checked ? [...consents, c.ref] : consents.filter((x) => x !== c.ref))} />
          {t("decision.consent", { title: titles.get(c.key) ?? c.key })}
        </label>
      ))}
      <div className="row">
        <button type="button" onClick={onPreview}>{t("decision.preview")}</button>
        <button type="button" className="primary" data-testid="publish" disabled={disabled || missing}
          onClick={() => onPublish(consents)}>{t("decision.publish")}</button>
        <span className="spacer" />
        {!rejecting && <button type="button" disabled={disabled} onClick={() => setRejecting(true)}>{t("decision.reject")}</button>}
      </div>
      {rejecting && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) onReject(reason.trim()); }}>
          <label>{t("decision.rejectReason")}
            <input value={reason} onChange={(e) => setReason(e.target.value)} required maxLength={500} autoFocus />
          </label>
          <button type="submit" disabled={disabled || !reason.trim()}>{t("decision.reject")}</button>
          <button type="button" onClick={() => setRejecting(false)}>{t("plan.cancel")}</button>
        </form>
      )}
    </div>
  );
}
