import type { Issue, Node, Wire } from "../types";
import { categories, stripe } from "./category";
import { KindIcon } from "../theme";
import { count, status } from "./blocks";
import { pair, selection, type Wiring } from "./connections";
import { Flags, type MapActions } from "./Overview";

export const partRef = (ref: string) => /^(component|pin|connector|protective):/.test(ref) ? ref.slice(ref.indexOf(":") + 1).split("/")[0] : "";

interface Props extends MapActions {
  net: Wiring;
  paint: boolean;
  mark?: string[];
  ids: string[];
  paths: string[][];
  choose: (i: number) => void;
  limited: boolean;
  shared: boolean;
  pending: boolean;
  incomplete: boolean;
  manual: boolean;
  notices: boolean;
  issue: (i: Issue) => void;
}

export function Answer({ net, ids, paths, choose, shared, limited, pending, incomplete, manual, notices, issue, ...p }: Props) {
  const { ws, groups, sim, pick, card, wire, expand, zoom } = p;
  const found = manual || ids.length === 1 || paths.length > 0;
  const hops = found ? selection(net, ids) : [];
  const wires = [...new Set(hops.flatMap(h => h.wires))];
  const parts = new Set([...ids, ...hops.flatMap(h => [h.a, h.b, ...h.via])]);
  const refs = new Set(wires.map(w => "conductor:" + w.id));
  const relevant = (o: string) => parts.has(partRef(o)) || refs.has(o);
  const issues = ws.issues.filter(i => i.objects.some(relevant));
  const problems = sim?.summary.groups.filter(g => g.objects.some(relevant) && !issues.some(i =>
    i.title === g.title || i.message === g.title)) ?? [];
  const cats = categories(ws.categories, ws.view.colour);
  const name = (id: string) => net.nodes.get(id)?.name || id;
  const part = (id: string, compact = false) => {
    const n = net.nodes.get(id);
    const cat = n && p.paint && cats.of(n);
    const cls = [compact ? "part-link" : "station", cat && "painted", p.mark?.includes(id) && "marked",
      sim?.items["component:" + id]?.status === "off" && "is-off"].filter(Boolean).join(" ");
    return n ? <button className={cls} style={cat ? { "--stripe": stripe(cat) } as React.CSSProperties : undefined} data-tour-node={id} data-tour={!compact && id === ids[0] ? "node" : undefined}
      title={n.name + " · " + id} onClick={e => e.shiftKey ? pick(n) : card(n)}>
      <KindIcon kind={n.kind} size={compact ? 14 : 20} /><span>{name(id)}</span><Flags state={status([n], [], sim)} />
    </button> : <span>{id}</span>;
  };
  const entry = (w: Wire) => <button key={w.id} className={"wire-entry" + (sim?.items["conductor:" + w.id]?.status === "off" ? " is-off" : "")} onClick={() => wire(w.id)} title={w.from + " ↔ " + w.to}>
    <strong>{w.label || w.id}</strong><span>{w.name || "—"}</span><small>{/^\d+$/.test(w.gauge) ? w.gauge + " AWG" : w.gauge || "—"}</small>
    <small>{w.cls || w.voltage || "—"}</small><span className="wire-flags"><Flags state={status([], [w], sim)} /></span>
  </button>;
  const fan = ids.length === 1 && hops.length > 0;
  const chain = ids.length > 1 && ids.every((id, i) => !i || net.hops.has(pair(ids[i-1], id)));
  const others = manual ? ws.components.filter(n => !ids.includes(n.id) && ids.some(id => net.hops.has(pair(id, n.id)))) : [];
  return <section className="answer" data-tour="diagram" aria-label="Wiring lookup">
    <div className="answer-scroll">
      <div className="result" style={{ zoom }}>
        <header className="result-head">
          <h2>{manual ? "Selected circuit" : ids.length === 1 ? "Connected parts" : "Wiring route"}</h2>
          {found && <span className="faint" role="status">{count(parts.size, "part")} · {count(wires.length, "wire")}</span>}
          <span className="spacer" />
          {paths.length > 1 && <label>{limited ? "First " : ""}{paths.length} routes
            <select className="input" aria-label="Choose route" disabled={pending} value={paths.indexOf(ids)} onChange={e => choose(+e.target.value)}>
              {paths.map((path, i) => {
                const classes = new Set(path.slice(1).flatMap((b, j) => net.hops.get(pair(path[j], b))!.wires.map(w => w.cls)));
                return <option key={i} value={i}>{i + 1} · {[...classes].filter(Boolean).join(" + ")} · {path.length} parts · {path.slice(1, -1).map(name).join(" → ") || "Direct"}</option>;
              })}
            </select></label>}
          {manual && <small>Shift-click a part to add or remove it</small>}
        </header>
        {pending && <p className="notice" role="status">Checking connector pins and splices…</p>}
        {incomplete && <p className="notice">Some runs through connectors or splices could not be verified. Only confirmed connections are shown.</p>}
        {limited && <p className="notice">Route search reached its limit. More routes may exist.</p>}
        {!found && !pending && <p className="no-path" role="status">
          {shared ? incomplete || limited ? "Shared ground found. Other routes unconfirmed." : "Shared ground only" : incomplete || limited ? "No route confirmed" : "No wiring connection found"}
          <small>{name(ids[0])} ↔ {name(ids[1])}</small></p>}
        {found && <>
          {!fan && <div className="chain" role="group" aria-label="Selected parts">
            {chain ? ids.map((id, i) => {
              const h = i ? net.hops.get(pair(ids[i-1], id)) : undefined;
              const st = h && status([], h.wires, sim);
              return <div key={id} className="step">
                {h && <button className={"bridge" + (st?.hv ? " hv" : "") + (st?.off ? " off" : "")}
                  onClick={() => h.wires.length === 1 ? wire(h.wires[0].id) : p.change([h.a, h.b])}
                  title={h.wires.map(w => w.label || w.id).join(", ")} aria-label={name(h.a) + " to " + name(h.b) + ", " + count(h.wires.length, "wire")}>
                  {h.wires.length > 1 && <small>{h.wires.length}</small>}</button>}
                {part(id)}
              </div>;
            }) : ids.map(id => <div key={id}>{part(id)}</div>)}
          </div>}
          {notices && <div className="findings">
            {issues.map(i => <button className={"finding " + i.severity} key={i.k} onClick={() => issue(i)} title={i.message}>
              <span className={"dot " + i.severity} />{i.title || i.message}</button>)}
            {problems.map((g, i) => <span className="finding" key={i}><span className={"dot " + (g.status === "warn" ? "warning" : g.status)} />{g.title}</span>)}
          </div>}
          {hops.length === 0 && !pending && <p className="empty">No confirmed wires for this selection.</p>}
          {hops.length > 0 && <div className={fan ? "fan" : ""}>
            {fan && <div className="origin">{part(ids[0])}</div>}
            <div className="runs">
            {hops.map(h => {
              const forward = ids.includes(h.a) && (!ids.includes(h.b) || ids.indexOf(h.a) < ids.indexOf(h.b));
              const [a, b] = forward ? [h.a, h.b] : [h.b, h.a];
              return <div className="run" key={pair(a, b)}>
                {!fan && part(a, true)}
                <div>{h.via.length > 0 && <div className="via">Via {h.via.map(id => <span key={id}>{part(id, true)}</span>)}</div>}
                  {(forward ? h.wires : [...h.wires].reverse()).map(entry)}</div>
                {part(b, true)}
              </div>;
            })}
            </div>
          </div>}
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
