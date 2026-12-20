"use client";

import { useEffect, useRef, useState } from "react";
import { useT } from "../i18n";
import { get, newKey, post } from "../lib/api";
import type { ProposalDetail, Snapshot } from "../lib/types";
import { ApprovalBar } from "./ApprovalBar";
import { PlanDiff } from "./PlanDiff";

/** Side-by-side proposal comparison. Focus moves into the drawer and returns on close. */
export function DecisionDrawer({ snapshot, writable, onClose, onDone }: {
  snapshot: Snapshot; writable: boolean; onClose: () => void; onDone: (message: string) => void;
}) {
  const { t, tError } = useT();
  const proposals = snapshot.pendingApprovals ?? [];
  const [selected, setSelected] = useState(proposals[0]?.proposalId ?? null);
  const [detail, setDetail] = useState<ProposalDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [baseline] = useState({ revision: snapshot.revision, factsVersion: snapshot.factsVersion });
  const heading = useRef<HTMLHeadingElement>(null);
  const opener = useRef<Element | null>(null);
  const key = useRef(newKey());

  // Parents re-render every second (clock) and pass a new onClose each time: keep the latest in a ref so focus
  // moves into the drawer once on open and back to the opener once on close, never in between.
  const closeRef = useRef(onClose);
  useEffect(() => { closeRef.current = onClose; }, [onClose]);
  useEffect(() => {
    opener.current = document.activeElement;
    heading.current?.focus();
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") closeRef.current(); };
    window.addEventListener("keydown", esc);
    return () => {
      window.removeEventListener("keydown", esc);
      (opener.current as HTMLElement | null)?.focus?.();
    };
  }, []);

  useEffect(() => {
    if (!selected) return;
    key.current = newKey();
    get<ProposalDetail>(`/events/${snapshot.eventId}/proposals/${selected}`).then((r) => {
      if (r.ok && r.data) setDetail(r.data); else setError(tError(r.error?.code));
    });
  }, [selected, snapshot.eventId, tError]);

  const stale = !!detail && (detail.status !== "READY" || detail.factsVersion !== snapshot.factsVersion
    || detail.baseRevision !== snapshot.revision || baseline.factsVersion !== snapshot.factsVersion);

  const publish = async (consents: string[]) => {
    if (!detail) return;
    setBusy(true);
    const r = await post<{ revision: number }>(`/events/${snapshot.eventId}/proposals/${detail.proposalId}/approve`,
      { baseRevision: detail.baseRevision, factsVersion: detail.factsVersion, consents }, key.current);
    setBusy(false);
    if (r.ok && r.data) onDone(t("decision.published", { revision: r.data.revision }));
    else setError(tError(r.error?.code));
  };
  const reject = async (reason: string) => {
    if (!detail) return;
    setBusy(true);
    const r = await post(`/events/${snapshot.eventId}/proposals/${detail.proposalId}/reject`, { reason });
    setBusy(false);
    if (r.ok) onDone(t("decision.reject")); else setError(tError(r.error?.code));
  };

  return (
    <aside className="drawer panel" role="dialog" aria-modal="true" aria-labelledby="drawer-title" data-testid="decision-drawer">
      <div className="row">
        <h2 id="drawer-title" tabIndex={-1} ref={heading}>{t("live.review")}</h2>
        <span className="spacer" />
        <button type="button" onClick={onClose}>{t("decision.close")}</button>
      </div>
      {proposals.length === 0 && <p>{t("decision.none")}</p>}
      {proposals.length > 1 && (
        <div className="row" role="tablist">
          {proposals.map((p) => (
            <button key={p.proposalId} type="button" role="tab" aria-selected={selected === p.proposalId}
              onClick={() => setSelected(p.proposalId)}>{t("decision.title", { rank: p.rank })}</button>
          ))}
        </div>
      )}
      {error && <p role="alert" className="badge danger">{error}</p>}
      {detail && (
        <>
          <PlanDiff detail={detail} snapshot={snapshot} />
          <ApprovalBar detail={detail} zone={snapshot.timezone} stale={stale} busy={busy} writable={writable}
            onPublish={publish} onReject={reject} onPreview={() => heading.current?.scrollIntoView()} />
        </>
      )}
    </aside>
  );
}
