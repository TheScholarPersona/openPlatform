"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { LogIn } from "lucide-react";
import { Alert } from "../../components/ui/alert";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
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
    <div className="mx-auto max-w-[480px] p-4 pt-10">
      <Card className="p-6">
        <form className="space-y-4" onSubmit={submit} aria-labelledby="login-h">
          <h1 id="login-h" className="m-0">{t("login.title")}</h1>
          <Label>{t("login.email")}
            <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </Label>
          <Label>{t("login.password")}
            <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </Label>
          {error && <Alert variant="destructive" role="alert">{t("login.failed")}</Alert>}
          <Button type="submit" variant="default" className="w-full" disabled={busy}><LogIn aria-hidden="true" />{t("login.submit")}</Button>
        </form>
      </Card>
    </div>
  );
}

export default function LoginPage() {
  return <Suspense fallback={null}><Login /></Suspense>;
}
