// Round 1.3e, a simpler app, against the in-memory mock: colour by sub-system or zone, the Simulate pre-flight, read-only cards,
// the Export menu, the first open.
import { expect, test, type Page } from "@playwright/test";
import { issues, key, parts } from "./open";

const node = (p: Page, id: string) => p.locator(`.node-card[data-tour-node="${id}"]`);
const open = async (p: Page, q = "") => { await p.goto(`/?mock=1&open=1${q}`); await parts(p); await expect(p.locator(".node-card").first()).toBeVisible(); await p.waitForTimeout(500); };
const seg = (p: Page, name: string) => p.getByRole("group", { name: "Colour the map by" }).getByRole("button", { name, exact: true });
const legend = (p: Page) => p.locator(".cat-legend");

test("A: colour by sub-system or zone, the legend highlights a row, the choice is kept per project", async ({ page }) => {
  await open(page);
  await expect(seg(page, "Off")).toHaveAttribute("aria-pressed", "true");
  await seg(page, "Sub-system").click();
  await expect(seg(page, "Sub-system")).toHaveAttribute("aria-pressed", "true");
  await expect(node(page, "EFIS")).toHaveClass(/\bcat\b/);
  await expect(node(page, "X-FW")).toHaveClass(/cat-none/);                     // a harness connector has no sub-system: grey, dashed
  await expect(legend(page)).toHaveCount(0);                                      // closed at first: it covers no card
  await key(page);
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
  await seg(page, "Sub-system").click();
  const bg = () => node(page, "EFIS").evaluate((e) => getComputedStyle(e).backgroundColor);
  const tinted = await bg();
  await page.getByRole("button", { name: "Simulate" }).click();
  await expect(page.locator(".flow.simulated")).toBeVisible();
  await page.getByLabel("Close simulation results").click();
  expect(await bg()).not.toBe(tinted);
  expect(await node(page, "EFIS").evaluate((e) => getComputedStyle(e).borderLeftWidth)).toBe("4px");
});

