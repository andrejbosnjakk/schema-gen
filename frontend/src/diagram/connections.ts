// A hop is a run between peers, including its connector pins and splices. A map
// edge alone cannot tell us whether two wires on a harness use the same pin.
import { get } from "../api";
import type { Drawing, Wire, Workspace } from "../types";

/** `back`: the wires the sheet writes against the direction from a to b; `pins`: the pins of each wire in that direction, when the server gave them. */
export type Hop = { a: string; b: string; wires: Wire[]; via: string[]; back?: Set<string>; pins?: Map<string, string> };
export const pair = (a: string, b: string) => JSON.stringify(a < b ? [a, b] : [b, a]);

export function indexWiring(ws: Workspace) {
  const nodes = new Map(ws.components.map(n => [n.id, n]));
  const wires = new Map(ws.conductors.map(w => [w.id, w]));
  // A single class applies to every wire in that bundle. Never infer one
  // from a mixed bundle's most common class.
  for (const e of ws.edges) if (e.cls.length === 1) for (const id of e.wires) {
    const w = wires.get(id);
    if (w && !w.cls) wires.set(id, { ...w, cls: e.cls[0] });
  }
  const hops = new Map<string, Hop>();
  const extra = new Map<string, Set<string>>();
  const sources = new Set(ws.sources.map(s => s.id));
  for (const e of ws.edges) {
    const a = nodes.get(e.a), b = nodes.get(e.b);
    if (!e.wires.length || !a || !b || sources.has(e.a) || sources.has(e.b)) continue;
    if (a.peers && b.peers && !a.peers.includes(b.id) && !b.peers.includes(a.id)) continue;
    const k = pair(e.a, e.b), prev = hops.get(k);
    const list = e.wires.map(id => wires.get(id)).filter((w): w is Wire => !!w);
    if (!list.length) continue;
    if (prev) prev.wires.push(...list);
    else hops.set(k, { a: e.a, b: e.b, wires: list, via: [] });
  }
  for (const n of ws.components) for (const id of n.peers ?? []) {
    if (sources.has(id) || sources.has(n.id) || !nodes.has(id) || hops.has(pair(n.id, id))) continue;
    if (!extra.has(n.id)) extra.set(n.id, new Set());
    extra.get(n.id)!.add(id);
  }
  return { nodes, hops, wires, extra };
}
export type Wiring = ReturnType<typeof indexWiring>;

/** Resolve the peer pairs missing from the folded map using the drawing engine.
 * Read a whole part once, starting with the one that resolves the most pairs. */
export async function resolveRuns(base: Wiring, cancelled: () => boolean) {
  const { extra, wires } = base, hops = new Map(base.hops);
  const pending = new Set([...extra].flatMap(([a, ids]) => [...ids].map(b => pair(a, b))));
  const order = [...extra].sort((a, b) => b[1].size - a[1].size);
  for (const [a, ids] of order) {
    if (cancelled()) break;
    if (![...ids].some(b => pending.has(pair(a, b)))) continue;
    const d = await get<Drawing>("/api/drawing/" + encodeURIComponent(a)).catch(() => null);
    if (!d || d.cut) continue;
    const runs = new Map<string, Hop & { back: Set<string> }>();
    for (const g of d.groups) for (const row of g.rows) for (const run of [row.left, row.right]) {
      if (!run.length) continue;
      const b = run[run.length - 1].comp, k = pair(a, b);
      if (!ids.has(b) || !pending.has(k) || run.some(s => !wires.has(s.wire))) continue;
      const h = runs.get(k) ?? { a, b, wires: [], via: [], back: new Set<string>() };
      let at = a;
      for (const s of run) {
        const w = wires.get(s.wire)!;
        if (w.b === at && w.a !== at || w.a === s.comp && w.b !== s.comp) h.back.add(w.id);
        at = s.comp;
        if (!h.wires.includes(w)) h.wires.push(w);
        if (s.comp && s.comp !== b && !h.via.includes(s.comp)) h.via.push(s.comp);
      }
      runs.set(k, h);
    }
    for (const [k, h] of runs) { hops.set(k, h); pending.delete(k); }
  }
  return { ...base, hops, incomplete: pending.size > 0 };
}

/** D127 draws all runs between the picks, including any additional cross-links. */
export function selection(net: Wiring, ids: string[]) {
  const picked = new Set(ids);
  const runs = [...net.hops.values()].filter(h => ids.length === 1 ? picked.has(h.a) || picked.has(h.b) :
    picked.has(h.a) && picked.has(h.b)).sort((a, b) => {
    const order = (h: Hop) => Math.max(ids.indexOf(h.a), ids.indexOf(h.b));
    return order(a) - order(b);
  });
  if (ids.length !== 1) return runs;
  // A run through a connector also appears as a map edge to the connector.
  // Show those segments only once, keeping any dangling wires on their own row.
  const accounted = new Set(runs.filter(h => h.via.length).flatMap(h => h.wires));
  return runs.flatMap(h => {
    if (h.via.length) return [h];
    const wires = h.wires.filter(w => !accounted.has(w));
    return wires.length ? [{ ...h, wires }] : [];
  });
}
