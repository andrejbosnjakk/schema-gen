# schema-gen

Turns a wire list (one row = one physical conductor) into wiring diagrams, checks and a DC simulation. It is for people who build
and rewire vehicles, aircraft and machines: anything with harness connectors, splices, breakers and buses. You keep the
wire list in a spreadsheet; schemagen shows the wiring between any two parts, finds mistakes in the list, and draws and
prints the wiring, without a circuit-design tool.

![the wiring between two parts of the example project](docs/screens/8-route/1920-light.png)

## Status

- **1.3.0** is the latest release. **1.5.0** is in development on `main`: the main screen that starts with "from which part, to which
  part", exports that check themselves, and a shorter wiring manual. What changed is in [CHANGELOG.md](CHANGELOG.md); this page describes `main`.
- A drawing is only as right as the wire list. The program checks its drawings against the list; only you can check the
  list against the vehicle.
- The Python distribution is `schema-gen`; the import package and the command are `schemagen`.

## What the app does

It runs as a desktop window or in the browser (see "Install and run"). Everything is local: it listens on 127.0.0.1 only,
sends nothing anywhere, and bundles its assets.

**Look up wiring**

- **Find wiring**: type the names or IDs of two parts in From and To (`Ctrl K` jumps there). You see every wire and part between
  them with the pins at both ends, and the problems on that wiring. Several routes are drawn as one tree; click a branch to see it.
  `Wiring diagram` draws exactly what is shown, `Save as PDF` saves it. One part alone shows everything wired to it.
- **What is not a route**: a shared ground, or a relay's coil and its contacts. The screen says so instead, and it also says
  when the sheet does not tell which terminals of a part are joined (D142).
- **The map**: the project opens as one block per sub-system, with the number of wires between them; click a block for its
  parts. `Parts` shows every part, in power-flow order and grouped by zone. Colour both by sub-system or zone if you like.
  Shift-click parts on the map to follow a circuit and draw just that.
- **Cards**: click a part or a wire for its details: the problems on it, its pins and wires, and its own wiring diagram. Cards are
  read-only; the footer names the rows to change in your wire sheet.
- **Wires**: a drawer with every row of the sheet; click a row to see the wire on the map.

**Check and simulate**

- **Issues**: the rules (below) as sentences, grouped by severity. The number of errors is always in the top bar. Click one to find it on the map.
- **Simulate**: one button switches the power on and draws the result: bus voltages, how loaded each breaker and wire is, which
  parts have no power and why. Switches and relays can be flipped. Red is only for real faults, such as a wire too thin for its breaker.
  If nothing in the sheet can power the system, it asks first; a result that rests on an assumed voltage says so.
- **+ Source**: click a bus and add a battery to it to try a fix. This is a change set; the sheet is not touched.

**In and out**

- **Import** a wire list: drop an `.xlsx` or `.csv` on the window. A readable sheet (display names, connector and pin in
  one cell, see [docs/readable.md](docs/readable.md)) and the neutral table format both work. Cells it cannot read become
  findings, not guesses.
- **Refresh** reads the sheet again, or a newer copy of it, and lists which wires, parts and issues changed. Settings, the map and
  added sources stay (D136).
- **All wiring diagrams · PDF**, on the first screen, saves the wiring manual of the whole project.
- **Export**: the wiring manual, a review edition with a cover and the open findings, the wire sheet, a wiring checklist to print, and a
  fault sweep. Exports run in the background with progress and Cancel. Every PDF of drawings is read back and compared with the
  sheet, and the app says the result (D135).
- **Your files stay yours**: what you add in the app is a change set (`changes/*.json`), applied on every load and undoable. Your sheet is never rewritten.

A five-step tour on the fictional example (`examples/aircraft`, an invented two-seat electric aircraft with planted mistakes) starts
the first time and can be replayed from the Help menu. See [docs/tour.md](docs/tour.md).

![the first screen: a block per sub-system](docs/screens/3-main/1920-light.png)

![Simulate on the example project](docs/screens/5-simulate/1920-light.png)

## The drawings

