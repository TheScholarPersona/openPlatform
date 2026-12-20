"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { useT } from "../../../i18n";
import { useLive } from "../../../lib/live";
import { ControlRoom } from "../../../views/ControlRoom";
import { MobileView } from "../../../views/MobileView";
import { ObserverView } from "../../../views/ObserverView";
import { PlanView } from "../../../views/PlanView";

export default function EventPage() {
  const { id } = useParams<{ id: string }>();
  const { t } = useT();
  const live = useLive(id);
  const [view, setView] = useState<"auto" | "plan" | "live">("auto");
  const { snapshot, error } = live;

  if (error && !snapshot) {
    const denied = error.status === 403 || error.status === 404;
    return (
      <div className="page" role="alert" data-testid="event-error">
        <p>{denied ? t("state.denied") : t("state.error")}</p>
        {!denied && <button type="button" onClick={() => void live.refresh()}>{t("state.retry")}</button>}
      </div>
    );
  }
  if (!snapshot) return <p className="page" aria-busy="true">{t("state.loading")}</p>;

  const props = { snapshot, connection: live.connection, lastSync: live.lastSync, writable: live.writable, refresh: live.refresh };
  if (snapshot.role === "observer") return <ObserverView {...props} />;
  if (snapshot.role === "contributor") return <MobileView {...props} />;
  const showLive = view === "live" || (view === "auto" && snapshot.runStatus === "live");
  return showLive
    ? <ControlRoom {...props} onPlanView={() => setView("plan")} />
    : <PlanView {...props} onLive={() => setView("live")} />;
}
