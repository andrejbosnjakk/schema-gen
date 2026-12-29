// The wire list and the issues are closed when a project opens (D143): a test that needs them opens them like a user does.
import { expect, type Page } from "@playwright/test";

export async function showWires(p: Page) {
  const handle = p.locator(".drawer-handle");
  await expect(p.locator("[data-tour=diagram] .node-card, .react-flow .card").first()).toBeVisible({ timeout: 20_000 });
  if (await handle.getAttribute("aria-expanded") !== "true") await handle.click();
  await expect(p.locator("[role=row][data-id]").first()).toBeVisible();
}

export async function showIssues(p: Page) {
  const chip = p.locator(".issues-chip");
  await expect(chip).toBeVisible({ timeout: 20_000 });
  if (await chip.getAttribute("aria-expanded") !== "true") await chip.click();
  await expect(p.locator(".issue").first()).toBeVisible();
}