// an imported sheet has no part data (the mock's stand-in for the example aircraft without part cards): no usable source
const csv = "label,name,from,to,gauge,voltage,current\n" + Array.from({ length: 40 }, (_, i) => `W${i + 1},Wire ${i + 1},A${i} 1,B${i} 1,20 AWG,14 V,1`).join("\n");
const importSheet = async (p: Page) => {
  await p.goto("/?mock=1");
  const chooser = p.waitForEvent("filechooser");
  await p.getByRole("button", { name: /Import your wire sheet/ }).click();
  (await chooser).setFiles({ name: "no-source.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
  await parts(p);
  await expect(p.locator(".node-card").first()).toBeVisible();
};
const dialog = (p: Page) => p.getByRole("dialog", { name: "Nothing can power this system yet" });

test("B: no usable source: Simulate asks first, and nothing turns red", async ({ page }) => {
  await importSheet(page);
  await page.getByRole("button", { name: "Simulate" }).click();
  await expect(dialog(page)).toBeVisible();
  await expect(dialog(page).locator(".need-reason")).toContainText("no part data");
  await expect(page.locator(".node-card.ring-error, .node-card.ring-off")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Simulation results" })).toHaveCount(0);
  await dialog(page).getByRole("button", { name: "Cancel" }).click();
  await expect(dialog(page)).toHaveCount(0);
  await expect(page.locator(".node-card.ring-error")).toHaveCount(0);

  await page.getByRole("button", { name: "Simulate" }).click();                       // Add a source: + Source mode, batteries and buses hinted
  await dialog(page).getByRole("button", { name: "Add a source" }).click();
  await expect(page.getByText("Choose a part to attach the source")).toBeVisible();
  await expect(node(page, "BAT")).toHaveClass(/\bhl\b/);
  await page.keyboard.press("Escape");
  await expect(page.locator(".node-card.hl")).toHaveCount(0);
});

test("B: use the batteries in the sheet: results marked assumed; unpowered is grey, grouped by cause; a switch flips", async ({ page }) => {
  await importSheet(page);
  await page.getByRole("button", { name: "Simulate" }).click();
  await dialog(page).getByRole("button", { name: "Use the batteries in the sheet" }).click();
  const sum = page.getByRole("region", { name: "Simulation results" });
  await expect(page.locator(".sim-panel .sim-text")).toContainText("voltage assumed from the sheet");
  await expect(sum.locator(".sim-chip")).toContainText("assumed");
  await expect(page.locator(".sim-panel .sim-assumed .tag")).toHaveText("assumed");
  const sw = page.locator(".sim-panel .sim-switches");
  await sw.locator("summary").click();
  await expect(sw).not.toHaveAttribute("open", "");
  await sw.locator("summary").click();
  const av = () => page.locator(".sim-panel .sim-switches li", { hasText: "Avionics switch" });
  await expect(av().getByRole("button")).toHaveText("Closed");
  await expect(av()).toContainText("assumed");
  await av().getByRole("button").click();                                               // open it: simulate again with it open
  await expect(av().getByRole("button")).toHaveText("Open");
  await expect(av()).toContainText("set by you");
  const g = page.locator(".sim-panel .sim-group", { hasText: "unpowered: the Avionics switch is open" });
  await expect(g).toHaveCount(1);
  await expect(g.locator(".dot.off")).toHaveCount(1);
  await g.click();
  await expect(page.locator(".node-card.ring-off").first()).toBeVisible();
  await page.locator(".node-card.ring-off").first().click({ force: true });
  await expect(page.getByRole("dialog").locator(".card-status.off")).toContainText("is open");
  await expect(page.getByRole("dialog").locator(".card-status .tag")).toHaveText("assumed");
});

test("D: the Export menu, in order, each with one plain line; the wiring manual exports", async ({ page }) => {
  await open(page);
  await page.getByRole("button", { name: "Export" }).click();
  const items = page.getByRole("menu", { name: "Export" }).getByRole("menuitem");
  await expect(items.locator("span:first-child")).toHaveText(["Wiring manual", "Review edition", "Wire sheet", "Wiring checklist", "Fault sweep"]);
  await expect(items.locator(".menu-hint")).toHaveText(["PDF: every sub-system with its wire tables, and the overview", "PDF with cover and open findings, to send for review", "your sheet written back",
    "print for reintegration: each wire under both ends", "what breaks if one part fails"]);
  await items.first().click();
  await expect(page.locator(".toast", { hasText: "wiring-manual.pdf" }).or(page.locator(".toast", { hasText: "Wiring manual" })).first()).toBeVisible();
});

test("D: a component card opens its chapter of the manual at its sheet", async ({ page }) => {
  await open(page);
  await node(page, "CB-XPDR").click();
  const dlg = page.getByRole("dialog");
  const ch = dlg.getByRole("button", { name: "Open its chapter in the manual (sheet 2)" });
  await expect(ch).toBeVisible();
  await expect(dlg.getByRole("button", { name: "Wiring diagram" })).toBeVisible();
  await ch.click();
  await expect(page.locator("[data-tour=viewer] .vw-sheets [role=status]")).toHaveText("Sheet 2 of 2");
});

test("D: an issue that names only wires zooms to them", async ({ page }) => {
  await open(page);
  await issues(page);
  const before = await page.locator(".react-flow__viewport").getAttribute("style");
  await page.locator(".issue", { hasText: "Signal wires whose direction" }).click();
  await expect(page.locator(".node-card.anim-pulse").first()).toBeVisible();
  await expect.poll(() => page.locator(".react-flow__viewport").getAttribute("style")).not.toBe(before);
});

test("D: first open and reopen show the lookup and map tips", async ({ page }) => {
  await page.goto("/?mock=1&open=1&first=1");
  const check = async () => {
    await expect(page.locator(".map-tip")).toHaveText("Open a block for parts · Line counts show wires");
    await expect(page.locator(".lookup .kbd")).toHaveText("Ctrl K");
    await parts(page);
    await expect(page.locator(".node-card").first()).toBeVisible();
    await expect(page.locator(".map-tip")).toHaveCount(0);
  };
  await check();
  await node(page, "EFIS").click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await node(page, "CB-XPDR").click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Back to the start screen" }).click();
  await page.getByRole("button", { name: "Open the example project" }).click();
  await check();
});
