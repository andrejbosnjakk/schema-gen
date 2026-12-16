// Checks the WCAG contrast of the colour tokens in tokens.css, both themes. Run: node src/theme/contrast.mjs
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("./tokens.css", import.meta.url), "utf8");
const block = (sel) => Object.fromEntries([...css.split(sel)[1].split("}")[0].matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})\b/gi)]
  .map((m) => [m[1], m[2]]));
const light = block(':root[data-theme="light"] {'), dark = { ...light, ...block(':root[data-theme="dark"] {') };
const lum = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
  .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)).reduce((s, c, i) => s + c * [0.2126, 0.7152, 0.0722][i], 0);
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

const checks = [
  ...["text", "text-2"].flatMap((t) => ["bg", "surface", "canvas", "surface-2"].map((b) => [t, b, 4.5])),
  ["on-accent", "accent", 4.5], ["accent", "surface", 4.5], ["accent", "accent-soft", 4.5],
  ...["ok", "warn", "err"].flatMap((s) => [[s, `${s}-soft`, 3], [s, "surface", 3]]),
];
let bad = 0;
for (const [name, t] of [["light", light], ["dark", dark]]) {
  for (const [fg, bg, min] of checks) {
    const r = ratio(t[fg], t[bg]), ok = r >= min;
    if (!ok) bad++;
    console.log(`${name.padEnd(5)} --${fg.padEnd(10)} on --${bg.padEnd(11)} ${r.toFixed(2).padStart(5)}:1  (min ${min})  ${ok ? "ok" : "FAIL"}`);
  }
}
// the map's category colours (diagram/category.ts): every step of every hue as a card stripe (3:1 on the surface, a graphic) and
// the card tinted with it (--cat-tint), under the card's text (4.5:1)
const STEPS = [[0, "text"], [0.35, "text"], [0.6, "text"], [0.15, "text"], [0.75, "text"]];
const hex = (c) => "#" + c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const mix = (a, b, f) => hex(rgb(a).map((v, i) => v * f + rgb(b)[i] * (1 - f)));   // f of a, the rest b (color-mix in srgb)
for (const [name, t, tint] of [["light", light, 0.1], ["dark", dark, 0.16]]) {
  let worst = [99, ""], worstS = [99, ""];
  for (let k = 1; k <= 8; k++) for (const [a, to] of STEPS) {
    const s = a ? mix(t[`cat-${k}`], t[to === "bg" ? "surface" : "text"], 1 - a) : t[`cat-${k}`], card = mix(s, t.surface, tint);
    for (const fg of ["text", "text-2"]) { const r = ratio(t[fg], card); if (r < worst[0]) worst = [r, `--${fg} on cat-${k} step ${a}${to}`]; }
    const rs = ratio(s, t.surface); if (rs < worstS[0]) worstS = [rs, `cat-${k} step ${a}${to}`];
  }
  for (const [w, min, what] of [[worst, 4.5, "card text on a tinted card"], [worstS, 3, "stripe on the surface"]]) {
    if (w[0] < min) bad++;
    console.log(`${name.padEnd(5)} ${what.padEnd(28)} worst ${w[0].toFixed(2)}:1 (${w[1]})  (min ${min})  ${w[0] >= min ? "ok" : "FAIL"}`);
  }
}
console.log(bad ? `${bad} pair(s) below the minimum` : "all pairs pass");
process.exit(bad ? 1 : 0);
