// The popup card for one component or one wire: what it is, its wiring, its issues. Read-only (D131): the footer says which rows of
// the wire sheet to edit; only a source added in the app can be removed here.
import { useEffect, useState } from "react";
import { DrawingRows } from "./drawing";
import type { Chapter, Drawing } from "./types";
import { canRetry, del, get, say } from "./api";
import { SkeletonRows } from "./panels";
import { KindIcon } from "./theme";
import type { CardTarget, ComponentCard, Issue, OverlayItem, Source, Wire, WireCard, Workspace } from "./types";
import { Dialog, DialogFooter, DialogTitle } from "./ui";
import { categories, stripe } from "./diagram/category";

/** The component's sub-system and zone, each with the colour chip the map gives it. */
function Places({ ws, id }: { ws: Workspace; id: string }) {
  const n = ws.components.find((x) => x.id === id);
  if (!n) return null;
  const one = (by: "subsystem" | "zone", label: string) => {
    const c = categories(ws.categories, by).of(n);
    return <span className="card-place" data-by={by}><span className={`cat-chip${c ? "" : " none"}`} style={c ? { "--cat-c": stripe(c) } as React.CSSProperties : undefined} aria-hidden="true" />
      <span className="faint">{label}</span>{c ? <>{c.name}{c.key !== c.name && <> <span className="faint">{c.key}</span></>}</> : <span className="faint">none</span>}</span>;
  };
  return <p className="card-places">{one("subsystem", "Sub-system")}{one("zone", "Zone")}</p>;
}

/** "Edit in your wire sheet: row L73" (a wire), "rows L03, L04 and 6 more" (a component's wires); every label in the tooltip. */
function SheetRows({ labels }: { labels: string[] }) {
  const l = [...new Set(labels.filter(Boolean))];
  if (!l.length) return null;
  const shown = l.length <= 4 ? l.join(", ") : `${l.slice(0, 3).join(", ")} and ${l.length - 3} more`;
  return <span className="sheet-rows" title={l.join(", ")}>Edit in your wire sheet: {l.length === 1 ? "row" : "rows"} <strong>{shown}</strong></span>;
}

/** One fetch with a reload: the card for `path`, or the plain message that explains why not. */
export function useCard<T>(path: string) {
  const [s, set] = useState<{ data: T | null; err: unknown }>({ data: null, err: null });
  const [n, bump] = useState(0);
  useEffect(() => {
    let live = true;
    set({ data: null, err: null });
    get<T>(path).then((data) => live && set({ data, err: null }), (err) => live && set({ data: null, err }));
    return () => { live = false; };
  }, [path, n]);
  return [s.data, s.err, () => bump((x) => x + 1)] as const;
}

function Status({ sim, stale, assumed, issues }: { issues: Issue[]; sim?: OverlayItem; stale: boolean; assumed?: boolean }) {
  if (!sim || (!stale && !assumed && sim.reason && issues.some(i =>
    i.title === sim.reason || i.message.startsWith(sim.reason)))) return null;
  return <p className={`card-status ${sim.status}${stale ? " stale" : ""}`} role="status">
    <span className={`dot ${sim.status === "error" ? "error" : sim.status === "warn" ? "warning" : sim.status === "off" ? "off" : ""}`} aria-hidden="true" />
    <span>{sim.reason}{stale && " (out of date)"}{assumed && <span className="tag" title="The battery voltages come from the sheet, not from part data">assumed</span>}</span></p>;
}

function Issues({ list }: { list: Issue[] }) {
  if (!list.length) return null;
  return <ul className="card-issues" aria-label="Issues">{list.map((i) => <li key={i.k}>
    <span className={`dot ${i.severity}`} aria-hidden="true" /><span><strong>{i.title || i.message}</strong>{i.title && i.message && <span className="faint issue-more">{i.message}</span>}</span></li>)}</ul>;
}

