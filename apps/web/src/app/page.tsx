"use client";

import { ArrowRight, CalendarDays, CheckCircle2, Eye, FlaskConical, OctagonAlert, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Alert } from "../components/ui/alert";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardTitle } from "../components/ui/card";
import { Input, Textarea } from "../components/ui/input";
import { useT } from "../i18n";
import { get, newKey, post } from "../lib/api";
import { useSession } from "../lib/session";
import { full } from "../lib/time";

interface EventItem { eventId: string; name: string; mode: string; timezone: string; windowStart: string; role: string }
interface Preview { name: string; activities: number; resources: number; fixed: string[] }

export default function Home() {
  const { t, tError, locale } = useT();
  const { session } = useSession();
  const router = useRouter();
  const [events, setEvents] = useState<EventItem[] | null>(null);
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  // one key per document: a retry of the same text replays, an edited text is a new command
  const key = useRef(newKey());

  useEffect(() => {
    if (!session) return;
    get<EventItem[]>("/events").then((r) => setEvents(r.ok && r.data ? r.data : []));
  }, [session]);

  const parse = (): unknown => {
    try { return JSON.parse(text); } catch { setError(tError("INVALID_JSON")); return null; }
  };
  const doPreview = async () => {
    setError(null);
    const plan = parse();
    if (!plan) return;
    const r = await post<Preview>("/plans/preview", { plan });
    if (r.ok && r.data) setPreview(r.data);
    else setError(r.error ? `${tError(r.error.code)} ${Object.entries(r.error.fields ?? {}).map(([k, v]) => `${k}: ${v}`).join("; ")}` : "?");
  };
  const create = async () => {
    const plan = parse();
    if (!plan) return;
    const r = await post<{ eventId: string }>("/events", { plan }, key.current);
    if (r.ok && r.data) router.push(`/events/${r.data.eventId}`); else setError(tError(r.error?.code));
  };
  const changeText = (value: string) => { setText(value); setPreview(null); setError(null); key.current = newKey(); };
  const onFile = async (file: File | undefined) => { if (file) changeText(await file.text()); };

  if (!session) return <p className="p-4">{t("state.loading")}</p>;
  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-4">
      <h1>{t("events.title")}</h1>
      {events === null && <p className="text-muted-foreground">{t("state.loading")}</p>}
      {events?.length === 0 && <p className="text-muted-foreground">{t("events.empty")}</p>}
      <ul className="m-0 list-none space-y-2 p-0" data-testid="events">
        {events?.map((e) => (
          <li key={e.eventId}>
            <Card className="flex flex-wrap items-center gap-3">
              <CalendarDays className="size-5 text-muted-foreground" aria-hidden="true" />
              <strong>{e.name}</strong>
              {e.mode === "rehearsal" && <Badge variant="warn"><FlaskConical aria-hidden="true" />{t("mode.rehearsal")}</Badge>}
              <span className="text-muted-foreground">{full(e.windowStart, e.timezone, locale)}</span>
              <Badge variant="muted">{t(`role.${e.role}` as "role.coordinator")}</Badge>
              <span className="flex-1" />
              <Button asChild variant="default"><Link href={`/events/${e.eventId}`}>{t("events.open")}<ArrowRight aria-hidden="true" /></Link></Button>
            </Card>
          </li>
        ))}
      </ul>
      <Card className="space-y-3" role="region" aria-labelledby="import-h">
        <CardTitle id="import-h">{t("events.import")}</CardTitle>
        <Input type="file" accept="application/json,.json" className="cursor-pointer bg-transparent text-foreground"
          aria-label={t("events.importFile")} onChange={(e) => void onFile(e.target.files?.[0])} />
        <Textarea rows={6} value={text} onChange={(e) => changeText(e.target.value)} aria-label={t("events.import")} />
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={doPreview} disabled={!text}><Eye aria-hidden="true" />{t("events.preview")}</Button>
          <Button type="button" variant="default" onClick={create} disabled={!preview}><Plus aria-hidden="true" />{t("events.create")}</Button>
        </div>
        {preview && (
          <Alert variant="info" role="status" data-testid="preview">
            <CheckCircle2 aria-hidden="true" />
            {t("events.previewSummary", { name: preview.name, activities: preview.activities, resources: preview.resources, fixed: preview.fixed.join(", ") || "–" })}
          </Alert>
        )}
        {error && <Alert variant="destructive" role="alert" data-testid="import-error"><OctagonAlert aria-hidden="true" />{error}</Alert>}
      </Card>
    </div>
  );
}
