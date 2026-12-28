// An in-memory server for development and the e2e tests (`?mock=1`), per docs/api.md. Fictional aircraft-like system.
//   ?mock=1             start screen          &open=1     start with the example open
//   &wires=1000         a bigger example      &fail=open  /api/open fails once (retry flow)
import { useMock } from "../api";
import aircraft from "./aircraft.json";
import type { Edge, Issue, NeedSource, Node, Overlay, Session, SimSwitch, Wire, Workspace } from "../types";

const PALETTE: Record<string, string> = { "14 V": "#ff0000", "GND": "#000000", "CAN_H": "#00ff00", "CAN_L": "#00ff00",
  "HV": "#ff8000", "signal": "#0066ff", "5 V": "#8000ff" };
const VOLT: Record<string, string> = { "14 V": "14 V", "GND": "0 V", "CAN_H": "CAN", "CAN_L": "CAN", "HV": "400 V", "signal": "signal", "5 V": "5 V" };

function rng(seed: number) { return () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296); }

// [id, name, kind, zone, bus, current A, via harness connector, on CAN]
type Load = [string, string, string, string, string, number, string, boolean];
const LOADS: Load[] = [
  ["PFD", "Primary flight display", "avionics", "Avionics", "AVB", 2.5, "", true],
  ["MFD", "Multi-function display", "avionics", "Avionics", "AVB", 2.5, "", true],
  ["GPS", "GPS receiver", "avionics", "Avionics", "AVB", 0.8, "", false],
  ["COM1", "COM 1 radio", "avionics", "Avionics", "AVB", 1.5, "", false],
  ["COM2", "COM 2 radio", "avionics", "Avionics", "AVB", 1.5, "", false],
  ["XPDR", "Transponder", "avionics", "Avionics", "AVB", 1, "", false],
  ["ADAHRS", "Air data and attitude unit", "sensor", "Avionics", "AVB", 0.6, "", true],
  ["AUD", "Audio panel", "avionics", "Avionics", "AVB", 0.5, "", false],
  ["AP", "Autopilot pitch servo", "motor", "Avionics", "AVB", 3, "X-TAIL", true],
  ["NAVL", "Navigation light left", "light", "Lighting", "MAIN", 1.2, "X-WING", false],
  ["NAVR", "Navigation light right", "light", "Lighting", "MAIN", 1.2, "X-WING", false],
  ["STRL", "Strobe left", "light", "Lighting", "MAIN", 1.8, "X-WING", false],
  ["STRR", "Strobe right", "light", "Lighting", "MAIN", 1.8, "X-WING", false],
  ["LDG", "Landing light", "light", "Lighting", "MAIN", 4, "X-WING", false],
  ["TAXI", "Taxi light", "light", "Lighting", "MAIN", 3, "X-WING", false],
  ["CABL", "Cabin light", "light", "Lighting", "ESS", 0.6, "", false],
  ["MC", "Motor controller", "motor", "Propulsion", "", 0, "", true],
  ["BMS", "Battery management system", "can", "Propulsion", "ESS", 0.4, "", true],
  ["PUMP", "Coolant pump", "motor", "Propulsion", "ESS", 5, "", false],
  ["FAN", "Radiator fan", "motor", "Propulsion", "ESS", 6, "", false],
  ["THR", "Throttle position sensor", "sensor", "Propulsion", "ESS", 0.1, "", true],
  ["PITOT", "Pitot heater", "device", "Systems", "MAIN", 7, "X-WING", false],
  ["FLAP", "Flap actuator", "motor", "Systems", "MAIN", 8, "X-WING", false],
  ["TRIM", "Elevator trim actuator", "motor", "Systems", "ESS", 2, "X-TAIL", false],
  ["STALL", "Stall warning sensor", "sensor", "Systems", "ESS", 0.2, "X-WING", false],
  ["CFAN", "Cabin fan", "motor", "Systems", "MAIN", 2, "", false],
  ["USB", "USB charging port", "device", "Systems", "MAIN", 3, "", false],
  ["CANOPY", "Canopy closed switch", "switch", "Systems", "ESS", 0.05, "", false],
];