Real wiring diagrams on A3 or A4 sheets with a title block (source file and hash, `revision:` and `date:` from
`schemagen.yml`), made by the engine in `schemagen/drawing/` (decision D106; no WireViz or Graphviz needed). A drawing
covers a scope: a component, a connection, a harness connector, a selection, a subsystem or the system. Each wire shows
pins, gauge, colour and label; a wire that leaves the sheet gets a flag naming the far drawing and sheet. A component
that does not fit one sheet becomes terminal strips. Long text is wrapped, never cut, and the wires of a drawing are listed
under it. Output is deterministic. See [docs/drawing-model.md](docs/drawing-model.md).

**The wiring manual** is one PDF with a contents page: per sub-system its parts and connections on a few sheets, then tables with
every wire; also power distribution sheets, the zones, and an overview of the whole system in a file of its own. Components belong to a
sub-system and a zone, and wires can carry Wire IDs: see [docs/subsystems.md](docs/subsystems.md).

**The verifier** (`schemagen check-drawings <project> <pdf folder>`) reads the PDFs back, with no drawing-engine code,
and compares every wire, pin, gauge, colour, junction, contact, wire-table row and off-sheet flag with the wire list, also in the wiring manual and its review edition; it proves
the drawings match the wire list, not that the wire list matches the real harness.

## Install and run

**Windows (recommended):** download `schemagen-setup-<version>.exe` from the
[GitHub Releases](https://github.com/andrejbosnjakk/schema-gen/releases) page and run it. It installs per user (no admin
rights), is not code-signed (SmartScreen shows "unknown publisher": More info, Run anyway), and contains neither WireViz
nor Graphviz. User data goes to `%LOCALAPPDATA%\schemagen`.

From a checkout (any OS):

```bash
pip install -e ".[dev]"              # the command is `schemagen`
schemagen app                        # the start screen; or: schemagen app examples/aircraft
schemagen app examples/demo --no-browser   # serve only, open http://127.0.0.1:8765 yourself
python -m pytest -q -n auto -m "not slow and not perf"   # the quick tests
```

- Optional **WireViz harness drawings** (`schemagen draw <project>` without `--scope`, and the older harness export):
  `pip install "schema-gen[wireviz]"` and Graphviz's `dot` on the PATH. Everything else works without them.
- Building the installer: `packaging/build.ps1` (PyInstaller, Inno Setup; needs a C compiler for the router). CI builds it for
  `v*` tags and publishes it as a release ([.github/workflows/installer.yml](.github/workflows/installer.yml)).
- Frontend development: `cd frontend && npm ci && npm run dev` (proxies `/api` to a running `schemagen app`);
  `npm run build` writes `schemagen/app/static/`; `npx playwright test` runs the end-to-end tests.

Start with the [tutorial](docs/tutorial.md) for the CLI. See also [CHANGELOG.md](CHANGELOG.md),
[docs/ROADMAP.md](docs/ROADMAP.md), [docs/decisions.md](docs/decisions.md) and [docs/api.md](docs/api.md).

## Command line

The CLI predates the app and still works on its own. `schemagen draw examples/demo --scope system -o demo.pdf` draws the demo with the built-in engine.

