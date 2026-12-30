// Where the lines of the map run (D147): in the channels between the columns and the gaps between the rows, never behind a card or a zone's name. Lines that go
// the same way share one track, so the map shows a few trunks and not a line per connection. Dijkstra on the grid of those channels, one run per card.
import type { Edge } from "../types";
import { CH, CW, GX, GY, headOf, PAD, type Pts, type XY } from "./layout";

const TURN = 46;         // a corner costs as much as this many px of line
const SHARED = 0.55;     // the price of a stretch another line already takes
const CLEAR = 3;         // px a line keeps from a card at least

type Zone = { name: string; x: number; y: number; w: number };

export function wires(edges: Edge[], pos: Map<string, XY>, zones: Zone[]): Map<string, Pts> {
  const out = new Map<string, Pts>(), cards = [...pos.values()];
  const uniq = (v: number[]) => [...new Set(v)].sort((a, b) => a - b);
  const X = uniq(cards.flatMap((p) => [p.x - GX / 2, p.x + CW + GX / 2])), Y = uniq(cards.flatMap((p) => [p.y - GY / 2, p.y + CH / 2, p.y + CH + GY / 2]));
  const nx = X.length, ny = Y.length, N = nx * ny;
  if (!N) return out;
  const boxes = [...cards.map((p) => [p.x - CLEAR, p.y - CLEAR, p.x + CW + CLEAR, p.y + CH + CLEAR]),
    ...zones.filter((z) => z.name).map((z) => [z.x + PAD - 4, z.y + 6, z.x + Math.min(z.w - PAD, PAD + z.name.length * 8.6), z.y + headOf(z.name, z.w) - 7])];
  const first = (v: number[], a: number) => { let lo = 0, hi = v.length; while (lo < hi) { const m = (lo + hi) >> 1; if (v[m] < a) lo = m + 1; else hi = m; } return lo; };
  // the stretch to the right of (or below) a crossing: its length, 0 when something is in the way
  const right = new Float32Array(N), down = new Float32Array(N);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { if (i + 1 < nx) right[j * nx + i] = X[i + 1] - X[i]; if (j + 1 < ny) down[j * nx + i] = Y[j + 1] - Y[j]; }
  for (const [x0, y0, x1, y1] of boxes) {
    const i0 = first(X, x0), i1 = first(X, x1), j0 = first(Y, y0), j1 = first(Y, y1);
    for (let j = j0; j < j1; j++) for (let i = Math.max(0, i0 - 1); i < i1; i++) right[j * nx + i] = 0;
    for (let i = i0; i < i1; i++) for (let j = Math.max(0, j0 - 1); j < j1; j++) down[j * nx + i] = 0;
  }
  const usedR = new Uint8Array(N), usedD = new Uint8Array(N);
  const by = new Map<string, Edge[]>();       // from the card with the most lines: they leave it as one trunk
  const deg = new Map<string, number>();
  for (const e of edges) for (const c of [e.a, e.b]) deg.set(c, (deg.get(c) ?? 0) + 1);
  for (const e of edges) {
    if (e.a === e.b || !pos.has(e.a) || !pos.has(e.b)) continue;
    const c = (deg.get(e.a)! >= deg.get(e.b)!) ? e.a : e.b, l = by.get(c);
    if (l) l.push(e); else by.set(c, [e]);
  }
  const port = (p: XY, side: 0 | 1) => first(Y, p.y + CH / 2) * nx + first(X, side ? p.x + CW + GX / 2 : p.x - GX / 2);
  const dist = new Float32Array(2 * N), from = new Int32Array(2 * N), done = new Uint8Array(2 * N);      // state: crossing * 2 + (came vertically)
  let hk: number[] = [], hv: number[] = [];
  const push = (k: number, v: number) => {
    let i = hk.length; hk.push(k); hv.push(v);
    while (i) { const p = (i - 1) >> 1; if (hk[p] <= k) break; hk[i] = hk[p]; hv[i] = hv[p]; i = p; }
    hk[i] = k; hv[i] = v;
  };
  const pop = () => {
    const v = hv[0], k = hk.pop()!, w = hv.pop()!, n = hk.length;
    if (n) { let i = 0; for (;;) { let c = 2 * i + 1; if (c >= n) break; if (c + 1 < n && hk[c + 1] < hk[c]) c++; if (hk[c] >= k) break; hk[i] = hk[c]; hv[i] = hv[c]; i = c; } hk[i] = k; hv[i] = w; }
    return v;
  };
  for (const [c, es] of [...by].sort((p, q) => q[1].length - p[1].length || (p[0] < q[0] ? -1 : 1))) {
    const s = pos.get(c)!, starts = [port(s, 1), port(s, 0)];
    const goals = new Map<number, number>();        // crossings beside the cards to reach
    let left = 0;
    const ends = es.map((e) => { const t = pos.get(e.a === c ? e.b : e.a)!; return [port(t, 0), port(t, 1)]; });
    for (const pr of ends) for (const g of pr) if (!goals.has(g)) { goals.set(g, 1); left++; }
    dist.fill(Infinity); done.fill(0); hk = []; hv = [];
    starts.forEach((n) => { if (dist[2 * n] > 0) { dist[2 * n] = 0; from[2 * n] = -1; push(0, 2 * n); } });
    const go = (v: number, n: number, vert: number, len: number, used: number) => {
      if (!len) return;
      const w = 2 * n + vert, d = dist[v] + len * (used ? SHARED : 1) + ((v & 1) === vert ? 0 : TURN);
      if (d < dist[w] - 1e-3) { dist[w] = d; from[w] = v; push(d, w); }
    };
    while (hk.length && left) {
      const v = pop();
      if (done[v]) continue;
      done[v] = 1;
      const n = v >> 1, i = n % nx;
      if (!(v & 1) && goals.has(n)) { goals.delete(n); left--; }          // a line enters a card level
      if (i + 1 < nx) go(v, n + 1, 0, right[n], usedR[n]);
      if (i) go(v, n - 1, 0, right[n - 1], usedR[n - 1]);
      if (n + nx < N) go(v, n + nx, 1, down[n], usedD[n]);
      if (n >= nx) go(v, n - nx, 1, down[n - nx], usedD[n - nx]);
    }
    es.forEach((e, k) => {
      const [l, r] = ends[k], t = pos.get(e.a === c ? e.b : e.a)!, at = (g: number) => Math.min(dist[2 * g], dist[2 * g + 1] + TURN);
      const g = at(l) <= at(r) ? l : r;
      if (at(g) === Infinity) return;                                    // walled in (cards dragged together): Diagram draws the plain route
      let v = dist[2 * g] <= dist[2 * g + 1] + TURN ? 2 * g : 2 * g + 1;
      const p: Pts = [[g === l ? t.x : t.x + CW, t.y + CH / 2]];
      for (; v >= 0; v = from[v]) {
        const n = v >> 1, q = from[v];
        p.push([X[n % nx], Y[(n / nx) | 0]]);
        if (q >= 0) { const m = q >> 1; if (Math.abs(m - n) === 1) usedR[Math.min(m, n)] = 1; else if (m !== n) usedD[Math.min(m, n)] = 1; }
      }
      const s0 = p[p.length - 1][0];
      p.push([s0 > s.x ? s.x + CW : s.x, s.y + CH / 2]);
      if (e.a === c) p.reverse();
      out.set(e.id, p.filter((q, i) => { const a = p[i - 1], b = p[i + 1]; return !a || !b || !((a[0] === q[0] && q[0] === b[0]) || (a[1] === q[1] && q[1] === b[1])); }));
    });
  }
  return out;
}