/** A whole Workspace of about `target` wires. */
export function build(target: number, name: string, extraIssues: Issue[] = []): Workspace {
  const r = rng(7);
  const comps = new Map<string, Node>();
  const zone = new Map<string, string>();
  const wires: Wire[] = [];
  const add = (id: string, nm: string, kind: string, rank: number, z: string) => {
    comps.set(id, { id, name: nm, kind, zone: z, subsystem: z, sub: "", pins: 0, rank, sev: "" }); zone.set(id, z);
  };
  const gauge = (a: number) => (a > 20 ? "8 AWG" : a > 7 ? "16 AWG" : a > 3 ? "18 AWG" : a > 1 ? "20 AWG" : "22 AWG");
  const wire = (a: string, b: string, cls: string, current: number | null, harness = "") => {
    const n = wires.length + 1, id = `W${String(n).padStart(4, "0")}`;
    const ca = comps.get(a)!, cb = comps.get(b)!;
    ca.pins++; cb.pins++;
    wires.push({ id, label: `L${String(n).padStart(3, "0")}`, name: `${cb.name} ${cls === "GND" ? "return" : cls.startsWith("CAN") ? cls.replace("_", " ") : "supply"}`,
      from: `${ca.name} J1 ${ca.pins}`, to: `${cb.name} J1 ${cb.pins}`, a, b, gauge: cls.startsWith("CAN") ? "24 AWG" : gauge(current ?? 1),
      voltage: VOLT[cls] ?? "", current, cls, hex: PALETTE[cls] ?? "#999999", length: Math.round(r() * 60 + 5) / 10, harness,
      protection: "", status: "", notes: "", sev: "" });
  };
  add("BAT", "Main battery 14 V", "battery", 0, "Power"); add("BAT2", "Standby battery 14 V", "battery", 0, "Power");
  add("HVB", "HV battery pack 400 V", "battery", 0, "Propulsion"); add("DCDC", "DC/DC converter 400 V to 14 V", "dcdc", 0, "Power");
  add("CB-MAIN", "Main breaker 60 A", "breaker", 1, "Power"); add("CB-STBY", "Standby breaker 20 A", "breaker", 1, "Power");
  add("CB-ESS", "Essential feed breaker 30 A", "breaker", 1, "Power"); add("CB-AV", "Avionics master breaker 15 A", "breaker", 1, "Power");
  add("F-HV", "HV main fuse 250 A", "fuse", 1, "Propulsion");
  add("MAIN", "Main bus 14 V", "bus", 2, "Power"); add("ESS", "Essential bus 14 V", "bus", 2, "Power");
  add("AVB", "Avionics bus 14 V", "bus", 2, "Power"); add("GNDB", "Ground bus", "ground", 2, "Power");
  add("X-WING", "Wing harness connector", "harness", 3, "Airframe"); add("X-TAIL", "Tail harness connector", "harness", 3, "Airframe");
  wire("BAT", "CB-MAIN", "14 V", 45); wire("CB-MAIN", "MAIN", "14 V", 45); wire("BAT", "GNDB", "GND", 45);
  wire("BAT2", "CB-STBY", "14 V", 15); wire("CB-STBY", "ESS", "14 V", 15); wire("BAT2", "GNDB", "GND", 15);
  wire("DCDC", "CB-ESS", "14 V", 25); wire("CB-ESS", "ESS", "14 V", 25); wire("DCDC", "GNDB", "GND", 25);
  add("SW-AV", "Avionics switch", "switch", 1, "Power");
  wire("CB-AV", "MAIN", "14 V", 12); wire("CB-AV", "SW-AV", "14 V", 12); wire("SW-AV", "AVB", "14 V", 12);
  wire("HVB", "DCDC", "HV", 3); wire("HVB", "DCDC", "GND", 3); wire("HVB", "F-HV", "HV", 200);

  const can: string[] = [];
  const place = (l: Load, sfx: string, zn: string, conn: string) => {
    const [id0, nm, kind, , bus, amps, , onCan] = l, id = id0 + sfx;
    add(id, nm + (sfx ? ` ${sfx.slice(1)}` : ""), kind, 4, zn);
    if (id0 === "MC") {
      wire("F-HV", id, "HV", 200); wire("HVB", id, "GND", 200);
      add("MOT" + sfx, "Propulsion motor", "motor", 4, zn);
      for (let p = 0; p < 3; p++) wire(id, "MOT" + sfx, "HV", 180);  // three phases
    } else if (conn) {
      wire(bus, conn, "14 V", amps, conn); wire(conn, id, "14 V", amps, conn); wire("GNDB", id, "GND", amps);
    } else { wire(bus, id, "14 V", amps); wire("GNDB", id, "GND", amps); }
    if (kind === "sensor" || kind === "switch") wire(id, "PFD", "signal", 0.01);
    if (onCan) can.push(id);
  };
  for (const l of LOADS) place(l, "", l[3], l[6]);
  for (let i = 1; wires.length < target - 2 * can.length; i++) {  // more cabin zones, each behind its own harness connector
    const x = `X-CAB${i}`, z = `Cabin section ${i}`;
    add(x, `Cabin harness connector ${i}`, "harness", 3, "Airframe");
    for (const l of LOADS.filter((l) => l[3] !== "Propulsion" && l[0] !== "PFD").slice(0, 12)) {
      if (wires.length >= target - 2 * can.length) break;
      place([l[0], l[1], l[2], z, l[4] || "MAIN", l[5], x, false], `-${i}`, z, x);
    }
  }
  for (let i = 0; i + 1 < can.length; i++) { wire(can[i], can[i + 1], "CAN_H", null); wire(can[i], can[i + 1], "CAN_L", null); }

  // findings (fictional); severity shows on the cards and wires they name
  const issues: Issue[] = [...extraIssues];
  const I = (severity: Issue["severity"], rule: string, title: string, message: string, objects: string[]) =>
    issues.push({ k: issues.length + 1, rule, severity, title, message, fix: "", objects });
  const w = (i: number) => wires[Math.min(i, wires.length - 1)];
  I("error", "gauge-vs-breaker", "Wire for the landing light is too thin for its breaker",
    `${w(40).label} is ${w(40).gauge}, but the feed is protected at 15 A (max 7.5 A for this gauge).`, [`conductor:${w(40).id}`, "component:LDG"]);
  I("error", "unpowered-bus", "Avionics bus has no source when the main breaker is open",
    "Every load on the avionics bus depends on CB-MAIN; consider a standby feed.", ["component:AVB"]);
  I("error", "can-termination", "CAN bus has only one termination", "The chain PFD … THR is terminated at PFD only; add a terminator at the far end.", ["component:THR", "component:PFD"]);
  I("warning", "missing-ground", "Pitot heater return shares a pin with the stall warning sensor", "Two returns on one pin make a fault hard to find.", ["component:PITOT", "component:STALL"]);
  I("warning", "direction", "Wire written from the load to the bus", `${w(12).label} runs ${w(12).to} → ${w(12).from}; the sheet usually writes source first.`, [`conductor:${w(12).id}`]);
  I("warning", "oversized", "Radiator fan wire is far heavier than needed", "16 AWG carries 6 A here; 20 AWG would do.", ["component:FAN"]);
  I("warning", "no-current", "No current given for the coolant pump", "The simulation assumes 5 A from the part name.", ["component:PUMP"]);
  I("info", "spare-pins", "Wing harness connector has 6 spare pins", "Spares are shown on the harness drawing.", ["component:X-WING"]);
  I("info", "no-length", "11 wires have no length", "Voltage drop is estimated with 2 m for these.", [`conductor:${w(70).id}`]);
  const rankSev = { error: 3, warning: 2, info: 1, "": 0 };
  const bump = (o: { sev: Node["sev"] }, s: Issue["severity"]) => { if (rankSev[s] > rankSev[o.sev]) o.sev = s; };
  const wById = new Map(wires.map((x) => [x.id, x]));
  for (const i of issues) for (const o of i.objects) {
    const [t, id] = [o.slice(0, o.indexOf(":")), o.slice(o.indexOf(":") + 1)];
    if (t === "component" && comps.has(id)) bump(comps.get(id)!, i.severity);
    if (t === "conductor" && wById.has(id)) { const x = wById.get(id)!; bump(x, i.severity); bump(comps.get(x.a)!, i.severity); }
  }

  // bundle per component pair, a -> b in power order
  const groups = new Map<string, Wire[]>();
  for (const x of wires) {
    const [a, b] = comps.get(x.a)!.rank <= comps.get(x.b)!.rank ? [x.a, x.b] : [x.b, x.a];
    const k = `${a}~${b}`; const g = groups.get(k); if (g) g.push(x); else groups.set(k, [x]);
  }
  const edges: Edge[] = [...groups].map(([k, g]) => {
    const [a, b] = k.split("~"), cls = [...new Set(g.map((x) => x.cls))];
    return { id: k, a, b, wires: g.map((x) => x.id), cls, label: g.length > 1 ? `${g.length} wires` : g[0].label };
  });
  for (const e of edges) { const a = comps.get(e.a)!, b = comps.get(e.b)!; a.peers = [...(a.peers ?? []), e.b]; b.peers = [...(b.peers ?? []), e.a]; }  // what shift-click may add
  const zones = [...new Set(zone.values())].map((z) => ({ id: z.toLowerCase().replace(/\s+/g, "-"), name: z, members: [...zone].filter(([, v]) => v === z).map(([k]) => k) }));
  return { project: { name, root: `C:\\Users\\you\\AppData\\Local\\schemagen\\projects\\${name}`, version: "1.0.0", warnings: [] },
    components: [...comps.values()], edges, conductors: wires, issues, zones, positions: {}, sources: [], palette: PALETTE,
    categories: { systems: [], zones: zones.map((z) => ({ id: z.name, name: z.name })) }, view: { colour: "subsystem", hint: false } };
}

