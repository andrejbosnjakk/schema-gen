// The app: a start screen when no project is open, else the main screen (diagram, issues, wires).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { act, canRetry, get, post, say, upload } from "./api";
import { CardDialog } from "./cards";
import { CatLegend, Diagram, Legend, type Focus } from "./diagram/Diagram";
import { Answer, partRef } from "./diagram/Answer";
import { Lookup } from "./diagram/Lookup";
import { Overview } from "./diagram/Overview";
import { blocks, count, status, type Block } from "./diagram/blocks";
import { indexWiring, resolveRuns } from "./diagram/connections";
import type { ColourBy } from "./diagram/category";
import { Issues, SkeletonRows, Wires } from "./panels";
import { NeedSourceDialog, SimSummary } from "./simulate";
import { ChangesDialog, summary, useSheet, WhereDialog } from "./refresh";
import { classVoltage, SourceDialog } from "./source";
import { Logo } from "./theme/icons";
import { startTour, stopTour, Tour } from "./tour";
import type { CardTarget, Changes, ExportStatus, Issue, NeedSource, Node, Overlay, Refreshed, Routes, Session, SimGroup, Wire, Workspace } from "./types";
import { ExportProgress, Glyph, MenuButton, Toasts, type Toast } from "./ui";
import { DiagramViewer } from "./viewer";

type Theme = "light" | "dark";
const SHEET = /\.(xlsx|csv)$/i;

