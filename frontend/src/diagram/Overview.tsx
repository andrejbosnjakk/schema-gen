import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { act } from "../api";
import { KindIcon } from "../theme";
import type { Node, Overlay, Wire, Workspace } from "../types";
import { Glyph } from "../ui";
import { blocks, count, plan, status, tracks, type Block } from "./blocks";
import { categories, stripe, type ColourBy } from "./category";
import { pair } from "./connections";

export function Flags({ state }: { state: ReturnType<typeof status> }) {
  return <>
    {state.hv && <span className="high-v" title="High voltage">HV</span>}
    {!!state.off && <span className="off-tag" title={count(state.off, "unpowered item")}>{state.off} off</span>}
    {state.severity && <span className={"dot " + state.severity} role="img" aria-label={state.severity} title={state.severity} />}
  </>;
}

export interface MapActions {
  ws: Workspace;
  groups: ReturnType<typeof blocks>;
  sim?: Overlay;
  change: (ids: string[]) => void;
  card: (n: Node) => void;
  pick: (n: Node) => void;
  wire: (id: string) => void;
  expand: (g: Block | undefined) => void;
  zoom: number;
}

interface Props extends MapActions {
  by: ColourBy;
  colour: boolean;
  open?: Block;
  marked?: string[];
  inspect: (wires: Wire[], title: string) => void;
}

export function Overview({ ws, groups, by, colour, marked, sim, open, expand, change, pick, card, inspect, zoom }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [hover, setHover] = useState<Block>();
  const [line, setLine] = useState<string>();
  const layout = useMemo(() => plan(groups.groups, size.w, size.h, open), [groups, size, open]);
  const bundles = useMemo(() => tracks(layout, groups.links), [groups, layout]);
  const cats = categories(ws.categories, by);
  const noted = new Set(marked);
  useLayoutEffect(() => {
    const el = box.current!;
    const resize = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    const ro = new ResizeObserver(resize); ro.observe(el); resize();
    return () => ro.disconnect();
  }, []);
  useLayoutEffect(() => {
    const el = box.current!;
    if (open) el.querySelector(".block.expanded")?.scrollIntoView({ block: "nearest", inline: "nearest" });
    else if (zoom === 1) el.scrollTo(0, 0);
  }, [open, layout, zoom]);
  const drag = useRef<{ x: number; y: number; left: number; top: number }>();
  return <div className="overview" ref={box} role="region" aria-label="System diagram" data-tour="diagram" tabIndex={0}
    onPointerDown={e => {
      if ((e.target as HTMLElement).closest("button,.block") || e.button !== 0 || e.pointerType === "touch") return;
      const el = e.currentTarget;
      drag.current = { x: e.clientX, y: e.clientY, left: el.scrollLeft, top: el.scrollTop };
      el.setPointerCapture(e.pointerId);
    }}
    onPointerMove={e => { const d = drag.current; if (d) e.currentTarget.scrollTo(d.left + d.x - e.clientX, d.top + d.y - e.clientY); }}
    onPointerUp={e => { const d = drag.current; drag.current = undefined;
      if (d && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) expand(undefined); else if (d) act("zoom"); }}
    onPointerCancel={() => { drag.current = undefined; }}>
    <div className="board" style={{ width: layout.width, height: layout.height, zoom }}>
      <svg width={layout.width} height={layout.height} aria-hidden="true">
        {bundles.map(({ link: { a, b, wires }, path }) => {
          const s = status([], wires, sim);
          return <path key={pair(a.key, b.key)} d={path} className={line === pair(a.key, b.key) || hover === a || hover === b ? "lit" : ""}
            style={{ stroke: s.hv ? "var(--cat-5)" : undefined }} strokeDasharray={s.off ? "5 4" : undefined}
            strokeWidth={1 + Math.min(Math.log2(wires.length), 4) * 0.4} />;
        })}
      </svg>
      {bundles.map(({ link: { a, b, wires }, cx, cy }) => {
        const s = status([], wires, sim), title = a.name + " ↔ " + b.name;
        return <button key={pair(a.key, b.key)} className={"bundle-count" + (line === pair(a.key, b.key) || hover === a || hover === b ? " lit" : "")}
          onMouseEnter={() => setLine(pair(a.key, b.key))} onMouseLeave={() => setLine(undefined)}
          onFocus={() => setLine(pair(a.key, b.key))} onBlur={() => setLine(undefined)}
          style={{ left: cx, top: cy }} onClick={() => inspect(wires, title)} title={title + " · " + count(wires.length, "wire")}
          aria-label={title + ", " + count(wires.length, "wire") + (s.severity ? ", " + s.severity : "") + (s.hv ? ", high voltage" : "") + (s.off ? ", " + s.off + " off" : "")}>
          {wires.length}<Flags state={s} />
        </button>;
      })}
      {[...layout.boxes.values()].map(({ g, x, y, w, h, head }) => {
        const state = status(g.parts, g.internal, sim), cat = cats.of(g.parts[0]), active = g === open;
        const style = { left: x, top: y, width: w, height: h, "--stripe": colour && cat ? stripe(cat) : undefined } as React.CSSProperties;
        return <section key={g.key} style={style} className={["block", head < 40 && "compact", w < 185 && "narrow", active && "expanded", !g.key && "uncategorised",
          colour && cat && "paint", g.parts.some(n => noted.has(n.id)) && "marked", state.off && "unpowered"].filter(Boolean).join(" ")}
          onMouseEnter={() => setHover(g)} onMouseLeave={() => setHover(undefined)}>
          <button className="block-heading" onClick={() => expand(active ? undefined : g)} aria-expanded={active} title={g.name + " · " + count(g.internal.length, "internal wire")}>
            <span className="block-code">{g.key && g.key !== g.name ? g.key : g.key ? by === "zone" ? "Zone" : "Sub-system" : "Unassigned"}
              <span className="spacer" /><Flags state={state} /><Glyph name={active ? "up" : "down"} size={14} /></span>
            <strong>{g.name}</strong>
            <small>{count(g.parts.length, "part")} · {count(g.internal.length, w < 185 ? "wire" : "internal wire")}</small>
          </button>
          {active && <>
            <div className="members">
              {g.parts.map((n, i) => <div key={n.id} className={noted.has(n.id) ? "noted" : undefined}>
                <button data-tour-node={n.id} data-tour={!i ? "node" : undefined}
                  title={n.name + " · " + n.id + " · Shift-click to follow the circuit"} onClick={e => e.shiftKey ? pick(n) : card(n)}>
                  <KindIcon kind={n.kind} size={14} /><span>{n.name}</span><Flags state={status([n], [], sim)} />
                </button>
                {!ws.sources.some(s => s.id === n.id) && <button title={"Find wiring from " + n.name} aria-label={"Find wiring from " + n.name}
                  onClick={() => change([n.id])}><Glyph name="search" size={14} /></button>}
              </div>)}
            </div>
            <button className="btn btn-ghost btn-sm" onClick={() => inspect(ws.conductors.filter(w => groups.at.get(w.a) === g || groups.at.get(w.b) === g), g.name)}>{w < 185 ? "Show wires" : "Show connected wires"}</button>
          </>}
        </section>;
      })}
    </div>
  </div>;
}