| command | does |
|---|---|
| `schemagen draw <project> --scope component:VCU [--sheet A3\|A4] -o vcu.pdf\|.svg` | one drawing of a scope (component, connection, harness, selection, subsystem, system) with the built-in engine; no WireViz or Graphviz needed |
| `schemagen draw <project> --manual [--edition review]` | the wiring manual as one PDF, or its review edition |
| `schemagen check-drawings <project> <pdf folder> [--source FILE] [-o report.json]` | the verifier: reads the drawing PDFs back and compares them with the wire list; JSON report and a summary; exits 1 on a hard finding |
| `schemagen draw <project> [X-BH ...] [--all] [--split none\|side\|function\|auto] [--no-render] [--no-interfaces]` | the optional WireViz route: harness drawings, interface drawings for every conductor no harness drawing reaches, coverage report, cut list, continuity / insulation test sheet, `index.html`; needs the `wireviz` extra, `--no-render` skips it |
| `schemagen check <project> [--format text\|json\|sarif] [-o FILE] [--rule ID]` | the rules (severity, objects, fix hint); exits 1 on an error |
| `schemagen fix direction\|names <project> [--apply]` | a reviewable change set (JSON + diff); `direction` makes every wire follow the direction convention; `--apply` stores it in `changes/` |
| `schemagen pinout <project> [--page-breaks]` | pinout and reintegration checklist per component and harness connector (XLSX + HTML), spares included |
| `schemagen wirelist <project> -o wirelist.xlsx` | readable wire list with the project's display names |
| `schemagen template [<project>] -o sheet.xlsx` | the editable workbook with dropdowns (works after upload to Google Sheets) |
| `schemagen labels <project> --update` | label ledger: records labels in use, retires removed ones with a reason (`--retire`, `--reason`) |
| `schemagen diff <A> <B> [--project DIR] [--format text\|json\|html]` | added, removed and changed wires, pins, labels, protection, open items; A and B are folders or git revisions |
| `schemagen changes <project> [--undo]` | list or undo the stored change sets |
| `schemagen app [<project>] [--port 8765] [--host H] [--no-browser]` | the local app; without a project it opens the start screen |
| `schemagen sim <project> [scenario.yml ...] [--faults all] [--infer]` | DC operating point per scenario and the fault sweep; HTML + JSON report in `<out>/sim/`; exits 1 when an expectation fails |
| `schemagen export <project> -o wires.xlsx [--readable]` | the project in the neutral table format: `.xlsx` workbook, a folder of CSVs, `.csv` (wires only) or `.json` (the whole model); `--readable` writes the readable sheet layout |
| `schemagen schema [-o schemas]` | JSON Schemas of the model, the part library and issues |
| `schemagen synth --wires N --seed S -o DIR [--readable] [--clean]` | a synthetic (fictional) project for tests and benchmarks |
| `schemagen palette <project> [--json]` | function class → colour code and hex, for spreadsheets and schematic tools |

`<project>` is a `schemagen.yml` or the folder that holds it. The WireViz route of `draw` produces:

- **Harness drawings** per harness connector, one bundle per far item, each wire labelled with its gauge
  (`RD:L05 · 22`), CAN pairs twisted and shielded. Wide harnesses are split by side or by function.
- **"Continues at"** notes: every wire that ends on a splice, bus, breaker or another harness gets a short next-hop
  note (`L05 → L04 (CB-ECU LOAD), L06 (X-BH 2) [1]`); the full continuation goes into a numbered footnote table and the cut list.
- **Cut list** (CSV) and a **continuity / insulation test sheet** (CSV) between reachable terminals only (splices are
  sleeved, so tests walk through them).
- **index.html**: all drawings in one offline page with a wire-label search.

![demo harness](docs/demo_X-BH.png)

## A project

A project is a folder with a `schemagen.yml` and a wire list. The wire list stays in your own (private) repository;
this repository only holds the tool and a fictional demo. The wire list is either a **table** or **Python row modules**:

```
my-project/
  schemagen.yml
  wires.csv            # a table: CSV, XLSX or JSON, one row per conductor (set `source` in schemagen.yml)
  wirelist/            # ...or Python row modules:
    ss01_power.py      #   R = [dict(id=..., p1=..., p1c=..., p1p=..., p2=..., ..., func=..., bus=..., awg=...)]
    labels.json        #   optional: wire id -> printed label (L05)
    display.py         # optional (both forms): readable names; default in display_default.py
    names.py           # optional: NAMES (id -> wire name)
  cards/               # optional: datasheet interface cards (markdown) for real pin names
```

Row fields (the neutral format, `schemagen export` writes it): `id`, `label`, `name`, `p1`/`p1c`/`p1p` = from device /
connector / pin, `p2`/`p2c`/`p2p` = to, `func`, `bus`, `awg`, `amps`, `st` (status; `Open…` is flagged),
`subsystem`, `notes`. Device strings start with a code (`SP-…` splice, `CB-…` breaker, `GNDB` ground bus, `X-…`
harness connector); the prefixes are set in `schemagen.yml`.

