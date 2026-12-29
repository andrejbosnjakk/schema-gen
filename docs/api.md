# App API (1.0)

The contract between the server (`schemagen/app/server.py`, stream A) and the frontend (`frontend/`, stream B).
Local only: the server binds to 127.0.0.1, nothing leaves the machine. All bodies are JSON unless stated.
Ids in `objects` and overlay keys are typed refs as in the rules engine: `component:ID`, `conductor:ID`, `pin:ID/C/P`.

## Errors (every endpoint)

Any non-2xx answer has this body, and the server never crashes or returns a bare 500:

```json
{"error": {"code": "graphviz-missing", "message": "Graphviz is not installed, so harness drawings cannot be made. The diagram and simulation still work.", "retry": false}}
```

- `message` is a plain sentence a user can read; the frontend shows it with a Retry button when `retry` is true.
- The full cause (traceback, stderr) goes to the log file (`%LOCALAPPDATA%\schemagen\logs\schemagen.log`, or
  `~/.local/state/schemagen/logs/` elsewhere), never to the response.
- Codes used: `no-project`, `bad-request`, `not-found`, `import-failed`, `graphviz-missing`, `render-failed`,
  `sim-failed`, `internal`.

## Session and projects

`schemagen app` may start with no project: the frontend then shows the start screen.

| method | path | body | returns |
|---|---|---|---|
| GET | `/api/health` | | `{ready, version, graphviz: {found, version, message}, error}` |
| GET | `/api/session` | | `{project: ProjectInfo \| null, recent: [{name, path, opened}], tour_done, theme}` (recent entries whose folder no longer exists are left out) |
| POST | `/api/close` | | `{ok: true}`: closes the open project; `/api/session` then has `project: null` (start screen) |
| POST | `/api/recent/remove` | `{path}` | `{ok: true}`: forgets one recent entry (the folder is not deleted) |
| POST | `/api/settings` | `{tour_done?, theme?: "light"\|"dark", shift_hint?}` (shift_hint: the shift-click tip was shown; `/api/session` returns it) | `{ok: true}` (stored in the user settings file, not the project) |
| POST | `/api/open` | `{path}` or `{example: true}` | `Workspace` |
| POST | `/api/import` | multipart, field `file` (.xlsx or .csv) | `Workspace` |
| GET | `/api/workspace` | | `Workspace` of the open project (error `no-project` if none) |
| POST | `/api/view` | `{colour?: "subsystem"\|"zone", hint?: boolean}` | `View`: the open project's map view, kept per project folder in the user settings file (not the project); `hint: true` once the first-open line was shown |

- `{example: true}` copies the shipped example (`examples/aircraft`) to the user's projects folder
  (`%LOCALAPPDATA%\schemagen\projects\Example aircraft`) the first time and opens that copy, since the install folder is
  read-only and edits write change sets.
- `/api/import` makes a project folder next to the example (named after the file), copies the sheet in, writes a
  `schemagen.yml` that points at it (readable layout detected by the existing importer) and opens it. Import problems
  are findings in `Workspace.issues`, never an error, unless the file cannot be read at all or has no wires
  (`import-failed`, `retry: false`): "<file> has no wires schemagen can read. A wire sheet needs at least the columns Label, From and To."
  In that case the folder it made is removed and nothing is added to `recent`.

## Refresh (D136)

| method | path | body | returns |
|---|---|---|---|
| GET | `/api/sheet` | | `{name, changed, missing, read}`: the project's sheet, whether it (or its component files, or schemagen.yml) was saved since it was read |
| POST | `/api/refresh` | | `{workspace: Workspace, changes: Changes \| null}`: reads the sheet again; `changes: null` when nothing on disk is newer |
| POST | `/api/update` | multipart, field `file` | the same: the file takes the place of the project's sheet (same type), the old one is kept in `<project>/previous/`; `null` when it is the same file |

```ts
interface Changes { added: Line[]; removed: Line[]; changed: (Line & {fields: {field: string; old: string; new: string}[]})[];
  parts: {added: string[]; removed: string[]};       // display names
  issues: {new: number[]; fixed: number} }            // new: places in Workspace.issues
interface Line { id: string; label: string; name: string; from: string; to: string }
```

A sheet that cannot be read is an error, and the project stays open as it was (after `/api/update` the old file is back in its place).

## Workspace (everything the main screen needs, in one call)