export function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [fatal, setFatal] = useState<string | null>(null);
  const [ws, setWs] = useState<Workspace | null>(null);
  const [busy, setBusy] = useState(false);                     // opening a project or importing
  const [importing, setImporting] = useState<{ name: string; p: number } | null>(null);
  const [theme, setTheme] = useState<Theme>("light");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [job, setJob] = useState<{ what: string; s: ExportStatus } | null>(null);   // the export running in the background
  const [panel, setPanel] = useState<"issues" | "wires" | "sim" | "key" | null>(null);
  const issuesOpen = panel === "issues", wiresOpen = panel === "wires", simOpen = panel === "sim";
  const setSimOpen = (open: boolean) => setPanel(p => open ? "sim" : p === "sim" ? null : p);
  const [subset, setSubset] = useState<{ wires: Wire[]; title: string } | null>(null);
  const [ends, setEnds] = useState<string[]>([]), [choice, setChoice] = useState(0);
  const [allParts, setAllParts] = useState(false), [paint, setPaint] = useState(false);
  const [expanded, setExpanded] = useState<string>();
  const [zoom, setZoom] = useState(1);
  const [dock, setDock] = useState<HTMLDivElement | null>(null);
  const [selWire, setSelWire] = useState<string | null>(null), [selIssue, setSelIssue] = useState<number | null>(null);
  const [reveal, setReveal] = useState<{ id: string; n: number } | null>(null);   // the Wires drawer scrolls to this wire
  const [focus, setFocus] = useState<Focus | null>(null);
  const [mark, setMark] = useState<{ key: string; ids: string[] } | null>(null);   // a legend row's components, highlighted on the map
  const [card, setCard] = useState<CardTarget | null>(null);
  const [picked, setPicked] = useState<string[]>([]);              // components shift-clicked on the map, in click order
  const [diagram, setDiagram] = useState<{ scope: string; sheet: number } | null>(null);   // the scope the wiring diagram viewer shows, from its sheet
  const [simulating, setSimulating] = useState(false);
  const [sim, setSim] = useState<{ o: Overlay; stale: boolean } | null>(null);   // the simulation drawn on the diagram; stale after any edit
  const [need, setNeed] = useState<NeedSource | null>(null);      // the pre-flight found no usable source: ask before simulating
  const simOpt = useRef<{ batteries?: boolean; set?: Record<string, "on" | "off"> }>({});   // "Use the batteries in the sheet", the switches flipped
  const [pick, setPick] = useState(false), [srcAt, setSrcAt] = useState<Node | null>(null);   // "+ Source": choosing the attach point, then the dialog
  const picker = useRef<HTMLInputElement>(null);
  const wsRef = useRef(ws); wsRef.current = ws;

  const toast = useCallback((t: Omit<Toast, "id">) => {
    const id = Date.now() + Math.random();
    setToasts((l) => [...l.slice(-2), { ...t, id }]);
    const keep = t.tone === "err" && !!t.action;   // an error with Retry stays until closed
    if (!keep) setTimeout(() => setToasts((l) => l.filter((x) => x.id !== id)), t.action ? 8000 : 5000);
  }, []);
  const fail = useCallback((e: unknown, retry?: () => void) =>
    toast({ tone: "err", text: say(e), action: retry && canRetry(e) ? { label: "Retry", run: retry } : undefined }), [toast]);

  const applyTheme = (t: Theme) => { setTheme(t); document.documentElement.dataset.theme = t; };
  const clearSel = () => {
    setSelWire(null); setSelIssue(null); setFocus(null); setPicked([]); setEnds([]); setChoice(0); setExpanded(undefined); setMark(null);
  };
  const show = (w: Workspace) => {
    setWs(w); clearSel(); setToasts([]); setPanel(null); setAllParts(false); setPaint(w.view.colour === "zone");
    setZoom(1); setSubset(null); setSim(null); setCard(null); setDiagram(null); setPick(false); setSrcAt(null); setNeed(null); setAsked(null); setChanges(null); simOpt.current = {}; };
  /** An edit came back as a Workspace: swap it in without touching the view, and the simulation no longer matches it. */
  const edited = useCallback((w: Workspace) => { setWs(w); setSim((s) => s && { ...s, stale: true }); }, []);

  const loadSession = useCallback(() => {
    setFatal(null);
    get<Session>("/api/session").then((s) => {
      setSession(s); applyTheme(s.theme === "dark" ? "dark" : "light");
      if (s.project) { setBusy(true); get<Workspace>("/api/workspace").then(show, (e) => fail(e, loadSession)).finally(() => setBusy(false)); }
    }, (e) => setFatal(say(e)));
  }, [fail]);
  useEffect(loadSession, [loadSession]);

  const open = useCallback((body: { path?: string; example?: boolean }) => {
    setBusy(true); setToasts([]);
    post<Workspace>("/api/open", body).then((w) => {
      show(w);
      if (body.example) { act("example-open"); if (session && !session.tour_done) setTimeout(startTour, 400); }
    }, (e) => fail(e, () => open(body))).finally(() => setBusy(false));
  }, [fail, session]);

  // ---- refresh: the open project's sheet read again, or a newer copy of it (refresh.tsx)
  const [sheet, lookAtSheet] = useSheet(ws?.project.root ?? null);
  const [asked, setAsked] = useState<File | null>(null);          // a sheet chosen while a project is open: update it, or a new project?
  const [changes, setChanges] = useState<Changes | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const took = useCallback((r: Refreshed) => {
    lookAtSheet(); setToasts([]);
    if (!r.changes) { toast({ tone: "info", text: "The sheet has not changed.", action: { label: "Choose a newer file", run: () => picker.current?.click() } }); return; }
    clearSel(); setPanel(null); setSubset(null); setCard(null); setDiagram(null); setPick(false); setSrcAt(null); edited(r.workspace);
    if (summary(r.changes)) setChanges(r.changes); else toast({ tone: "ok", text: "The sheet was read again. No wire changed." });
    act("refreshed");
  }, [edited, lookAtSheet, toast]);
  const refresh = useCallback(() => {
    setRefreshing(true);
    post<Refreshed>("/api/refresh").then(took, (e) => fail(e, refresh)).finally(() => setRefreshing(false));
  }, [fail, took]);
  const update = useCallback((f: File) => {
    setAsked(null); setRefreshing(true); setImporting({ name: f.name, p: 0 });
    upload<Refreshed>("/api/update", f, (p) => setImporting({ name: f.name, p })).then(took, (e) => fail(e)).finally(() => { setRefreshing(false); setImporting(null); });
  }, [fail, took]);

  const importFile = useCallback((f: File, anew = false) => {
    if (!SHEET.test(f.name)) { toast({ tone: "err", text: `${f.name} is not a wire sheet. Import an .xlsx or .csv file.` }); return; }
    if (wsRef.current && !anew) { setAsked(f); return; }
    setAsked(null);
    act("import-start");
    setBusy(true); setToasts([]); setImporting({ name: f.name, p: 0 });
    upload<Workspace>("/api/import", f, (p) => setImporting({ name: f.name, p })).then((w) => { show(w); act("import-done"); },
      (e) => fail(e, () => importFile(f, true))).finally(() => { setBusy(false); setImporting(null); });
  }, [fail, toast]);

  // a sheet dropped anywhere on the window imports it
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    let depth = 0;
    const files = (e: DragEvent) => !!e.dataTransfer && [...e.dataTransfer.types].includes("Files");
    const enter = (e: DragEvent) => { if (files(e)) { depth++; setDragging(true); } };
    const leave = (e: DragEvent) => { if (files(e) && --depth <= 0) { depth = 0; setDragging(false); } };
    const over = (e: DragEvent) => { if (files(e)) e.preventDefault(); };
    const drop = (e: DragEvent) => { if (!files(e)) return; e.preventDefault(); depth = 0; setDragging(false); const f = e.dataTransfer!.files[0]; if (f) importFile(f); };
    window.addEventListener("dragenter", enter); window.addEventListener("dragleave", leave);
    window.addEventListener("dragover", over); window.addEventListener("drop", drop);
    return () => { window.removeEventListener("dragenter", enter); window.removeEventListener("dragleave", leave); window.removeEventListener("dragover", over); window.removeEventListener("drop", drop); };
  }, [importFile]);

  /** Back to the start screen: the project is closed on the server and the recent list read again. */
  const closeProject = () => {
    stopTour();
    post("/api/close").then(() => get<Session>("/api/session")).then((s) => {
      setSession(s); setWs(null); clearSel(); setToasts([]); setSim(null); setCard(null); setDiagram(null); setPick(false); setSrcAt(null);
    }, (e) => fail(e, closeProject));
  };
  const removeRecent = (path: string) => {
    post("/api/recent/remove", { path }).then(() => setSession((s) => s && { ...s, recent: s.recent.filter((r) => r.path !== path) }), (e) => fail(e));
  };

  /** Colour the map by sub-system or zone; remembered for this project. */
  const colourBy = (c: ColourBy) => {
    setMark(null); setPaint(true); setExpanded(undefined); setWs((w) => w && { ...w, view: { ...w.view, colour: c } }); act("colour-" + c);
    post("/api/view", { colour: c }).catch(() => { /* kept for this session */ });
  };
  const toggleTheme = () => { const t = theme === "light" ? "dark" : "light"; applyTheme(t); post("/api/settings", { theme: t }).catch(() => { /* kept for this session */ }); };

  /** Simulate asks first: with nothing to power the system the server answers need_source and the dialog says why (no red map). */
  const simulate = (opt: typeof simOpt.current = {}) => {
    simOpt.current = { ...simOpt.current, ...opt };
    setSimulating(true);
    post<Overlay | { need_source: NeedSource }>("/api/simulate", simOpt.current).then((o) => {
      if ("need_source" in o) { setPanel(null); setCard(null); setSim(null); setNeed(o.need_source); act("simulate-need"); return; }
      setCard(null); setSim({ o, stale: false }); setSimOpen(true); act("simulate-done");
    }, (e) => fail(e, () => simulate())).finally(() => setSimulating(false));
  };
  const flip = (id: string, closed: boolean) => simulate({ set: { ...simOpt.current.set, [id]: closed ? "off" : "on" } });
  /** "Add a source": + Source mode, with the sheet's batteries and the buses highlighted as the likely places. */
  const addSourceFor = (n: NeedSource) => { setCard(null); setPanel(null); clearSel(); setAllParts(true); setNeed(null); setMark({ key: "suggest", ids: n.suggest }); setPick(true); };
  const clearSim = () => { setSimOpen(false); setSim(null); act("simulate-clear"); };
  /** An export runs on the server as a job: start it, show its progress (the app stays usable), and say what it made when it is done. */
  const exportAs = (kind: string, what: string, scope?: string) => {
    post<ExportStatus>("/api/export", { kind, scope }).then(async (s0) => {
      let s = s0;
      while (s.state === "running") { setJob({ what, s }); await new Promise((r) => setTimeout(r, 500)); s = await get<ExportStatus>(`/api/export/${s.job}`); }
      setJob(null);
      if (s.state === "cancelled") toast({ tone: "info", text: `${what}: cancelled, nothing was saved.` });
      else if (s.state === "failed") toast({ tone: "err", text: s.error || `${what} could not be saved.` });
      else {
        const files = (s.files ?? []).filter((f) => f !== "drawing-check.txt"), show = () => { post("/api/reveal", { path: s.folder }).catch((e) => fail(e)); };
        if (s.check) {   // drawings: the app read them back and compared them with the sheet
          toast({ tone: s.check.ok ? "ok" : s.check.ok === null ? "info" : "err", text: `${what}: ${files.length} ${files.length === 1 ? "file" : "files"} saved. ${s.check.text}`, action: { label: "Show folder", run: show } });
          return;
        }
        toast({ tone: "ok", text: `${what}: ${files.length} ${files.length === 1 ? "file" : "files"} saved.${s.failed.length ? ` ${s.failed.length} could not be drawn: ${s.failed.join(", ")}.` : ""}`,
          action: { label: "Show folder", run: show } });
      }
    }).catch((e) => { setJob(null); fail(e, () => exportAs(kind, what, scope)); });
  };

  /** Zoom to and pulse the objects a list of typed refs ("component:ID", "conductor:ID", "pin:ID/C/P") names. */
  const focusOn = (objects: string[]) => {
    clearSel(); setAllParts(true);
    const ids: string[] = [];
    let wire: string | undefined;
    for (const o of objects) {
      const t = o.slice(0, o.indexOf(":")), id = o.slice(o.indexOf(":") + 1);
      if (partRef(o)) ids.push(partRef(o));
      else if (t === "conductor") { const w = ws?.conductors.find((c) => c.id === id); if (w) { ids.push(w.a, w.b); wire ??= w.id; } }
    }
    setSelWire(wire ?? null);
    setFocus({ ids, wire, nonce: Date.now() });
  };
  const pickIssue = (i: Issue) => {
    if (selIssue === i.k) { clearSel(); return; }   // the same issue again clears it
    focusOn(i.objects); setSelIssue(i.k); act("issue-click");
  };
  const pickGroup = (g: SimGroup) => focusOn(g.objects);
  const openWire = useCallback((id: string) => { setPanel(null); setSelWire(id); setCard((c) => { if (!c) act("card-open"); return { type: "wire", id }; }); }, []);
  const showWire = (w: Wire) => { clearSel(); setAllParts(true); setSelIssue(null); setSelWire(w.id); setFocus({ ids: [w.a, w.b], wire: w.id, nonce: Date.now() }); };
  const pickWire = (w: Wire) => { showWire(w); act("wire-click"); };
  const openCard = useCallback((n: Node) => {
    if (pick) { setPanel(null); setPick(false); setSrcAt(n); return; }
    setPanel(null); setCard({ type: "component", id: n.id }); act("card-open");
  }, [pick]);
  /** Shift-click: the first component is the one drawn; each next one must be wired to one already picked, so a pick can follow a chain
   *  (battery, its breaker, the contactor behind it) to its end (D117, D127). Shift-clicking a pick again removes it and the picks only it
   *  connected; the first one again starts over. Sources added in the app are not in the wire sheet, so they cannot be drawn. */
  const togglePicked = useCallback((n: Node) => {
    if (pick || wsRef.current?.sources.some((s) => s.id === n.id)) return;
    setEnds([]); setChoice(0); setExpanded(undefined); setAllParts(false); setPanel(null); setCard(null);
    if (!picked.length || picked[0] === n.id) { setPicked(picked.length ? [] : [n.id]); if (!picked.length) act("shift-pick"); return; }
    const comps = wsRef.current?.components ?? [];
    if (picked.includes(n.id)) { setPicked(chained(picked.filter((x) => x !== n.id), comps)); return; }
    if (!picked.some((p) => wired(p, n.id, comps))) {
      const to = picked.length === 1 ? comps.find((c) => c.id === picked[0])?.name ?? picked[0] : "the selection";
      toast({ tone: "info", text: `${n.name} is not wired to ${to}.` }); return;
    }
    setPicked([...picked, n.id]);
  }, [pick, picked, toast]);
  const openDiagram = (scope: string, sheet = 1) => { setPanel(null); setCard(null); setDiagram({ scope, sheet }); };
  const closeCard = useCallback(() => { setCard(null); act("card-close");
    // a card opened from the wire list closed that list: the keyboard goes on at the button that opens it again
    requestAnimationFrame(() => { if (document.activeElement === document.body) document.querySelector<HTMLElement>(".drawer-handle")?.focus(); }); }, []);
  const saved = useCallback((w: Workspace, what: string) => { edited(w); setCard(null); act("card-close"); toast({ tone: "ok", text: what.startsWith("Removed") ? `${what}.` : `Saved ${what}.` }); }, [edited, toast]);
  const sourceAdded = useCallback((w: Workspace) => { edited(w); setSrcAt(null); act("source-added"); }, [edited]);
  const picking = pick || srcAt !== null;  // the tour steps aside while a source is being placed (docs/tour.md)
  useEffect(() => { if (picking) setSimOpen(false); else setMark((m) => (m?.key === "suggest" ? null : m)); }, [picking]);
  useEffect(() => { act(picking ? "source-pick" : "source-pick-end"); }, [picking]);
  useEffect(() => {
    if (!pick) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setPick(false); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [pick]);
  // Esc clears the selection when nothing else (a dialog, a menu, source placing) is using the key
  const busyKey = asked !== null || changes !== null || card !== null || srcAt !== null || pick;
  useEffect(() => {
    if (busyKey) return;
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || document.querySelector("[role=menu], .scrim") || (e.target as HTMLElement).closest?.("input, textarea, select")) return;
      clearSel();
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [busyKey]);  // eslint-disable-line react-hooks/exhaustive-deps
  // what the tour asks for (docs/tour.md): these send no action events, so the tour does not advance by itself
  useEffect(() => {
    const h = (e: Event) => {
      const { what, arg } = (e as CustomEvent<{ what: string; arg?: string }>).detail;
      if (what === "close") { setPanel(null); setCard(null); setSrcAt(null); setPick(false); }
      if (what === "clear") clearSel();
      if (what === "parts") { clearSel(); setAllParts(true); setPanel(null); }
      if (what === "overview") { clearSel(); setAllParts(false); }
      if (what === "sim-collapse") setSimOpen(false);
      if (what === "show-wire") {
        const w = wsRef.current?.conductors.find((x) => x.id === arg);
        if (w) { setSubset(null); setPanel("wires"); showWire(w); setReveal({ id: w.id, n: Date.now() }); }
      }
    };
    window.addEventListener("schemagen:tour", h);
    return () => window.removeEventListener("schemagen:tour", h);
  }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  const by = ws?.view.colour ?? "subsystem";
  const groups = useMemo(() => ws && blocks(ws, paint ? by : "subsystem"), [ws, paint, by]);
  const base = useMemo(() => ws && indexWiring(ws), [ws?.components, ws?.conductors, ws?.edges]);
  const [resolved, setResolved] = useState<Awaited<ReturnType<typeof resolveRuns>>>();
  useEffect(() => {
    if (!base || !base.extra.size) return;
    let cancelled = false;
    resolveRuns(base, () => cancelled).then(r => { if (!cancelled) setResolved(r); },
      () => { if (!cancelled) setResolved({ ...base, incomplete: true }); });
    return () => { cancelled = true; };
  }, [base]);
  const ready = resolved && resolved.nodes === base?.nodes ? resolved : undefined;
  const net = ready ?? base;
  // the wiring between the two parts asked for; kept with what it answers, so an answer to an earlier question is never shown
  const [answered, setAnswered] = useState<{ ws: Workspace; ends: string[]; r: Routes | null } | null>(null);
  const wiring = ws?.conductors;
  const asking = useRef(0);
  const ask = useCallback(() => {
    const n = ++asking.current;     // a slow answer to an earlier question must not take the place of the newer one
    if (!ws || !ends[0] || !ends[1]) return;
    get<Routes>(`/api/routes?a=${encodeURIComponent(ends[0])}&b=${encodeURIComponent(ends[1])}`).then((r) => { if (n !== asking.current) return; setAnswered({ ws, ends, r }); if (r.routes.length) act("route"); },
      (e) => { if (n === asking.current) { setAnswered({ ws, ends, r: null }); fail(e, ask); } });
  }, [wiring, ends, fail]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(ask, [ask]);
  const reply = answered?.ends === ends && answered.ws.conductors === wiring ? answered : undefined;
  const found = !picked.length && reply?.r || undefined, route = found?.routes[choice] ?? found?.routes[0];
  const ids = picked.length ? picked : route?.parts ?? ends.filter(Boolean);
  const answer = ids.length > 0;
  const enabled = !!(picked.length || ids.length === 1 || route);
  const change = (next: string[]) => {
    clearSel(); setEnds(next); setZoom(1); setAllParts(false); setPanel(null); setCard(null); setPick(false);
  };
  const expand = (g?: Block) => {
    if (answer) change([]);
    setExpanded(g?.key);
  };
  const inspect = (wires: Wire[], title: string) => {
    setCard(null); setSubset({ wires, title }); setPanel("wires"); act("wires-open");
  };
  const setScale = (v: number) => { setZoom(Math.min(2, Math.max(0.5, Math.round(v * 100) / 100))); act("zoom"); };

  const fitMap = () => {
    const box = document.querySelector<HTMLElement>(".overview, .answer-scroll");
    const content = box?.querySelector<HTMLElement>(".board, .chain, .fan");
    setScale(!box || !content || expanded !== undefined ? 1 :
      Math.min(1, box.clientWidth / content.scrollWidth, box.clientHeight / content.scrollHeight));
    setExpanded(undefined); box?.scrollTo(0, 0);
  };

  const filePicker = <input ref={picker} type="file" accept=".xlsx,.csv" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) importFile(f); }} />;
  const overlays = <>
    {dragging && <div className="drop-overlay" aria-hidden="true"><div className="drop-card anim-pop"><Glyph name="upload" size={24} /><strong>Drop to import the wire sheet</strong><span>.xlsx or .csv</span></div></div>}
    {importing && <ImportBar name={importing.name} p={importing.p} />}
    <Toasts list={toasts} close={(id) => setToasts((l) => l.filter((t) => t.id !== id))}>
      {job && <ExportProgress what={job.what} s={job.s} cancel={() => { post(`/api/export/${job.s.job}/cancel`).catch((e) => fail(e)); }} />}
    </Toasts>
    <Tour />
  </>;

  if (fatal) return <div className="fatal" role="alert"><Logo size={32} /><p>{fatal}</p><button className="btn btn-primary" onClick={loadSession}>Try again</button></div>;
  if (!session) return <div className="start" aria-busy="true"><div className="start-col"><div className="skeleton" style={{ height: 40, width: 40 }} /><SkeletonRows n={4} tall /></div></div>;

  if (!ws && !busy) return <>
    <Start session={session} onExample={() => open({ example: true })} onRecent={(path) => open({ path })} onRemove={removeRecent} onPick={() => picker.current?.click()} />
    {filePicker}{overlays}
  </>;

  const counts = ws ? { error: ws.issues.filter((i) => i.severity === "error").length, all: ws.issues.length } : null;
  const map = ws && groups && { ws, groups, sim: sim?.stale ? undefined : sim?.o, change, pick: togglePicked, card: openCard, wire: openWire, expand, zoom };
  const full = allParts && !answer;
  const controls = ws && groups && <>
    <div className="seg" role="group" aria-label="Map detail">
      <button className="seg-btn" aria-pressed={!full} onClick={() => change([])}>Overview</button>
      <button className="seg-btn" aria-pressed={full} onClick={() => { change([]); setAllParts(true); }}>Parts ({ws.components.length})</button>
    </div>
    <div className="seg" role="group" aria-label="Colour the map by" data-tour="colour-by">
      <span className="seg-label">Colour</span>
      <button className="seg-btn" aria-pressed={!paint} onClick={() => { setPaint(false); setMark(null); setExpanded(undefined); setPanel(null); }}>Off</button>
      {([["subsystem", "Sub-system"], ["zone", "Zone"]] as const).map(([k, l]) =>
        <button key={k} className="seg-btn" aria-pressed={paint && by === k} onClick={() => colourBy(k)}>{l}</button>)}
    </div>
    <CatLegend ws={ws} by={by} open={panel === "key"} dock={dock} toggle={() => {
      setCard(null); setPaint(true); setPanel(panel === "key" ? null : "key");
    }} mark={mark?.key ?? null} onMark={(key, ids) => { setMark(key === null ? null : { key, ids }); if (key !== null) act("legend-mark"); }} />
    <span className="spacer" />
    {pick ? <strong role="status">Choose a part to attach the source · Esc to cancel</strong> :
      !answer && !full && <small className="map-tip">Open a block for parts · Line counts show wires</small>}
    {groups.loose.length > 0 && <button className="btn btn-sm" onClick={() => inspect(groups.loose, "Unmapped wires")}>
      {groups.loose.length} unmapped <span className={"dot " + (status([], groups.loose).severity || "")} /></button>}
    {!full && <div className="scale-tools" role="group" aria-label="Zoom">
      <button className="btn btn-ghost btn-icon btn-sm" onClick={() => setScale(zoom - 0.1)} aria-label="Zoom out"><Glyph name="minus" /></button>
      <span>{Math.round(zoom * 100)}%</span>
      <button className="btn btn-ghost btn-icon btn-sm" onClick={() => setScale(zoom + 0.1)} aria-label="Zoom in"><Glyph name="plus" /></button>
      <button className="btn btn-ghost btn-icon btn-sm" data-tour="fit" onClick={fitMap} aria-label="Fit to screen" title="Fit to screen"><Glyph name="fit" /></button>
    </div>}
  </>;
  return <div className="main ask">
    <header className="topbar">
      <div className="brand"><button className="btn btn-ghost btn-icon logo-btn" onClick={closeProject} aria-label="Back to the start screen" title="Back to the start screen"><Logo size={20} /></button><h1 className="project" title={ws?.project.root}>{ws ? ws.project.name : <span className="skeleton" style={{ width: 160, height: 14, display: "inline-block" }} />}</h1></div>
      <div className="actions">
        {ws && <button className={`btn${sheet?.changed ? " btn-attn" : ""}`} onClick={refresh} disabled={refreshing || busy} aria-busy={refreshing}
          title={sheet?.changed ? `${sheet.name} was saved again since it was read` : `Read ${sheet?.name ?? "the wire sheet"} again and see what changed`}>
          <Glyph name="refresh" />{refreshing ? "Reading…" : sheet?.changed ? "Sheet changed: refresh" : "Refresh"}</button>}
        <button className="btn" data-tour="import" onClick={() => picker.current?.click()} title="Import your wire sheet (.xlsx or .csv)"><Glyph name="upload" />Import</button>
        <MenuButton label="Export" tour="export" tip="Save the wiring manual, the lists and the drawings as files" items={[
          { label: "Wiring manual", hint: "PDF: every sub-system with its wire tables, and the overview", run: () => exportAs("manual", "Wiring manual") },
          { label: "Review edition", hint: "PDF with cover and open findings, to send for review", run: () => exportAs("review", "Review edition") },
          { label: "Wire sheet", hint: "your sheet written back", run: () => exportAs("wirelist", "Wire sheet") },
          { label: "Wiring checklist", hint: "print for reintegration: each wire under both ends", run: () => exportAs("pinout", "Wiring checklist") },
          { label: "Fault sweep", hint: "what breaks if one part fails", run: () => exportAs("faults", "Fault sweep") }]} />
        <span className="sep" />
        <button className="btn btn-ghost" data-tour="add-source" aria-pressed={pick} onClick={() => {
          clearSel(); setPanel(null); setCard(null); setAllParts(true); setPick(!pick);
        }} title="Add a simulation source"><Glyph name="plus" />Source</button>
        <button className="btn" data-tour="simulate" onClick={() => simulate()} disabled={!ws || simulating} aria-busy={simulating} title="Switch the power on and check every wire, breaker and bus">
          <Glyph name="play" />{simulating ? "Simulating…" : "Simulate"}</button>
        {sim && <SimSummary o={sim.o} stale={sim.stale} open={simOpen} dock={dock} onOpen={o => { setCard(null); setSimOpen(o); }} onGroup={pickGroup} onFlip={flip} onClear={clearSim} />}
        {counts && <button className="btn issue-toggle" aria-expanded={issuesOpen} data-tour={!issuesOpen ? "issues" : undefined}
          onClick={() => { setCard(null); setPanel(issuesOpen ? null : "issues"); }}>
          Issues {counts.all}<span className={counts.error ? "error-count" : ""}>{count(counts.error, "error")}</span>
        </button>}
        <span className="sep" aria-hidden="true" />
        <button className="btn btn-ghost btn-icon" onClick={toggleTheme} aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"} title={theme === "light" ? "Dark theme" : "Light theme"}>
          <Glyph name={theme === "light" ? "moon" : "sun"} /></button>
        <MenuButton label="Help" icon="help" iconOnly tour="help" items={[{ label: "Replay the tour", hint: "five steps on the example aircraft", run: () => { setPanel(null); requestAnimationFrame(startTour); } }]} />
      </div>
    </header>
    {ws && !busy && <Lookup nodes={ws.components.filter(n => !ws.sources.some(s => s.id === n.id))}
      ends={picked.length ? [picked[0], picked.length > 1 ? picked[picked.length - 1] : ""] : ends}
      change={change} enabled={enabled} diagram={() => openDiagram(ids.length === 1 ? "component:" + ids[0] : "selection:" + [...new Set(ids)].join(","))}
      manual={() => exportAs("manual", "All wiring diagrams")} />}
    <div className="body">
      {issuesOpen && <Issues issues={ws?.issues ?? null} loading={busy} sel={selIssue} onPick={pickIssue} onClose={() => setPanel(null)} />}
      <main className="canvas" aria-busy={busy}>
        {ws && !busy && map && net ? answer ?
          <Answer key={JSON.stringify(ends)} {...map} paint={paint} mark={mark?.ids} net={net} ids={ids} found={found} shown={route ? found!.routes.indexOf(route) : 0} choose={setChoice}
            pending={ends[0] && ends[1] && !picked.length ? !reply : net.extra.size > 0 && !ready}
            incomplete={!!ready?.incomplete} manual={!!picked.length} notices={!card && !issuesOpen && !simOpen}
            issue={i => { setCard(null); setPanel("issues"); setSelIssue(i.k); act("issue-click"); }} /> :
          full ? <Diagram colourBy={by} paint={paint} mark={mark?.ids ?? null} ws={ws} focus={focus} selWire={selWire} picked={picked}
            onPick={togglePicked} onCard={openCard} onWire={id => { if (!pick) openWire(id); }}
            onLink={(id, to) => { if (!pick) { setPanel(null); setCard({ type: "link", id, to }); act("card-open"); } }}
            onClear={clearSel} overlay={sim} picking={pick} /> :
          <Overview {...map} by={by} colour={paint} open={map.groups.groups.find(g => g.key === expanded)}
            marked={mark?.ids} inspect={inspect} /> : <DiagramSkeleton />}
      </main>
      <div className="dock" ref={setDock} />
      {card && ws && <CardDialog target={card} ws={ws} stale={!!sim?.stale} assumed={!!sim?.o.assumed} onClose={closeCard} onSwitch={setCard} onSaved={saved} onError={fail} onDiagram={openDiagram} />}
    </div>
    <Wires wires={wiresOpen && subset ? subset.wires : ws?.conductors ?? null}
      legend={wiresOpen ? subset ? <button className="btn btn-ghost btn-sm subset" onClick={() => setSubset(null)} title="Show all wires">{subset.title}<Glyph name="x" /></button>
        : ws && <Legend palette={ws.palette} used={ws.edges.flatMap(e => e.cls)} /> : controls}
      open={wiresOpen} loading={busy} sel={selWire} reveal={reveal} onPick={pickWire} onOpen={openWire}
      onToggle={() => { setCard(null); setSubset(null); setPanel(wiresOpen ? null : "wires"); if (!wiresOpen) act("wires-open"); }} />
    {diagram && <DiagramViewer scope={diagram.scope} sheet={diagram.sheet} onClose={() => setDiagram(null)} onSave={() => exportAs("diagram", "Wiring diagram", diagram.scope)} />}
    {need && <NeedSourceDialog n={need} onClose={() => { setNeed(null); act("simulate-cancel"); }} onAdd={() => addSourceFor(need)} onBatteries={() => { setNeed(null); simulate({ batteries: true }); }} />}
    {srcAt && ws && <SourceDialog at={srcAt} volt={classVoltage(ws, srcAt.id)} onClose={() => setSrcAt(null)} onSaved={sourceAdded} onError={fail} />}
    {asked && ws && <WhereDialog file={asked.name} project={ws.project.name} onClose={() => setAsked(null)} onUpdate={() => update(asked)} onNew={() => importFile(asked, true)} />}
    {changes && ws && <ChangesDialog c={changes} issues={ws.issues} onClose={() => setChanges(null)}
      onWire={(id) => { const w = ws.conductors.find((x) => x.id === id); setChanges(null); if (w) { setSubset(null); setPanel("wires"); showWire(w); setReveal({ id: w.id, n: Date.now() }); } }}
      onIssue={(k) => { const i = ws.issues[k]; setChanges(null); if (i) { setPanel("issues"); focusOn(i.objects); setSelIssue(i.k); } }} />}
    {filePicker}{overlays}
  </div>;
}

