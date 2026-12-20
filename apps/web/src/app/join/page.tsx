"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useT } from "../../i18n";
import { post, setCsrf } from "../../lib/api";
import { useSession } from "../../lib/session";
import type { Session } from "../../lib/types";

function Join() {
  const { t } = useT();
  const { setSession } = useSession();
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await post<Session & { eventId?: string }>("/invitations/accept",
      { token, displayName: name || undefined, password: password || undefined });
    if (r.ok && r.data) {
      setCsrf(r.data.csrfToken);
      setSession(r.data);
      const event = r.data.memberships.at(-1)?.eventId;
      router.replace(event ? `/events/${event}` : "/");
    } else setError(true);
  };

  return (
    <div className="page narrow">
      <form className="panel stack" onSubmit={submit} aria-labelledby="join-h">
        <h1 id="join-h">{t("join.title")}</h1>
        <label>{t("join.name")}<input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} /></label>
        <label>{t("join.password")}<input type="password" minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" /></label>
        {error && <p role="alert" className="badge danger">{t("join.invalid")}</p>}
        <button type="submit" className="primary" disabled={!token}>{t("join.submit")}</button>
      </form>
    </div>
  );
}

export default function JoinPage() {
  return <Suspense fallback={null}><Join /></Suspense>;
}
