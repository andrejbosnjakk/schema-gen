import { expect, type Page } from "@playwright/test";

export const parts = (p: Page) => p.getByRole("button", { name: /^Parts \(/ }).click();
export const issues = (p: Page) => p.locator(".issue-toggle[aria-expanded=false]").click();

export async function wires(p: Page) {
  await p.locator(".lookup").waitFor();  // opening a project resets the drawer
  await p.locator(".drawer-handle[aria-expanded=false]").click();
}

export const key = (p: Page) => p.getByRole("button", { name: "Key", expanded: false }).click();

export async function lookup(p: Page, from = "main battery", to = "transponder") {
  const a = p.getByRole("combobox", { name: "From" });
  await a.fill(from);
  await a.press("Enter");
  await expect(p.getByRole("combobox", { name: "To" })).toBeFocused();
  await p.keyboard.type(to);
  await p.keyboard.press("Enter");
}
