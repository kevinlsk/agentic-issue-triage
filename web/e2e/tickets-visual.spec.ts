import { mkdirSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { installTicketApiMock } from "./fixtures";

const ARTIFACT_DIR = "/opt/cursor/artifacts/m13-screenshots";
const VIEWPORTS = [
  { name: "desktop", width: 1280, height: 720 },
  { name: "mobile", width: 390, height: 844 },
] as const;
const STATES = ["empty", "loading", "populated", "error"] as const;

async function capture(page: Page, state: (typeof STATES)[number], viewport: (typeof VIEWPORTS)[number]) {
  mkdirSync(ARTIFACT_DIR, { recursive: true });
  const path = `${ARTIFACT_DIR}/${state}-${viewport.name}.png`;
  await page.screenshot({ path, fullPage: true, animations: "disabled" });
  const baselinesEnabled = process.env.VISUAL_BASELINES === "1";
  if (!baselinesEnabled) {
    test.info().annotations.push({
      type: "skip-baseline",
      description: "Visual baselines are not locked until human sign-off",
    });
    return;
  }
  await expect(page).toHaveScreenshot(`${state}-${viewport.name}.png`, {
    fullPage: true,
    animations: "disabled",
  });
}

async function prepareState(page: Page, state: (typeof STATES)[number]) {
  if (state === "empty") {
    await installTicketApiMock(page);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Ticket submission and trace" })).toBeVisible();
    return;
  }
  if (state === "loading") {
    await installTicketApiMock(page, { holdPending: true });
    await page.goto("/");
    await page.getByRole("textbox", { name: "Title" }).fill("Custom crash");
    await page.getByRole("textbox", { name: "Body" }).fill("repro steps");
    await page.getByRole("button", { name: /submit/i }).click();
    await expect(page.getByRole("status").filter({ hasText: /pending|looking up|loading|triage/i })).toBeVisible();
    return;
  }
  if (state === "populated") {
    await installTicketApiMock(page, { completeDelayMs: 50 });
    await page.goto("/");
    await page.getByRole("textbox", { name: "Title" }).fill("Custom crash");
    await page.getByRole("textbox", { name: "Body" }).fill("repro steps");
    await page.getByRole("button", { name: /submit/i }).click();
    await expect(page.getByRole("region", { name: /triage result/i })).toBeVisible();
    return;
  }
  await installTicketApiMock(page, { postStatus: 500, postFailures: 1 });
  await page.goto("/");
  await page.getByRole("textbox", { name: "Title" }).fill("Custom crash");
  await page.getByRole("textbox", { name: "Body" }).fill("repro steps");
  await page.getByRole("button", { name: /submit/i }).click();
  await expect(page.getByRole("alert").filter({ hasText: /fail|error|unable|could not/i })).toBeVisible();
}

test("Visual approval uses deterministic-data screenshots before baselines are locked", async ({
  page,
}) => {
  for (const viewport of VIEWPORTS) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    for (const state of STATES) {
      await prepareState(page, state);
      await capture(page, state, viewport);
    }
  }
});
