import { expect, test } from "@playwright/test";
import { USERS, api, freezeClock, login, seedWedding, session, tabTo } from "./helpers";

// T05: access, recovery, locales and keyboard-only approval.
test("observer sees the redacted published schedule and cannot read proposals", async ({ page }) => {
  const eventId = seedWedding();
  await login(page, USERS.observer);
  await page.goto(`/events/${eventId}`);
  await expect(page.getByTestId("observer-view")).toBeVisible();
  await expect(page.getByTestId("obs-dinner")).toContainText("18:00–19:30");
  const proposals = await page.request.get(`/api/v1/events/${eventId}/proposals/00000000-0000-0000-0000-000000000000`);
  expect(proposals.status()).toBe(403);
});

test("contributor cannot mutate another order and foreign events are hidden", async ({ page }) => {
  const eventId = seedWedding();
  await login(page, USERS.kitchen);
  const snap = await (await page.request.get(`/api/v1/events/${eventId}/snapshot`)).json();
  const shoot = snap.activities.find((a: { key: string }) => a.key === "shoot");
  const r = await api(page, "POST", `/events/${eventId}/orders/${shoot.orderId}/forecast`, { orderVersion: shoot.orderVersion, remainingMinutes: 5 });
  expect(r.status()).toBe(403);
  await page.goto(`/events/00000000-0000-4000-8000-000000000000`);
  await expect(page.getByTestId("event-error")).toBeVisible();
});

test("expired or unknown invitation is rejected", async ({ page }) => {
  await page.goto("/join?token=this-token-does-not-exist-123456");
  await page.getByRole("button", { name: /Join|Beitreten/ }).click();
  await expect(page.getByRole("alert")).toBeVisible();
});

test("disconnect disables writes; reconnect loads a fresh snapshot", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "runs once");
  const eventId = seedWedding();
  const coord = await session(browser, USERS.coordinator);
  const photo = await session(browser, USERS.photographer, true);
  await freezeClock(coord.page, eventId);
  await coord.page.goto(`/events/${eventId}`);
  await expect(coord.page.getByTestId("connection")).toHaveAttribute("data-state", "live");
  await coord.context.setOffline(true);
  await expect(coord.page.getByTestId("connection")).toHaveAttribute("data-state", /disconnected|connecting/);
  await expect(coord.page.getByRole("button", { name: "Compute again" })).toBeDisabled();
  // another browser changes the facts meanwhile
  const snap = await (await photo.page.request.get(`/api/v1/events/${eventId}/snapshot`)).json();
  const shoot = snap.activities.find((a: { key: string }) => a.key === "shoot");
  const r = await api(photo.page, "POST", `/events/${eventId}/orders/${shoot.orderId}/forecast`,
    { orderVersion: shoot.orderVersion, remainingMinutes: 45 });
  expect(r.status()).toBe(202);
  await expect(coord.page.getByTestId("active-shoot")).not.toContainText("17:30");
  await coord.context.setOffline(false);
  await expect(coord.page.getByTestId("connection")).toHaveAttribute("data-state", "live", { timeout: 30_000 });
  await expect(coord.page.getByTestId("active-shoot")).toContainText("17:30");
  await expect(coord.page.getByRole("button", { name: "Compute again" })).toBeEnabled();
  for (const s of [coord, photo]) await s.context.close();
});

test("locale switch and keyboard-only approval", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "runs once");
  const eventId = seedWedding();
  const coord = await session(browser, USERS.coordinator);
  const photo = await session(browser, USERS.photographer, true);
  await freezeClock(coord.page, eventId);
  const page = coord.page;
  // the locale is stored on the user: always restore it, or later tests would see German labels
  try {
    await page.goto(`/events/${eventId}`);
    await page.getByTestId("locale").selectOption("de");
    await expect(page.getByRole("heading", { name: "Läuft" })).toBeVisible();
    const snap = await (await photo.page.request.get(`/api/v1/events/${eventId}/snapshot`)).json();
    const shoot = snap.activities.find((a: { key: string }) => a.key === "shoot");
    await api(photo.page, "POST", `/events/${eventId}/orders/${shoot.orderId}/forecast`, { orderVersion: shoot.orderVersion, remainingMinutes: 45 });
    await expect(page.getByTestId("review")).toBeVisible();
    await page.locator("body").click({ position: { x: 5, y: 5 } });
    await tabTo(page, /Änderungen prüfen/);
    await page.keyboard.press("Enter");
    const drawer = page.getByTestId("decision-drawer");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByTestId("consequence")).toContainText("Dinner bleibt um 18:00.");
    await tabTo(page, /Veröffentlichen und informieren/);
    await page.keyboard.press("Enter");
    await expect(page.getByText("Revision 2 veröffentlicht.")).toBeVisible();
  } finally {
    expect((await api(page, "PUT", "/session/locale", { locale: "en" })).ok()).toBe(true);
    for (const s of [coord, photo]) await s.context.close();
  }
});