/** Whether a and b are wired to each other (either one's peers name the other). */
function wired(a: string, b: string, comps: Node[]): boolean {
  const pa = comps.find((c) => c.id === a)?.peers ?? [], pb = comps.find((c) => c.id === b)?.peers ?? [];
  return pa.includes(b) || pb.includes(a);
}

/** The picks still joined to the first one through other picks, in click order (removing a link of a chain drops what hung on it, D127). */
function chained(ids: string[], comps: Node[]): string[] {
  if (!ids.length) return ids;
  const keep = new Set([ids[0]]);
  for (let grown = true; grown;) { grown = false; for (const x of ids) if (!keep.has(x) && [...keep].some((k) => wired(k, x, comps))) { keep.add(x); grown = true; } }
  return ids.filter((x) => keep.has(x));
}

function Start({ session, onExample, onRecent, onRemove, onPick }: { session: Session; onExample: () => void; onRecent: (p: string) => void; onRemove: (p: string) => void; onPick: () => void }) {
  return <div className="start">
    <div className="start-grid">
    <div className="start-brand">
      <Motif />
      <h1><Logo size={26} />schemagen</h1>
    </div>
    <div className="start-col">
      <button className="btn btn-primary btn-lg" onClick={onExample}>Open the example project</button>
      <div className="or" aria-hidden="true"><span>or</span></div>
      <div className="dropzone" onClick={onPick} role="button" tabIndex={0} aria-label="Import your wire sheet (.xlsx or .csv)"
           onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPick(); } }}>
        <Glyph name="upload" size={20} />
        <strong>Import your wire sheet</strong>
        <span>Drop an .xlsx or .csv file here, or <u>choose a file</u></span>
      </div>
      {session.recent.length > 0 && <section className="recent" aria-labelledby="recent-h">
        <h2 id="recent-h">Recent</h2>
        <ul>{session.recent.map((r) => <li key={r.path}><button className="r-open" onClick={() => onRecent(r.path)} title={r.path}>
          <Glyph name="file" /><span className="r-name">{r.name}</span><span className="r-date">{ago(r.opened)}</span>
        </button><button className="btn btn-ghost btn-icon btn-sm r-remove" onClick={() => onRemove(r.path)} aria-label={`Remove ${r.name} from the list`} title="Remove from the list"><Glyph name="x" size={14} /></button></li>)}</ul>
      </section>}
    </div>
    </div>
  </div>;
}

