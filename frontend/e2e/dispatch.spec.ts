import { execFileSync } from "node:child_process";

import { expect, test, type Page } from "@playwright/test";

const PIN = "1111"; // demo seed value, see README

test.beforeEach(async ({ page }) => {
  execFileSync("../backend/.venv/bin/python", ["../backend/scripts/e2e_server.py", "reset"]);
  await page.goto("/");
  await page.getByLabel("Name").fill("clerk");
  await page.getByLabel("PIN").fill(PIN);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "Start session" }).click();
});

async function type(page: Page, fields: Record<string, string>) {
  for (const [label, value] of Object.entries(fields)) await page.getByLabel(label).fill(value);
  await page.getByRole("button", { name: "Check order" }).click();
}

const row = (page: Page, label: string) =>
  page.locator("dt", { hasText: new RegExp(`^${label}$`) }).locator("xpath=following-sibling::dd");

const log = (page: Page) => page.getByRole("region", { name: "Action log" });

async function smallTargets(page: Page): Promise<string[]> {
  return page
    .locator("button:visible, input:visible")
    .evaluateAll((elements) =>
      elements
        .filter((e) => e.getBoundingClientRect().height < 48)
        .map((e) => e.outerHTML.slice(0, 80)),
    );
}

test("e2e_typed_happy_path", async ({ page }) => {
  expect(await smallTargets(page)).toEqual([]);
  await type(page, { "Order number": "1024", Quantity: "40" });
  await expect(page.getByRole("heading", { name: "Confirm dispatch" })).toBeVisible();
  expect(await smallTargets(page)).toEqual([]);
  await page.getByRole("button", { name: "Tap to save" }).click();
  await expect(page.getByText("Order 1024: 40 dispatched. Pending 20.")).toBeVisible();
  await expect(page.getByTestId("status-chip")).toHaveText("Saved");
  await expect(log(page)).toContainText(/Save · saved.*\d+ms/);
  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByText("40 pieces · M8 Flange Bolt")).toBeVisible();
});

test("e2e_confirm_screen_matches_draft", async ({ page }) => {
  const reply = page.waitForResponse((r) => r.url().endsWith("/api/dispatch/propose"));
  await type(page, { "Order number": "1024", Quantity: "40", "Note (optional)": "Balance tomorrow" });
  const draft = await (await reply).json();
  await expect(row(page, "Order")).toHaveText(draft.order_no);
  await expect(row(page, "Customer")).toHaveText(draft.customer);
  await expect(row(page, "Ordered")).toHaveText(String(draft.ordered_qty));
  await expect(row(page, "Dispatch now")).toHaveText(String(draft.dispatch_now));
  await expect(row(page, "Pending after")).toHaveText(String(draft.pending_after));
  await expect(page.getByTestId("read-back")).toHaveText(`“${draft.read_back}”`);
  await expect(page.getByText("MOCK").first()).toBeVisible();
  await expect(page.getByText("Say ‘Yes’ to save")).toHaveCount(0);
});

test("e2e_blocked_state", async ({ page }) => {
  await type(page, { "Order number": "1011", Quantity: "40" });
  await expect(page.getByRole("alert")).toContainText("Only 20 pieces are pending on order 1011.");
  await expect(page.getByRole("button", { name: "Tap to save" })).toHaveCount(0);
  await page.getByRole("button", { name: "Use 20" }).click();
  await expect(row(page, "Dispatch now")).toHaveText("20");
  await expect(row(page, "Pending after")).toHaveText("0");
});

test("e2e_ambiguous_pick", async ({ page }) => {
  await type(page, { "Customer name": "ABC Traders", Quantity: "5" });
  await expect(page.getByRole("button", { name: /Order 1024/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Tap to save" })).toHaveCount(0);
  await page.getByRole("button", { name: /Order 1031/ }).click();
  await expect(row(page, "Order")).toHaveText("1031");
  await expect(row(page, "Pending after")).toHaveText("20");
});

test("e2e_cancel", async ({ page }) => {
  await type(page, { "Order number": "1024", Quantity: "40" });
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("status")).toHaveText("Cancelled. Nothing was saved.");
  await expect(page.getByLabel("Order number")).toHaveValue("");
  await expect(page.getByLabel("Quantity")).toHaveValue("");
  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByText("40 pieces")).toHaveCount(0);
});

test("e2e_correct_then_save_only_the_corrected_value", async ({ page }) => {
  await type(page, { "Order number": "1024", Quantity: "14" });
  await page.getByRole("button", { name: "Correct" }).click();
  await page.getByLabel("Quantity").fill("40");
  await page.getByRole("button", { name: "Check order" }).click();
  await expect(row(page, "Dispatch now")).toHaveText("40");
  await page.getByRole("button", { name: "Tap to save" }).click();
  await expect(page.getByText("Pending 20.")).toBeVisible();
});

test("e2e_missing_and_unknown_keep_the_quantity", async ({ page }) => {
  await type(page, { Quantity: "40" });
  await expect(page.getByRole("status")).toHaveText("Which order?");
  await expect(page.getByLabel("Quantity")).toHaveValue("40");
  await type(page, { "Order number": "9999" });
  await expect(page.getByRole("status")).toContainText("repeat or spell");
  await expect(page.getByLabel("Quantity")).toHaveValue("40");
});

test("e2e_failed_save_claims_nothing_and_retries", async ({ page }) => {
  await type(page, { "Order number": "1024", Quantity: "40" });
  await page.route("**/api/dispatch/commit", (route) => route.abort());
  await page.getByRole("button", { name: "Tap to save" }).click();
  await expect(page.getByRole("alert")).toContainText("It is safe to retry.");
  await expect(page.getByText("40 dispatched")).toHaveCount(0);
  await page.unroute("**/api/dispatch/commit");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("Order 1024: 40 dispatched. Pending 20.")).toBeVisible();
});
