# Changelog

## 1.5.0 (not released yet): drawings you can rely on, in half a minute

A main screen that starts with your question (D142):

- Type a part's name or ID in From and To, and the screen shows every wire and part between them, with the pins at both ends of each wire. `Wiring diagram` draws
  exactly that, and `Save as PDF` saves it.
- When there are several routes they are drawn as one tree; click a branch to see it. A shared ground is not shown as a route, and neither is the way from a relay's coil
  to its contacts: the screen says so instead. Problems on the wiring you found stand right under it.
- `All wiring diagrams · PDF` is on the first screen. It saves the wiring manual, which is also still in the Export menu.
- The project opens as one block per sub-system with the number of wires between them. Click a block for its parts, or `Parts` for the map with every part.
- Issues, wires and the simulation are closed until you open them, one at a time. The number of errors is always in the top bar.
- Colours by sub-system or zone are off until you choose one.

A manual you can follow (D140):

- Each sub-system starts with its parts on a few sheets and one line per connection, then the tables with every wire: both pins, gauge and colour. The sheets with one splice or
  one connector each are gone from the manual and the review edition; so is the PDF per component from the Export menu. A component's own diagram is still on its card.
- The wires of a drawing are listed under it, so sheets are no longer half empty; the zone pages share one page (D141).
- The Export menu has five entries; the overview comes with the wiring manual.
- The check reads the new sheets and tables.

Exports in half a minute:

- Every export of a 500-wire sheet, its check included, takes less than 30 s on two cores (D138). The manual took about four and a half minutes, the overview's check one more.
- Fixed the overview of a big sheet: wires were drawn on top of each other, and the check did not look for that there. It has none now, and the check looks.
- Every wire of a big overview has its label.
- A click on a group of simulation problems always zooms to it; about one time in ten it did not. The same for "Fit to screen".
- Drawings of buses and splices with very long names on both sides no longer run off the paper; the flags get more lines (D139).
- Power sheets: wires of a battery or contactor no longer run back through the part or cross the row they leave from.

Drawings you can rely on (branch dev/1.4, never released on its own):

- Fixed a wrong picture: a switch, relay or battery terminal with several wires was drawn over the terminal below it, as if the two were joined (D134).
- Fixed a crash that lost the whole manual ("a wire has no route"). A page or chapter that cannot be drawn now says so in the book, and the rest is written.
- Sheets no longer run off the paper when one terminal feeds many wires: the ones that go on elsewhere are one flag, `+ 12 more wires on SW1 pin 3`.
- The overview's pages no longer show the names of connectors that have no wire on them.
- Zone lines no longer run through names, parts and flags.
- Every export of drawings is checked: the app reads the PDFs back, compares them with the sheet and says the result; `drawing-check.txt` goes with the files (D135).
- Refresh: read the sheet again, or update the open project with a newer copy, and see which wires, parts and issues changed. Settings, map and sources stay (D136).
- The sheet's mistakes are findings instead of silence: unfinished rows, missing columns, empty or unclear pin cells, wires joined at different voltages, numbers that
  do not read, names that look like one device (D137).
- Without a Components tab the manual's flags lead to the sub-system chapters.
- `check-drawings` gives fewer false alarms (D135).

## 1.3.0: the wiring manual, checked

Everything in 1.3.0-rc1 below, and:

- `check-drawings` checks the wiring manual (D133): every sub-system drawing, the power distribution sheets and both books
  (`wiring-manual.pdf`, `wiring-manual-review.pdf`), from the PDF and the wire list only. It also reads what a contact joins and whether it is
  drawn closed, what is on a coil, two wires on one line, a wire through a part, the pass-through named on a label, and says when a wire of
  the list is in no chapter.