```ts
interface Workspace {
  project: ProjectInfo;          // {name, root, version, warnings: string[]}
  components: Node[];            // every component except splices (they fold into edges)
  edges: Edge[];                 // wires bundled per component pair
  conductors: Wire[];            // every wire
  issues: Issue[];
  zones: {id: string; name: string; members: string[]}[];   // subsystem (else zone) groups for the soft regions
  positions: Record<string, [number, number]>;              // user-dragged positions, by component id
  sources: Source[];             // sources added in the app (see below)
  palette: Record<string, string>;  // function class -> hex
  categories: {systems: {code: string; name: string; subs: {key: string; name: string}[]}[];   // what the map can be coloured by:
               zones: {id: string; name: string}[]};   // systems and zones in schemagen.yml order, then any other code in use
  view: View;                    // {colour: "subsystem" | "zone", hint: boolean}: what the map is coloured by; first-open line dismissed
}
interface Node { id: string; name: string; kind: string;   // "battery" / "dcdc" also for components the simulation treats as sources (part data or sim.sources name match)
                 zone: string; subsystem: string; pins: number;
                 sub: string;    // the sub-system key the map colours it by, as the manual draws it: its own, else its bus's (D126), else D130's

                 rank: number;   // power-flow column: 0 sources, 1 protection, 2 buses, 3 harness connectors, 4 loads
                 sev: "" | "error" | "warning" | "info" }
interface Edge { id: string; a: string; b: string; wires: string[]; cls: string[]; label: string }  // a -> b in power order; label e.g. "3 × 14 V"
interface Wire { id: string; label: string; name: string; from: string; to: string;   // display text "Device conn pin"
                 a: string; b: string;                                                  // component ids at each end (after splices)
                 gauge: string; voltage: string; current: number | null; cls: string; hex: string;
                 length: number | null; harness: string; protection: string; status: string; notes: string;
                 sev: "" | "error" | "warning" | "info" }
interface Issue { k: number; rule: string; severity: "error" | "warning" | "info"; title: string;  // short plain sentence
                  message: string; fix: string; objects: string[] }
```

## Cards (popup)

Read-only since 1.3e (D131): a card shows a component or wire and names its rows in the wire sheet; changes are made there.

| method | path | returns |
|---|---|---|
| GET | `/api/card/component/{id}` | `{id, name, kind, location, rating_A, connectors: [{id, pins: [{pin, pin_name, wire, wire_label, wire_name, name, other, gauge}]}], issues: Issue[], sim?: OverlayItem}` |
| GET | `/api/card/wire/{id}` | `{id, label, name, from, to, gauge, voltage, current, length, colour, hex, harness, protection, status, notes, issues: Issue[], sim?: OverlayItem}` |
| GET | `/api/chapter/{id}` | `{scope, title, sheet, sheets}`: the wiring manual's chapter (`subsystem:KEY`) that draws the component and its first sheet there; `not-found` when none does. `/api/diagram` shows any `subsystem:` scope, whatever its size |
| POST | `/api/positions` | body `{positions: {id: [x, y]}}` → `{ok}`; stored in `<project>/layout.json` (view state, not wire data) |

Pin rows: `pin` is the pin number, or the sheet's text when there is none ("red lead", "line stud"); `pin_name` the pin's name from part
data ("" if none; `name` is the same, kept for older callers); `wire_name` the wire's name ("BMS supply"); `other` is display text for the
far end(s), without codes ("Breaker 'DCDC' 30 A LINE"; several ends joined by "; ").

## Wiring diagram (the viewer)

| method | path | returns |
|---|---|---|
| GET | `/api/diagram?scope={scope}` | `{title, scope, sheets: [svg, ...]}`: the engine's A3 drawing of the scope (`component:ID`, `connection:A~B`, `selection:A,B,...`, see docs/drawing-model.md), one SVG string per sheet, black on white |

An unknown scope or component is `bad-request` with a plain sentence. The SVG uses the page's Inter font; it embeds no font.

## Routes (the wiring between two parts, D142)

| method | path | returns |
|---|---|---|
| GET | `/api/routes?a={id}&b={id}` | `Routes`: the chains of parts that join the two, shortest first; `not-found` for an unknown part or the same part twice |

