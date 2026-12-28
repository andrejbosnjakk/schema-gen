import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import aircraft from "../src/mock/aircraft.json" with { type: "json" };
import { lookup } from "./open";

const shown = (p: Page) => p.locator(".stop:not(.off-route) .station").evaluateAll(nodes => nodes.map(n => n.getAttribute("data-tour-node")));
const labels = (p: Page) => p.locator(".wire-entry strong");

test("keyboard lookup shows every wire with both pins in route order", async ({ page }) => {
  await page.goto("/?mock=1&open=1");
  await expect(page.locator(".overview")).toBeVisible();
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("combobox", { name: "From" })).toBeFocused();
  await page.keyboard.type("essential bus");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("combobox", { name: "To" })).toBeFocused();
  await page.keyboard.type("transponder");
  await page.keyboard.press("Enter");
  await expect(labels(page)).toHaveText(["W057", "W058"]);
  expect(await shown(page)).toEqual(["BB-ESSENTIAL-BUS", "CB-XPDR", "TRANSPONDER"]);
  await expect(page.locator(".wire-entry .pins")).toHaveText(["Stud → LINE", "LOAD → 1"]);
  await expect(page.locator(".wire-entry")).toHaveCount(2);
});

test("numbered routes and a click on another branch change the parts and wires together", async ({ page }) => {
  await page.goto("/?mock=1&open=1");
  await lookup(page, "BB-MAIN-BUS", "X-FW");
  const buttons = page.getByRole("group", { name: "4 routes" }).getByRole("button");
  await expect(buttons).toHaveText(["1", "2", "3", "4"]);
  await expect(buttons.first()).toHaveAttribute("aria-pressed", "true");
  await expect(labels(page)).toHaveText(["W087", "W088"]);
  await page.locator('.off-route [data-tour-node="CB-COOLANT-PUMP"]').click();
  await expect(buttons.nth(1)).toHaveAttribute("aria-pressed", "true");
  expect(await shown(page)).toEqual(["BB-MAIN-BUS", "CB-COOLANT-PUMP", "X-FW"]);
  await expect(labels(page)).toHaveText(["W092", "W093"]);
  await buttons.first().click();
  await expect(labels(page)).toHaveText(["W087", "W088"]);
});

// Without ?mock the same aircraft can answer over HTTP, so we can hold a reply or inspect the viewer request.
async function project(page: Page) {
  await page.route("**/api/session", r => r.fulfill({ json: { project: aircraft.project, theme: "light", tour_done: true, recent: [] } }));
  await page.route("**/api/workspace", r => r.fulfill({ json: aircraft }));
  await page.route("**/api/sheet", r => r.fulfill({ json: { name: "wires.xlsx", changed: false } }));
  await page.route("**/api/drawing/*", r => r.fulfill({ json: { groups: [], cut: 0 } }));
  await page.goto("/");
}

const a = "BB-MAIN-BUS", b = "X-FW";
const empty = { a, b, routes: [], more: false, other: false, equipment: false, coils: [], ground: false };
const hop = (a: string, b: string, id: string, from: string, to: string) => ({ a, b, via: [], wires: [{ id, from, to }] });
const routes = [
  { parts: [a, "CB-BMS", b], unsure: [], hops: [hop(a, "CB-BMS", "W087", "Stud", "LINE"), hop("CB-BMS", b, "W088", "LOAD", "9")] },
  { parts: [a, "CB-COOLANT-PUMP", b], unsure: [], hops: [hop(a, "CB-COOLANT-PUMP", "W092", "Stud", "LINE"), hop("CB-COOLANT-PUMP", b, "W093", "LOAD", "13")] },
];

test("Wiring diagram opens the viewer with exactly the shown branch", async ({ page }) => {
  await project(page);
  await page.route("**/api/routes?*", r => r.fulfill({ json: { ...empty, routes } }));
  await page.route("**/api/diagram?*", r => r.fulfill({ json: { title: "Selection", sheets: ['<svg viewBox="0 0 420 297"></svg>'] } }));
  await lookup(page, a, b);
  await page.getByRole("button", { name: /^Route 2,/ }).click();
  const ids = await shown(page);
  expect(ids).toEqual([a, "CB-COOLANT-PUMP", b]);
  const request = page.waitForRequest("**/api/diagram?*");
  await page.getByRole("button", { name: "Wiring diagram", exact: true }).click();
  expect(new URL((await request).url()).searchParams.get("scope")).toBe("selection:" + ids.join(","));
  await expect(page.getByRole("dialog").locator(".vw-paper svg")).toBeVisible();
});

async function noRoute(page: Page, message: string, detail: string) {
  await expect(page.locator(".no-path")).toContainText(message);
  await expect(page.locator(".no-path")).toContainText(detail);
  await expect(page.locator(".wire-entry")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Wiring diagram", exact: true })).toBeDisabled();
}

test("Shared ground only", async ({ page }) => {
  await page.goto("/?mock=1&open=1");
  await lookup(page, "cabin fan", "transponder");
  await noRoute(page, "Shared ground only", "Both are wired to ground. That is not a route between them.");
});

test("Joined only by a relay coil", async ({ page }) => {
  await project(page);
  const a = "SW-MASTER", b = "CB-BATTERY";
  await page.route("**/api/routes?*", r => r.fulfill({ json: { ...empty, a, b, coils: ["K-BATTERY-CONTACTOR"] } }));
  await lookup(page, a, b);
  await noRoute(page, "Joined only by a relay coil", "The wiring ends at the coil of Battery contactor.");
});

test("No wiring connection found", async ({ page }) => {
  await project(page);
  await page.route("**/api/routes?*", r => r.fulfill({ json: { ...empty, a: "GPS-ANTENNA", b: "CABIN-FAN" } }));
  await lookup(page, "GPS-ANTENNA", "CABIN-FAN");
  await noRoute(page, "No wiring connection found", "GPS antenna ↔ Cabin fan");
});

test("a late answer cannot replace a newer route", async ({ page }) => {
  await project(page);
  let release!: () => void;
  const held = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/api/routes?*", async r => {
    const to = new URL(r.request().url()).searchParams.get("b");
    if (to === "TRANSPONDER") await held;
    await r.fulfill({ json: to === b ? { ...empty, routes } : { ...empty, b: to } });
  });
  const first = page.waitForRequest("**/api/routes?*b=TRANSPONDER");
  await lookup(page, a, "transponder");
  const old = await first;
  const to = page.getByRole("combobox", { name: "To" });
  await to.fill(b);
  await to.press("Enter");
  await expect(labels(page)).toHaveText(["W087", "W088"]);
  release();
  expect(await (await old.response())!.finished()).toBeNull();
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  await expect(labels(page)).toHaveText(["W087", "W088"]);
  expect(await shown(page)).toEqual([a, "CB-BMS", b]);
  await expect(page.locator(".no-path, .notice")).toHaveCount(0);
});

for (const theme of ["light", "dark"]) test(`axe: route shown (${theme})`, async ({ page }) => {
  await page.goto("/?mock=1&open=1");
  if (theme === "dark") await page.getByRole("button", { name: "Switch to dark theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
  await lookup(page);
  await expect(page.locator(".wire-entry .pins").first()).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.filter(v => v.impact === "serious" || v.impact === "critical")).toEqual([]);
});
