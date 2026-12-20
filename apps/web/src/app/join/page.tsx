"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { UserPlus } from "lucide-react";
import { Alert } from "../../components/ui/alert";
import { Button } from "../../components/ui/button";
import { Card } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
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
    <div className="mx-auto max-w-[480px] p-4 pt-10">
      <Card className="p-6">
        <form className="space-y-4" onSubmit={submit} aria-labelledby="join-h">
          <h1 id="join-h" className="m-0">{t("join.title")}</h1>
          <Label>{t("join.name")}<Input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} /></Label>
          <Label>{t("join.password")}
            <Input type="password" minLength={12} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
          </Label>
          {error && <Alert variant="destructive" role="alert">{t("join.invalid")}</Alert>}
          <Button type="submit" variant="default" className="w-full" disabled={!token}><UserPlus aria-hidden="true" />{t("join.submit")}</Button>
        </form>
      </Card>
    </div>
  );
}

export default function JoinPage() {
  return <Suspense fallback={null}><Join /></Suspense>;
}