The neutral table is lossless: every input key that has no column of its own is kept in the model's `extra` and gets
its own column on export (`key:json` when it holds lists or numbers). Row-module keys `src` (sources: `DOC p. 4; DOC2 p. 7`),
`zone`, `harn` (harness), `prot` (protective device) and `col` (explicit colour) map to model fields; module-level
`P` (protection), `D` (decisions) and `O` (open items) tables become objects. Plain column names (`from`, `from connector`,
`from pin`, `from side`, `gauge`, `current_A`, ...) and the 0.2 names (`p1`, `p1c`, ...) are both accepted.

Connector-half sides: give them in `schemagen.yml` (`sides: {X-BH: {Cabin half: near, Engine half: far}}`) or in the
table's `from side` / `to side` columns. `near_words` is only a fallback, and every guess is reported as a warning.

A *readable* wire list (display names, connector and pin merged into one text cell) is also accepted since 0.7: the
importer in `importers/readable.py` parses the cells into devices, connectors and pins, and cells it cannot parse become
findings (see [docs/readable.md](docs/readable.md)). The structured neutral table stays the lossless format.

`schemagen.yml` (all keys optional except what your data needs; see [examples/demo/schemagen.yml](examples/demo/schemagen.yml)):

| key | meaning |
|---|---|
| `wirelist`, `cards`, `out` | folders, relative to the yml |
| `source` | table input: `{path, sheet, header_row, columns: {field: column name}}` (see `table.py`) |
| `default_harnesses` | harness connectors drawn when none are named |
| `split`, `split_default`, `split_threshold` | per-harness split mode; `auto` splits by side above the threshold of far items (default 20) |
| `buses`, `bus_prefixes`, `breaker_prefixes`, `splice_prefix` | how device codes map to roles |
| `near_words` | words in a connector-half name that put it on the left (e.g. `cabin`, `half a`) |
| `colours` | function class → WireViz colour. Default: 14 V `RD`, 24 V `YE`, 5 V `VT`, GND `BK`, signal `BU`, CAN_H `GN`, CAN_L `GNWH`. Orange is not used: it is the usual HV colour. |
| `bus_class` | bus name → function class (e.g. `Switched out: 14 V`) |
| `label_class` | wire-label regex → function class, for powered wires whose bus name has no voltage (e.g. `'^T\d': 24 V`) |
| `harnesses` | for projects without `display.py`: `prefix: [name, code, far side]` |
| `cardmap` | fallback for cards without a structured block: `{device, connector, card, table}` regexes |

Optional `<out>/lengths.csv` (`label,length_m`) fills in lengths in the cut list, the bundles and the BOM.

### Datasheet cards

A card is a markdown file in `cards/`. schemagen reads a fenced block marked `yaml schemagen` anywhere in it:

````markdown
```yaml schemagen
device: '^ECU$'                 # regex on the device code in the wire list
connectors:
  - id: J1
    match: '^J1$'               # regex on the wire list's connector field
    part: TE 776286-1
    pins:
      - {n: 1, name: VBAT, type: power_in, v_max: 16, i_max: 5}
```
````

Cards without a block can still be used through `cardmap` (markdown pin tables), but that is fragile; ask whoever
writes the cards for the block.

## Rules

`schemagen check` runs every rule; each finding has an id, a severity, the objects it concerns
(`conductor:W12`, `pin:X-BH//3`, `component:ECU`, ...) and a fix hint. Switch a rule off or change its severity in
`schemagen.yml`: `rules: {duplicate-ends: off, contact-current: warning}`.