- A chapter shows every wire its sub-system owns, also one between two parts of another sub-system.
- A switch or relay at the edge of a chapter shows its other wires as flags; a terminal wired in another chapter looked unconnected.
- A flag names its part in full: `supply splice (tail)` no longer reads as `supply splice` when there are two.
- `+ N more wires` on a ground or bus stays that on every sheet of a chapter; it was turned into the label of one of the wires.
- A coil or contact with one terminal wired on a sheet is drawn with that terminal toward its wire; the wire ran through the symbol.
- Every wire of the overview has a label; where there is no room beside the wire, a thin slanted line leads from the label to it.
- Fixed wrong pictures of switches, relays and contactors (D132). Contacts were paired by the order of the terminals when no part data said
  otherwise: a two-pole switch was drawn joining its two circuits, a relay joining its coil to its contact. They now come from what the sheet writes at
  the terminals (pole, NO, NC, common, coil); if that does not tell, the part is a plain box. Normally closed contacts are drawn closed.
- Power sheets: a contact and its coil are drawn apart, every wire has its own track, and no wire runs through a part.
- `draw --manual` checks every sheet and exits 1 when wires lie on top of each other, run through a part or leave the sheet.
- A CAN L wire that only its splice names as CAN L gets the CAN L colour.

## 1.3.0-rc1 (release candidate, branch dev/1.3): a simpler app

- Colour the map by sub-system or by zone (Colour: Sub-system | Zone, remembered per project): one hue per system, its sub-systems
  as steps of it, a categorical colour per zone; no sub-system or zone: grey and dashed. Key opens the colour key with counts;
  a row highlights its parts. The card shows the part's sub-system and zone. During a simulation only the stripe stays.
- Simulate asks first: a pre-flight finds the sources it may use (batteries with part data, sources added with + Source, DC/DC
  converters whose input is powered). With none: "Nothing can power this system yet", one sentence why, and Add a source, Use the
  batteries in the sheet (results marked assumed) or Cancel. Red is only for real faults; unpowered parts are grey and dashed,
  grouped by cause ("14 parts unpowered: the AVIONICS switch is open"). The summary lists the switch and relay positions; each
  can be flipped.
- Cards are read-only (D131): the footer names the rows to edit in your wire sheet. `POST /api/component/{id}` and
  `POST /api/wire/{id}` are gone.
- Export menu in the order of use with one plain line each, starting with the wiring manual and its review edition. A component
  card opens its chapter of the manual at its sheet. The first open of a project shows one line on how to start; the shift-click
  tip comes once; the tour is five steps.

## 1.3.0-beta2 (pre-release, branch dev/1.3): the review edition of the wiring manual

- `schemagen draw <project> --manual --edition review` writes `wiring-manual-review.pdf`: cover with the source file's hash and
  the scope line, how to read, zones, power distribution, sub-systems in `systems:` order, to be assigned, zone crossings and
  open findings, bookmarked per part, chapter and sheet, every page numbered in its chapter and in the book (docs/subsystems.md).
- No dangling terminals: `check-drawings` reports a terminal with no wire and no dashed lead. Fixed on the way: relay coils on a
  distribution sheet lost their flag, a harness connector's two halves could be split over two strip sheets, parts that no bus
  reaches were dropped from a distribution sheet.
- Every off-sheet flag names a drawing: a flag to a splice, a harness or a hub falls back to the sub-system of the wires there;
  a switch, relay or fuse of no sub-system is drawn with the sub-system owning most of its wires (D130).
