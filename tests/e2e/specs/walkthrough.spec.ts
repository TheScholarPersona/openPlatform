import { expect, test } from "@playwright/test";
import { USERS, api, freezeClock, seedWedding, session } from "./helpers";

// ACCEPTANCE_CRITERIA "Functional evidence" in the browser: report the delay, add a speech and publish from
// the coordinator view; both fixed starts, five minutes of slack, no duplicate instructions, a new revision.
test("three sessions: report, request, review, publish, acknowledge", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "multi-session walkthrough runs once with explicit viewports");
  const eventId = seedWedding();
  const coord = await session(browser, USERS.coordinator);
  const photo = await session(browser, USERS.photographer, true);
  const bestman = await session(browser, USERS.bestman, true);
  const kitchen = await session(browser, USERS.kitchen, true);
  await freezeClock(coord.page, eventId);

  // coordinator: live control room (dark)
  await coord.page.goto(`/events/${eventId}`);
  await expect(coord.page.getByTestId("control-room")).toBeVisible();
  await expect(coord.page.getByTestId("revision")).toHaveText("1");
  await expect(coord.page.getByTestId("connection")).toHaveAttribute("data-state", "live");

  // photographer (mobile): +30 on the active shoot, the resulting end is shown before confirming
  await photo.page.goto(`/events/${eventId}`);
  const current = photo.page.getByTestId("current");
  await expect(current).toHaveAttribute("data-key", "shoot");
  await photo.page.getByRole("button", { name: "+30 min" }).click();
  await expect(photo.page.getByTestId("pending-end")).toContainText("17:30");
  await photo.page.getByTestId("pending-end").getByRole("button", { name: "Confirm" }).click();

  // coordinator sees the delay immediately (forecast is a fact; nothing is published yet)
  await expect(coord.page.getByTestId("active-shoot")).toContainText("17:30");

  // best man (mobile): request an additional speech after the speech, before the game
  await bestman.page.goto(`/events/${eventId}`);
  await bestman.page.getByRole("button", { name: "Request an item" }).click();
  const form = bestman.page.getByTestId("request-form");
  await form.getByLabel("Title").fill("Additional speech");
  await form.getByLabel("Minutes").fill("10");
  await form.getByLabel("After").selectOption({ label: "Speech" });
  await form.getByLabel("Before").selectOption({ label: "Wedding game" });
  await form.getByLabel("Couple").check();
  await form.getByLabel("DJ").check();
  await form.getByRole("button", { name: "Send request" }).click();
  await expect(bestman.page.getByText(/stays pending until the coordinator approves/)).toBeVisible();

  // nobody has an instruction before approval
  await kitchen.page.goto(`/events/${eventId}`);
  await expect(kitchen.page.getByTestId("mobile-view")).toBeVisible();
  await expect(kitchen.page.getByTestId("instructions")).toHaveCount(0);

  // coordinator: wait until the proposal includes the request (report and request may be solved separately)
  await expect.poll(async () => {
    const snap = await (await coord.page.request.get(`/api/v1/events/${eventId}/snapshot`)).json();
    return snap.pendingApprovals?.[0]?.headline?.added?.length ?? 0;
  }, { timeout: 30_000 }).toBeGreaterThan(0);
  // review the proposal side by side and publish
  await coord.page.getByTestId("review").click();
  const drawer = coord.page.getByTestId("decision-drawer");
  await expect(drawer.getByTestId("consequence")).toContainText("Dinner stays at 18:00.");
  await expect(drawer.getByTestId("consequence")).toContainText("First dance stays at 21:00.");
  await expect(drawer.getByTestId("consequence")).toContainText("5 minutes remain before First dance.");
  await expect(drawer.getByTestId("diff-group")).toContainText("17:30–18:00");
  await expect(drawer.getByTestId("diff-speech")).toContainText("19:30–19:45");
  await expect(drawer.getByTestId("affected")).toContainText("Kitchen lead Kim");
  await drawer.getByTestId("publish").click();
  await expect(coord.page.getByText("Revision 2 published.")).toBeVisible();
  await expect(coord.page.getByTestId("revision")).toHaveText("2");

  // kitchen (German locale): exactly one instruction (cake), dinner unchanged; acknowledge it
  const cake = kitchen.page.getByTestId("instruction-cake");
  await expect(cake).toBeVisible();
  await expect(cake).toContainText("20:00 → 20:25");
  await expect(kitchen.page.getByTestId("instructions").locator("li")).toHaveCount(1);
  await cake.getByRole("button", { name: "Bestätigen" }).click();
  await expect(cake).toHaveAttribute("data-status", "ACKNOWLEDGED");
  // the coordinator sees it live; other instructions are still open
  await expect(coord.page.getByTestId("ack-cake").filter({ hasText: "Kitchen lead Kim" })).toHaveAttribute("data-status", "ACKNOWLEDGED");
  await expect(coord.page.getByTestId("acks").locator('li[data-status="SENT"]').first()).toBeVisible();

  // no duplicate instructions for anyone (server truth)
  const snap = await (await coord.page.request.get(`/api/v1/events/${eventId}/snapshot`)).json();
  const times = Object.fromEntries(snap.activities.filter((a: { published: unknown }) => a.published)
    .map((a: { title: string; published: { start: string } }) => [a.title,
      new Date(a.published.start).toLocaleTimeString("en-GB", { timeZone: "Europe/Berlin", hour: "2-digit", minute: "2-digit" })]));
  expect(times).toMatchObject({ "Group photos": "17:30", Dinner: "18:00", Speech: "19:30", "Additional speech": "19:45",
    "Wedding game": "19:55", "Cake cutting": "20:25", "First dance": "21:00" });
  const members = await api(coord.page, "GET", `/events/${eventId}/members`);
  expect(members.status()).toBe(200);

  for (const s of [coord, photo, bestman, kitchen]) await s.context.close();
});

test("blocked case shows a blocker and no publish path", async ({ browser }, info) => {
  test.skip(info.project.name !== "desktop", "runs once");
  const eventId = seedWedding();
  const coord = await session(browser, USERS.coordinator);
  const photo = await session(browser, USERS.photographer, true);
  await freezeClock(coord.page, eventId);
  await coord.page.goto(`/events/${eventId}`);
  await photo.page.goto(`/events/${eventId}`);
  // custom remaining time counts from now: 50 minutes -> 17:35, too late for group photos before dinner
  await photo.page.getByLabel("Remaining minutes").fill("50");
  await photo.page.getByRole("button", { name: "Confirm" }).first().click();
  await expect(photo.page.getByTestId("pending-end")).toContainText("17:35");
  await photo.page.getByTestId("pending-end").getByRole("button", { name: "Confirm" }).click();

  await expect(coord.page.getByTestId("blocked")).toBeVisible();
  await expect(coord.page.getByTestId("blocked")).toContainText("Dinner has a fixed start");
  await expect(coord.page.getByTestId("blocked")).toContainText("Portrait shoot runs until its forecast");
  await expect(coord.page.getByTestId("alerts")).toContainText("Plan blocked");
  await expect(coord.page.getByTestId("review")).toHaveCount(0);
  await expect(coord.page.getByTestId("revision")).toHaveText("1");
  for (const s of [coord, photo]) await s.context.close();
});
