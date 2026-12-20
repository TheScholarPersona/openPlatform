"use client";

// Snapshot + live channel. The WebSocket only carries invalidations; data always comes from a fresh,
// consistent snapshot. While disconnected the last snapshot stays visible with its timestamp and
// writes are disabled; after reconnecting the snapshot is reloaded before edits are enabled again.
import { useCallback, useEffect, useRef, useState } from "react";
import { get } from "./api";
import type { ApiErrorBody, Snapshot } from "./types";

export type Connection = "connecting" | "live" | "disconnected";

function wsBase(): string {
  const configured = process.env.NEXT_PUBLIC_WS_BASE;
  if (configured) return configured;
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  // local pilot: the web app runs on :3000 and the API on :8000 of the same host
  return location.port === "3000" ? `${proto}//${location.hostname}:8000` : `${proto}//${location.host}`;
}

export function useLive(eventId: string) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<{ status: number; body?: ApiErrorBody } | null>(null);
  const [connection, setConnection] = useState<Connection>("connecting");
  const [lastSync, setLastSync] = useState<Date | null>(null);
  const seq = useRef(0);
  const pending = useRef<ReturnType<typeof setTimeout> | null>(null);

  const refresh = useCallback(async () => {
    const r = await get<Snapshot>(`/events/${eventId}/snapshot`);
    if (r.ok && r.data) {
      seq.current = r.data.sequence;
      setSnapshot(r.data);
      setLastSync(new Date());
      setError(null);
      return true;
    }
    if (r.status !== 0) setError({ status: r.status, body: r.error });
    return false;
  }, [eventId]);

  const scheduleRefresh = useCallback(() => {
    if (pending.current) return;
    pending.current = setTimeout(() => { pending.current = null; void refresh(); }, 150);
  }, [refresh]);

  useEffect(() => {
    let socket: WebSocket | null = null;
    let closed = false;
    let attempt = 0;
    let retry: ReturnType<typeof setTimeout> | null = null;

    const connect = async () => {
      setConnection("connecting");
      const ok = await refresh();
      if (closed) return;
      if (!ok) { schedule(); return; }
      socket = new WebSocket(`${wsBase()}/ws/events/${eventId}`);
      socket.onopen = () => socket?.send(JSON.stringify({ after: seq.current }));
      socket.onmessage = (ev) => {
        const msg = JSON.parse(String(ev.data)) as { type: string; cursor?: number };
        if (msg.type === "ready") { attempt = 0; setConnection("live"); }
        // notifications and escalations invalidate without a new fact, so the cursor may be unchanged
        else if (msg.type === "resync" || msg.type === "invalidate") scheduleRefresh();
      };
      socket.onclose = () => {
        if (closed) return;
        setConnection("disconnected");
        schedule();
      };
    };
    const schedule = () => {
      const delay = [1000, 2000, 5000, 10000][Math.min(attempt++, 3)];
      retry = setTimeout(() => void connect(), delay);
    };
    const offline = () => { setConnection("disconnected"); socket?.close(); };
    window.addEventListener("offline", offline);
    void connect();
    return () => {
      closed = true;
      window.removeEventListener("offline", offline);
      if (retry) clearTimeout(retry);
      if (pending.current) clearTimeout(pending.current);
      socket?.close();
    };
  }, [eventId, refresh, scheduleRefresh]);

  return { snapshot, error, connection, lastSync, refresh, writable: connection === "live" };
}