```ts
interface Routes { a: string; b: string; routes: Route[];   // at most 8
  more: boolean;        // there are more than these
  other: boolean;       // there are also ways through other equipment (not breakers, fuses, switches, relays, buses, batteries or converters)
  equipment: boolean;   // these routes run through such equipment: there is no other way
  coils: string[];      // no route: the wiring from one part ends at the coil of these relays, whose contacts lead to the other
  ground: boolean }     // no route: only ground joins them
interface Route { parts: string[]; unsure: string[];   // unsure: parts on it whose joined terminals the sheet does not tell
  hops: {a: string; b: string; via: string[];          // via: harness connectors passed
         wires: {id: string; from: string; to: string}[]}[] }   // the terminals in the direction of the route
```

## Drawing (inside a card)

| method | path | returns |
|---|---|---|
| GET | `/api/drawing/{id}` | `Drawing` of that component: every pin, and each wire's run through connector pins and splices to where it lands |
| GET | `/api/drawing/{id}?to={other}` | only the runs that reach `other` (the card of a line on the map) |

```ts
interface Drawing { id: string; name: string; kind: string; to: {id: string; name: string} | null; project: string;
  sides: string[];              // a harness connector: its two halves, drawn left and right of each pin; else []
  groups: {name: string; rows: {pin: string; pin_name: string; left: Seg[]; right: Seg[]}[]}[];   // one row per run, outward from the pin
  wires: number; cut: number }  // cut: runs left out above 600 rows
interface Seg { wire: string; label: string; name: string; gauge: string; colour: string; hex: string; sev: string; reason: string;
  at: string; comp: string; role: "device" | "breaker" | "bus" | "splice" | "harness" }   // the wire, then where it lands
```

A run ends on a device, breaker or bus; splices and harness pins are passed through. An edge's `label` on the map is the wire
count ("6 wires"), or the wire's own label when it is a single wire.

## Simulate

| method | path | body | returns |
|---|---|---|---|
| POST | `/api/simulate` | `{batteries?: boolean, set?: {id: "on" \| "off"}}` | `Overlay` or `{need_source: NeedSource}` |

First a pre-flight (`sim/preflight.py`, 1.3e) finds the sources the simulation may use: a battery with part data (a voltage), a
source added in the app, and a DC/DC converter whose input a usable source powers (so a converter fed from outside the wire sheet is
never a source on its own). With none, the answer is `need_source` and nothing is simulated; the app shows the dialog "Nothing can
power this system yet" with `reason`, one sentence. `batteries: true` ("Use the batteries in the sheet") also uses the batteries the
sheet only names, at the voltage of their name or wires; the result then has `assumed: true` and the text says so. `set` gives switch
and relay positions ("on" closes, "off" opens; a switch without part data and with more than two power terminals closes pole by
pole, its terminals grouped by the voltage of their wires).

Then the DC operating point with loads inferred where part data is missing. A switch or relay without part data is taken as closed
(its two power terminals joined; with any other number of terminals it stays open), and each such assumption is listed in
`assumptions` in words ("Battery contactor (relay): no part data, so it is taken as closed (assumed)"). A part's data, a scenario
state or `set` wins over the assumption.

```ts
interface NeedSource { title: string; reason: string; batteries: string[]; suggest: string[] }   // suggest: the sheet's batteries and the buses, for + Source
interface Overlay {
  ok: boolean;                   // false while any error item exists
  summary: {problems: number; trips: number; unpowered: number; off: number; text: string;   // unpowered: buses; off: parts no source reaches
            groups: {title: string; objects: string[]; status: "ok" | "warn" | "error" | "off"}[]};  // one per root cause; problems = the non-off groups
  buses: {id: string; voltage_V: number; nominal_V: number | null; powered: boolean}[];
  breakers: {id: string; current_A: number; rating_A: number | null; loading: number | null; trips: boolean}[];
  items: Record<string, OverlayItem>;   // key "component:ID" or "conductor:ID"; only objects with something to say
  assumptions: string[];
  sources: {id: string; name: string; volts: number; assumed: boolean}[];   // the sources used (app sources are in the text)
  assumed: boolean;              // a battery voltage came from the sheet
  switches: {id: string; name: string; closed: boolean; why: "part data" | "set" | "assumed"}[];
}
interface OverlayItem { status: "ok" | "warn" | "error" | "off"; reason: string }  // reason: one line with its subject, e.g. "W045 is 22 AWG and carries 6 A, more than the 5 A it may carry behind the 10 A LANDING LT breaker"
```