| rule | severity | checks |
|---|---|---|
| duplicate-id, duplicate-ends, label-duplicate, label-reused | error / warning | identity: ids, end pairs, printed labels, the label ledger |
| direction | warning | the wire direction convention (below) |
| gauge-protection | error | wire gauge vs breaker / fuse rating, FAA AC 43.13-1B Table 11-3 (`core/data/protection.yml`) |
| contact-gauge, contact-current, dsub-gauge | error | contact AWG range and current per contact from part data; D-sub crimp contacts 20–24 AWG |
| output-conflict, power-ground, required-pin | error / warning | pin types on a net: two outputs, power wired to ground, required pins left open |
| can-terminators, can-nodes, can-stub, can-part-data | error / warning / info | two terminations per bus, node count and stub length (SAE J1939-11, `core/data/can.yml`) |
| open-end, pin-clash, half-naming, side-guessed, gauge-change, class-change | error / warning | harness connector pins (ported from 0.2) |
| open-status, open-item, pin-tbd, gauge-tbd | info / warning | open items and fields still to be decided |
| row-incomplete, column-missing, readable-cell, pin-missing, import-note | error / warning | the sheet itself: rows, columns and cells that are missing or cannot be read (D137) |
| voltage-clash, pin-type-clash, pin-not-in-part, no-power-source | error | wires joined at different voltages, CAN pins swapped or on power, a pin the part does not have, a bus that nothing feeds |
| component-unassigned, component-id-mismatch, owner-ambiguous, zone-crossing, disconnect-zone-mismatch | warning | sub-systems and zones: missing, contradicting or unclear |
| wire-id-duplicate, printed-label-changed, wire-id-provisional, direction-unknown | error / info | Wire IDs, and signals without a clear direction |

Every number from a standard is in `schemagen/core/data/*.yml` with its source, and overridable per project
(`tables: {protection: {breaker: {22: 5}}}`, `tables: {can: {max_stub_m: 0.3}}`).