/** A plausible overlay for `ws`, after the server's pre-flight (sim/preflight.py): a project without part data (an imported sheet) has no
 *  usable source until the user adds one or takes the batteries in the sheet (results assumed). Buses reachable from a source through
 *  closed switches are powered; every error issue is a red group; what no source reaches is grey ("off"), grouped by why. */
function simulate(ws: Workspace, parts: boolean, opt: { batteries?: boolean; set?: Record<string, string> }): Overlay | { need_source: NeedSource } {
  const name = (id: string) => ws.components.find((c) => c.id === id)?.name ?? id;
  const bats = ws.components.filter((n) => n.kind === "battery" && !/HV/.test(n.id));
  if (!parts && !opt.batteries && !ws.sources.length) return { need_source: { title: "Nothing can power this system yet",
    reason: `${bats.map((b) => b.name).join(" and ")} have no part data, so their voltage would only be assumed from the sheet.`,
    batteries: bats.map((b) => b.name), suggest: [...bats.map((b) => b.id), ...ws.components.filter((n) => n.kind === "bus" && !/ground/i.test(n.name)).map((n) => n.id)] } };
  const open = new Set(Object.entries(opt.set ?? {}).filter(([, v]) => v === "off").map(([k]) => k));
  const harness = new Set(ws.components.filter((n) => n.kind === "harness").map((n) => n.id)), bus = new Set(ws.components.filter((n) => n.kind === "bus").map((n) => n.id));
  const reach = (blocked: Set<string>) => {   // a harness connector passes each feed through, never one bus to another
    const live = new Set<string>([...bats.map((n) => n.id), ...ws.sources.map((x) => x.attach)]);
    for (let moved = true; moved;) { moved = false; for (const e of ws.edges) if (e.cls.some((c) => !/^(GND|CAN|SIG)/i.test(c)) || !e.wires.length)
      for (const [x, y] of [[e.a, e.b], [e.b, e.a]]) if (live.has(x) && !blocked.has(x) && !live.has(y) && !(harness.has(x) && bus.has(y))) { live.add(y); moved = true; } }
    return live;
  };
  const all = reach(new Set()), live = reach(open);
  const buses = ws.components.filter((n) => n.kind === "bus" && !/ground/i.test(n.name)).map((n) => ({ id: n.id, voltage_V: live.has(n.id) ? 13.4 : 0, nominal_V: 14, powered: live.has(n.id) }));
  const rating = (n: Node) => Number(/(\d+(?:\.\d+)?) A/.exec(n.name)?.[1]) || null;
  const breakers = ws.components.filter((n) => n.kind === "breaker").map((n) => {
    const i = Math.max(0, ...ws.conductors.filter((w) => w.a === n.id || w.b === n.id).map((w) => w.current ?? 0)), r = rating(n);
    return { id: n.id, current_A: i, rating_A: r, loading: r ? i / r : null, trips: false };
  }).filter((b) => b.loading !== null);
  const items: Overlay["items"] = {}, groups: Overlay["summary"]["groups"] = [];
  for (const i of ws.issues.filter((x) => x.severity === "error" && x.objects.length)) {
    groups.push({ title: i.title, objects: i.objects, status: "error" });
    for (const o of i.objects) items[o] = { status: "error", reason: i.title };
  }
  const offg = new Map<string, string[]>();
  for (const n of ws.components) {
    if (live.has(n.id) || ["battery", "dcdc", "breaker", "fuse", "harness", "ground", "switch", "splice"].includes(n.kind) || /ground/i.test(n.name) || items[`component:${n.id}`]) continue;
    const why = all.has(n.id) ? `the ${[...open].map(name).join(" and the ")} ${open.size === 1 ? "is" : "are"} open`
      : buses.some((b) => b.id === n.id) ? `${n.name} has no power source` : "no usable source is wired to them";
    offg.set(why, [...(offg.get(why) ?? []), `component:${n.id}`]);
    items[`component:${n.id}`] = { status: "off", reason: `${n.name} has no supply: ${why}` };
  }
  let off = 0;
  for (const [why, objs] of offg) { off += objs.length; groups.push({ title: `${objs.length} part${objs.length === 1 ? "" : "s"} unpowered: ${why}`, objects: objs, status: "off" }); }
  const assumed = !parts && !!opt.batteries;
  const sources = [...bats.map((b) => ({ id: b.id, name: b.name, volts: 14, assumed })), ...ws.sources.map((x) => ({ id: x.id, name: x.name, volts: x.nominal_V, assumed: false }))];
  const n = groups.filter((g) => g.status !== "off").length, dead = buses.filter((b) => !b.powered).length;
  const switches = ws.components.filter((c) => c.kind === "switch").map((c) => ({ id: c.id, name: c.name, closed: !open.has(c.id), why: (opt.set?.[c.id] ? "set" : parts ? "part data" : "assumed") as SimSwitch["why"] }));
  return { ok: n === 0, summary: { problems: n, trips: 0, unpowered: dead, off,
    text: `${sources.length} source${sources.length === 1 ? "" : "s"} used (${sources.map((x) => x.name).join(", ")})${assumed ? ", voltage assumed from the sheet" : ""}. ${n} problem${n === 1 ? "" : "s"}, 0 trips${off ? `, ${off} parts unpowered` : ""}.`, groups },
    buses, breakers, items, assumptions: ["Loads without part data draw their sheet current."], sources, assumed, switches };
}

