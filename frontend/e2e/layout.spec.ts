// No layout jumps (an added source keeps every card where it was, and stays next to its bus after a reload) and
// a collapsed Simulate summary never covers a card. Real server of its own, the example project.
import { expect, test, type Page } from "@playwright/test";
import { startServer, type Server } from "./server";

let srv: Server;
test.beforeAll(async () => { srv = await startServer(8870); });
test.afterAll(() => srv.stop());

const node = (p: Page, id: string) => p.locator(`.node-card[data-tour-node="${id}"]`);
const ready = async (p: Page) => { await p.goto(srv.url); await expect(p.locator(".node-card").first()).toBeVisible({ timeout: 20_000 }); await p.waitForTimeout(800); };
/** Every card's top-left in diagram coordinates (independent of pan and zoom). */
const flowPos = (p: Page) => p.evaluate(() => Object.fromEntries([...document.querySelectorAll<HTMLElement>(".react-flow__node-card")].map((e) => {
  const m = new DOMMatrix(getComputedStyle(e).transform); return [e.dataset.id!, [Math.round(m.e), Math.round(m.f)]]; })));

test.beforeEach(async ({ page }) => { await page.request.post(srv.url + "api/settings", { data: { tour_done: true } }); });

test("adding a source keeps every card where it was, also after a reload; the source stays beside its bus", async ({ page }) => {
  await page.goto(srv.url);
  await page.getByRole("button", { name: "Open the example project" }).click();
  await expect(page.locator(".node-card").first()).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(800);
  const before = await flowPos(page), ids = Object.keys(before);
  expect(ids.length).toBeGreaterThan(10);
  for (const id of ["CB-XPDR", "BB-CABIN-BUS"]) expect(before[id], id).toBeTruthy();
  await page.locator("[data-tour=add-source]").click();
  await node(page, "BB-CABIN-BUS").click();
  await page.getByRole("dialog").getByRole("button", { name: "Add source" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.locator(".node-card")).toHaveCount(ids.length + 1);
  await page.waitForTimeout(1200);  // the positions post
  await ready(page);
  await expect(page.locator(".node-card")).toHaveCount(ids.length + 1);
  const after = await flowPos(page);
  for (const id of ids) expect(after[id], id).toEqual(before[id]);  // all of them, so the 5 sample cards too
  const src = Object.keys(after).find((id) => !ids.includes(id))!, bus = after["BB-CABIN-BUS"];
  expect(Math.hypot(after[src][0] - bus[0], after[src][1] - bus[1])).toBeLessThan(300);
});

test("collapsed, the Simulate summary covers no card: every card centre is clickable", async ({ page }) => {
  await ready(page);
  await page.locator("[data-tour=simulate]").click();
  const sum = page.getByRole("region", { name: "Simulation results" });
  await expect(sum.locator(".sim-group").first()).toBeVisible({ timeout: 30_000 });  // open right after Simulate
  await sum.getByRole("button", { expanded: true }).click();
  await expect(sum.locator(".sim-group")).toHaveCount(0);
  await expect(sum.getByRole("button", { name: "Clear" })).toBeVisible();
  await page.mouse.move(150, 600);
  await page.waitForTimeout(600);
  const bad = await page.evaluate(() => [...document.querySelectorAll<HTMLElement>(".node-card")].filter((c) => {
    const r = c.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
    return x >= 0 && y >= 0 && x <= innerWidth && y <= innerHeight && !c.contains(document.elementFromPoint(x, y)); }).map((c) => c.dataset.tourNode));
  expect(bad).toEqual([]);
});

test("the summary collapses while a source is being placed and opens again on the next Simulate", async ({ page }) => {
  await ready(page);
  await page.locator("[data-tour=simulate]").click();
  const sum = page.getByRole("region", { name: "Simulation results" });
  await expect(sum.locator(".sim-group").first()).toBeVisible({ timeout: 30_000 });
  await page.locator("[data-tour=add-source]").click();
  await expect(sum.locator(".sim-group")).toHaveCount(0);
  await expect(sum.locator(".sim-chip")).toContainText(/problem/);
  await page.keyboard.press("Escape");
  await page.locator("[data-tour=simulate]").click();
  await expect(sum.locator(".sim-group").first()).toBeVisible({ timeout: 30_000 });
});

test("the name of a group is shown whole, above its parts, also a long one; parts keep their distance (D143)", async ({ page }) => {
  await ready(page);
  const got = await (await page.request.get(srv.url + "api/workspace")).json(), was = (got.workspace ?? got).positions ?? {};                 // an earlier test may have pinned the cards
  await page.request.post(srv.url + "api/positions", { data: { positions: Object.fromEntries(Object.keys(was).map((k) => [k, null])) } });
  const long = ["A long name for a group of parts, for this test only", "Another long name, with a comma, and one more comma", "The longest of them all: a name that needs three lines or more in a narrow group", "Short name"];
  await page.route("**/api/**", async (r) => {
    const a = await r.fetch(), type = a.headers()["content-type"] ?? "";
    if (!type.includes("json")) return r.fulfill({ response: a });
    const j = await a.json(), ws = j?.zones ? j : j?.workspace;
    if (ws?.zones) ws.zones.forEach((z: { name: string }, i: number) => { z.name = long[i % long.length]; });
    return r.fulfill({ response: a, json: j });
  });
  await ready(page);
  const m = await page.evaluate(() => {
    const box = (e: Element) => { const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, r: r.right, b: r.bottom }; };
    const k = new DOMMatrix(getComputedStyle(document.querySelector(".react-flow__viewport")!).transform).a;
    return { k, names: [...document.querySelectorAll(".zone-name")].map((e) => ({ text: e.textContent!, cut: e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1, ...box(e) })), cards: [...document.querySelectorAll(".node-card")].map(box) };
  });
  expect(m.names.some((n) => long.includes(n.text))).toBe(true);
  for (const b of await page.locator(".issues-chip, button:has-text('Source')").all()) { const r = (await b.boundingBox())!; for (const n of m.names) expect(n.y, n.text).toBeGreaterThanOrEqual(r.y + r.height); }   // not under the buttons over the map either
  const hit = (a: typeof m.cards[0], b: typeof m.cards[0], d = 0) => a.x < b.r + d && a.r + d > b.x && a.y < b.b + d && a.b + d > b.y;
  for (const n of m.names) { expect(n.cut, n.text).toBe(false); expect(m.cards.filter((c) => hit(n, c, 3 * m.k)).length, n.text).toBe(0); }
  for (const [i, c] of m.cards.entries()) for (const o of m.cards.slice(i + 1)) expect(hit(c, o, 11 * m.k)).toBe(false);
});

