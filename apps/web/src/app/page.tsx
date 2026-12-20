"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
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

  if (!session) return <p className="page">{t("state.loading")}</p>;
  return (
    <div className="page stack">
      <h1>{t("events.title")}</h1>
      {events === null && <p>{t("state.loading")}</p>}
      {events?.length === 0 && <p className="muted">{t("events.empty")}</p>}
      <ul className="plain stack" data-testid="events">
        {events?.map((e) => (
          <li key={e.eventId} className="panel row">
            <strong>{e.name}</strong>
            {e.mode === "rehearsal" && <span className="badge">{t("mode.rehearsal")}</span>}
            <span className="muted">{full(e.windowStart, e.timezone, locale)}</span>
            <span className="badge">{t(`role.${e.role}` as "role.coordinator")}</span>
            <span className="spacer" />
            <Link className="button primary" href={`/events/${e.eventId}`}>{t("events.open")}</Link>
          </li>
        ))}
      </ul>
      <section className="panel stack" aria-labelledby="import-h">
        <h2 id="import-h">{t("events.import")}</h2>
        <input type="file" accept="application/json,.json" onChange={(e) => void onFile(e.target.files?.[0])} />
        <textarea rows={6} value={text} onChange={(e) => changeText(e.target.value)} aria-label={t("events.import")} />
        <div className="row">
          <button type="button" onClick={doPreview} disabled={!text}>{t("events.preview")}</button>
          <button type="button" className="primary" onClick={create} disabled={!preview}>{t("events.create")}</button>
        </div>
        {preview && <p role="status" data-testid="preview">{t("events.previewSummary", { name: preview.name, activities: preview.activities, resources: preview.resources, fixed: preview.fixed.join(", ") || "–" })}</p>}
        {error && <p role="alert" className="badge danger" data-testid="import-error">{error}</p>}
      </section>
    </div>
  );
}
