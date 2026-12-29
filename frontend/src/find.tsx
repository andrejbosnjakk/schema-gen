import { useEffect, useId, useMemo, useRef, useState } from "react";
import { KindIcon } from "./theme";
import type { Node } from "./types";
import { Glyph } from "./ui";

const MOST = 8;

/** The parts whose name or id has every word typed; those that start with it first, then by length. */
export function matches(parts: Node[], text: string): Node[] {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean), all = words.join(" ");
  if (!words.length) return [];
  const starts = (n: Node) => (n.name.toLowerCase().startsWith(all) || n.id.toLowerCase().startsWith(all) ? 0 : 1);
  return parts.filter((n) => words.every((w) => `${n.name} ${n.id}`.toLowerCase().includes(w)))
    .sort((a, b) => starts(a) - starts(b) || a.name.length - b.name.length || a.id.localeCompare(b.id));
}

/** Find a part: the map goes to it. With Shift it is also added to the selection, like a Shift-click on the map. */
export function Find({ parts, onFind, onPick }: { parts: Node[]; onFind: (n: Node) => void; onPick: (n: Node) => void }) {
  const [text, setText] = useState(""), [at, setAt] = useState(0), [open, setOpen] = useState(false);
  const box = useRef<HTMLInputElement>(null), id = useId();
  const all = useMemo(() => matches(parts, text), [parts, text]), list = all.slice(0, MOST);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "k" && !document.querySelector(".scrim")) { e.preventDefault(); box.current?.focus(); box.current?.select(); }
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, []);
  const go = (n: Node | undefined, shift: boolean) => {
    if (!n) return;
    onFind(n);
    if (shift) onPick(n);
    setText(""); setOpen(false);
  };
  const shown = open && text.trim() !== "";
  return <div className="find">
    <Glyph name="search" />
    <input ref={box} type="text" role="combobox" value={text} placeholder="Find a part" aria-label="Find a part" title="Find a part on the map (Ctrl K). Shift-Enter also selects it"
      aria-expanded={shown} aria-controls={id} aria-autocomplete="list" aria-activedescendant={shown && list[at] ? `${id}-${at}` : undefined} autoComplete="off" spellCheck={false}
      onChange={(e) => { setText(e.target.value); setAt(0); setOpen(true); }} onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
      onKeyDown={(e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setOpen(true); if (list.length) setAt((at + (e.key === "ArrowDown" ? 1 : list.length - 1)) % list.length); }
        else if (e.key === "Enter") { e.preventDefault(); go(list[at], e.shiftKey); }
        else if (e.key === "Escape") { e.preventDefault(); if (text) setText(""); else box.current?.blur(); }
      }} />
    {shown && <div className="find-list" id={id} role="listbox" aria-label="Parts" onMouseDown={(e) => e.preventDefault()}>
      {list.map((n, i) => <div key={n.id} id={`${id}-${i}`} role="option" aria-selected={i === at} className="find-row" onMouseMove={() => setAt(i)} onClick={(e) => go(n, e.shiftKey)}>
        <KindIcon kind={n.kind} size={14} /><span>{n.name}</span>{n.name !== n.id && <small>{n.id}</small>}</div>)}
      {!list.length && <p>No part has this in its name or ID.</p>}
      {all.length > MOST && <p>{all.length - MOST} more. Type more of the name.</p>}
    </div>}
  </div>;
}
