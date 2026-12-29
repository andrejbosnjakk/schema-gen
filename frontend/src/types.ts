// The server contract (docs/api.md), as TypeScript types.

export type Sev = "" | "error" | "warning" | "info";
export interface ProjectInfo { name: string; root: string; version: string; warnings: string[] }
export interface Recent { name: string; path: string; opened: string }
export interface Session { project: ProjectInfo | null; recent: Recent[]; tour_done: boolean; theme: "light" | "dark"; shift_hint?: boolean }   // shift_hint: the tip was shown

export interface Node { id: string; name: string; kind: string; zone: string; subsystem: string; sub: string; pins: number; rank: number; sev: Sev; peers?: string[] }
export interface Edge { id: string; a: string; b: string; wires: string[]; cls: string[]; label: string }
export interface Wire {
  id: string; label: string; name: string; from: string; to: string; a: string; b: string;
  gauge: string; voltage: string; current: number | null; cls: string; hex: string;
  length: number | null; harness: string; protection: string; status: string; notes: string; sev: Sev;
}
export interface Issue { k: number; rule: string; severity: "error" | "warning" | "info"; title: string; message: string; fix: string; objects: string[] }
export interface Zone { id: string; name: string; members: string[] }
export interface Source { id: string; name: string; attach: string; type: string; nominal_V: number; r_int_ohm: number | null; i_limit_A: number | null; capacity_Ah: number | null }
/** What the map can be coloured by: the systems with their sub-systems (keys SYS-SUB), and the zones. */
export interface Categories { systems: { code: string; name: string; subs: { key: string; name: string }[] }[]; zones: { id: string; name: string }[] }
export interface View { colour: "subsystem" | "zone"; hint: boolean }   // per project: what the map is coloured by, whether the first-open line was dismissed
export interface Workspace {
  project: ProjectInfo; components: Node[]; edges: Edge[]; conductors: Wire[]; issues: Issue[];
  zones: Zone[]; positions: Record<string, [number, number]>; sources: Source[]; palette: Record<string, string>;
  categories: Categories; view: View;
}
export interface OverlayItem { status: "ok" | "warn" | "error" | "off"; reason: string }   // off: no source reaches it (grey, not a fault)
export interface SimGroup { title: string; objects: string[]; status: "ok" | "warn" | "error" | "off" }
export interface SimSwitch { id: string; name: string; closed: boolean; why: "part data" | "set" | "assumed" }
export interface NeedSource { title: string; reason: string; batteries: string[]; suggest: string[] }   // the pre-flight found no usable source
export interface Overlay {
  ok: boolean; summary: { problems: number; trips: number; unpowered: number; off: number; text: string; groups: SimGroup[] };
  sources: { id: string; name: string; volts: number; assumed: boolean }[]; assumed: boolean; switches: SimSwitch[];
  buses: { id: string; voltage_V: number; nominal_V: number | null; powered: boolean }[];
  breakers: { id: string; current_A: number; rating_A: number | null; loading: number | null; trips: boolean }[];
  items: Record<string, OverlayItem>; assumptions: string[];
}
export interface ExportStatus { job: string; state: "running" | "done" | "failed" | "cancelled"; n: number; N: number; current: string; failed: string[]; folder?: string; files?: string[]; error?: string; check?: DrawingCheck | null }   // /api/export and /api/export/{job}
export interface Chapter { scope: string; title: string; sheet: number; sheets: number }   // /api/chapter: the manual's chapter that draws a component
export interface DiagramSheets { title: string; scope: string; sheets: string[] }   // /api/diagram: one SVG per sheet

export interface Pin { pin: string; wire: string; wire_label: string; name: string; other: string; gauge: string; pin_name?: string; wire_name?: string }
export interface ComponentCard {
  id: string; name: string; kind: string; location: string; rating_A: number | null;
  connectors: { id: string; pins: Pin[] }[]; issues: Issue[]; sim?: OverlayItem;
}
export interface WireCard {
  id: string; label: string; name: string; from: string; to: string; gauge: string; voltage: string; current: number | null;
  length: number | null; colour: string; hex: string; harness: string; protection: string; status: string; notes: string;
  issues: Issue[]; sim?: OverlayItem;
}
export type CardTarget = { type: "component" | "wire"; id: string } | { type: "link"; id: string; to: string };   // link: the connection between two components
export interface DrawingSeg { wire: string; label: string; name: string; gauge: string; colour: string; hex: string; sev: string; reason: string; at: string; comp: string; role: string }
export interface Drawing { id: string; name: string; kind: string; to: { id: string; name: string } | null; project: string; sides: string[];
  groups: { name: string; rows: { pin: string; pin_name: string; left: DrawingSeg[]; right: DrawingSeg[] }[] }[]; wires: number; cut: number }

/** /api/routes: the chains of parts between two parts, shortest first. `other`: more ways exist through other equipment; `equipment`: these run through it;
 *  `coils`: relays that only their coil joins to the other part; `unsure`: parts whose joined terminals the sheet does not tell. */
export interface Route { parts: string[]; hops: { a: string; b: string; wires: { id: string; from: string; to: string }[]; via: string[] }[]; unsure: string[] }
export interface Routes { a: string; b: string; routes: Route[]; more: boolean; other: boolean; equipment: boolean; coils: string[]; ground: boolean }

export interface DrawingCheck { ok: boolean | null; text: string; problems: { at: string; msg: string }[]; hard_to_read: number }   // what reading the exported PDFs back said; ok null: not checked
export interface SheetStatus { name: string; changed: boolean; missing: boolean; read: string }   // /api/sheet
export interface WireLine { id: string; label: string; name: string; from: string; to: string }
export interface Changes { added: WireLine[]; removed: WireLine[]; changed: (WireLine & { fields: { field: string; old: string; new: string }[] })[];
  parts: { added: string[]; removed: string[] }; issues: { new: number[]; fixed: number } }   // /api/refresh and /api/update; issues.new: places in Workspace.issues
export interface Refreshed { workspace: Workspace; changes: Changes | null }   // changes null: the sheet is the one already shown
