// Local wall-clock formatting in the event's zone. Cross-day values show the date and zone explicitly.

export function hhmm(iso: string | null | undefined, zone: string): string {
  if (!iso) return "–";
  return new Intl.DateTimeFormat("en-GB", { timeZone: zone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .format(new Date(iso));
}

export function dayOf(iso: string, zone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" })
    .format(new Date(iso));
}

export function full(iso: string | null | undefined, zone: string, locale: string): string {
  if (!iso) return "–";
  return new Intl.DateTimeFormat(locale, {
    timeZone: zone, weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
    timeZoneName: "short", hourCycle: "h23",
  }).format(new Date(iso));
}

/** Time of day, with the date when it falls on another day than ``reference``. */
export function when(iso: string | null | undefined, zone: string, reference: string, locale: string): string {
  if (!iso) return "–";
  return dayOf(iso, zone) === dayOf(reference, zone) ? hhmm(iso, zone) : full(iso, zone, locale);
}

export function minutesBetween(a: string, b: string): number {
  return Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60000);
}

export function addMinutes(iso: string, minutes: number): string {
  return new Date(new Date(iso).getTime() + minutes * 60000).toISOString();
}
