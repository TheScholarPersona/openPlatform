import { expect, test } from "@playwright/test";
import { USERS, login, seedWedding } from "./helpers";

// Layout at both project widths (desktop 1440, mobile Pixel 7) plus 360 and 768.
for (const width of [360, 768, 1440]) {
  test(`plan view, run sheet and export at ${width}px`, async ({ page }) => {
    const eventId = seedWedding();
    await page.setViewportSize({ width, height: 900 });
    await login(page, USERS.coordinator);
    await page.goto(`/events/${eventId}`);
    await page.getByRole("button", { name: "Plan view" }).click();
    await expect(page.getByTestId("plan-view")).toBeVisible();
    await expect(page.getByTestId("row-dinner").getByTestId("fixed-badge")).toBeVisible();
    await expect(page.getByTestId("time-dinner")).toHaveText("18:00–19:30");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(1);
    const csv = await page.request.get(`/api/v1/events/${eventId}/export.csv`);
    expect(csv.status()).toBe(200);
    expect(await csv.text()).toContain("Dinner");
    await page.goto(`/events/${eventId}/print`);
    await expect(page.getByTestId("run-sheet")).toContainText("First dance");
  });
}

test("mobile contributor view keeps one-hand targets", async ({ page }) => {
  const eventId = seedWedding();
  await login(page, USERS.photographer);
  await page.goto(`/events/${eventId}`);
  await expect(page.getByTestId("mobile-view")).toBeVisible();
  for (const name of ["+5 min", "+15 min", "+30 min", "Done"]) {
    const box = await page.getByRole("button", { name }).boundingBox();
    expect(box!.height).toBeGreaterThanOrEqual(44);
  }
});

test("JSON import preview validates before creating", async ({ page }) => {
  await login(page, USERS.coordinator);
  await page.goto("/");
  const plan = {
    format: "eventflow.plan", version: 1,
    event: { name: "Imported event", timezone: "Europe/Berlin", windowStart: "2027-07-01T09:00", windowEnd: "2027-07-01T12:00" },
    resources: [{ key: "pat", name: "Pat", kind: "person", capacity: 1 }], transfers: [],
    activities: [{ key: "a", title: "Setup", start: "2027-07-01T09:30", minutes: 30, resources: [{ key: "pat" }] }],
  };
  const input = page.getByLabel("Import plan (JSON)").last();
  const create = page.getByRole("button", { name: "Create event" });
  // invalid documents are explained and cannot be created
  await input.fill("{ not json");
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByTestId("import-error")).toHaveText("This is not valid JSON.");
  await expect(create).toBeDisabled();
  const broken = { ...plan, activities: [{ ...plan.activities[0]!, resources: [{ key: "nobody" }] }] };
  await input.fill(JSON.stringify(broken));
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByTestId("import-error")).toContainText("The plan document is invalid:");
  await expect(page.getByTestId("import-error")).toContainText("activities[0].resources[0].key: unknown resource");
  await expect(create).toBeDisabled();
  // a valid document: preview, then create
  await input.fill(JSON.stringify(plan));
  await expect(page.getByTestId("import-error")).toHaveCount(0);
  await page.getByRole("button", { name: "Preview" }).click();
  await expect(page.getByTestId("preview")).toContainText("Imported event: 1 activities, 1 resources");
  await create.click();
  await expect(page.getByTestId("plan-view")).toBeVisible();
  await expect(page.getByTestId("time-a")).toHaveText("09:30–10:00");
});
