import { useEffect, useRef, useState } from "react";
import type { Node } from "../types";
import { Glyph } from "../ui";
import { KindIcon } from "../theme";

const normal = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

interface Props {
  nodes: Node[];
  ends: string[];
  change: (ids: string[]) => void;
  diagram: () => void;
  enabled: boolean;
  manual: () => void;
}

/** Start typing anywhere on the map. Accepting From puts the caret in To,
 * without covering the newly revealed connections with an empty suggestions list. */
export function Lookup({ nodes, ends, change, diagram, enabled, manual }: Props) {
  const view = useRef<HTMLButtonElement>(null);
  const inputs = useRef<(HTMLInputElement | null)[]>([]);
  const [editing, setEditing] = useState(-1), [q, setQ] = useState(""), [cursor, setCursor] = useState(0);
  const begin = (i: number, s = "") => {
    inputs.current[i]?.focus(); setEditing(i); setQ(s); setCursor(0);
  };
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing || e.altKey || document.querySelector(".scrim:not(:has(.card-dialog)), [role=menu], .driver-active")) return;
      const shortcut = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k";
      if (!shortcut && (e.ctrlKey || e.metaKey || (e.target as HTMLElement).closest("input, textarea, select, [contenteditable]"))) return;
      if (shortcut || e.key === "/" || /^[\p{L}\p{N}]$/u.test(e.key)) {
        e.preventDefault(); begin(ends[0] && !ends[1] ? 1 : 0, shortcut || e.key === "/" ? "" : e.key);
      }
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [ends]);
  useEffect(() => {
    document.getElementById("match-" + cursor)?.scrollIntoView({ block: "nearest" });
  }, [cursor, editing, q]);
  const query = normal(q), words = query.split(" ");
  const results = editing < 0 ? [] : nodes.filter(n => n.id !== ends[1 - editing]).map(n => {
    const id = normal(n.id), name = normal(n.name);
    const score = name === query || id === query ? 0 : name.startsWith(query) ? 1 : id.startsWith(query) ? 2 :
      words.every(w => (name + " " + id).includes(w)) ? 3 : 4;
    return { n, score };
  }).filter(r => r.score < 4).sort((a, b) => a.score - b.score || a.n.name.localeCompare(b.n.name));
  const accept = (n: Node) => {
    const ids = [...ends]; ids[editing] = n.id;
    setEditing(-1); change(ids);
    if (!ids[1 - editing]) inputs.current[1 - editing]?.focus();
    else { inputs.current[editing]?.blur(); requestAnimationFrame(() => view.current?.focus()); }
  };
  const field = (label: string, i: number) => {
    const part = nodes.find(n => n.id === ends[i]), active = i === editing;
    return <div className="endpoint">
      <label htmlFor={"end-" + i}>{label}</label>
      {part && !active ? <KindIcon kind={part.kind} /> : <Glyph name="search" />}
      <input id={"end-" + i} ref={el => { inputs.current[i] = el; }} role="combobox" aria-expanded={active}
        aria-controls={active ? "part-matches" : undefined} aria-autocomplete="list" aria-activedescendant={active && results[cursor] ? "match-" + cursor : undefined}
        value={active ? q : part?.name || part?.id || ""} placeholder="Part name or ID" autoComplete="off" spellCheck={false}
        onClick={() => { if (!active) begin(i); }} onFocus={e => e.target.select()} onBlur={() => setEditing(-1)}
        onChange={e => begin(i, e.target.value)} onKeyDown={e => {
          if (e.key === "Escape") { e.preventDefault(); if (active) setEditing(-1); else { e.currentTarget.blur(); change([]); } }
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            if (!active) begin(i);
            else setCursor((cursor + (e.key === "ArrowDown" ? 1 : -1) + results.length) % (results.length || 1));
          }
          if (e.key === "Enter") {
            e.preventDefault();
            if (active && results[cursor]) accept(results[cursor].n);
            else if (!active && enabled) diagram();
          }
        }} />
      {part && !active ? <button className="btn btn-ghost btn-sm btn-icon" aria-label={"Clear " + label} onClick={() => {
        const ids = [...ends]; ids[i] = ""; change(ids.some(Boolean) ? ids : []); inputs.current[i]?.focus();
      }}><Glyph name="x" /></button> : !i && !active && <span className="kbd">Ctrl K</span>}
      {active && <div className="matches" id="part-matches" role="listbox" aria-label={label + " part"}>
        {!results.length && <p className="empty" role="status">No matching part</p>}
        {results.map(({ n }, j) => <button type="button" key={n.id} id={"match-" + j} role="option" tabIndex={-1}
          aria-selected={cursor === j} onMouseDown={e => e.preventDefault()} onClick={() => accept(n)}>
          <KindIcon kind={n.kind} /><span>{n.name || n.id}</span>{n.sev && <span className={"dot " + n.sev} aria-label={n.sev} />}<small>{n.id}</small>
        </button>)}
      </div>}
    </div>;
  };
  return <section className="lookup" data-tour="lookup" aria-label="Find wiring">
    <h2>Find wiring</h2>{field("From", 0)}
    <svg width="20" height="16" viewBox="0 0 20 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M1 8h17m-6-6 6 6-6 6" /></svg>
    {field("To", 1)}
    {ends.length > 0 && <button className="btn btn-ghost" onClick={() => change([])}>Clear</button>}
    {ends.length > 0 && <button ref={view} className="btn btn-primary" disabled={!enabled} onClick={diagram}><Glyph name="file" />Wiring diagram</button>}
    <span className="sep" />
    <button className={ends.length ? "btn" : "btn btn-primary"} onClick={manual} title="Save the whole wiring manual as one PDF"><Glyph name="download" />All wiring diagrams · PDF</button>
  </section>;
}