- The scene check compares a distribution sheet with what it is meant to show (it stops at the loads' sub-systems) and a
  wire table row with its printed Wire ID.
- The trunk to a shared splice (power or return) belongs to the sub-system with the most legs on it; ties: the first leg in the
  wire list (D129). A wire straight between two devices of two sub-systems stays `owner-ambiguous`.
- Example aircraft: map light circuit (W141-W145, a pin wired on one side only) and a battery temperature sensor (W146, W147), a second ELT return
  (W148) and a dimmer link between two sub-systems (W149).

## 1.3.0-beta1 (pre-release, branch dev/1.3): sub-systems, disconnects and bundle labels

A wiring diagram manual instead of a drawing per component (D120). Part A, the model:

- Components tab in the readable sheet (Device, an ID column, System, Sub-system, Zone, Ref; `readable.components` names the
  tab): blank columns are filled from the component ID `SYS-SUB-ZONE-CODE-Name`, configured names read as codes
  (`systems:`), placeholders such as `???` are blanks. Without the tab the section title rows stay the sub-systems (with a
  warning); with it they are headers only (D123).
- Every wire gets an owner sub-system (D121), every wire row a bundle (the run inside one zone between disconnects; `bundles:`
  splits a zone), every harness connector half the zone it faces (`disconnects:` or derived), every wire a Wire ID
  `{bundle}-{subsystem}-{number}-{gauge}` (`labels.scheme`, `labels.gauge_codes`; D122). Optional Subsystem and Bundle columns
  in the wire sheet override.
- `components:` in schemagen.yml: a team's component list read as it is (`list`, `skip`), and your own file that wins (`mine`;
  Component and Zone columns are enough, `CPT - Cockpit` reads as CPT). Near matches are reported with their candidates (D124).
- New rules: `component-unassigned`, `component-id-mismatch`, `owner-ambiguous`, `zone-crossing`, `wire-id-provisional`,
  `wire-id-duplicate`, `printed-label-changed`, `disconnect-zone-mismatch`. `gauge-tbd` accepts mm² and named cable types.
- The wiring manual (part B, first step): `schemagen draw <project> --manual` writes `wiring-manual.pdf`, a drawing per sub-system
  (`subsystem:<key>`, then `subsystem:unassigned` for equipment without one) with the symbol sheet and contents first and a PDF
  bookmark per sub-system. Off-sheet flags lead to the far end's sub-system drawing; the wire tables give the printed Wire ID.
- Zone boundaries in the manual: a dashed line through every disconnect between two zones, with the zone codes at the top; parts
  drawn on the wrong side are named in the sheet's notes (D125).
- Shift-click on the map follows a chain: each pick may be wired to any earlier one (battery, its breaker, the contactor behind it),
  and `selection:` with several picks draws the wiring between them; removing a link drops the picks that hung on it (D127).
- Power distribution (1.3b, D126): source feeders, bus and strip links, bus-to-breaker wires and the coil feeds of the relays on
  them belong to the sub-system of the bus they feed; that sub-system's drawing is a one-line diagram, a sheet per bus with its
  feed on the left and a row per breaker ending in a flag to the load's sub-system. Elsewhere a breaker is drawn with both sides,
  its line side a flag to the bus's sheet. A long breaker name goes on to a second line. `sim.not_sources` also excludes
  lamps, LEDs, lights and indicators ("battery fault LED" is not a battery).
- Pass-throughs (D128): `pass_throughs:` names feed-throughs between two zones with no connector (a firewall grommet), `open: true`
  for zones with no wall between them. Wires through one are no zone crossing and lie in its bundle; the drawings mark a closed one
  on the wire.
- Zone pages in the manual (1.3b): a zone map after the contents (the zones in plan view, nose left, each pair joined by a disconnect
  or a pass-through numbered and named in a table; `zones: xy` places them), the disconnect table (zone of each half, pins used and
  spare, bundles on each side, sub-systems through it) with the pass-throughs and their wires, and "Zone crossings to resolve" at
  the end.
- `schemagen labels <project> --printed [LABEL ...]` marks Wire IDs as printed.
- One run walk for drawings and ownership (`Net.runs`). Model schema 0.6.
- The example aircraft has a Components tab, four zones, a third disconnect (tail), a cockpit split into two bundles and a
  planted case for each new rule (examples/aircraft/README.md); 139 wires.

## 1.2.0-rc1 (pre-release, branch dev/1.2-overview)

Release candidate for 1.2: everything below 1.2.0-dev, plus:

- Shift-click draws one component's wiring (D117): the first shift-click picks the component, the components its wires
  land on are outlined and every other card is faded; a shift-click on an unwired one says so instead of adding it. One
  pick draws all its wiring; more picks narrow it to its wires to those (`selection:A,B` = A's runs to B).
- Wire tables list only what the sheet draws as a wire or a flag; the wires behind a `+ N more wires on <bus>` flag are
  listed on the bus's own drawing (D116).
- Assurance report (D118): the diagrams export writes `assurance.html`, layer by layer: the sheet's own rules, datasheet
  coverage (wire ends on pins a card describes), the scenarios and fault sweep with every assumed value, the build check.
  New rules `pin-not-in-part` (connectors a card marks `complete: true`) and `pin-type-clash` (swapped CAN lines, CAN on
  power or ground). `schemagen check` prints the datasheet coverage line.
- Overview: the wires that cross most are routed again once everything is placed (D119), 15 to 25 % fewer crossings on a
  real project at the same page size.
- Readable sheets: a part's kind comes from its name before any trailing `(notes)`; `breaker` and `fuse` count anywhere in
  the name; a gauge naming a bus, strip or bar (`bus strip`) is a link, not a wire. Narrower flags keep more drawings as a
  connected net instead of terminal strips.
- Start screen in two columns, without the tagline.
- The desktop app no longer flashes a console window on start (Graphviz check) or when a project opens (git history).
- CI green again: JSON schemas regenerated, two end-to-end races and a slow export test fixed.

## 1.2.0-dev (pre-release, branch dev/1.2)

Reliable drawings. A preview for trying the app; the drawings are a review draft, not a wiring set. Contains all of 1.1.

- The overview is one PDF of three pages made by one engine: power distribution, CAN network, all wires (Export > Overview,
  `overview.pdf`; Wiring diagrams writes it too). Every wire carries its label next to its own wire and no other; a breaker
  terminal that has no wire says `LINE: not in wire list` instead of drawing a stub. `check-drawings` reads `overview.pdf` page by
  page against the wire list. Known: in dense bundles a few wires (the fixture's jumper; 30 of 800 on the real project) find
  no room for their label.
- Export runs as a background job: progress bar, Cancel, the folder opens when done. One drawing that fails is listed
  and the rest complete; drawings stream to disk instead of being held in memory.
- `schemagen check-drawings <project> <pdf folder>`: an independent verifier that reads the PDFs back (no drawing-engine
  code) and compares every wire, pin, gauge, colour, junction, wire-table row and off-sheet flag with the wire list.
- Components that do not fit one sheet are drawn as terminal strips: one stub and flag per wire, no routing across the
  sheet. Boxes and flags show the Name column; flags name the far drawing and sheet.
- Title block: source file name and content hash, `revision:` and `date:` from schemagen.yml. Output is deterministic.
- Faster drawing (text-width cache, routing memo, one layout per page).
- Text is wrapped instead of cut (the verifier reports any text ending in `..`); a flag that names several far sheets gets
  one sheet per flag; the wire table is printed once per drawing, its rows under the first sheet that draws each wire.
- The book starts with a contents page (name, id, sheets, start page) that the verifier checks against the book.
- The verifier has mutation tests for wrapped cells and the contents page.
- The installer workflow builds `dev/1.2*` branches and `v*` tags; a `v*` tag publishes the installer as a GitHub release
  (pre-release when the tag has a "-"). The start screen shows a small wire-and-breaker picture and a one-line statement.
- Known open: sheet counts are above target.

## 1.1.0 (merged into 1.2; branch dev/1.1, never released separately)

Real wiring drawings, made by schemagen itself (decision D106): the drawing engine in `schemagen/drawing/` (geometry JSON,
SVG in the app, SVG and PDF export, A3 / A4 sheets with a title block, a netlist round trip as the accuracy check).
WireViz is an optional extra (D107). Merged into `dev/1.2` (merge 92444f9). What the branch added:

- The map labels a line with its wire count ("6 wires"); a single wire shows its own label. Hovering a card lights its
  power circuit. The per-wire menu on edges is gone.
- The component card shows a drawing of each pin's run (`GET /api/drawing/{id}`, `?to=` for one line) instead of the
  pin table. This first version is not the planned engine.
- A line with several wires opens a connection card.
- "Save as PDF" prints the card's drawing as a sheet with a title block.
- The app uses the drawing engine: "Wiring diagram" on the component and connection cards, and shift-click on the map
  (a selection bar), open a viewer (zoom, pan, sheets) with "Save as PDF" (`GET /api/diagram`). Export "Wiring diagrams"
  writes a PDF per component and one book with the symbol sheet; it no longer needs Graphviz or WireViz (D113). The
  print sheet of the cards is gone.

## 1.0.0

One screen, one idea: import a wire list, see the system, find what is wrong, simulate. Reviewed on branch dev/1.0.
`pyproject.toml` went from 0.6.0 to 1.0.0; there was no separate 0.7 release.

- **Main screen:** a start screen, drag-and-drop import, one block diagram of the whole system (components in power-flow
  order, zones as blocks, bundles instead of wires, no overlapping edge labels), an Issues list in sentences grouped by
  cause, and a compact Wires drawer. Light and designed dark theme, bundled Inter font, black-and-white bolt logo.
- **Cards:** a popup card per component and per wire; read first (issues, then pins and wires), Edit reveals the fields.
  Edits and rating changes are change sets. Adding or removing a card pins every position, so nothing jumps.
- **Simulate:** one button draws the DC result on the cards: voltages, breaker and wire loading, a one-line reason per
  object, a summary chip. A wire that carries more than its gauge allows is too small; one that carries less than
  its breaker rating means the breaker is too big. A bus with loads and no source is never a pass.
- **+ Source:** click a bus and add a battery; stored as a change set, removable.
- **Quickstart tour:** eight steps on the example, advancing on the user's actions, skippable and replayable.
- **Example project:** `examples/aircraft`, a fictional electric aircraft (121 wires, three deliberate mistakes).
- **Desktop app and installer:** `schemagen/desktop.py` (pywebview window around the local server), PyInstaller onedir
  build, per-user Inno Setup installer (`packaging/build.ps1`, CI workflow `installer.yml`). Not code-signed. The
  installer contains no WireViz and no Graphviz (D72).
- **API:** one `/api/workspace` call for the main screen, card endpoints, `/api/simulate`, `/api/sources`,
  `/api/export`, one error shape, a session with recent projects (docs/api.md). The 0.5 endpoints remain.
- **Export:** the checklist (one table per component with tick boxes, A4 print layout); harness drawings fail with a
  plain message when Graphviz or WireViz is missing and leave nothing behind.
- A file that is not a spreadsheet, or has no wires, gets a plain message.
- Docs: `docs/api.md`, `docs/tour.md`, `docs/design-tokens.md`, `docs/review-notes.md`.

## 0.7 (in the 1.0 line, never released on its own)

- **Readable-sheet importer and exporter:** connector and pin grammar, device kinds from names (a Components tab
  overrides), unparseable cells as findings, near-duplicate names, `schemagen export --readable`,
  `schemagen synth --readable`, `schemagen fix names` (docs/readable.md).
- **Fixes from running a real sheet:** CAN wires by name and CAN terminations after T-pieces or by jumper; no direction
  for terminator leads, loops, E-STOP chains or returns through a harness; text such as TBD in number columns is
  kept on the round trip; harness connectors keep the code their name carries; default harness sides.
- **Drawings:** an item's interface drawing shows every wire on it; connector size from the name (D-sub 25, 12-pin);
  Graphviz is found on PATH, `SCHEMAGEN_DOT` or the install folders.
- **Workspace shell and system canvas** (React Flow, dagre): the base the 1.0 screen replaced.
- `schemagen sim --infer` also finds sources by name ("14 V battery", "DC/DC converter").

## 0.6.0

Fixes from running 0.5 on a real wire list, and Windows support.

- **Windows:** XLSX sources are closed after reading (no lock); every text read/write names UTF-8, enforced by a
  test; the tutorial edits files without `sed`; CI runs test, app (Playwright) and wheel jobs on Ubuntu and Windows
  with Python 3.12 and 3.14; frontend sources and built assets are LF so builds match across systems.
- **Row modules:** `P` / `D` / `O` entries may be tuples (field order in `tables.<table>.fields`); unreadable entries
  are warnings naming file, table and index; `display.set_protection` receives the entries as written.
- **Simulation:** a project without sources or loads is no longer a pass (exit 2, says what is missing);
  `schemagen sim --infer` assumes sources (`sim.sources`) and loads (conductor current), all marked assumed.
- **Pinout:** a printable reintegration checklist: one row per conductor end (splices and buses included), display
  names, gauge, colour, wire name, check columns, A4 landscape, `--page-breaks`.
- **Direction rule:** bonds have no direction; returns judged by where the chain ends; sender / receiver fallbacks
  for untyped signals; `direction-unknown` (info) counts the rest.
- **CAN:** terminations inferred from device names and nodes from stubs when there is no card data; stub limit by bit
  rate (SAE J1939-11, ISO 11898-2).
- **App:** display names in the wire table, object pages and graph (codes in tooltips), column chooser.
- `docs/citations.md`: every cited value with its clause and whether it has been checked.

## 0.5.0

Distribution renamed to **`schema-gen`** on PyPI (the name `schemagen` is taken by another project); the import
package and the command stay `schemagen`. Every 0.2 command, the row-module input and the table input keep working;
0.2 module paths (`schemagen.drawing`, `.outputs`, `.cards`, `.project`, `.net`, `.palette`, `.config`, `.table`,
`.styles`, `.display_default`) are kept as thin re-exports.

### 0.3: typed model, rules and views
- Typed, lossless core model (Pydantic v2) with JSON Schemas in `schemas/`; unknown input keys survive in `extra`;
  `P` / `D` / `O` tables become protective devices, decisions and open items; validation errors name file, row and column.
- Importers: row modules, XLSX / CSV / CSV folder / JSON tables (plain or 0.2 column names), WireViz YAML, part cards.
  Exporters: neutral workbook or CSV folder, JSON model.
- Explicit connector-half sides (`sides:` or a side column); the `near_words` guess remains as a fallback with a warning.
- Rules engine (24 rules, severity, objects, fix hints, config switches); `schemagen check --format text|json|sarif`.
- Wire direction convention and `schemagen fix direction` (change set + diff, never silent).
- Pinout (XLSX, HTML), readable wire list, sheet template with dropdowns, label ledger, `schemagen diff` (folders or
  git revisions), interface drawings so every conductor is drawn, coverage report, parallel WireViz rendering.
- Change sets (`changes/*.json`) applied on load: the edit mechanism for every source format.

### 0.4: DC simulation
- Modified nodal analysis (scipy sparse), Newton for constant-power / constant-current loads and current-limited
  sources, relay coils to a fixed point (oscillation reported), breaker and fuse trip curves.
- Provenance on every parameter (measured / datasheet / design / estimated / assumed) and on every result.
- Scenario files with `set`, `faults`, `expect`; `schemagen sim` (HTML + JSON report, non-zero exit on failure).
- Fault sweep: prospective current, first trip and time, wire I²t survival, interrupt rating, selectivity.

### 0.5: the app
- `schemagen app`: local FastAPI server and bundled React + TypeScript frontend: wire table editor (change sets,
  undo), object pages with git history, net explorer across table, drawings and graph, system graph, simulation
  dashboard, issues board, diff and direction-fix preview, Ctrl-K search. Light and dark. No network, no telemetry.

### Tooling
- `schemagen synth` (synthetic projects), `benchmarks/bench.py`, licence check for Python and npm runtime
  dependencies, CI: ruff, mypy (strict on `core/` and `sim/`), pytest with coverage, demo render, Playwright end to
  end, wheel install with pipx and a smoke test.
