import { useMemo } from "react";
import type { Issue, Node, Routes, Wire } from "../types";
import { categories, stripe } from "./category";
import { KindIcon } from "../theme";
import { count, status } from "./blocks";
import { pair, selection, type Hop, type Wiring } from "./connections";
import { Flags, type MapActions } from "./Overview";
import { keyed, RouteGraph } from "./RouteGraph";

export const partRef = (ref: string) => /^(component|pin|connector|protective):/.test(ref) ? ref.slice(ref.indexOf(":") + 1).split("/")[0] : "";

interface Props extends MapActions {
  net: Wiring;
  paint: boolean;
  mark?: string[];
  ids: string[];
  found?: Routes;      // the answer for two parts; none for one part, or while parts are shift-clicked
  shown: number;
  choose: (i: number) => void;
  pending: boolean;
  incomplete: boolean;
  manual: boolean;
  notices: boolean;
  issue: (i: Issue) => void;
}

export function Answer({ net, ids, found: answer, shown, choose, pending, incomplete, manual, notices, issue, ...p }: Props) {
  const { ws, groups, sim, pick, card, wire, expand, zoom } = p;
  const route = answer?.routes[shown];
  const graph = useMemo(() => answer?.routes.map(r => keyed(r.parts)) ?? [], [answer]);
  const found = manual || ids.length === 1 || !!route;
  const hops: Hop[] = !found ? [] : route ? route.hops.map(h => ({ a: h.a, b: h.b, via: h.via,
    wires: h.wires.map(w => net.wires.get(w.id)).filter((w): w is Wire => !!w),
    pins: new Map(h.wires.map(w => [w.id, w.from + " → " + w.to])) })) : selection(net, ids);
  const legs = ids.slice(1).map((b, i) => route ? hops[i] : hops.find(h => pair(h.a, h.b) === pair(ids[i], b)));
  const wires = [...new Set(hops.flatMap(h => h.wires))];
  const parts = new Set([...ids, ...hops.flatMap(h => [h.a, h.b, ...h.via])]);
  const refs = new Set(wires.map(w => "conductor:" + w.id));
  const relevant = (o: string) => parts.has(partRef(o)) || refs.has(o);
  const issues = ws.issues.filter(i => i.objects.some(relevant));
  const problems = sim?.summary.groups.filter(g => g.objects.some(relevant) && !issues.some(i =>
    i.title === g.title || i.message === g.title)) ?? [];
  const cats = categories(ws.categories, ws.view.colour);
  const name = (id: string) => net.nodes.get(id)?.name || id;
  const part = (id: string, compact = false, choose?: () => void) => {
    const n = net.nodes.get(id);
    const cat = n && p.paint && cats.of(n);
    const cls = [compact ? "part-link" : "station", cat && "painted", p.mark?.includes(id) && "marked",
      sim?.items["component:" + id]?.status === "off" && "is-off"].filter(Boolean).join(" ");
    return n ? <button className={cls} style={cat ? { "--stripe": stripe(cat) } as React.CSSProperties : undefined} data-tour-node={id} data-tour={!compact && id === ids[0] ? "node" : undefined}
      title={choose ? "Show the route through " + n.name : n.name + " · " + id} onClick={e => e.shiftKey ? pick(n) : choose ? choose() : card(n)}>
      <KindIcon kind={n.kind} size={compact ? 14 : 20} /><span>{name(id)}</span><Flags state={status([n], [], sim)} />
    </button> : <span>{id}</span>;
  };
  /** The pins of a wire: alone on the parts at the ends of its row, with the name on a splice or connector in between. */
  const ends = (w: Wire, h: Hop, a: string, b: string) => {
    const at = (t: string) => { for (const id of [a, b]) for (const s of [`${name(id)} (${id}) `, name(id) + " ", id + " "]) if (t.startsWith(s)) return t.slice(s.length); return t; };
    return (h.back?.has(w.id) ?? w.a !== h.a) === (h.a === a) ? at(w.to) + " → " + at(w.from) : at(w.from) + " → " + at(w.to);
  };
  const entry = (w: Wire, h: Hop, a: string, b: string) => <button key={w.id} className={"wire-entry" + (sim?.items["conductor:" + w.id]?.status === "off" ? " is-off" : "")} onClick={() => wire(w.id)} title={w.from + " ↔ " + w.to}>
    <strong>{w.label || w.id}</strong><span className="wire-name">{w.name || "—"}</span><span className="pins">{h.pins?.get(w.id) ?? ends(w, h, a, b)}</span><small>{/^\d+$/.test(w.gauge) ? w.gauge + " AWG" : w.gauge || "—"}</small>
    <small>{w.cls || w.voltage || "—"}</small><span className="wire-flags"><Flags state={status([], [w], sim)} /></span>
  </button>;
  const fan = ids.length === 1 && hops.length > 0;
  const chain = !!route || ids.length > 1 && ids.every((id, i) => !i || net.hops.has(pair(ids[i-1], id)));
  const others = manual ? ws.components.filter(n => !ids.includes(n.id) && ids.some(id => net.hops.has(pair(id, n.id)))) : [];
  return <section className="answer" data-tour="diagram" aria-label="Wiring lookup">
    <div className="answer-scroll">
      <div className="result" style={{ zoom }}>
        <header className="result-head">
          <h2>{manual ? "Selected circuit" : ids.length === 1 ? "Connected parts" : "Wiring route"}</h2>
          {found && <span className="faint" role="status">{count(parts.size, "part")} · {count(wires.length, "wire")}</span>}
          <span className="spacer" />
          {answer && answer.routes.length > 1 && <div className="seg" role="group" aria-label={count(answer.routes.length, "route")}>
            <span className="seg-label">{answer.more ? "First " : ""}{answer.routes.length} routes</span>
            {answer.routes.map((r, i) => <button key={i} className="seg-btn" aria-pressed={i === shown} onClick={() => choose(i)}
              title={r.parts.slice(1, -1).map(name).join(" → ") || "Direct"} aria-label={`Route ${i + 1}, ${count(r.parts.length, "part")}`}>{i + 1}</button>)}</div>}
          {manual && <small>Shift-click a part to add or remove it</small>}
        </header>
        {pending && <p className="notice" role="status">{ids.length > 1 && !manual ? "Looking for the wiring…" : "Checking connector pins and splices…"}</p>}
        {incomplete && !route && ids.length !== 2 && <p className="notice">Some runs through connectors or splices could not be verified. Only confirmed connections are shown.</p>}
        {answer?.more && <p className="notice">Only the shortest routes are shown. There are more.</p>}
        {answer?.equipment && <p className="notice">No route of breakers, switches and buses joins these parts. {answer.routes.length > 1 ? "These run" : "This one runs"} through other equipment, and the sheet does not say how that joins its terminals.</p>}
        {route && route.unsure.length > 0 && <p className="notice">The sheet does not say which terminals are joined inside {route.unsure.map(name).join(", ")}. Check that before you rely on this route.</p>}
        {!found && !pending && <div className="no-path" role="status">
          {!answer ? "The wiring could not be looked up" : answer.coils.length ? "Joined only by a relay coil" : answer.ground ? "Shared ground only" : answer.more ? "No route found, but the search was cut short" : "No wiring connection found"}
          <small>{name(ids[0])} ↔ {name(ids[1])}</small>
          {!!answer?.coils.length && <small>The wiring ends at the coil of {answer.coils.map(name).join(", ")}. A coil moves the contacts, but no current flows from one to the other.</small>}
          {answer?.ground && <small>Both are wired to ground. That is not a route between them.</small>}</div>}
        {found && <>
          {!fan && (chain ? <RouteGraph routes={route ? graph : [ids]} shown={shown} choose={choose}
            part={(id, choose) => part(id, false, choose)}
            tone={i => { const h = legs[i], st = h && status([], h.wires, sim); return (st?.hv ? "hv " : "") + (st?.off ? "off" : ""); }}
            hop={i => { const h = legs[i]; return h && h.wires.length > 1 && <button onClick={() => p.change([h.a, h.b])} title={h.wires.map(w => w.label || w.id).join(", ")}
              aria-label={name(h.a) + " to " + name(h.b) + ", " + count(h.wires.length, "wire")}>{h.wires.length}</button>; }} /> :
            <div className="chain" role="group" aria-label="Selected parts">{ids.map(id => <div key={id}>{part(id)}</div>)}</div>)}
          {notices && <div className="findings">
            {issues.map(i => <button className={"finding " + i.severity} key={i.k} onClick={() => issue(i)} title={i.message}>
              <span className={"dot " + i.severity} />{i.title || i.message}</button>)}
            {problems.map((g, i) => <span className="finding" key={i}><span className={"dot " + (g.status === "warn" ? "warning" : g.status)} />{g.title}</span>)}
          </div>}
          {hops.length === 0 && !pending && <p className="empty">No confirmed wires for this selection.</p>}
          {hops.length > 0 && <div className={fan ? "fan" : ""}>
            {fan && <div className="origin">{part(ids[0])}</div>}
            <div className="runs">
            {hops.map((h, n) => {
              const forward = !!route || ids.includes(h.a) && (!ids.includes(h.b) || ids.indexOf(h.a) < ids.indexOf(h.b));
              const [a, b] = forward ? [h.a, h.b] : [h.b, h.a];
              return <div className="run" key={n}>
                {!fan && part(a, true)}
                <div>{h.via.length > 0 && <div className="via">Via {h.via.map(id => <span key={id}>{part(id, true)}</span>)}</div>}
                  {(forward ? h.wires : [...h.wires].reverse()).map(w => entry(w, h, a, b))}</div>
                {part(b, true)}
              </div>;
            })}
            </div>
          </div>}
          {answer?.other && <p className="faint">Ways round through other equipment, such as displays and controllers, are not shown.</p>}
          {others.length > 0 && <div className="more-picks"><strong>Continue with</strong>{others.map((n: Node) =>
            <button key={n.id} className="btn btn-sm" onClick={() => pick(n)}>{n.name}</button>)}</div>}
        </>}
      </div>
    </div>
    <div className="context-strip" role="group" aria-label="Project groups">
      {groups.groups.map(g => <button key={g.key} className={g.parts.some(n => parts.has(n.id)) ? "in-path" : ""}
        onClick={() => expand(g)}><span>{g.name}</span><small>{count(g.parts.length, "part")}<Flags state={status(g.parts, g.internal, sim)} /></small></button>)}
    </div>
  </section>;
}