interface Props {
  target: CardTarget; ws: Workspace; stale: boolean; assumed?: boolean; onClose: () => void; onSwitch: (t: CardTarget) => void;
  onSaved: (w: Workspace, what: string) => void; onError: (e: unknown, retry?: () => void) => void; onDiagram: (scope: string, sheet?: number) => void;
}

export function CardDialog(p: Props) {
  const key = `${p.target.type}:${p.target.id}:${p.target.type === "link" ? p.target.to : ""}`;
  const src = p.target.type === "component" ? p.ws.sources.find((s) => s.id === p.target.id) : undefined;
  return <Dialog onClose={p.onClose} tour="card" className="card-dialog" focusKey={key}>
    {p.target.type === "link" ? <LinkView key={key} {...p} /> : p.target.type === "wire" ? <WireView key={key} {...p} /> : src ? <SourceView key={key} src={src} {...p} /> : <ComponentView key={key} {...p} />}
  </Dialog>;
}

export function Failed({ err, retry }: { err: unknown; retry: () => void }) {
  return <div className="card-failed" role="alert"><p>{say(err)}</p>{canRetry(err) && <button className="btn" onClick={retry}>Retry</button>}</div>;
}

/** The title and footer go to the dialog's own header and footer; the children are the body. */
function Shell({ title, footer, children }: { title: React.ReactNode; footer?: React.ReactNode; children: React.ReactNode }) {
  return <><DialogTitle>{title}</DialogTitle><DialogFooter>{footer}</DialogFooter>{children}</>;
}

const titleSkel = <span className="skeleton" style={{ width: 160, height: 16, display: "inline-block", verticalAlign: "middle" }} />;

function LinkView({ target, onSwitch, onDiagram }: Props) {
  const to = target.type === "link" ? target.to : "";
  const [d, err, reload] = useCard<Drawing>(`/api/drawing/${encodeURIComponent(target.id)}?to=${encodeURIComponent(to)}`);
  return <Shell title={d ? `${d.name} to ${d.to?.name ?? to}` : titleSkel} footer={d && <><button className="btn" onClick={() => onDiagram(`connection:${target.id}~${to}`)}>Wiring diagram</button><span className="spacer" /></>}>
    {err ? <Failed err={err} retry={reload} /> : !d ? <div className="card-skel" aria-busy="true"><SkeletonRows n={5} /></div> : <DrawingRows d={d} onSwitch={onSwitch} />}
  </Shell>;
}

function ComponentView(p: Props) {
  const { target, ws, stale, onSwitch, onDiagram } = p;
  const [c, err, reload] = useCard<ComponentCard>(`/api/card/component/${encodeURIComponent(target.id)}`);
  const [d] = useCard<Drawing>(`/api/drawing/${encodeURIComponent(target.id)}`);   // its wiring, drawn: replaces the pin table
  const [ch] = useCard<Chapter>(`/api/chapter/${encodeURIComponent(target.id)}`);   // the manual's chapter that draws it (none: no link)
  const rows = c ? c.connectors.flatMap((k) => k.pins.map((x) => x.wire_label)) : [];
  return <Shell title={c ? c.name || c.id : titleSkel} footer={c && <><SheetRows labels={rows} /><span className="spacer" />
    {ch && <button className="btn" onClick={() => onDiagram(ch.scope, ch.sheet)} title={`${ch.title}, sheet ${ch.sheet} of ${ch.sheets}`}>Open its chapter in the manual (sheet {ch.sheet})</button>}
    {d && <button className="btn" onClick={() => onDiagram(`component:${target.id}`)} title="This component and everything wired to it">Wiring diagram</button>}</>}>
    {err ? <Failed err={err} retry={reload} /> : !c ? <div className="card-skel" aria-busy="true"><SkeletonRows n={3} /><SkeletonRows n={5} /></div> : <>
      <p className="card-kind"><span className="kind-chip"><KindIcon kind={c.kind} size={14} />{c.kind}</span>
        <span className="faint">{c.id}</span></p>
      <Places ws={ws} id={c.id} />
      <Status issues={c.issues} sim={c.sim} stale={stale} assumed={p.assumed} />
      <Issues list={c.issues} />
      {d ? <DrawingRows d={d} onSwitch={onSwitch} /> : <SkeletonRows n={5} />}
    </>}
  </Shell>;
}