Red (error) is only for a real fault: a trip, a wire too thin, a breaker too big, an overload, a short, a load below its minimum
voltage. A part no source reaches is `off` (grey, dashed on the map), never red. Off parts are grouped by cause, each group a
title such as "14 parts unpowered: the AVIONICS switch is open" (the fewest switches or relays that would have to close), "…: Cabin
bus has no power source", "…: HV DC/DC converter is not used: its input is not in your wire sheet" or "…: no usable source is wired
to them". The text starts with the sources used ("2 sources used (…), voltage assumed from the sheet; 14 V bus is unpowered because
… is not used (…)"), then "N problems, T trips" and ", K parts unpowered" when K > 0.

Flags (status and reason): wire too thin for its breaker or current (error); wire far heavier than needed (warn: the gauge two
steps thinner would still be allowed for its breaker; a wire without a protective device is never flagged for weight);
breaker too big for its wire (error) or undersized for its load (warn/error); component below its minimum voltage
(error); breaker trips (error); bus with loads and no source (error).

The wire-versus-breaker fault is one sentence in the `gauge-protection` issue and here (`core/fit.py`), framed from the sheet only:
the wire's listed current above what its gauge may carry behind that device (FAA AC 43.13-1B Table 11-3) means "W045 is too thin for
the 10 A LANDING LT breaker"; otherwise "The 15 A XPDR breaker is too big for wire W058 (20 AWG, max 7.5 A)". Titles use display names;
the standard is named in the issue's message.

Issues also include `no-power-source` (error): a bus with loads that no source reaches with every breaker, fuse, switch and relay
closed ("Cabin bus has no power source", objects `component:<bus>`); when the project has no recognisable source at all, one
warning "No power source found" instead of one per bus. Sources added in the app count.

## Sources added in the app

| method | path | body | returns |
|---|---|---|---|
| POST | `/api/sources` | `{attach: "component id", type: "battery"\|"dcdc"\|"bench", nominal_V, r_int_ohm?, i_limit_A?, capacity_Ah?, name?}` | `Workspace` |
| DELETE | `/api/sources/{id}` | | `Workspace` |

`Source = {id, name, attach, type, nominal_V, r_int_ohm, i_limit_A, capacity_Ah}`. Stored as a change set (so it lives in
the project folder and survives reloads) and used by `/api/simulate`. It appears in `Workspace.components` with `rank 0`.

## Export

| method | path | body | returns |
|---|---|---|---|
| POST | `/api/export` | `{kind: "diagram", scope}`, or `{kind: "manual"\|"review"\|"drawings"\|"overview"\|"pinout"\|"faults"\|"wirelist"}` (`manual` writes `wiring-manual.pdf`, `review` `wiring-manual-review.pdf`; `overview` writes `overview.pdf`, three pages; `drawings` writes it too) | 202 `ExportStatus` of the new job (a bad request is refused at once; `busy` 409 while another export runs) |
| GET | `/api/export/{job}` | | `ExportStatus` |
| POST | `/api/export/{job}/cancel` | | `ExportStatus`: the job stops within a moment and writes nothing |
| POST | `/api/reveal` | `{path}` | `{ok}`: opens the folder in the file manager |


`ExportStatus = {job, state: "running"|"done"|"failed"|"cancelled", n, N, current, failed: string[]}`: the export runs in the background, `check` (exports of drawings, when done; else null) is `{ok: true \| false \| null, text, problems: {at, msg}[], hard_to_read}`: what reading the PDFs back said (D135; null: not
checked), with `drawing-check.txt` among the files. `n` of `N`
drawings are done and `current` is the component being drawn; `done` adds `folder` and `files`, `failed` adds `error`. `failed` lists the components
that could not be drawn (`drawings`); `pinout` writes `checklist.html` and `checklist.xlsx`: the wiring checklist.
`diagram` writes the one drawing as `drawings/<scope>.pdf` (`component-ECU.pdf`, `connection-A_B.pdf`, `selection-A+B.pdf`). `drawings` draws every
component and harness connector that has wires (splices are drawn inside the runs through them) with schemagen's own engine: one PDF each in
`drawings/` and `wiring-diagrams.pdf`, one book of all of them in the same order with the symbol sheet first. They are rendered aside and moved into
the out folder. One that cannot be drawn is logged and listed in `failed`; the others and the book are still written (every one failing is a 400). Neither needs Graphviz or WireViz.

## Kept from 0.7

`/api/index`, `/api/object`, `/api/graph`, `/api/edit`, `/api/undo`, `/api/sim/*`, `/api/drawings*`, `/api/diff` stay
for the CLI tests and power users; the 1.0 frontend does not call them.
