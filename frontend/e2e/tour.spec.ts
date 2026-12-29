// The quickstart tour on a real `schemagen app` with a fresh home (tour_done false): it starts after the example opens, each
// step is finished by doing the real action, it can be skipped and replayed. Steps whose target is missing are skipped.
import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { startServer, type Server } from "./server";

test.describe.configure({ mode: "serial" });
const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../docs/screens/7-tour");
const pop = (p: Page) => p.locator(".driver-popover.sg-tour");
const count = (p: Page) => pop(p).locator(".sg-tour-count");
const title = (p: Page) => pop(p).locator(".driver-popover-title");

let srv: Server;
test.beforeAll(async () => { srv = await startServer(8830); });
test.afterAll(() => srv.stop());

const tourDone = async (page: Page) => (await (await page.request.get(srv.url + "api/session")).json()).tour_done as boolean;
const inViewport = async (page: Page) => {
  const b = (await pop(page).boundingBox())!, v = page.viewportSize()!;
  expect(b.x).toBeGreaterThanOrEqual(0); expect(b.y).toBeGreaterThanOrEqual(0);
  expect(b.x + b.width).toBeLessThanOrEqual(v.width); expect(b.y + b.height).toBeLessThanOrEqual(v.height);
};

/** Does each step's real action and checks the next step shows. Returns the titles seen. */
async function walk(page: Page, shot?: (n: number) => Promise<void>) {
  const seen: string[] = [];
  const at = async (t: string) => { await expect(title(page)).toHaveText(t); await page.waitForTimeout(500); await inViewport(page); seen.push(t); };
  await at("Colour by sub-system or zone");
  if (shot) await shot(1);
  await page.getByRole("group", { name: "Colour the map by" }).getByRole("button", { name: "Zone", exact: true }).click();
  await at("Click a part for its details");
  if (shot) await shot(2);
  await page.locator('[data-tour-node="CB-XPDR"]').click();
  await at("Everything about one part");
  await page.locator(".scrim .dialog").getByRole("button", { name: "Close" }).click();
  await at("Shift-click to follow a circuit");
  await expect(page.locator(".scrim .dialog")).toHaveCount(0);
  if (shot) await shot(3);
  await page.locator('[data-tour-node="MAIN-BATTERY"]').click({ modifiers: ["Shift"] });
  await at("Simulate to check power");
  if (shot) await shot(4);
  await page.locator("[data-tour=simulate]").click();
  await at("What the simulation shows");                 // the same step, now on the result; it waits for Next
  await expect(count(page)).toHaveText("4 of 5");
  if (shot) await shot(5);
  await pop(page).getByRole("button", { name: "Next" }).click();
  await at("Export the wiring diagrams");
  return seen;
}

/** The example open, with no tour showing: a test may run on a fresh server (alone, or after a failure restarted the worker). */
async function openProject(page: Page) {
  const example = page.getByRole("button", { name: "Open the example project" });
  await expect(page.locator(".node-card").first().or(example)).toBeVisible({ timeout: 20_000 });
  if (await example.isVisible()) await example.click();  // run on its own: no project open yet
  await expect(page.locator(".node-card").first()).toBeVisible({ timeout: 20_000 });
  if (await page.locator(".driver-popover.sg-tour").count()) await page.locator(".driver-popover.sg-tour").getByRole("button", { name: "Skip tour" }).click();
}

test("starts after the example opens; each step advances on the real action; Done ends it for good", async ({ page }) => {
  await page.goto(srv.url);
  await page.getByRole("button", { name: "Open the example project" }).click();
  await expect(page.locator(".node-card").first()).toBeVisible({ timeout: 20_000 });
  await expect(pop(page)).toBeVisible();
  await expect(count(page)).toHaveText("1 of 5");
  const seen = await walk(page);
  expect(seen).toHaveLength(7);   // five steps; the card and the simulation result are second phases
  await expect(count(page)).toHaveText("5 of 5");
  await pop(page).getByRole("button", { name: "Done" }).click();
  await expect(pop(page)).toHaveCount(0);
  await expect(page.locator(".driver-overlay")).toHaveCount(0);
  await expect.poll(() => tourDone(page)).toBe(true);
});

test("Next moves on without the action, a card never opened is skipped, Skip ends it, no tour on reload", async ({ page }) => {
  await page.goto(srv.url);
  await expect(page.locator(".node-card").first()).toBeVisible({ timeout: 20_000 });
  await expect(pop(page)).toHaveCount(0);
  await page.getByRole("button", { name: "Help" }).click();
  await page.getByRole("menuitem", { name: "Replay the tour" }).click();
  await expect(title(page)).toHaveText("Colour by sub-system or zone");
  await pop(page).getByRole("button", { name: "Next" }).click();
  await expect(title(page)).toHaveText("Click a part for its details");
  await pop(page).getByRole("button", { name: "Next" }).click();
  await expect(title(page)).toHaveText("Shift-click to follow a circuit");
  await pop(page).getByRole("button", { name: "Skip tour" }).click();
  await expect(pop(page)).toHaveCount(0);
  await expect(page.locator(".driver-overlay")).toHaveCount(0);
});

test("replay from the help menu runs the whole tour again", async ({ page }) => {
  await page.goto(srv.url);
  await openProject(page);
  await page.getByRole("button", { name: "Help" }).click();
  await page.getByRole("menuitem", { name: "Replay the tour" }).click();
  await walk(page);
  await pop(page).getByRole("button", { name: "Done" }).click();
  await expect(pop(page)).toHaveCount(0);
});

for (const [w, h] of [[1366, 768], [1920, 1080]]) for (const theme of ["light", "dark"]) {
  test(`screenshots ${w}x${h} ${theme}`, async ({ page }) => {
    fs.mkdirSync(OUT, { recursive: true });
    await page.setViewportSize({ width: w, height: h });
    await page.request.post(srv.url + "api/settings", { data: { theme } });
    await page.goto(srv.url);
    await openProject(page);
    await page.getByRole("button", { name: "Help" }).click();
    await page.getByRole("menuitem", { name: "Replay the tour" }).click();
    const names: Record<number, string> = { 1: "1-colour", 2: "2-component", 3: "3-shift-click", 4: "4-simulate", 5: "5-result" };
    await walk(page, async (n) => { await page.mouse.move(5, h - 5); await page.waitForTimeout(400); await page.screenshot({ path: path.join(OUT, `${names[n]}-${w}-${theme}.png`) }); });
    await pop(page).getByRole("button", { name: "Done" }).click();
  });
}
