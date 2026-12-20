"use client";

import { Ban, Eye, Send } from "lucide-react";
import { useState } from "react";
import { useT } from "../i18n";
import { hhmm } from "../lib/time";
import type { ProposalDetail } from "../lib/types";
import { Alert } from "./ui/alert";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Input } from "./ui/input";
import { Label } from "./ui/label";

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
    <div className="space-y-3 border-t pt-4" data-testid="approval-bar">
      <p className="text-sm text-muted-foreground">{t("decision.expires", { time: hhmm(detail.expiresAt, zone) })}</p>
      {stale && <Alert variant="destructive" role="alert"><Ban aria-hidden="true" />{t("decision.stale")}</Alert>}
      {detail.requiresConsent.map((c) => (
        <div key={c.ref} className="flex items-center gap-3">
          <Checkbox id={`consent-${c.ref}`} checked={consents.includes(c.ref)}
            onCheckedChange={(v) => setConsents(v === true ? [...consents, c.ref] : consents.filter((x) => x !== c.ref))} />
          <Label htmlFor={`consent-${c.ref}`} className="text-base">{t("decision.consent", { title: titles.get(c.key) ?? c.key })}</Label>
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" onClick={onPreview}><Eye aria-hidden="true" />{t("decision.preview")}</Button>
        <Button type="button" variant="default" data-testid="publish" disabled={disabled || missing}
          onClick={() => onPublish(consents)}><Send aria-hidden="true" />{t("decision.publish")}</Button>
        <span className="flex-1" />
        {!rejecting && (
          <Button type="button" variant="outline" disabled={disabled} onClick={() => setRejecting(true)}>{t("decision.reject")}</Button>
        )}
      </div>
      {rejecting && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) onReject(reason.trim()); }}>
          <Label className="min-w-64 flex-1">{t("decision.rejectReason")}
            <Input value={reason} onChange={(e) => setReason(e.target.value)} required maxLength={500} autoFocus />
          </Label>
          <Button type="submit" variant="destructive" disabled={disabled || !reason.trim()}>{t("decision.reject")}</Button>
          <Button type="button" variant="ghost" onClick={() => setRejecting(false)}>{t("plan.cancel")}</Button>
        </form>
      )}
    </div>
  );
}
