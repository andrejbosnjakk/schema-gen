// Refresh from the sheet against a real server: edit the sheet on disk, refresh, see what changed; drop a newer copy; an export says it was checked.
import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { PYTHON, ROOT, startServer, type Server } from "./server";

let srv: Server, dir: string;
const shot = (n: string) => process.env.SHOTS ? path.join(process.env.SHOTS, `${n}.png`) : undefined;
/** Saves the project's sheet with cells changed: {"I5": 18}, or a row removed. */
const save = (to: string, cells: Record<string, unknown>, drop = 0) => execFileSync(PYTHON, ["-c",
  "import sys,json,openpyxl\nwb=openpyxl.load_workbook(sys.argv[1]);ws=wb.worksheets[0]\nfor k,v in json.loads(sys.argv[3]).items(): ws[k]=v\nif int(sys.argv[4]): ws.delete_rows(int(sys.argv[4]))\nwb.save(sys.argv[2])",
  path.join(dir, "wires.xlsx"), to, JSON.stringify(cells), String(drop)]);

test.beforeAll(async () => {
  dir = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "sg-refresh-")), "Kestrel");
  fs.cpSync(path.join(ROOT, "examples", "aircraft"), dir, { recursive: true });
  srv = await startServer(8797);
  const r = await fetch(new URL("/api/open", srv.url), { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ path: dir }) });
  expect(r.ok).toBe(true);
});
test.afterAll(() => srv?.stop());

test("a sheet saved again is noticed, read and compared", async ({ page }) => {
  await page.goto(srv.url);
  const refresh = page.getByRole("button", { name: "Refresh" });
  await expect(refresh).toBeVisible();
  await refresh.click();
  await expect(page.getByText("The sheet has not changed.")).toBeVisible();
  save(path.join(dir, "wires.xlsx"), { I4: 12, F5: null });
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  const changed = page.getByRole("button", { name: "Sheet changed: refresh" });
  await expect(changed).toBeVisible();
  await page.screenshot({ path: shot("1-changed") });
  await changed.click();
  const dlg = page.getByRole("dialog", { name: "What changed in the sheet" });
  await expect(dlg).toContainText("2 wires changed");
  await expect(dlg).toContainText("W001"); await expect(dlg).toContainText("Gauge");
  await page.screenshot({ path: shot("2-changes") });
  await dlg.getByRole("button", { name: /W001/ }).click();
  await expect(dlg).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Refresh", exact: true })).toBeVisible();
});

test("a newer copy: update this project, the old sheet is kept", async ({ page }) => {
  await page.goto(srv.url);
  await expect(page.getByRole("button", { name: "Refresh" })).toBeVisible();
  const copy = path.join(path.dirname(dir), "export (2).xlsx");
  save(copy, {}, 5);
  await page.locator("input[type=file]").setInputFiles(copy);
  const ask = page.getByRole("dialog", { name: "Use this sheet for the open project?" });
  await expect(ask).toContainText("export (2).xlsx");
  await page.screenshot({ path: shot("3-where") });
  await ask.getByRole("button", { name: "Update this project" }).click();
  await expect(page.getByRole("dialog", { name: "What changed in the sheet" })).toContainText("1 wire removed");
  await page.getByRole("button", { name: "Done" }).click();
  expect(fs.readdirSync(path.join(dir, "previous"))).toHaveLength(1);
  await expect(page.locator(".project")).toContainText("Kestrel");
});

test("an export of drawings says whether it matches the sheet", async ({ page }) => {
  await page.goto(srv.url);
  await page.getByRole("button", { name: "Export" }).click();
  await page.getByRole("menuitem", { name: /^Sub-system wiring diagrams/ }).click();
  await expect(page.getByText("Checked: the drawings match your sheet.")).toBeVisible({ timeout: 50_000 });
  await page.screenshot({ path: shot("4-checked") });
});