/** Route the app's calls to the in-memory server. */
export function install(q: URLSearchParams) {
  const big = Number(q.get("wires")) || 120;
  const views = new Map<string, Workspace["view"]>();   // per project, as the server keeps them in the user's settings
  const example = () => { const w = q.has("wires") ? build(big, "Kestrel E2") : structuredClone(aircraft) as Workspace; w.view = views.get(w.project.name) ?? { ...w.view, hint: !q.has("first") }; return w; };
  let ws: Workspace | null = q.has("open") ? example() : null;
  let refreshed = false;
  let failOpen = q.get("fail") === "open";
  let overlay: Overlay | null = null, parts = true;   // parts: the project has part data (the example); an imported sheet has none
  const first = q.has("first");   // ?first=1: a first open (the first-open line, the shift-click tip); otherwise both were seen
  const session: Session = { project: ws?.project ?? null, tour_done: true, theme: "light", shift_hint: !first, recent: [
    { name: "Kestrel E2", path: "examples/aircraft", opened: "2026-11-06T09:12:00" },
    { name: "Glider avionics retrofit", path: "C:\\Users\\you\\Documents\\wiring\\glider-avionics", opened: "2026-10-28T16:40:00" }] };
  const ok = (json: unknown, ms = 120) => new Promise<{ status: number; json: unknown }>((res) => setTimeout(() => res({ status: 200, json }), ms));
  const err = (status: number, code: string, message: string, retry = false) => ok({ error: { code, message, retry } }).then((r) => ({ ...r, status }));
  useMock(async (method, path, body) => {
    if (path === "/api/health") return ok({ ready: true, version: "1.0.0", graphviz: { found: true, version: "", message: "" }, error: "" }, 10);
    if (path === "/api/session") return ok({ ...session, project: ws?.project ?? null });
    if (path === "/api/close") { ws = null; overlay = null; return ok({ ok: true }, 20); }
    if (path === "/api/recent/remove") { session.recent = session.recent.filter((r) => r.path !== (body as { path: string }).path); return ok({ ok: true }, 20); }
    if (path === "/api/settings") { Object.assign(session, body); return ok({ ok: true }, 20); }
    if (path === "/api/open") {
      if (failOpen) { failOpen = false; return err(503, "internal", "The project could not be opened just now. Please try again.", true); }
      ws = example(); overlay = null; parts = true; return ok(ws, 350);
    }
    if (path === "/api/import") {
      const f = body as File;
      if (!/\.(xlsx|csv)$/i.test(f.name)) return err(400, "import-failed", "Only .xlsx and .csv wire sheets can be imported.");
      const rows = /\.csv$/i.test(f.name) ? (await f.text()).split(/\r?\n/).filter((l) => l.trim()).length - 1 : Math.round(f.size / 80);
      if (rows < 1) return err(400, "import-failed", "This file has no wires. Check that it is a wire sheet with one wire per row.");
      parts = false;
      ws = build(Math.max(20, rows), f.name.replace(/\.[^.]+$/, ""), [{ k: 0, rule: "readable-cell", severity: "warning",
        title: "Row 14: the pin cell could not be read", message: "“pin 3/4?” is not a pin; the wire is kept without a pin.", fix: "", objects: [] }]);
      ws.view.hint = !first;
      return ok(ws, 200 + rows * 0.5);
    }
    if (path === "/api/sheet") return ok({ name: "wires.xlsx", changed: q.has("changed") && !refreshed, missing: false, read: "2026-11-06T09:12:00" }, 10);
    if ((path === "/api/refresh" || path === "/api/update") && ws) {   // ?changed=1: the sheet on disk is newer (one wire changed, one added, one removed)
      if (path === "/api/refresh" && (!q.has("changed") || refreshed)) return ok({ workspace: ws, changes: null }, 100);
      refreshed = true;
      const [a, b, c] = ws.conductors, line = (w: Wire) => ({ id: w.id, label: w.label, name: w.name, from: w.from, to: w.to });
      return ok({ workspace: ws, changes: { added: [line(b)], removed: [line(c)], changed: [{ ...line(a), fields: [{ field: "Gauge", old: a.gauge, new: "18" }] }], parts: { added: [], removed: [] },
        issues: { new: ws.issues.length ? [0] : [], fixed: 1 } } }, 200);
    }
    if (path.startsWith("/api/routes") && ws) {   // the shortest ways over the map's lines, ground left out (the real server follows the terminals)
      const u = new URLSearchParams(path.split("?")[1]), a = u.get("a")!, b = u.get("b")!, all = ws, by = new Map(ws.conductors.map((w) => [w.id, w]));
      const on = (x: string, ground: boolean) => all.edges.flatMap((e) => (e.a === x || e.b === x) && e.wires.length && (ground || e.cls.some((c) => !/^GND/i.test(c))) ? [{ to: e.a === x ? e.b : e.a, wires: e.wires }] : []);
      const find = (ground: boolean) => {
        const found: string[][] = []; let level = [[a]];
        while (level.length && !found.length) { const next: string[][] = [], seen = new Set<string>(); for (const p of level) for (const s of on(p[p.length - 1], ground)) { if (p.includes(s.to)) continue; if (s.to === b) found.push([...p, b]); else if (!seen.has(s.to)) { seen.add(s.to); next.push([...p, s.to]); } } level = level[0].length > 12 ? [] : next; }
        return found.slice(0, 8);
      };
      const pin = (w: Wire, x: string) => (w.a === x ? w.from : w.to).split(" ").pop()!;
      const routes = find(false).map((parts) => ({ parts, unsure: [], hops: parts.slice(1).map((y, i) => ({ a: parts[i], b: y, via: [],
        wires: on(parts[i], true).find((s) => s.to === y)!.wires.map((id) => ({ id, from: pin(by.get(id)!, parts[i]), to: pin(by.get(id)!, y) })) })) }));
      return ok({ a, b, routes, more: false, other: false, equipment: false, coils: [], ground: !routes.length && find(true).length > 0 });
    }
    if (path === "/api/workspace") return ws ? ok(ws) : err(409, "no-project", "No project is open.");
    if (path === "/api/view") { if (!ws) return err(409, "no-project", "No project is open."); ws.view = { ...ws.view, ...(body as object) }; views.set(ws.project.name, ws.view); return ok(ws.view, 20); }
    if (path === "/api/positions") { if (ws) Object.assign(ws.positions, (body as { positions: object }).positions); return ok({ ok: true }, 20); }
    const chap = /^\/api\/chapter\/(.+)$/.exec(path);
    if (chap && ws) {   // the manual's chapter: the component's sub-system, sheet 2 for a breaker (so the viewer's start sheet shows)
      const n = ws.components.find((x) => x.id === decodeURIComponent(chap[1]));
      if (!n?.sub) return err(404, "not-found", "No chapter of the wiring manual draws it.");
      return ok({ scope: `subsystem:${n.sub}`, title: `Sub-system ${n.sub}`, sheet: n.kind === "breaker" ? 2 : 1, sheets: 2 }, 60);
    }
    if (path === "/api/simulate") { if (!ws) return err(409, "no-project", "No project is open."); const o = simulate(ws, parts, body as object ?? {}); overlay = "need_source" in o ? null : o; return ok(o, 600); }
    const dg = /^\/api\/diagram\?scope=(.+)$/.exec(path);
    if (dg && ws) {   // two small A3 sheets, one per page, whatever the scope
      const scope = decodeURIComponent(dg[1]), id = scope.slice(scope.indexOf(":") + 1).split(/[~,]/)[0];
      if (!(scope.startsWith("subsystem:") ? ws.components.some((n) => n.sub === id) : ws.components.some((n) => n.id === id))) return err(400, "bad-request", `Unknown component '${id}'.`);
      const sheet = (n: number) => `<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297"><rect width="420" height="297" fill="#fff"/>` +
        `<rect x="10" y="10" width="400" height="277" fill="none" stroke="#000" stroke-width="0.5"/><rect x="150" y="100" width="40" height="30" fill="none" stroke="#000" stroke-width="0.5"/>` +
        `<text x="170" y="117" font-size="4" text-anchor="middle">${id}</text><polyline points="190,115 260,115" fill="none" stroke="#000" stroke-width="0.35"/>` +
        `<text x="20" y="280" font-size="3.5">Sheet ${n} of 2</text></svg>`;
      return ok({ title: scope.startsWith("selection") ? "Selection" : id, scope, sheets: [sheet(1), sheet(2)] }, 200);
    }
    const dr = /^\/api\/drawing\/(.+)$/.exec(path);
    if (dr && ws) {   // one run per wire end on the component (the real server also walks through connector pins and splices)
      const id = decodeURIComponent(dr[1]), to = q.get("to") ?? "", n = ws.components.find((x) => x.id === id);
      if (!n) return err(404, "not-found", `There is no component ${id}.`);
      const sev = { error: "error", warning: "warning" } as Record<string, string>;
      const rows = ws.conductors.filter((w) => (w.a === id || w.b === id) && (!to || w.a === to || w.b === to)).map((w, i) => {
        const o = w.a === id ? w.b : w.a;
        return { pin: q.has("nopins") ? "" : String(i + 1), pin_name: q.has("nopins") || i % 3 ? "" : w.cls === "GND" ? "Return" : "Supply", left: [], right: [{ wire: w.id, label: w.label, name: w.name, gauge: w.gauge, colour: w.cls, hex: w.hex,
          sev: sev[w.sev] ?? "", reason: overlay?.items[`conductor:${w.id}`]?.reason ?? "", at: w.a === id ? w.to : w.from, comp: o, role: "device" }] };
      });
      const t = ws.components.find((x) => x.id === to);
      return ok({ id, name: n.name, kind: n.kind, to: t ? { id: t.id, name: t.name } : null, project: ws.project.name, sides: [], groups: rows.length ? [{ name: "J1", rows }] : [], wires: rows.length, cut: 0 }, 200);
    }
    const card = /^\/api\/card\/(component|wire)\/(.+)$/.exec(path);
    if (card && ws) {
      const id = decodeURIComponent(card[2]);
      if (card[1] === "wire") {
        const w = ws.conductors.find((x) => x.id === id);
        if (!w) return err(404, "not-found", `There is no wire ${id}.`);
        const sim = overlay?.items[`conductor:${id}`];
        return ok({ id, label: w.label, name: w.name, from: w.from, to: w.to, gauge: w.gauge, voltage: w.voltage, current: w.current, length: w.length, colour: w.cls, hex: w.hex,
          harness: w.harness, protection: w.protection, status: w.status, notes: w.notes, issues: ws.issues.filter((i) => i.objects.includes(`conductor:${id}`)), ...(sim ? { sim } : {}) }, 200);
      }
      const n = ws.components.find((x) => x.id === id);
      if (!n) return err(404, "not-found", `There is no component ${id}.`);
      const pins = ws.conductors.filter((w) => w.a === id || w.b === id).map((w, i) => ({ pin: q.has("nopins") ? "" : String(i + 1), pin_name: q.has("nopins") || i % 3 ? "" : w.cls === "GND" ? "Return" : "Supply", wire: w.id, wire_label: w.label,
        wire_name: w.name, name: w.name, gauge: w.gauge, other: w.a === id ? w.to : w.from }));
      const sim = overlay?.items[`component:${id}`];
      return ok({ id, name: n.name, kind: n.kind, location: n.zone, rating_A: /(\d+(?:\.\d+)?) A/.exec(n.name) && /breaker|fuse/.test(n.kind) ? Number(/(\d+(?:\.\d+)?) A/.exec(n.name)![1]) : null,
        connectors: pins.length > 12 ? [{ id: "Firewall side", pins: pins.slice(0, Math.ceil(pins.length / 2)) }, { id: "Cabin side", pins: pins.slice(Math.ceil(pins.length / 2)) }] : pins.length ? [{ id: "J1", pins }] : [], issues: ws.issues.filter((i) => i.objects.some((o) => o === `component:${id}` || o === `protective:${id}` || o.startsWith(`pin:${id}/`))), ...(sim ? { sim } : {}) }, 200);
    }
    if (path === "/api/sources" && method === "POST" && ws) {
      const b = body as { attach: string; type: string; nominal_V: number; r_int_ohm?: number; i_limit_A?: number; capacity_Ah?: number; name?: string };
      const id = `SRC-${ws.sources.length + 1}`, nm = b.name || `${{ battery: "Battery", dcdc: "DC/DC", bench: "Bench supply" }[b.type] ?? "Source"} ${b.nominal_V} V`;
      ws.sources.push({ id, name: nm, attach: b.attach, type: b.type, nominal_V: b.nominal_V, r_int_ohm: b.r_int_ohm ?? (b.type === "battery" ? 0.01 : null), i_limit_A: b.i_limit_A ?? null, capacity_Ah: b.capacity_Ah ?? null });
      ws.components.push({ id, name: nm, kind: b.type, zone: "", subsystem: "", sub: "", pins: 0, rank: 0, sev: "" });
      ws.edges.push({ id: `${id}~${b.attach}`, a: id, b: b.attach, wires: [], cls: [], label: `${b.nominal_V} V` });
      return ok(structuredClone(ws), 150);
    }
    const rm = /^\/api\/sources\/(.+)$/.exec(path);
    if (rm && method === "DELETE" && ws) {
      const id = decodeURIComponent(rm[1]);
      ws.sources = ws.sources.filter((x) => x.id !== id); ws.components = ws.components.filter((x) => x.id !== id); ws.edges = ws.edges.filter((x) => x.a !== id);
      return ok(structuredClone(ws), 150);
    }
    if (path === "/api/export") return ok({ job: "mock", state: "done", n: 1, N: 1, current: "", failed: [], check: ["manual", "review", "diagram", "drawings", "overview"].includes((body as { kind: string }).kind) ? { ok: true, text: "Checked: the drawings match your sheet.", problems: [], hard_to_read: 0 } : null, folder: `${ws?.project.root}\\out`, files: { manual: ["wiring-manual.pdf"], review: ["wiring-manual-review.pdf"], diagram: ["drawings/component-X-WING.pdf"], drawings: ["wiring-diagrams.pdf", "drawings/component-X-WING.pdf", "drawings/component-X-TAIL.pdf"] }[(body as { kind: string }).kind] ?? ["checklist.html", "checklist.xlsx"] }, 400);
    if (path === "/api/reveal") return ok({ ok: true });
    return err(404, "not-found", `Nothing at ${method} ${path}.`);
  }, q.has("slow") ? 500 : 40);
}