**Wire direction convention** (`direction:` in schemagen.yml): supply runs source → load; returns run device → where
they return (ground bus, else the supplying unit's ground pin, else a splice); one-way signals run sender → receiver;
CAN runs in bus order from one terminator end, other bidirectional links from the controlling unit outward. Pin types
come from the part cards; breakers, switches and relays fall back to their terminal names (LINE / LOAD, IN / OUT,
COM / NO). `schemagen fix direction` swaps ends in a change set and never touches a label.

**Change sets** (`changes/*.json`) are applied on every load, in order. They are how the app and the fixes edit a
project whatever its source format; commit them like any other file.

## Simulation

`schemagen sim` builds a DC circuit from the model (modified nodal analysis, scipy sparse): every conductor is copper
resistance (Ω/m by AWG × length × temperature factor) plus contact resistance at each pin; breakers and fuses are
small resistances with a trip curve; switch and relay contacts are present when closed and relay coils close their
contacts at pick-up (iterated to a fixed point, oscillation reported). Sources and loads come from the part cards:

```yaml schemagen
kind: battery
source: {v_oc: 13.2, r_int: 0.02}            # DC/DC: {v_out, i_limit, r_out, efficiency}
load: {model: constant_power, p_w: 12, v_min: 9}   # or constant_current (i_a) or resistive (r_ohm)
trip_curve: [[1.15, 3600], [2, 12], [10, 0.02]]    # breakers / fuses: multiple of rating -> seconds
```

Lengths come from `lengths.csv` (measured), then the conductor's `length_m` (design), then zone-to-zone estimates
(`zones: {CB: {xy: [1.5, 0]}}`), then a default; every parameter is marked measured / datasheet / design / estimated /
assumed and every result lists the assumptions it rests on. Defaults and their sources: `schemagen/core/data/sim.yml`,
`wire.yml`; override them under `sim:` and `tables:` in schemagen.yml.

Scenarios are YAML files in `<project>/scenarios/` (`set` switch / relay / breaker / load states, `faults` short /
open / fail, `expect` `powered`, `max_drop_V`, `min_voltage`, `no_trip`); see `schemagen/sim/report.py`.
`--faults all` shorts every powered node to ground and reports the prospective current, the device that trips first
and when, wire survival (I²t, IEC 60364-4-43 k), the interrupt rating and selectivity. A design check, not certification evidence.

## The app's server

`schemagen app` starts a FastAPI server (127.0.0.1 only, no telemetry, assets bundled in the package) that serves the
React + TypeScript frontend from `schemagen/app/static/`. The desktop window (`schemagen/desktop.py`) wraps the same
server in a pywebview window. The endpoints the frontend uses are in [docs/api.md](docs/api.md). The endpoints of the
0.5 multi-page app (`/api/index`, `/api/object`, `/api/graph`, `/api/sim/*`, `/api/drawings*`, `/api/diff`) are still
served for tests and power users; the 1.0 frontend does not call them.

## Code map

| module | role |
|---|---|
| `core/model.py` | the typed model (Pydantic v2): conductors, components, connectors, parts, protection, decisions, open items, ledger; JSON Schemas in `schemas/` |
| `core/config.py` | `schemagen.yml` → `Config` |
| `core/load.py`, `core/build.py` | pick the importer, resolve labels / classes / sides, derive components and protection |
| `core/net.py` | typed connectivity (union-find); breakers and switches are elements, not connections |
| `importers/` | row modules, tables (XLSX / CSV / CSV folder / JSON), the readable sheet, WireViz YAML, part cards |
| `exporters/` | neutral table (workbook / CSV folder / CSV), JSON model, pinout, readable wire list, sheet template |
| `core/rules.py`, `core/context.py`, `core/direction.py` | rules engine, shared analysis (pin types, protection regions, CAN buses), direction convention |
| `core/changes.py`, `core/diff.py`, `core/ledger.py` | change sets, project diff (folders or git revisions), label ledger |
| `core/tables.py`, `core/data/` | cited reference tables (protection, copper, CAN, simulation defaults) |
| `renderers/` | interface drawings, the WireViz command runner (parallel batches) |
| `drawing/`, `verify/` | the wiring-diagram engine (layout, routing, geometry JSON, SVG / PDF) and the independent drawing verifier |
| `app/routes.py`, `core/contacts.py` | the wiring between two parts, followed terminal by terminal; which terminals a switch or relay joins |
| `core/wdm.py` | sub-systems, zones, bundles and Wire IDs |
| `app/server.py`, `app/workspace.py`, `app/drawing.py` (the older per-pin run drawing), `app/userdata.py`, `desktop.py`, `frontend/` | the local app: FastAPI server, the main screen and cards in one call, per-user settings, the desktop window, and the React + TypeScript frontend (built into `app/static/`) |
| `packaging/` | Windows installer: PyInstaller spec, Inno Setup script, `build.ps1`, smoke test, third-party notices |
| `sim/overlay.py`, `core/fit.py` | the app's Simulate overlay (one status and reason per object); the one sentence for a wire that does not fit its protective device |
| `sim/engine.py`, `sim/build.py`, `sim/api.py`, `sim/report.py` | MNA solver (Newton, relays, current limits), model → circuit with provenance, operating point / expectations / fault sweep, report and CLI |
| `renderers/project.py`, `renderers/wirenet.py` | the loaded project as 0.2-style wire dicts and net queries, for the drawing code |
| `drawing.py`, `outputs.py`, `cards.py`, `project.py`, `net.py`, `palette.py`, `config.py`, `table.py`, `styles.py` | 0.2 import paths, kept as re-exports |
| `core/classes.py` | function class, wire colour, gauge |
| `importers/cards.py`, `importers/display.py` | pin names from card blocks (or markdown tables); default readable names |
| `renderers/harness.py`, `renderers/checks.py` | WireViz document for one harness connector or one part of it; its 0.2 checks |
| `exporters/documents.py`, `exporters/palette.py` | YAML, footnotes, cut list, test sheet, checks, index page; the palette |
| `cli/` | `schemagen` command (`cli/draw.py`, `cli/commands.py`) |

## Why WireViz 0.4.1 (and not Filare)

This is about the optional WireViz route of `draw`; the default drawings come from the built-in engine (see above).
Short version: WireViz renders everything this needs; Filare 1.6.0 (its fork) drops notes on simple nodes and
wires without a length from the BOM, and does not install cleanly. Details in [docs/history/wireviz-evaluation.md](docs/history/wireviz-evaluation.md).
The generator emits plain WireViz YAML, so the renderer stays replaceable.

## Licence

MIT (see `LICENSE`). WireViz (GPL-3.0, the optional `wireviz` extra) is never imported by schemagen: it writes WireViz YAML and runs the separate
`wireviz` command (a test checks this). The Windows installer does not contain WireViz or Graphviz (D72).
