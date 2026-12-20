import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { USERS, api, freezeClock, login, seedWedding, session } from "./helpers";

// Automated WCAG 2.1 A/AA audit (axe-core) of every view in the state a user sees it.
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

async function audit(page: Page, label: string): Promise<void> {
  const result = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const summary = result.violations.map((v) =>
    `${label}: ${v.id} (${v.impact}) ${v.help}\n${v.nodes.map((n) => `  ${n.target.join(" ")} ${n.failureSummary ?? ""}`).join("\n")}`);
  expect(summary, summary.join("\n\n")).toEqual([]);
}

test("login, invitation and event list have no WCAG A/AA violations", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("button", { name: /Sign in|Anmelden/ })).toBeVisible();
  await audit(page, "login");
  await page.goto("/join?token=this-token-does-not-exist-123456");
  await expect(page.getByRole("button", { name: /Join|Beitreten/ })).toBeVisible();
  await audit(page, "join");
  seedWedding();
  await login(page, USERS.coordinator);
  await expect(page.getByRole("button", { name: "Preview" })).toBeVisible();
  await audit(page, "event list");
});

test("control room, decision drawer, plan view and run sheet have no WCAG A/AA violations", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "coordinator views are audited at desktop width");
  const eventId = seedWedding();
  const coord = await session(browser, USERS.coordinator);
  const photo = await session(browser, USERS.photographer, true);
  const page = coord.page;
  try {
    await freezeClock(page, eventId);
    await page.goto(`/events/${eventId}`);
    await expect(page.getByTestId("connection")).toHaveAttribute("data-state", "live");
    await audit(page, "control room");
    const snap = await (await photo.page.request.get(`/api/v1/events/${eventId}/snapshot`)).json();
    const shoot = snap.activities.find((a: { key: string }) => a.key === "shoot");
    await api(photo.page, "POST", `/events/${eventId}/orders/${shoot.orderId}/forecast`, { orderVersion: shoot.orderVersion, remainingMinutes: 45 });
    await expect(page.getByTestId("review")).toBeVisible();
    await audit(page, "control room with review");
    await page.getByTestId("review").click();
    await expect(page.getByTestId("decision-drawer")).toBeVisible();
    await expect(page.getByTestId("consequence")).toBeVisible();
    await audit(page, "decision drawer");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Plan view" }).click();
    await expect(page.getByTestId("plan-view")).toBeVisible();
    await audit(page, "plan view");
    await page.goto(`/events/${eventId}/print`);
    await expect(page.getByTestId("run-sheet")).toBeVisible();
    await audit(page, "run sheet");
  } finally {
    for (const s of [coord, photo]) await s.context.close();
  }
});

test("contributor and observer views have no WCAG A/AA violations", async ({ page }) => {
  const eventId = seedWedding();
  await login(page, USERS.photographer);
  await page.goto(`/events/${eventId}`);
  await expect(page.getByTestId("mobile-view")).toBeVisible();
  await audit(page, "mobile view");
  await page.getByRole("button", { name: "+15 min" }).click();
  await expect(page.getByTestId("pending-end")).toBeVisible();
  await audit(page, "mobile view, pending end");
  await page.context().clearCookies();
  await login(page, USERS.observer);
  await page.goto(`/events/${eventId}`);
  await expect(page.getByTestId("observer-view")).toBeVisible();
  await audit(page, "observer view");
});
