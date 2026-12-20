import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, type Browser, type BrowserContext, type Page } from "@playwright/test";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../../..");

export const USERS = {
  coordinator: "coordinator@eventflow.test",
  photographer: "photographer@eventflow.test",
  bestman: "bestman@eventflow.test",
  dj: "dj@eventflow.test",
  kitchen: "kitchen@eventflow.test",
  father: "father@eventflow.test",
  observer: "observer@eventflow.test",
} as const;

function envValue(name: string): string {
  if (process.env[name]) return process.env[name]!;
  const line = readFileSync(resolve(ROOT, ".env"), "utf8").split("\n").find((l) => l.startsWith(`${name}=`));
  if (!line) throw new Error(`${name} missing: run scripts/init-env.sh`);
  return line.slice(name.length + 1).trim();
}

export const PASSWORD = envValue("SEED_PASSWORD");

/** A fresh copy of the reference wedding (synthetic users, simulated clock). Returns the event id. */
export function seedWedding(): string {
  const out = execFileSync("docker", ["compose", "exec", "-T", "-e", `SEED_PASSWORD=${PASSWORD}`, "api",
    "eventflow-seed", "--force"], { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
  const ids = out.match(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g);
  if (!ids) throw new Error(`seed printed no id: ${out}`);
  return ids[ids.length - 1]!;
}

export async function login(page: Page, email: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel(/E-Mail|Email/).fill(email);
  await page.getByLabel(/Passwort|Password/).fill(PASSWORD);
  await page.getByRole("button", { name: /Anmelden|Sign in/ }).click();
  await expect(page).toHaveURL(/\/$/);
}

export async function session(browser: Browser, email: string, mobile = false): Promise<{ context: BrowserContext; page: Page }> {
  const context = await browser.newContext(mobile
    ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }
    : { viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  await login(page, email);
  return { context, page };
}

/** Authenticated API call from a logged-in page (cookie session + CSRF header + Idempotency-Key). */
export async function api(page: Page, method: string, path: string, body?: unknown) {
  const s = await page.request.get("/api/v1/session");
  const csrf = (await s.json()).csrfToken as string;
  return page.request.fetch(`/api/v1${path}`, {
    method, data: body ?? {}, headers: { "X-CSRF-Token": csrf, "Idempotency-Key": crypto.randomUUID(), Origin: "http://localhost:3000" },
  });
}

/** Freeze the simulated clock at the fixture time so the scenario is deterministic. */
export async function freezeClock(coordinator: Page, eventId: string, local = "2027-06-12T16:45"): Promise<void> {
  const r = await api(coordinator, "POST", `/events/${eventId}/clock`, { simulatedNow: local, rate: 0 });
  expect(r.status(), await r.text()).toBe(200);
}

/** Keyboard-only: press Tab until an element with this accessible text has focus. */
export async function tabTo(page: Page, text: RegExp, limit = 80): Promise<void> {
  for (let i = 0; i < limit; i++) {
    await page.keyboard.press("Tab");
    const label = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return el ? `${el.innerText ?? ""} ${el.getAttribute("aria-label") ?? ""}` : "";
    });
    if (text.test(label)) return;
  }
  throw new Error(`could not reach ${text} with Tab`);
}
