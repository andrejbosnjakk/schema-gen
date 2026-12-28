import type { Node, Overlay, Sev, Wire, Workspace } from "../types";
import { categories, type ColourBy } from "./category";
import { pair } from "./connections";

export const count = (n: number, label: string) => n + " " + label + (n === 1 ? "" : "s");
export type Block = { key: string; name: string; parts: Node[]; internal: Wire[]; peers: Set<Block> };
type Bundle = { a: Block; b: Block; wires: Wire[] };

export function blocks(ws: Workspace, by: ColourBy) {
  const groups = new Map<string, Block>(), links = new Map<string, Bundle>(), at = new Map<string, Block>();
  const cats = categories(ws.categories, by);
  const legacy = by === "subsystem" && !ws.components.some(n => n.sub) && !ws.categories.systems.length;
  for (const n of ws.components) {
    const key = by === "zone" ? n.zone : legacy ? n.subsystem : n.sub;
    const name = cats.of(n)?.name || key || (by === "zone" ? "No zone" : "No sub-system");
    if (!groups.has(key)) groups.set(key, { key, name, parts: [], internal: [], peers: new Set() });
    const g = groups.get(key)!;
    g.parts.push(n); at.set(n.id, g);
  }
  const loose: Wire[] = [];
  for (const w of ws.conductors) {
    const a = at.get(w.a), b = at.get(w.b);
    if (!a || !b) { loose.push(w); continue; }
    if (a === b) { a.internal.push(w); continue; }
    const k = pair(a.key, b.key);
    if (!links.has(k)) links.set(k, { a, b, wires: [] });
    links.get(k)!.wires.push(w);
    a.peers.add(b); b.peers.add(a);
  }
  return { groups: [...groups.values()], links: [...links.values()], loose, at };
}

/** Keep counts and safety indications even at the most compact level. */
export function status(parts: Node[], wires: Wire[], sim?: Overlay) {
  const sev: Sev[] = [], off: string[] = [];
  const check = (v: Node | Wire, ref: string) => {
    const s = sim?.items[ref + v.id]?.status;
    if (s === "off") off.push(v.id);
    sev.push(v.sev, s === "error" ? "error" : s === "warn" ? "warning" : "");
  };
  parts.forEach(n => check(n, "component:"));
  wires.forEach(w => check(w, "conductor:"));
  return { severity: (["error", "warning", "info"] as const).find(s => sev.includes(s)), off: off.length, hv: wires.some(w => w.cls === "HV") };
}

export type Box = { g: Block; x: number; y: number; w: number; h: number; head: number };
const H = 76;
const gap = (col: Block[]) => col.length > 7 ? 6 : 8;
const head = (col: Block[]) => col.length > 7 ? 36 : H;

/** Put the busiest two junctions on either side of their common neighbours.
 * Leaf blocks have their own lanes. No node sizes depend on text zoom. */
export function plan(groups: Block[], width: number, height: number, open: Block | undefined) {
  const sorted = [...groups].sort((a, b) => b.peers.size - a.peers.size || b.parts.length - a.parts.length);
  const cols: Block[][] = [];
  const add = (gs: Block[]) => { if (gs.length) cols.push(gs); };
  const shared: Block[] = [];
  if (sorted.length > 3 && sorted[0].peers.size >= 3) {
    const [one, two, ...rest] = sorted;
    const [left, right] = one.parts.length >= two.parts.length ? [one, two] : [two, one];
    const l: Block[] = [], r: Block[] = [], other: Block[] = [];
    for (const g of rest) {
      if (left.peers.has(g) && right.peers.has(g)) shared.push(g);
      else if (left.peers.has(g)) l.push(g);
      else if (right.peers.has(g)) r.push(g);
      else other.push(g);
    }
    for (const g of other) {
      const near = l.findIndex(t => shared.some(c => g.peers.has(c) && t.peers.has(c)));
      if (near >= 0) l.splice(near + 1, 0, g);
      else (l.length <= r.length ? l : r).push(g);
    }
    // Keep the shared branches close to the leaves they connect to.
    const pos = (g: Block) => {
      const i = l.findIndex(t => t.peers.has(g));
      return i < 0 ? (l.length - 1) / 2 : i;
    };
    shared.sort((a, b) => pos(a) - pos(b));
    add(l); add([left]); add(shared); add([right]); add(r);
  } else {
    const n = Math.max(1, Math.ceil(sorted.length / 4));
    for (let i = 0; i < sorted.length; i += n) add(sorted.slice(i, i + n));
  }
  const dense = cols.some(c => c.length > 7);
  const lane = dense ? 132 : width < 1200 ? 52 : 70;
  const w = Math.min(256, Math.max(146, Math.floor((width - 48 - (cols.length - 1) * lane) / cols.length)));
  const dx = Math.max(lane, Math.min(152, (width - 48 - cols.length * w) / Math.max(1, cols.length - 1)));
  const size = (g: Block, col: Block[]) => head(col) + (g === open ? Math.min(g.parts.length, 7) * 32 + 40 : 0);
  const sum = (col: Block[]) => col.reduce((v, g) => v + size(g, col), (col.length - 1) * gap(col));
  const channel = shared.length > 7 ? 36 : 68;
  const span = Math.max(height, ...cols.map(c => sum(c) + (c === shared ? channel : 0) + 24));
  const boxes = new Map<Block, Box>();
  cols.forEach((col, i) => {
    const centre = col === shared;
    const available = span - sum(col) - (centre ? channel : 0);
    const margin = Math.max(12, available / (col.length + 1));
    const pad = (available - 2 * margin) / Math.max(1, col.length - 1);
    let y = margin;
    col.forEach((g, j) => {
      if (centre && j === Math.ceil(col.length / 2)) y += channel;
      const h = size(g, col);
      boxes.set(g, { g, x: 24 + i * (w + dx), y, w, h, head: head(col) });
      y += h + gap(col) + (j < col.length - 1 ? pad : 0);
    });
  });
  return { boxes, width: 48 + cols.length * w + (cols.length - 1) * dx, height: span };
}