function WireView(p: Props) {
  const { target, ws, stale, onSwitch } = p;
  const [c, err, reload] = useCard<WireCard>(`/api/card/wire/${encodeURIComponent(target.id)}`);
  const w: Wire | undefined = ws.conductors.find((x) => x.id === target.id);
  const ends = w ? [w.a, w.b].filter((id, i, l) => l.indexOf(id) === i && ws.components.some((n) => n.id === id)) : [];
  const meta = (c ? [["Label", c.label], ["Name", c.name], ["From", c.from], ["To", c.to], ["Gauge", c.gauge], ["Voltage", c.voltage], ["Current", c.current === null ? "" : `${c.current} A`],
    ["Length", c.length === null ? "" : `${c.length} m`], ["Harness", c.harness], ["Protection", c.protection], ["Status", c.status], ["Notes", c.notes]] : []).filter(([, v]) => v);

  return <Shell title={c ? <><span className="swatch swatch-lg" style={{ "--c": c.hex } as React.CSSProperties} aria-hidden="true" />{c.label || c.id}</> : titleSkel}
    footer={c && <SheetRows labels={[c.label || c.id]} />}>
    {err ? <Failed err={err} retry={reload} /> : !c ? <div className="card-skel" aria-busy="true"><SkeletonRows n={3} /><SkeletonRows n={5} /></div> : <>
      <p className="card-kind"><span className="kind-chip">wire</span><span className="faint">{c.id}{c.colour ? ` · ${c.colour}` : ""}</span></p>
      <Status issues={c.issues} sim={c.sim} stale={stale} assumed={p.assumed} />
      <dl className="meta">{meta.map(([k, v]) => <div key={k} className={k === "Notes" ? "wide" : undefined}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <Issues list={c.issues} />
      {ends.length > 0 && <p className="card-ends"><span className="faint">Ends</span>{ends.map((id) => <button key={id} className="link" onClick={() => onSwitch({ type: "component", id })}>
        {ws.components.find((n) => n.id === id)?.name || id}</button>)}</p>}
    </>}
  </Shell>;
}

const SRC_TYPE: Record<string, string> = { battery: "Battery", dcdc: "DC-DC converter", bench: "Bench supply" };

/** A source added in the app: not part of the wire sheet, so no fetch; it can be removed. */
function SourceView({ src, ws, onClose, onSaved, onError }: Props & { src: Source }) {
  const [busy, setBusy] = useState(false);
  const remove = () => {
    setBusy(true);
    del<Workspace>(`/api/sources/${encodeURIComponent(src.id)}`).then((w) => onSaved(w, `Removed ${src.name}`), (e) => { setBusy(false); onError(e, remove); });
  };
  const at = ws.components.find((n) => n.id === src.attach);
  const rows: [string, string][] = [["Attached to", at?.name || src.attach], ["Voltage", `${src.nominal_V} V`]];
  if (src.r_int_ohm !== null) rows.push(["Internal resistance", `${src.r_int_ohm} Ω`]);
  if (src.i_limit_A !== null) rows.push(["Current limit", `${src.i_limit_A} A`]);
  if (src.capacity_Ah !== null) rows.push(["Capacity", `${src.capacity_Ah} Ah`]);
  return <Shell title={src.name}
    footer={<><button className="btn btn-danger" onClick={remove} disabled={busy} aria-busy={busy}>Remove source</button><span className="spacer" /><button className="btn" onClick={onClose}>Cancel</button></>}>
    <p className="card-kind"><span className="kind-chip"><KindIcon kind={src.type} size={14} />{SRC_TYPE[src.type] ?? src.type}</span><span className="faint">{src.id} · added in the app, not in your sheet</span></p>
    <dl className="meta">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd title={v}>{v}</dd></div>)}</dl>
  </Shell>;
}
