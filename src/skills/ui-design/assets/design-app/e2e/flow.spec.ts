import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

// The clickable prototype works at every width: the flows of the brief, on the mock scenarios.
// The page clock starts at design.json's "now"; runFor() moves the mock API and stream timers.

const now = new Date((JSON.parse(readFileSync("design.json", "utf8")) as { now: string }).now);

test.beforeEach(async ({ page }) => {
  await page.clock.install({ time: now });
});

const title = (page: Page) => page.getByRole("heading", { level: 1 });
const orders = (page: Page) => page.getByRole("list", { name: "Orders" });

test("open an order from the list and go back", async ({ page }) => {
  await page.goto("/");
  await expect(title(page)).toHaveText("Orders");
  await orders(page).getByRole("button").first().click();
  await expect(title(page)).toHaveText(/^Order #\d+$/);
  await expect(page.getByRole("list", { name: "Lines" })).toBeVisible();
  await page.getByRole("button", { name: "All orders" }).click();
  await expect(title(page)).toHaveText("Orders");
});

test("a failed load recovers on retry", async ({ page }) => {
  await page.goto("/?scenario=error");
  await expect(page.getByRole("alert")).toContainText("Orders did not load");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(orders(page)).toBeVisible();
});

test("a slow load says so after 3 seconds", async ({ page }) => {
  await page.goto("/?scenario=slow");
  await expect(page.getByRole("status", { name: "Loading orders" })).toBeVisible();
  await expect(page.getByText("Still loading")).toBeHidden();
  await page.clock.runFor(3_000);
  await expect(page.getByText("Still loading")).toBeVisible();
});

test("live orders arrive and count once", async ({ page }) => {
  await page.goto("/?scenario=realtime");
  await expect(page.getByText("24 orders", { exact: true })).toBeVisible();
  await page.clock.runFor(7_000);
  await expect(page.getByText("26 orders · 2 new, 1 updated just now")).toBeVisible();
  await expect(orders(page).getByRole("listitem")).toHaveCount(26);
});

test("an order paid while it is open shows its new status", async ({ page }) => {
  await page.goto("/?scenario=realtime");
  await orders(page).getByRole("button").filter({ hasText: "Pending" }).first().click();
  await expect(title(page)).toHaveText(/^Order #\d+$/);
  await page.clock.runFor(6_000);
  await expect(page.getByText("Paid just now")).toBeVisible();
});

test("a missing order says so and leads back", async ({ page }) => {
  await page.goto("/orders/ord_does_not_exist");
  await expect(page.getByRole("alert")).toContainText("This order does not exist");
  await page.getByRole("button", { name: "Back to all orders" }).click();
  await expect(title(page)).toHaveText("Orders");
});

test("the gallery shows every state", async ({ page }) => {
  const design = JSON.parse(readFileSync("design.json", "utf8")) as {
    screens: Record<string, { states: Record<string, string> }>;
  };
  const drawn = Object.values(design.screens)
    .flatMap(({ states }) => Object.values(states))
    .filter((description) => !description.startsWith("none:"));
  await page.goto("/gallery");
  await expect(page.locator("iframe")).toHaveCount(drawn.length);
});
