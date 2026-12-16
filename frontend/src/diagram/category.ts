// Map colours by category (sub-system or zone): a stripe on the card's left edge and a light tint of the card. Hues are the
// --cat-1..8 tokens in their validated order; a system's sub-systems are steps of its hue. The same formula is checked by
// theme/contrast.mjs (card text on the tint, the stripe on the surface); the tint's share is the --cat-tint token.
import type { Categories, Node } from "../types";

export type ColourBy = "subsystem" | "zone";
export const SLOTS = 8;
/** Step k of a hue: the hue mixed toward the text colour (darker in light, lighter in dark), so every step keeps 3:1 on the
 *  surface; the same list is in theme/contrast.mjs. A system with more sub-systems than steps repeats them (the legend names each). */
export const STEPS: [number, "bg" | "text"][] = [[0, "text"], [0.35, "text"], [0.6, "text"], [0.15, "text"], [0.75, "text"]];

export interface Cat { key: string; name: string; hue: number; step: number; system?: string }   // hue: 1..8, step: index in STEPS

/** Every category of the mode, in legend order: sub-system mode lists each system's sub-systems after it. */
export function categories(c: Categories, by: ColourBy): { rows: Cat[]; of: (n: Node) => Cat | null } {
  const rows: Cat[] = [], at = new Map<string, Cat>();
  if (by === "zone") c.zones.forEach((z, i) => { const x = { key: z.id, name: z.name || z.id, hue: (i % SLOTS) + 1, step: Math.floor(i / SLOTS) % STEPS.length }; rows.push(x); at.set(x.key, x); });
  else c.systems.forEach((s, i) => {
    const hue = (i % SLOTS) + 1, sys = { key: s.code, name: s.name || s.code, hue, step: 0 };
    rows.push(sys); at.set(sys.key, sys);
    s.subs.forEach((b, k) => { const x = { key: b.key, name: b.name || b.key, hue, step: k % STEPS.length, system: s.code }; rows.push(x); at.set(x.key, x); });
  });
  return { rows, of: (n) => at.get(by === "zone" ? n.zone : n.sub) ?? null };
}

/** CSS colour of a category's stripe: its hue stepped toward the surface or the text (color-mix, so it follows the theme). */
export function stripe(c: Cat): string {
  const [a, to] = STEPS[c.step], hue = `var(--cat-${c.hue})`;
  return a ? `color-mix(in srgb, ${hue} ${Math.round((1 - a) * 100)}%, var(${to === "bg" ? "--surface" : "--text"}))` : hue;
}
