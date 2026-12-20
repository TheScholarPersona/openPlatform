"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useT } from "../../i18n";
import { typed, setCsrf } from "../../lib/api";
import { useSession } from "../../lib/session";
import type { Session } from "../../lib/types";

function Login() {
  const { t } = useT();
  const { setSession } = useSession();
  const router = useRouter();
  const next = useSearchParams().get("next") ?? "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    const { data, response } = await typed.POST("/api/v1/session", { body: { email, password } });
    setBusy(false);
    if (response.ok && data) {
      setCsrf(data.csrfToken);
      setSession(data as Session);
      router.replace(next.startsWith("/") && !next.startsWith("//") ? next : "/");
    } else setError(true);
  };

  return (
    <div className="page narrow">
      <form className="panel stack" onSubmit={submit} aria-labelledby="login-h">
        <h1 id="login-h">{t("login.title")}</h1>
        <label>{t("login.email")}<input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>{t("login.password")}<input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
        {error && <p role="alert" className="badge danger">{t("login.failed")}</p>}
        <button type="submit" className="primary" disabled={busy}>{t("login.submit")}</button>
      </form>
    </div>
  );
}

export default function LoginPage() {
  return <Suspense fallback={null}><Login /></Suspense>;
}
