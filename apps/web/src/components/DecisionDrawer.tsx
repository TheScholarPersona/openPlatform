"use client";

import { OctagonAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useT } from "../i18n";
import { get, newKey, post } from "../lib/api";
import type { ProposalDetail, Snapshot } from "../lib/types";
import { ApprovalBar } from "./ApprovalBar";
import { PlanDiff } from "./PlanDiff";
import { Alert } from "./ui/alert";
import { Sheet, SheetContent, SheetTitle } from "./ui/sheet";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";

/**
 * Side-by-side proposal comparison in a modal sheet (Radix Dialog): focus moves to the title on open, is
 * trapped while open and returns to the opener on close; Esc closes. `dark` renders it in live colors.
 */
export function DecisionDrawer({ snapshot, writable, onClose, onDone, dark = false }: {
  snapshot: Snapshot; writable: boolean; onClose: () => void; onDone: (message: string) => void; dark?: boolean;
}) {
  const { t, tError } = useT();
  const proposals = snapshot.pendingApprovals ?? [];
  const [selected, setSelected] = useState(proposals[0]?.proposalId ?? null);
  const [detail, setDetail] = useState<ProposalDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [baseline] = useState({ revision: snapshot.revision, factsVersion: snapshot.factsVersion });
  const heading = useRef<HTMLHeadingElement>(null);
  const key = useRef(newKey());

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

  const body = detail && (
    <>
      <PlanDiff detail={detail} snapshot={snapshot} />
      <ApprovalBar detail={detail} zone={snapshot.timezone} stale={stale} busy={busy} writable={writable}
        onPublish={publish} onReject={reject} onPreview={() => heading.current?.scrollIntoView()} />
    </>
  );

  return (
    <Sheet open onOpenChange={(open) => { if (!open) onClose(); }}>
      <SheetContent closeLabel={t("decision.close")} className={dark ? "live" : undefined} data-testid="decision-drawer"
        aria-describedby={undefined}
        onOpenAutoFocus={(e) => { e.preventDefault(); heading.current?.focus(); }}>
        <SheetTitle ref={heading} tabIndex={-1} className="m-0 pr-32 text-2xl font-semibold">{t("live.review")}</SheetTitle>
        {proposals.length === 0 && <p>{t("decision.none")}</p>}
        {error && <Alert variant="destructive" role="alert"><OctagonAlert aria-hidden="true" />{error}</Alert>}
        {proposals.length > 1 ? (
          <Tabs value={selected ?? undefined} onValueChange={setSelected} activationMode="manual">
            <TabsList aria-label={t("live.review")}>
              {proposals.map((p) => (
                <TabsTrigger key={p.proposalId} value={p.proposalId}>{t("decision.title", { rank: p.rank })}</TabsTrigger>
              ))}
            </TabsList>
            {/* every tab needs its panel in the DOM (aria-controls); inactive panels stay mounted but hidden.
                The panel itself is not a tab stop: Tab goes from the tab list straight to the approval controls. */}
            {proposals.map((p) => (
              <TabsContent key={p.proposalId} value={p.proposalId} forceMount tabIndex={-1} className="mt-4 data-[state=inactive]:hidden">
                {p.proposalId === selected && body}
              </TabsContent>
            ))}
          </Tabs>
        ) : body}
      </SheetContent>
    </Sheet>
  );
}