/** Fan out bundles to distinct ports. Long runs cross a free channel between
 * columns. Keep the clickable count on a clear section of the run. */
export function tracks(layout: ReturnType<typeof plan>, links: Bundle[]) {
  const box = (g: Block) => layout.boxes.get(g)!;
  const mid = (b: Box) => b.y + b.head / 2;
  const port = (a: Box, b: Box) => {
    const peers = [...a.g.peers].map(box).filter(c => Math.sign(c.x - a.x) === Math.sign(b.x - a.x)).sort((l, r) => mid(l) - mid(r));
    return mid(a) + ((peers.indexOf(b) + 1) / (peers.length + 1) - 0.5) * (a.head - 12);
  };
  const labels: { x: number; y: number }[] = [];
  return links.map(link => {
    let a = box(link.a), b = box(link.b);
    if (a.x > b.x || (a.x === b.x && a.y > b.y)) [a, b] = [b, a];
    const x = a.x + a.w, u = b.x, y = port(a, b), v = port(b, a);
    let path: string, cx: number, cy: number;
    if (a.x === b.x) {
      cx = x - a.w / 2; cy = (a.y + a.h + b.y) / 2;
      if (b.y - a.y - a.h >= 28 && ![...layout.boxes.values()].some(t => t.x === u && t.y > a.y && t.y < b.y)) {
        path = `M${cx} ${a.y + a.h}V${b.y}`;
      } else {
        cx = x + 24; cy = a.head === H ? (y + v) / 2 : v;
        path = `M${x} ${y}H${cx}V${v}H${x}`;
      }
    } else {
      const obstacles = [...layout.boxes.values()].filter(t => t.x > a.x && t.x < u);
      cy = (y + v) / 2; cx = (x + u) / 2;
      if (obstacles.length) {
        const clear = (py: number) => py > 10 && py < layout.height - 10 &&
          obstacles.every(t => py < t.y - 6 || py > t.y + t.h + 6);
        for (let d = 0; d < layout.height; d++) {
          if (clear(cy + d)) { cy += d; break; }
          if (clear(cy - d)) { cy -= d; break; }
        }
        path = `M${x} ${y}C${x+48} ${y} ${x+24} ${cy} ${x+64} ${cy}H${u-64}C${u-24} ${cy} ${u-48} ${v} ${u} ${v}`;
        cx = x + 86;
        if (obstacles.some(t => cy >= t.y - 14 && cy <= t.y + t.h + 14)) cx = x + (Math.min(...obstacles.map(t => t.x)) - x) / 2;
        if (obstacles.every(t => t.head < H)) cx = obstacles[0].x + obstacles[0].w / 2;
      } else {
        if (a.head < H || b.head < H) {
          // A tall bank of common destinations needs separate count columns.
          const trunk = a.head < H ? u - 28 : x + 28;
          cx = a.head < H ? x + 76 : u - 40;
          cy = a.head < H ? y : v;
          path = `M${x} ${y}H${trunk}V${v}H${u}`;
        } else path = `M${x} ${y}C${cx} ${y} ${cx} ${v} ${u} ${v}`;
      }
    }
    const blocked = (px: number, py: number) => labels.some(p => Math.abs(p.x - px) < 44 && Math.abs(p.y - py) < 24) ||
      [...layout.boxes.values()].some(t => px > t.x - 22 && px < t.x + t.w + 22 && py > t.y - 12 && py < t.y + t.h + 12);
    if (blocked(cx, cy)) {
      for (let d = 1; d < layout.height; d++) {
        if (!blocked(cx, cy + d) && cy + d < layout.height - 12) { cy += d; break; }
        if (!blocked(cx, cy - d) && cy - d > 12) { cy -= d; break; }
      }
    }
    labels.push({ x: cx, y: cy });
    return { link, path, cx, cy };
  });
}
