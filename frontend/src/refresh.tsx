// Refresh from the sheet (docs/api.md, Refresh): is the sheet on disk newer than what is shown, take a newer copy, and say what changed.
import { useCallback, useEffect, useState } from "react";
import { get } from "./api";
import type { Changes, SheetStatus, WireLine } from "./types";
import { Dialog } from "./ui";

/** Asks the server whether the sheet changed on disk: when the window gets the focus back (the sheet was edited or downloaded meanwhile) and every 15 s. */
export function useSheet(project: string | null): [SheetStatus | null, () => void] {
  const [s, setS] = useState<SheetStatus | null>(null);
  const look = useCallback(() => { if (project && !document.hidden) get<SheetStatus>("/api/sheet").then(setS, () => { /* asked again soon */ }); }, [project]);
  useEffect(() => {
    setS(null); look();
    if (!project) return;
    const t = setInterval(look, 15000);
    window.addEventListener("focus", look); document.addEventListener("visibilitychange", look);
    return () => { clearInterval(t); window.removeEventListener("focus", look); document.removeEventListener("visibilitychange", look); };
  }, [project, look]);
  return [s, look];
}

/** A sheet was chosen or dropped while a project is open: is it this project's newer sheet, or another project? */
export function WhereDialog({ file, project, onUpdate, onNew, onClose }: { file: string; project: string; onUpdate: () => void; onNew: () => void; onClose: () => void }) {
  return <Dialog title="Use this sheet for the open project?" onClose={onClose} className="need-source" focus=".btn-primary"
    footer={<><button className="btn" onClick={onClose}>Cancel</button><span className="spacer" /><button className="btn" onClick={onNew}>Open as a new project</button>
      <button className="btn btn-primary" onClick={onUpdate}>Update this project</button></>}>
    <p className="need-reason"><strong>{file}</strong> replaces the wire sheet of <strong>{project}</strong>. Your settings, map and sources stay, and the old sheet is kept in the project's folder.</p>
  </Dialog>;
}

const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;
/** One line for a toast: "2 wires added, 1 removed, 3 changed". */
export function summary(c: Changes): string {
  const p = [c.added.length && `${plural(c.added.length, "wire")} added`, c.removed.length && `${plural(c.removed.length, "wire")} removed`, c.changed.length && `${plural(c.changed.length, "wire")} changed`,
    c.issues.new.length && plural(c.issues.new.length, "new issue"), c.issues.fixed && `${plural(c.issues.fixed, "issue")} fixed`].filter(Boolean);
  return p.join(", ");
}

/** What a refresh changed: new findings first (they need a look), then the wires. A wire that is still in the sheet can be clicked. */
export function ChangesDialog({ c, issues, onWire, onIssue, onClose }: { c: Changes; issues: { title: string; severity: string }[]; onWire: (id: string) => void; onIssue: (k: number) => void; onClose: () => void }) {
  const ends = (w: WireLine) => <span className="chg-ends">{w.from} → {w.to}</span>;
  const list = (title: string, ws: WireLine[], cls: string, click: boolean) => ws.length > 0 && <section className="chg"><h3>{title} <span className="count">{ws.length}</span></h3><ul>
    {ws.map((w, i) => <li key={i} className={cls}>{click ? <button className="chg-row" onClick={() => onWire(w.id)}><b>{w.label || "no label"}</b> {w.name}{ends(w)}</button>
      : <span className="chg-row"><b>{w.label || "no label"}</b> {w.name}{ends(w)}</span>}</li>)}</ul></section>;
  return <Dialog title="What changed in the sheet" onClose={onClose} className="changes" footer={<><span className="spacer" /><button className="btn btn-primary" onClick={onClose}>Done</button></>}>
    <p className="need-reason">{summary(c)}.</p>
    {c.issues.new.length > 0 && <section className="chg"><h3>New issues <span className="count">{c.issues.new.length}</span></h3><ul>
      {c.issues.new.map((k) => issues[k] && <li key={k}><button className="chg-row" onClick={() => onIssue(k)}><span className={`dot ${issues[k].severity}`} aria-hidden="true" /> {issues[k].title}</button></li>)}</ul></section>}
    {c.changed.length > 0 && <section className="chg"><h3>Changed wires <span className="count">{c.changed.length}</span></h3><ul>
      {c.changed.map((w, i) => <li key={i}><button className="chg-row" onClick={() => onWire(w.id)}><b>{w.label || "no label"}</b> {w.name}
        {w.fields.map((f) => <span className="chg-field" key={f.field}>{f.field}: <del>{f.old || "empty"}</del> → <ins>{f.new || "empty"}</ins></span>)}</button></li>)}</ul></section>}
    {list("Added wires", c.added, "add", true)}
    {list("Removed wires", c.removed, "gone", false)}
    {c.parts.added.length > 0 && <p className="chg-parts">New parts: {c.parts.added.join(", ")}</p>}
    {c.parts.removed.length > 0 && <p className="chg-parts">Parts no longer in the sheet: {c.parts.removed.join(", ")}</p>}
  </Dialog>;
}
