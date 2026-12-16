// Round 1.3e, a simpler app, against the in-memory mock: colour by sub-system or zone, the Simulate pre-flight, read-only cards,
// the Export menu, the first-open line.
import { expect, test, type Page } from "@playwright/test";

const node = (p: Page, id: string) => p.locator(`.node-card[data-tour-node="${id}"]`);
const open = async (p: Page, q = "") => { await p.goto(`/?mock=1&open=1${q}`); await expect(p.locator(".node-card").first()).toBeVisible(); await p.waitForTimeout(500); };
const seg = (p: Page, name: string) => p.getByRole("group", { name: "Colour the map by" }).getByRole("button", { name, exact: true });
const legend = (p: Page) => p.locator(".cat-legend");

test("A: colour by sub-system or zone, the legend highlights a row, the choice is kept per project", async ({ page }) => {
  await open(page);
  await expect(seg(page, "Sub-system")).toHaveAttribute("aria-pressed", "true");
  await expect(node(page, "EFIS")).toHaveClass(/\bcat\b/);
  await expect(node(page, "X-FW")).toHaveClass(/cat-none/);                     // a harness connector has no sub-system: grey, dashed
  await expect(legend(page)).toContainText("Electrical power");
  const efis = await node(page, "EFIS").evaluate((e) => getComputedStyle(e).borderLeftColor);
  const bat = await node(page, "MAIN-BATTERY").evaluate((e) => getComputedStyle(e).borderLeftColor);
  expect(efis).not.toBe(bat);                                                      // two systems, two hues

  await legend(page).getByRole("button", { name: /^Avionics/ }).click();          // highlight a system's parts
  await expect(node(page, "EFIS")).toHaveClass(/\bhl\b/);
  await expect(node(page, "MAIN-BATTERY")).toHaveClass(/\bdim\b/);
  await legend(page).getByRole("button", { name: /^Avionics/ }).click();          // again: cleared
  await expect(page.locator(".node-card.dim")).toHaveCount(0);
  await legend(page).getByRole("button", { name: "Show the sub-systems of Avionics" }).click();
  await expect(legend(page).getByRole("button", { name: /^Flight display/ })).toBeVisible();

  await seg(page, "Zone").click();
  await expect(seg(page, "Zone")).toHaveAttribute("aria-pressed", "true");
  await expect(legend(page)).toHaveAttribute("aria-label", "Zones");
  await legend(page).getByRole("button", { name: /^Motor bay/ }).click();
  await expect(node(page, "MOTOR-CONTROLLER")).toHaveClass(/\bhl\b/);
  await expect(node(page, "EFIS")).toHaveClass(/\bdim\b/);

  await page.getByRole("button", { name: "Back to the start screen" }).click();   // the same project again: still by zone
  await page.getByRole("button", { name: "Open the example project" }).click();
  await expect(seg(page, "Zone")).toHaveAttribute("aria-pressed", "true");
});

test("A: while a simulation is shown the category is only the stripe", async ({ page }) => {
  await open(page);
  const bg = () => node(page, "EFIS").evaluate((e) => getComputedStyle(e).backgroundColor);
  const tinted = await bg();
  await page.getByRole("button", { name: "Simulate" }).click();
  await expect(page.locator(".flow.simulated")).toBeVisible();
  expect(await bg()).not.toBe(tinted);
  expect(await node(page, "EFIS").evaluate((e) => getComputedStyle(e).borderLeftWidth)).toBe("4px");
});