test("no line runs behind a part or a group's name; the pointer on a part colours its own lines only (D147)", async ({ page }) => {
  await ready(page);
  const behind = await page.evaluate(() => {
    const boxes = [...document.querySelectorAll(".node-card, .zone-name")].map((e) => { const r = document.createRange(); r.selectNodeContents(e); return e.matches(".zone-name") ? r.getBoundingClientRect() : e.getBoundingClientRect(); });
    return [...document.querySelectorAll<SVGPathElement>(".bundle")].filter((q) => {
      const L = q.getTotalLength(), m = q.getScreenCTM()!;
      for (let d = 4; d < L - 4; d += 4) { const p = q.getPointAtLength(d), x = m.a * p.x + m.e, y = m.d * p.y + m.f; if (boxes.some((b) => x > b.left + 2 && x < b.right - 2 && y > b.top + 1 && y < b.bottom - 1)) return true; }
      return false;
    }).length;
  });
  expect(behind).toBe(0);
  const card = page.locator(".node-card", { hasText: "Main bus" }).first(), id = await card.evaluate((e) => e.closest("[data-id]")!.getAttribute("data-id")!);
  await card.hover();
  await expect(page.locator(".bundle.on")).not.toHaveCount(0);
  const got = await page.locator(".react-flow__edge:has(.bundle.on)").evaluateAll((es) => es.map((e) => e.getAttribute("data-id")!));
  expect(got.every((e) => e.includes(id)), got.join(" ")).toBe(true);
  await expect(page.locator(".bundle.dim")).toHaveCount(0);
});
