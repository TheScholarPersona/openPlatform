"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { Loader2, OctagonAlert, RotateCw } from "lucide-react";
import { Alert } from "../../../components/ui/alert";
import { Button } from "../../../components/ui/button";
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
      <div className="mx-auto max-w-[720px] p-4">
        <Alert variant="destructive" role="alert" data-testid="event-error">
          <OctagonAlert aria-hidden="true" />
          <span className="flex-1">{denied ? t("state.denied") : t("state.error")}</span>
          {!denied && <Button type="button" onClick={() => void live.refresh()}><RotateCw aria-hidden="true" />{t("state.retry")}</Button>}
        </Alert>
      </div>
    );
  }
  if (!snapshot) {
    return (
      <p className="mx-auto flex max-w-[1440px] items-center gap-2 p-4 text-muted-foreground" aria-busy="true">
        <Loader2 className="size-5 animate-spin" aria-hidden="true" />{t("state.loading")}
      </p>
    );
  }

  const props = { snapshot, connection: live.connection, lastSync: live.lastSync, writable: live.writable, refresh: live.refresh };
  if (snapshot.role === "observer") return <ObserverView {...props} />;
  if (snapshot.role === "contributor") return <MobileView {...props} />;
  const showLive = view === "live" || (view === "auto" && snapshot.runStatus === "live");
  return showLive
    ? <ControlRoom {...props} onPlanView={() => setView("plan")} />
    : <PlanView {...props} onLive={() => setView("live")} />;
}
