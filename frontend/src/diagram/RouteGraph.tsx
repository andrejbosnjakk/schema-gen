// The routes between two parts as one picture: the shown route is the straight line, every other way branches off it and joins it again.
import { useMemo } from "react";

const COL = 146, LANE = 124, CARD = 98, NODE = 104, GAP = (COL - NODE) / 2;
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
  const busy: Set<number>[] = [], tracks: Track[] = [], drawn = new Set<string>();
  const X = (c: number) => c * COL + COL / 2, Y = (l: number) => l * LANE + LANE / 2;
  const line = (route: number, from: string, to: string, l: number) => {
    if (drawn.has(from + "\n" + to)) return;
    drawn.add(from + "\n" + to);
    const back = col.get(to)! < col.get(from)!, x1 = X(col.get(from)!) + NODE / 2, x2 = X(col.get(to)!) - NODE / 2;
    const y1 = Y(lane.get(from)!), y2 = Y(lane.get(to)!), y = Y(l);
    tracks.push({ route, from, to, d: y === y1 && y === y2 && !back ? `M${x1} ${y}H${x2}` : `M${x1} ${y1}H${x1 + GAP}V${y}H${x2 - GAP}V${y2}H${x2}` });
  };
  routes.forEach((r, n) => {
    if (!n) { r.forEach((x) => lane.set(x, 0)); r.slice(1).forEach((x, i) => line(0, r[i], x, 0)); return; }
    for (let i = 0; i + 1 < r.length;) {
      let j = i + 1;
      while (!lane.has(r[j])) j++;                             // r[i] and r[j] have a place, what lies between is new
      if (j > i + 1 || !drawn.has(r[i] + "\n" + r[j])) {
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
  const at = new Map([...col].map(([x, c]) => [x, { x: X(c), y: Y(lane.get(x)!) }]));
  return { at, tracks, width: cols * COL, height: Math.max(1, busy.length) * LANE };
}

interface Props {
  routes: string[][];
  shown: number;
  choose: (i: number) => void;
  part: (id: string, choose?: () => void) => React.ReactNode;     // the card of a part; `choose` when it is not on the shown route
  hop: (a: string, b: string) => React.ReactNode;                 // what stands on a line of the shown route
  tone: (a: string, b: string) => string;
}

export function RouteGraph({ routes, shown, choose, part, hop, tone }: Props) {
  const g = useMemo(() => layoutRoutes(routes), [routes]);
  const r = routes[shown] ?? routes[0], on = new Set(r.slice(1).map((x, i) => r[i] + "\n" + x));
  const lit = (t: Track) => on.has(t.from + "\n" + t.to);
  return <div className="route-scroll"><div className="route-graph" style={{ width: g.width, height: g.height }} role="group" aria-label="Parts on the route">
    <svg width={g.width} height={g.height} aria-hidden="true">
      {[...g.tracks].sort((a, b) => +lit(a) - +lit(b)).map((t) => <path key={t.from + "\n" + t.to} d={t.d} className={(lit(t) ? "on " : "") + tone(t.from, t.to)} />)}
    </svg>
    {[...g.at].sort(([a], [b]) => (r.indexOf(a) + 1 || 99) - (r.indexOf(b) + 1 || 99)).map(([id, p]) => {
      const here = r.includes(id), other = routes.findIndex((x) => x.includes(id));
      return <div key={id} className={"stop" + (here ? "" : " off-route") + (id === r[0] || id === r[r.length - 1] ? " end" : "")}
        style={{ left: p.x, top: p.y, width: NODE, height: CARD }}>{part(id, here ? undefined : () => choose(other))}</div>;
    })}
    {r.slice(1).map((x, i) => {
      const a = g.at.get(r[i])!, b = g.at.get(x)!;
      return <div key={r[i] + "\n" + x} className="hop" style={{ left: a.y === b.y && b.x > a.x ? (a.x + b.x) / 2 : b.x - COL / 2, top: a.y === b.y ? a.y : (a.y + b.y) / 2 }}>{hop(r[i], x)}</div>;
    })}
  </div></div>;
}
