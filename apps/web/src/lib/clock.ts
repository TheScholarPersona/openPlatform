"use client";

import { useEffect, useState } from "react";
import type { Snapshot } from "./types";

/** Run-clock "now" derived from the last snapshot (simulated clocks may be frozen, rate 0). */
export function useRunNow(snapshot: Snapshot | null, lastSync: Date | null): string | null {
  const [wallMs, setWallMs] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setWallMs(Date.now());
    const first = setTimeout(tick, 0);
    const id = setInterval(tick, 1000);
    return () => { clearTimeout(first); clearInterval(id); };
  }, []);
  if (!snapshot || !lastSync) return null;
  const elapsed = Math.max(0, (wallMs ?? lastSync.getTime()) - lastSync.getTime()) * snapshot.clock.rate;
  return new Date(new Date(snapshot.clock.now).getTime() + elapsed).toISOString();
}