/** The start screen's picture, in the app's own symbols: wires joining at a splice, a breaker, and the loads they feed. */
function Motif() {
  return <svg className="motif" viewBox="0 0 440 96" role="presentation" aria-hidden="true" focusable="false">
    <g className="m-wire"><path d="M8 16H84Q96 16 96 28V36Q96 48 108 48" /><path d="M8 80H84Q96 80 96 68V60Q96 48 108 48" /><path d="M8 48H108" /></g>
    <path className="m-main" d="M112 48H196M240 48H300" />
    <g className="m-wire"><path d="M300 48H332Q344 48 344 36V28Q344 16 356 16H426" /><path d="M300 48H332Q344 48 344 60V68Q344 80 356 80H426" /><path d="M300 48H426" /></g>
    <path className="m-main" d="M300 48H340" />
    <circle className="m-splice" cx="110" cy="48" r="5" />
    <circle className="m-term" cx="199" cy="48" r="3.5" /><circle className="m-term" cx="237" cy="48" r="3.5" /><path className="m-blade" d="M201 46L230 31" />
    <circle className="m-splice" cx="300" cy="48" r="5" />
    {[16, 48, 80].map((y) => <g key={y}><circle className="m-term" cx="430" cy={y} r="3.5" /><circle className="m-term" cx="4" cy={y} r="3.5" /></g>)}
  </svg>;
}

function ImportBar({ name, p }: { name: string; p: number }) {
  const done = p >= 1;
  return <div className="importbar anim-pop" role="status" aria-label={`Importing ${name}`}>
    <span className="ib-text">{done ? "Reading" : "Uploading"} <strong>{name}</strong></span>
    <span className={`bar${done ? " indeterminate" : ""}`}><span style={{ width: done ? undefined : `${Math.round(p * 100)}%` }} /></span>
  </div>;
}

function DiagramSkeleton() {
  return <div className="diagram-skel" aria-hidden="true">{[3, 4, 3, 2, 5].map((n, c) =>
    <div key={c} className="skel-col">{Array.from({ length: n }, (_, i) => <div key={i} className="skeleton skel-card" />)}</div>)}</div>;
}

function ago(iso: string) {
  const d = new Date(iso), days = Math.round((Date.now() - d.getTime()) / 864e5);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? `${days} days ago` : d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
