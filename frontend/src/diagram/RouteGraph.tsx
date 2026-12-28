// The routes between two parts as one picture: the shown route is the straight line, every other way branches off it and joins it again.
import { useMemo } from "react";

const COL = 146, LANE = 124, CARD = 98, NODE = 104;
export interface Track { route: number; from: string; to: string; d: string }

/** Columns follow the longest way to a part; a way off the first line gets the first lane that is free over its length. */
export function layoutRoutes(routes: string[][]) {
  const col = new Map<string, number>(), lane = new Map<string, number>();
  // two routes may pass the same parts in opposite order: the earlier route decides, and the later one runs back there
  const next = new Map<string, Set<string>>(routes.flat().map((x) => [x, new Set()]));
  const leads = (x: string, y: string): boolean => x === y || [...next.get(x)!].some((z) => leads(z, y));
  for (const r of routes) r.slice(1).forEach((x, i) => { if (!leads(x, r[i])) next.get(r[i])!.add(x); });
  const place = (x: string, c: number) => { if (c > (col.get(x) ?? -1)) { col.set(x, c); next.get(x)!.forEach((y) => place(y, c + 1)); } };
  place(routes[0][0], 0);
  const cols = Math.max(...col.values()) + 1;
  const busy: Set<number>[] = [], drawn = new Map<string, { route: number; from: string; to: string; l: number }>();
  const X = (c: number) => c * COL + COL / 2, Y = (l: number) => l * LANE + LANE / 2;
  const line = (route: number, from: string, to: string, l: number) => { if (!drawn.has(from + "\t" + to)) drawn.set(from + "\t" + to, { route, from, to, l }); };
  routes.forEach((r, n) => {
    if (!n) { r.forEach((x) => lane.set(x, 0)); r.slice(1).forEach((x, i) => line(0, r[i], x, 0)); return; }
    for (let i = 0; i + 1 < r.length;) {
      let j = i + 1;
      while (!lane.has(r[j])) j++;                             // r[i] and r[j] have a place, what lies between is new
      if (j > i + 1 || !drawn.has(r[i] + "\t" + r[j])) {
        const cs = r.slice(i, j + 1).map((x) => col.get(x)!), lo = Math.min(...cs), hi = Math.max(...cs);
        let l = 1;
        while (busy[l] && [...busy[l]].some((c) => c >= lo && c <= hi)) l++;
        busy[l] ??= new Set();
        for (let c = lo; c <= hi; c++) busy[l].add(c);
        for (let k = i + 1; k < j; k++) lane.set(r[k], l);
        for (let k = i; k < j; k++) line(n, r[k], r[k + 1], l);
      }
      i = j;
    }
  });
  // Lines turn in the gaps between the columns. All lines out of one part turn at one place, and so do all lines into one part; no two parts share it.
  const gaps: string[][] = Array.from({ length: cols + 1 }, () => []);
  const flat = (t: { from: string; to: string; l: number }) => lane.get(t.from) === t.l && lane.get(t.to) === t.l && col.get(t.to)! > col.get(t.from)!;
  const turn = (g: number, key: string) => { if (!gaps[g].includes(key)) gaps[g].push(key); };
  for (const t of drawn.values()) if (!flat(t)) { turn(col.get(t.from)! + 1, "out " + t.from); turn(col.get(t.to)!, "in " + t.to); }
  gaps.forEach((g) => g.sort((x, y) => +x.startsWith("in ") - +y.startsWith("in ")));   // out before in, or a line would overshoot and turn back
  const turnX = (g: number, key: string) => g * COL + (COL - NODE) * ((gaps[g].indexOf(key) + 1) / (gaps[g].length + 1) - 0.5);
  let backs = 0;
  const tracks: Track[] = [...drawn.values()].map((t) => {
    const c1 = col.get(t.from)!, c2 = col.get(t.to)!, x1 = X(c1) + NODE / 2, x2 = X(c2) - NODE / 2, y1 = Y(lane.get(t.from)!), y2 = Y(lane.get(t.to)!);
    const y = c2 > c1 ? Y(t.l) : Y(t.l) - LANE / 2 + 4 * (backs++ % 3 - 1);   // a line that runs back passes between the lanes
    return { route: t.route, from: t.from, to: t.to, d: flat(t) ? `M${x1} ${y}H${x2}` : `M${x1} ${y1}H${turnX(c1 + 1, "out " + t.from)}V${y}H${turnX(c2, "in " + t.to)}V${y2}H${x2}` };
  });
  const at = new Map([...col].map(([x, c]) => [x, { x: X(c), y: Y(lane.get(x)!) }]));
  return { at, tracks, width: cols * COL, height: Math.max(1, busy.length) * LANE };
}

/** The parts of a route as keys of its picture: a part it comes back to (by another pole) is drawn a second time. */
export const keyed = (parts: string[]) => parts.map((x, i) => { const n = parts.slice(0, i).filter((y) => y === x).length; return n ? x + "\n" + n : x; });
export const partOf = (key: string) => key.split("\n")[0];

interface Props {
  routes: string[][];
  shown: number;
  choose: (i: number) => void;
  part: (id: string, choose?: () => void) => React.ReactNode;     // the card of a part; `choose` when it is not on the shown route
  hop: (i: number) => React.ReactNode;                            // what stands on line i of the shown route
  tone: (i: number) => string;
}

export function RouteGraph({ routes, shown, choose, part, hop, tone }: Props) {
  const g = useMemo(() => layoutRoutes(routes), [routes]);
  const r = routes[shown] ?? routes[0], on = new Set(r.slice(1).map((x, i) => r[i] + "\t" + x));
  const lit = (t: Track) => on.has(t.from + "\t" + t.to);
  return <div className="route-scroll"><div className="route-graph" style={{ width: g.width, height: g.height }} role="group" aria-label="Parts on the route">
    <svg width={g.width} height={g.height} aria-hidden="true">
      {[...g.tracks].sort((a, b) => +lit(a) - +lit(b)).map((t) => <path key={t.from + "\t" + t.to} d={t.d} className={lit(t) ? "on " + tone(r.indexOf(t.to) - 1) : undefined} />)}
    </svg>
    {[...g.at].sort(([a], [b]) => (r.indexOf(a) + 1 || 99) - (r.indexOf(b) + 1 || 99)).map(([id, p]) => {
      const here = r.includes(id), other = routes.findIndex((x) => x.includes(id));
      return <div key={id} className={"stop" + (here ? "" : " off-route") + (id === r[0] || id === r[r.length - 1] ? " end" : "")}
        style={{ left: p.x, top: p.y, width: NODE, height: CARD }}>{part(partOf(id), here ? undefined : () => choose(other))}</div>;
    })}
    {r.slice(1).map((x, i) => {
      const a = g.at.get(r[i])!, b = g.at.get(x)!;
      return <div key={r[i] + "\t" + x} className="hop" style={{ left: a.y === b.y && b.x > a.x ? (a.x + b.x) / 2 : b.x - COL / 2, top: a.y === b.y ? a.y : (a.y + b.y) / 2 }}>{hop(i)}</div>;
    })}
  </div></div>;
}
