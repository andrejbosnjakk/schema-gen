# Decisions

One entry per choice: what was chosen and why. Numbers are stable (code and tests refer to them) and the entries are in the order they
were written, so an early one may have been changed by a later one. Find the subject here, then read only those entries
(`grep -n "^## D126" docs/decisions.md`). A new entry gets the next number and a place in this index.

## Index

| subject | in force |
|---|---|
| Model, tables, change sets | D4 D5 D6 D7 D8 D10 D26 |
| Readable sheet, component list | D36 D123 D124 D131 D136 D137 |
| Rules and checks | D9 D11 D12 D13 D32 D33 D35 D40 D97 D98 D99 |
| Sub-systems, owners, zones, Wire IDs | D120 D121 D122 D125 D126 D128 D129 D130 |
| Drawing engine | D106 D108 D109 D110 D111 D112 D114 D115 D116 D119 D132 D134 D138 D139 D140 D141 D143 D144 D145 |
| What a drawing or manual shows | D113 D117 D120 D125 D126 D127 D130 |
| Contacts of switches and relays | D132 |
| The verifier (`check-drawings`) | D110 D133 D135 D138 D139 D140 D141 D145 |
| Simulation | D14 D15 D16 D18 D19 D29 D44 D45 D48 D75 D84 D86 D96 |
| App: screens and behaviour | D42 D49 D50 D51 D53 D55 to D58 D76 to D80 D82 D87 D88 D95 D105 D131 D143 D147 |
| App: server, errors, session | D22 D24 D46 D47 D100 D104 |
| Look, tour, example project | D43a D60 to D68 D90 to D94 |
| Checklists, assurance report | D30 D102 D118 |
| Packaging, licences | D21 D23 D25 D70 to D74 D107 D146 |
| Synthetic projects, tests | D2 D3 D17 D79 D89 |

Changed later, wholly or in part:

| entry | what no longer holds | see |
|---|---|---|
| D20, D39 | the Cytoscape graph and the workspace shell | D41, D42 |
| D41 | dagre for the layout | D56 |
| D54, D83 | a bundle's label and what a click on it opens | D106 |
| D69 | eight tour steps; there are five | CHANGELOG 1.3.0-rc1 |
| D81, D103 | editing in cards | D131 |
| D85 | the summary as a panel on the canvas | D95 |
| D96 | Simulate starts at once with inferred batteries; it asks first | CHANGELOG 1.3.0-rc1 |
| D101 | drawings need Graphviz and WireViz; only the old WireViz route does | D107, D113 |
| D113 | what a selection may hold and draws | D117, then D127 |
| D114 | table rows for wires behind a summary flag | D116 |
| D121 | feeders take the sub-system of their sources; a trunk to a shared splice is ambiguous | D126, D129 |


## D1. Branch name
- Context: the task asks for `dev/0.5`; the session that did the work may only push to `claude/schema-gen-upgrade-fxrgwk`.
- Choice: all milestones are committed on `claude/schema-gen-upgrade-fxrgwk`; the pull request goes from there to `main`.
- Why: pushing to another branch was not permitted in that session. Rename the branch on merge if wanted.

## D2. Synthetic project format
- Context: M0 needs fictional projects of any size that also run on 0.2 for the baseline.
- Choice: `schemagen synth` writes the 0.2 row-module format (ss??_*.py with `R`, plus `P`, `D`, `O`), labels.json,
  cards with ```yaml schemagen blocks, lengths.csv and scenarios/. Extra keys (`src`, `zone`, `harn`, `prot`, `col`,
  `legacy`) and the P/D/O tables mirror what real lists carry. The exact wire count is reached with structure ground
  straps at the end.
- Why: the same files measure 0.2 and every later version, and exercise the lossless import.

## D3. Synthetic harness halves
- Context: 0.2 guesses connector-half sides from `near_words`.
- Choice: synthetic halves are named after their zones (`Front half`, `Cabin half`) and the sides are given only as
  the explicit `sides:` map that 0.3 reads. 0.2 ignores the map, so its baseline shows the guessing problem
  (every half is "far": 651 false open-end findings on synthetic 1k).
- Why: it reproduces the failure seen on the private list with fictional data.

## D4. Plain column names in the neutral table
- Context: "the workbook a team edits is the neutral table itself, with plain column names"; 0.2 used `p1`, `p1c`, ...
- Choice: the exporter writes plain names (`from`, `from connector`, `from pin`, `from side`, `gauge`, `current_A`,
  `length_m`, `sources`, ...). Importers accept both the plain names and the 0.2 names (and `col`, `color`, `harn`,
  `prot`, `src`), so every 0.2 table still loads.
- Why: readable for a student team, backward compatible for everybody else.

## D5. What "lossless" means for empty values and whitespace
- Context: a spreadsheet cell cannot tell an empty string from a missing key, and table importers strip cells.
- Choice: extras with `None` or an empty/blank string are not stored; text extras are stripped. Non-text extras
  (numbers, lists, dicts, booleans) are written as JSON in a `key:json` column and read back with their type.
  A value in a numeric field that is not a number (`amps: "~3"`) is kept as text in `extra` with a warning.
- Why: nothing that carries information is dropped, and import → export → import is exactly equal (property-tested).

## D6. Resolved fields are stored in the model
- Context: label, name, function class, CAN polarity, palette colour and connector sides are derived from
  labels.json, names.py, the config and the display module.
- Choice: the model stores both the input (`cls`, `colour`, `p1side`...) and the resolved value (`kind`, `can`,
  `colour_code`, `Terminal.side`). The table exporter writes inputs (and label, name); sides are written only when
  they were not guessed, so a guess stays a guess (with its warning) after a round trip.
- Why: every view reads one value, and the round trip stays exact.

## D7. A single CSV holds the wires only
- Context: 0.2 `export -o wires.csv` wrote one CSV.
- Choice: `.csv` still writes only the Wires table, with a warning naming the tables left out; `.xlsx` and a folder
  are the lossless table forms, `.json` the lossless model form.
- Why: backward compatible, and the loss is never silent.

## D8. Rows without an id
- Context: 0.2 skipped any row missing id, p1 or p2 (section headers).
- Choice: a row with no id and not both ends is a section header and is skipped; any other incomplete row is a
  validation error naming file, row and column.
- Why: section headers keep working, a half-filled wire row is no longer dropped silently.

## D9. Protection regions end at buses
- Context: the gauge rule needs the conductors each breaker or fuse protects.
- Choice: a region starts at the device's load-side terminal and follows splices, harness pins, shared device pins
  and switch / relay contacts (from part data); it ends at loads, other protective devices and buses. Feeders from a
  bus bar to a breaker's line side are therefore not checked against the upstream main breaker.
- Why: checking panel feeders against the main breaker would flag every bus-fed breaker; real panels size or
  short-link them separately. A project that wants them checked can model the bus as a splice.

## D10. Edits are change sets applied on load
- Context: the app, `fix direction` and future assistants must edit projects whose source may be Python row modules,
  a CSV, a workbook or a JSON model; edits must be reviewable and git-friendly, with undo.
- Choice: an edit is a JSON change set in `<project>/changes/NNNN-*.json` (set / add / delete by conductor id, with
  the old value). Loading applies them in order; a value that is neither old nor new is a conflict and is reported.
  Undo removes the last file. `fix direction` writes its change set and a diff to `out/changes/` and stores it only
  with `--apply`.
- Why: one mechanism for every source format, nothing is edited silently, and history lives in git.

## D11. CAN direction start
- Context: "CAN in bus order from one terminator end" does not say which end.
- Choice: `direction.can_start` can name the end; otherwise the terminator end that most conductors already agree
  with is used (ties: the first by component id).
- Why: a consistent bus order is what matters for review; the choice that changes fewest rows is the least noisy.

## D12. Rule ids are names
- Context: rules need stable ids for config switches, SARIF and the app.
- Choice: kebab-case names (`gauge-protection`, `can-terminators`) instead of numbers.
- Why: readable in schemagen.yml and in findings, and stable.

## D13. Wires lighter than the protection table
- Context: AC 43.13-1B Table 11-3 stops at 22 AWG.
- Choice: a lighter wire is held to the 22 AWG limit (5 A), and the message says so.
- Why: conservative; a 24 AWG wire on a 10 A breaker must not pass silently.

## D14. Fault sweep: loads as their operating-point resistance
- Context: shorting every node with constant-power loads in a full Newton solve took 57 s on synthetic 1k and did
  not converge for 159 faults (constant-power loads have no physical meaning near 0 V).
- Choice: the sweep linearises the circuit at the scenario's operating point (each load becomes the resistance it
  has there; relays hold their settled state), factorises once, and solves every short as a rank-1 update
  (Sherman–Morrison). Current-limited sources switch to their limit when the short pushes them over it.
- Why: short-circuit practice (IEC 60909) neglects load current; the fault current is set by sources and wiring.
  The sweep now takes 0.6 s on 1k and 13.5 s on 5k. The assumption is listed in every sweep result.

## D15. Current-limit modes change only between converged solves
- Context: with constant-power loads a current-limited DC/DC has two consistent solutions (in limit at low voltage,
  out of limit at nominal voltage); switching modes during Newton locked it into the low one.
- Choice: Newton converges for a fixed set of source modes; only then a source over its limit switches to constant
  current (and back, at most five times). Steps are damped to 2 V per iteration and halved when they reverse.
- Why: it finds the nominal operating point, which is the one a real converter starts into.

## D16. Assumed contact resistance by gauge
- Context: one assumed 5 mΩ per contact made 100 A battery feeds through two harness connectors drop 3 V.
- Choice: without part data, contact resistance is assumed by the gauge it carries (0.3 mΩ for 4 AWG up to 5 mΩ for
  20 AWG and lighter; `sim.contact_resistance_by_awg`), and listed as assumed.
- Why: power contacts are larger; the values are typical orders of magnitude and overridable.

## D17. Synthetic power topology scales with size
- Context: one battery feed and one bus could not supply 1k or 5k projects' loads at all (no DC solution exists).
- Choice: `schemagen synth` creates a 14 V bus (with its own 100 A main breaker from the battery) per 16 breakers,
  a 24 V bus with its own DC/DC per 6 breakers, a relay-control breaker per 18 coils, and parallel battery returns
  (marked `parallel: true`). Battery internal resistance scales with the number of buses.
- Why: a synthetic vehicle should be electrically feasible so the simulation metrics mean something.

## D18. numpy and scipy are core dependencies
- Choice: both (BSD) are installed with schemagen; `schemagen[sim]` remains as an empty extra.
- Why: the app's simulation dashboard needs them, and a second install step is a trap for student teams.

## D19. Voltage drop to a load
- Context: `max_drop_V` needs a reference voltage.
- Choice: drop = voltage of the nearest bus or source terminal upstream of the load's supply pin (breadth-first
  over conductors, breakers and closed contacts) minus the voltage across the load (supply pin minus return pin), so
  the return path counts.
- Why: it is the wiring drop a designer budgets, without needing a source per load.

## D20. System graph with Cytoscape.js and its built-in layouts
- Context: the task suggests "Cytoscape.js or React Flow with ELK layout"; ELK (elkjs) is EPL-2.0, which the licence
  rule does not allow.
- Choice: Cytoscape.js (MIT) with its built-in `cose` layout (`concentric` above 300 nodes). The graph shows buses,
  breakers, sources, controllers and harness connectors by default, every component on request.
- Why: permissive, no extra layout dependency, fast enough for synthetic 5k.

## D21. Licence check scope; MPL-2.0 test tools
- Context: hypothesis (property tests) and axe-core (accessibility tests) are MPL-2.0, and the task requires both.
- Choice: `tools/check_licences.py` checks what ships: the Python install closure of schemagen and the npm
  production dependencies bundled into the frontend. Test-only tools (pytest, hypothesis, ruff, mypy, Playwright,
  axe-core, Vite, TypeScript) are not shipped and are not counted. WireViz (GPL-3.0) is reported as an external command.
- Why: MPL-2.0 is file-level copyleft and nothing of those tools is distributed with schemagen.

## D22. The app loads the whole index once
- Context: cold start ≤ 3 s and net highlight ≤ 100 ms on 5,000 wires.
- Choice: `/api/index` returns every conductor, component, connector, harness, net and finding in one cached,
  gzipped JSON document (2.4 MB raw for 5k); search, pins and net membership are derived in the browser; object pages
  are fetched on demand. The server listens at once and loads the project in a background thread while the browser
  fetches the bundle.
- Why: one round trip, then every interaction is local: net highlight takes 20–30 ms on 5k.

## D23. Built frontend assets are committed
- Context: "the built assets ship inside the wheel, so Node is not needed at runtime"; `pip install -e .` from a
  clone should work too.
- Choice: `frontend/` builds into `schemagen/app/static/` and that output is committed (180 kB gzipped); CI rebuilds
  and fails when the committed output is stale.
- Why: no Node for anyone who only installs or runs schemagen.

## D24. No telemetry, even from the web framework
- Context: FastAPI 0.16x ships OpenTelemetry instrumentation (it exports only when OTLP variables are set).
- Choice: the app passes `telemetry={tracing, metrics, logs, operation_spans: False, auto_configure: False}` and
  excludes every request; the server binds to 127.0.0.1; the frontend loads nothing from the network.
- Why: wiring data is often under NDA; nothing may leave the machine.

## D25. Distribution name `schema-gen`
- Context: release prep asks to check the PyPI name; `schemagen` is taken (another project, version 1.0.5).
- Choice: the distribution is `schema-gen` (free when checked); the import package and the command stay `schemagen`.
- Why: no code or user command changes; only `pip install schema-gen`.

## D26. Package layout and 0.2 import paths
- Choice: code lives in `core/`, `importers/`, `exporters/`, `renderers/`, `sim/`, `app/`, `cli/`; the 0.2 module
  paths remain as one-line re-exports.
- Why: backward compatible for anyone importing schemagen modules directly (the 0.2 tests still do).

## D27. Tutorial edits without sed
- Context: the tutorial changed `wires.csv` with `sed -i`, which Windows does not have; `cmd /c` also runs only the
  first line of a multi-line block.
- Choice: an `<!-- edit: path -->` marker with `old  ->  new` lines (find and replace in any editor; the test applies
  them in Python); the test joins a run block's lines with `&&`, which bash and cmd both understand.
- Why: the tutorial stays tested on both platforms, and a reader on Windows can follow it as written.

## D28. Tuple entries in row-module tables
- Context: row modules may give `P`, `D` and `O` as tuples; 0.5 kept only dicts and dropped the rest silently.
- Choice: tuples are zipped with `tables.<table>.fields` from schemagen.yml (defaults: decisions `id, title, decision,
  rationale, reference`; open items `id, text, owner`; protection `id, rating, panel, loads`). Fields the model has no
  slot for (title, rationale, reference) go to `extra` and so survive export. A tuple longer than the field list, or
  an entry that is neither dict nor tuple, is a load warning naming file, table and index.
- Why: the `tables:` key already holds per-project overrides; `fields` is a key no cited table uses, so the two do
  not collide. A shorter tuple is accepted (the missing fields stay empty).

## D29. Simulating without part data
- Context: without battery, source or load part data `schemagen sim` reported `pass` on an empty circuit.
- Choice: a circuit with no source or no load is not a result: the CLI lists what is missing and exits 2, the report
  shows it and the scenario is not ok. `--infer` (or `sim: {infer: true}`) adds sources for devices matched by
  `sim.sources` (regex -> kind battery/dcdc, v_oc / v_out, r_int / r_out, i_limit; defaults `^BAT` and `^DCDC` in
  core/data/sim.yml); without a voltage the highest nominal bus voltage ("14 V") on the device's conductors is used,
  and only those conductors are its output. A DC/DC's input current is not modelled. Loads come from the conductor
  `current` field, as before. Every inferred value is an "assumed" entry in the report.
- Why: the simplest model that gives an operating point and a non-empty fault sweep from a wire list alone, and it
  never hides that the numbers are assumptions.

## D30. Pinout as a reintegration checklist
- Choice: one row per conductor end, so each conductor is listed exactly twice; splices, buses and harness
  connectors get their own blocks (their ends are listed there). Columns: connector/half, pin, pin name, wire label,
  wire name, gauge, colour, far end (display names, codes where there is none), then empty `connected`,
  `continuity`, `initials`. The far end continues through splices and harness pins only, away from the row's own
  end, and stops at devices, breakers and buses (so a breaker never appears twice and a row never names itself).
- Print: one sheet, each block with its own title and header row, A4 landscape, fit to one page wide;
  `schemagen pinout --page-breaks` starts each component on a new page. Excel repeats only one title-row range per
  sheet, so a block longer than a page does not repeat its header on the next page.
- Why: one sheet is what gets printed and ticked off; one sheet per component would need 200+ tabs on a real list.

## D31. Project hooks get the protection table as written
- Context: D28 turned `P` tuples into dicts, so a project's `display.set_protection(P)` that indexes tuples broke.
- Choice: with row modules, `set_protection` receives the modules' `P` entries unchanged (tuples stay tuples, dicts
  stay dicts); with a table source it receives the rows as dicts, as before. Extra tuple fields stay in the
  protective device's `extra` and so in the export's Protection sheet (a test round-trips ten-field tuples).
- Why: existing display.py files keep working without edits; a table source never had tuples to give.

## D32. Direction rule without pin data
- Context: on a list without part data the rule flagged bonds to structure and returns that run splice → harness →
  ground stud (it took the nearest splice as the return's target), and never judged one-way signals.
- Choice: `direction:` patterns (regex on device code or name), with defaults:
  - `bond` (`\bbond`, `structure`, `airframe`, or conductor class `bond`): no direction, never flagged;
  - `ground_points` (`^GND`, `\bground\b`, `earth`): where a return ends when the net has no ground bus; tried after
    buses and before the supplying unit's ground pin and splices;
  - `senders` (`^SW-`, `switch`, `sensor`, `\bmic`) and `receivers` (`{device: driver, function: low.?side}`) type
    untyped signal ends; a `{device, function}` entry also needs a conductor there whose function text matches.
  Signal wires still without a direction are one `direction-unknown` info finding with the count.
- Why: the smallest set of fallbacks that covers the cases seen, all overridable; a pattern that is wrong for a
  project is replaced in its schemagen.yml rather than in code.

## D33. CAN checks without card data
- Context: without CAN pin data every device on a CAN net was "unknown" and the termination check was skipped, so a
  list without cards got no termination or node-count findings (and terminator plugs counted as nodes).
- Choice: a device without CAN pin data whose code or name matches `tables.can.terminator_pattern` (default
  `^R-CAN|terminator|120 ?(Ω|ohm)`) is a termination; every other device on the net is a node (from its stub
  conductor). The termination check is skipped only when no termination is known at all, since an unknown node may
  be terminated inside; otherwise its fix text says so. `can-part-data` (info) names what was inferred.
- Stub limit: `max_stub_m_by_bitrate` (250 kbit/s: 1 m from SAE J1939-11; 500 kbit/s and above: about 0.3 m, the
  ISO 11898-2 design guideline) at `bitrate_kbit` (default 250), one rate per project; `max_stub_m` set in the
  project still wins.
- Why: a bit rate per project is what real lists state; per-bus rates can come later if a project needs them.

## D34. Display names in the app
- Choice: the app shows a component's display name (from display.py, DISPLAY or the default), with its code in
  brackets when the name does not contain it, in the wire table, object page titles and links, and graph labels.
  The code stays in tooltips and in URLs and `data-pin`, so links and tests do not depend on names. Pin cells that
  may be cut off carry the full text in `title`. The wire table's column chooser is kept per browser
  (localStorage, optional).
- Why: names are what people read; codes are what the data joins on.

## D35. Citation status
- Choice: `docs/citations.md` lists every value in `core/data/` with its clause and a status: *definition* (defined
  constants and formulas) or *to verify* (written from memory of the document, not yet checked against a copy).
  Nothing is marked verified until someone has checked it against the current edition.
- Why: the tool cannot check standards it does not hold; the list makes the check a short, explicit task.

## D36. The readable sheet
- Context: the team's source of truth is a hand-edited sheet with plain device names and free-text connector / pin
  cells; the tool could not read it.
- Choice: a separate importer (`importers/readable.py`, docs/readable.md) that keeps every original cell in the
  conductor's `extra.readable`, so an unedited sheet exports cell for cell; codes are generated from the kind and
  name and registered in the in-memory config (prefixes, harness connectors, sides) so the model builder needs no
  changes. Unparseable cells are a rule finding (`readable-cell`), not a load error, so a half-finished sheet still
  loads. Near-duplicates are a load warning plus `schemagen fix names` (a change set), never merged silently.
- Limits: empty rows and a component header with no wires under it are not written back; a relay coil terminal
  (`coil +` / `coil -`) is typed as a load / return everywhere, not only in readable sheets.
- Why: the sheet stays the team's file; schemagen reads it, checks it and proposes edits as change sets.

## D37. CLI output on Windows pipes
- Choice: when stdout / stderr are not UTF-8 (a Windows pipe is cp1252), characters it cannot encode (→, −) are
  printed as `?` instead of raising UnicodeEncodeError.
- Why: a check that crashes while printing its findings is worse than a `?`.

## D38. An item's interface drawing has all its wires
- Context: interface drawings were a set cover, so each conductor appeared once; a device's grounds were only on the
  ground-bus drawing and its harness wires only on the harness drawing.
- Choice: every device, breaker or bus with a conductor outside the harness drawings gets a drawing with every
  conductor on it; a conductor that is on another drawing too is labelled "(also on X-BH, IF-GNDB)". Splices are only
  drawn for what is still undrawn. Items whose conductors all run through harness drawings get no drawing of their
  own (as before).
- Why: a drawing that misses a device's ground is read as "no ground"; repeating costs a few drawings.

## D39. The workspace shell
- Choice: Blueprint 5 (`@blueprintjs/core`, Apache-2.0) for icons, buttons and hotkeys (`HotkeysProvider`,
  `useHotkeys`; `?` shows the list), not for the tree or the Omnibar: the navigator is plain nested lists with
  `aria-expanded` buttons, and the Omnibar is the existing Ctrl K palette with commands added (after `>`, or when the
  box is empty) so its listbox / option roles and the two-click measurement stay as they were. The page keeps one h1
  (the canvas); panels use h2 / h3. Panel visibility is kept per viewer in localStorage.
- Hotkeys: Ctrl K Omnibar, Alt 1-6 views, `[` navigator, `]` inspector, Shift P problems, Shift T theme.
- Why: Blueprint's Tree and Omnibar would bring their own ARIA patterns to re-check with axe for little gain; the
  bundle stays at a third of its budget.

## D40. Fewer false CAN and direction findings (real readable sheet)
- CAN terminations: a T-piece (`T-piece`, `tee` in the name) is a splice, so a terminator after a chain of T-pieces is
  on the bus the chain carries; a jumper between two pins of one device named like a termination ("CAN termination:
  jumper pin 28 to pin 45") counts as that device's termination.
- Direction: no direction for terminator leads (CAN stubs stay in bus order), loops (`direction.loops`: names with
  loop / E-STOP; `direction.loop_devices`: every conductor on a net with an E-STOP), and jumpers on one device. A
  return that reaches no ground bus or ground point and continues through a harness connector is not judged. When a
  supply (or signal) net has loads (receivers) but no source (sender), only the conductors that reach a load are
  judged: a feed from a bus to an untyped terminal has no known direction.
- Why: each case was a false warning on the real sheet; the seeded fault corpus still finds every flipped conductor.

## D41. System canvas: React Flow and dagre
- Choice: `@xyflow/react` and `@dagrejs/dagre` (both MIT; elkjs is EPL and was ruled out). Edges point from the lower
  power rank to the higher one so dagre lays the system out left to right; the `tight-tree` ranker, because network
  simplex took minutes on the synthetic 5k graph. The React Flow attribution stays visible.
- Limits: the 5k main view has about 98 000 straight-line crossings (hub buses and harness connectors); grouping by
  subsystem or zone is the next step if it is used at that size.

## D42. 1.0: one screen, one idea
- Context: the owner's first real use of the 0.7 app: it felt overloaded and sloppy, drawings failed with a 500, the
  simulation said "pass" with unpowered 14 V buses, the wire table scrolled sideways.
- Choice: the engine stays; the UI is rebuilt around "drop your wire sheet → see the whole system as one diagram →
  see what is wrong → press Simulate". Drawings, simulation, diff and revisions are no longer views: harness drawings,
  pinout and the fault sweep are Export options. The shell, navigator, Omnibar commands and hotkeys leave the default UI.
- Work is split into five streams (A engine and API, B main screen, C design system, D example project and tour,
  E desktop packaging), each in its own git worktree and branch `dev/1.0-<stream>`, merged by the lead into `dev/1.0`.
  The contracts come first: `docs/api.md` (A ↔ B), `docs/design-tokens.md` (C → B), `docs/tour.md` (B ↔ D).
- Why: one clear path a new user can follow in ten minutes matters more than feature count.

## D43a. The logo is black and white (owner's decision)
- Choice: the logo is the owner's bolt mark (`logo_bolt.svg`: a lightning bolt drawn as one wire between two round pin
  nodes), used as given, strictly black and white: near-black `#111418` on light backgrounds, white on dark. The app
  icon is the white mark on a near-black rounded tile (the black mark on a white tile only where a light icon fits
  better). Every icon (.ico, PNG sizes, window, installer, start screen) is generated from that one SVG. The rest of
  the UI keeps its accent colour.

## D60. Design tokens: one accent, cool neutrals, designed dark
- Choice: accent blue `#2f5fd0` (dark `#6d8ff0` with near-black text on it); neutrals are a slightly cool grey ramp
  (light: `--canvas #f6f7f9` under white surfaces; dark: elevation by lightness, `--canvas #111316` < `--bg #17191d` <
  `--surface #1d2025` < `--surface-2 #25282e`). Status colours are darker in light (`#1d7a43`, `#a15c00`, `#c8323c`) so
  they work as text on their soft fills, lifted in dark. Only popups and menus have a shadow.
- Check: `node frontend/src/theme/contrast.mjs` verifies `--text` / `--text-2` ≥ 4.5:1 on every background, the accent
  and on-accent ≥ 4.5:1, and status ≥ 3:1 on soft fills and surfaces, in both themes.

## D61. Inter, bundled
- Choice: `@fontsource-variable/inter` (OFL-1.1), imported by `src/theme/index.ts`; Vite bundles the woff2 files, so no
  font is fetched from the network. `tools/check_licences.py` now allows `OFL` (a font licence that permits bundling
  and redistribution with software). Base 13 px, `cv05` on (a tailed lowercase l, so wire ids like l1 / I1 / 11 read
  apart).

## D62. Base styles, motion and component classes
- Choice: `base.css` (element defaults, one `:focus-visible` ring, thin token-coloured scrollbars, motion classes) and
  `components.css` (`.btn`, `.input`, `.badge`, `.card`, `.dialog`, `.menu`, `.kbd`, `.divider`, `.tooltip`) so screens
  share one look without a component library. Motion animates transform and opacity only (no layout jumps),
  150-200 ms ease-out; `prefers-reduced-motion` turns animations and transitions off.

## D63. Icons are hand-drawn
- Choice: 18 component-kind icons (`KindIcon`) and 25 UI icons (`Icon`), 16 x 16, 1.5 px round strokes in
  `currentColor`, written as SVG paths in `icons.tsx`; no icon library. Electrical kinds follow IEC symbols where one
  fits at 16 px (breaker: switch with a cross, lamp: circle with a cross, motor: M in a circle, ground, fuse).

## D64. Logo and app icons from one SVG
- Choice: `Logo` inlines `logo.svg` (`?raw`) so the mark's `currentColor` follows `--logo` (D43a). `make_icons.py`
  (dev-only, Pillow) reads the polyline, stroke and pin circles from that SVG and draws the white mark on a `#111418`
  rounded tile: `packaging/assets/icon.ico` (16-256) and `icon-16/32/48/256/512.png`, supersampled 8x.
- At 16 and 24 px the wire is drawn 1.45x and 1.25x thicker and the mark fills 80 % of the tile (72 % from 32 px): at
  the original weight the 16 px wire is about one pixel and blurs; thickened it reads as the bolt.

## D65. The 1.0 example: a fictional electric aircraft
- Choice: `examples/aircraft`, the Kestrel E2 demonstrator, 121 wires in the readable layout, with a 14 V main and
  essential bus, two 14 V batteries, a DC-DC converter from a 400 V pack stub, firewall and wing-root connectors, one
  terminated CAN bus, avionics, lights, the motor controller's LV side and sensors. The HV side is a single stub (two
  wires) so the example stays about LV wiring, which is what the rules and the simulation check.
- Why: the tour and a first-time user need a project that looks like theirs (a sheet, not Python wire lists) and is
  small enough to read in one screen; the demo vehicle stays for the 0.2 tests.

## D66. Exactly three deliberate mistakes, everything else clean
- Choice: an undersized wire (W045, 22 AWG on the 10 A landing-light breaker), an oversized breaker (CB-XPDR 15 A on a
  1.5 A transponder, 20 AWG) and a bus with loads and no feed (the cabin bus). Any other finding was fixed in the data,
  not the code; `check` leaves two `gauge-protection` errors and one info (antenna coax has no direction).
- Today `gauge-protection` catches both 1 and 2 (the wire is lighter than the breaker allows); the 1.0 overlay tells
  them apart (wire too small vs breaker oversized). No rule catches 3: the simulation shows the bus at 0 V but `sim`
  still says pass; stream A's overlay flags it. The test pins the ids so the tour texts stay true.
- Update (D97): still three mistakes; the `no-power-source` rule now reports the third in `check` and the app's Issues too.

## D67. The example sheet is generated, and byte-reproducible
- Choice: `examples/aircraft/make_sheet.py` writes `wires.xlsx` from rows in the script (openpyxl only); the zip entry
  times and the document's modified time are fixed, so the same rows give the same bytes, and a test checks the
  committed sheet against the script.
- Why: a binary sheet in git is unreviewable; the script is the reviewable source, the xlsx is what users open.

## D68. Example card data: only what the simulation needs
- Choice: cards for sources (v_oc / v_out, r_int), a generic SPST card for every `SW-` switch, the battery contactor's
  coil and contacts, constant-power loads with v_min for the avionics, motor controller and BMS, and CAN pin types
  (terminations as `kind: terminator`). Lights, pump and cabin loads stay as currents from the sheet (assumed). Signal,
  RF and sensor-supply rows have no current, so the simulation does not read sensors and antennas as loads.
- Why: without switch and contactor cards the simulation sees open circuits; without the rest it still runs.

## D69. Tour steps follow the example's findings
- Choice: eight steps (diagram, a component card, its contents, Issues, Wires, Simulate, + Source, Import), each naming
  the real finding it shows (W045, CB-XPDR, the 0 V cabin bus) instead of generic help; listed in docs/tour.md.
- Why: a tour that points at a real mistake teaches what the tool is for in the first minute.

## D70. Desktop app: pywebview window around the local server
- Choice: `schemagen/desktop.py` starts uvicorn on a free 127.0.0.1 port in a thread, waits for `/api/health`, opens a
  pywebview window titled "schemagen" (maximised, minimum 1280 × 720, black-and-white bolt icon), and stops the server
  when the window closes. pywebview (BSD-3-Clause) uses the WebView2 runtime that ships with Windows 10/11, so nothing
  else is installed and no browser tab opens. Logs go to `%LOCALAPPDATA%\schemagen\logs\schemagen.log`
  (`SCHEMAGEN_HOME` overrides the folder); a startup failure is a native error dialog that names the log.
- Without a project argument it uses the server's start screen when `create_app(None)` is accepted; until then it
  copies the bundled example to `%LOCALAPPDATA%\schemagen\projects\Example aircraft` and opens that copy. It sets
  `SCHEMAGEN_EXAMPLE` to the bundled example. Web storage persists in `%LOCALAPPDATA%\schemagen\webview`.
- Why: the owner's users are not programmers: double-click, a window, no terminal, no Python or Node.

## D71. PyInstaller onedir, Python 3.14
- Choice: one onedir bundle (`packaging/schemagen.spec`), windowed, no UPX. Onefile would unpack about 130 MB to %TEMP%
  on every start (seconds, and antivirus scans each time); onedir starts in about 2 s and the installer compresses it
  anyway (132 MB on disk, 42 MB installer). Built with Python 3.14 (pythonnet 3.2 and cffi have 3.14 wheels).
- Bundled: `schemagen/app/static`, `schemagen/core/data`, `schemagen/templates`, `examples/aircraft` (else
  `examples/demo`), `packaging/assets/icon*`. Excluded: `wireviz`, the `graphviz` Python package and Pillow (only
  WireViz needs them), tkinter, test tools, and pywebview's non-Windows back ends.
- `packaging/third_party.py` writes `THIRD_PARTY.txt` from what PyInstaller actually bundled (its TOC files), with the
  licence texts, and fails the build on a non-permissive package or on WireViz.

## D72. No Graphviz or WireViz in the installer
- WireViz is GPL-3.0: schemagen only runs it as a command and it never ships in the bundle. Graphviz is EPL-1.0, a weak copyleft
  licence, not on the permissive list for anything that ships; its Windows build also carries LGPL libraries (cairo,
  pango, glib). Shipping unmodified binaries would be legal with a source offer, but it fails the permissive-only rule,
  and it would not help: without WireViz there is nothing to call `dot`.
- Behaviour in the installed app: the main diagram, checks, simulation, pinout, wire list and fault sweep need neither.
  Harness drawings run the `wireviz` command if it is on PATH (a user who installs Graphviz and `pip install
  wireviz==0.4.1`); otherwise the export answers `graphviz-missing` with a plain sentence. No runtime download.

## D73. Per-user Inno Setup installer
- Choice: `packaging/installer.iss`: no admin (`PrivilegesRequired=lowest`), installs into
  `%LOCALAPPDATA%\Programs\schemagen`, Start-menu entry and a desktop shortcut (checked by default), MIT licence page,
  `LICENSE.txt` and `THIRD_PARTY.txt` in the install folder, uninstaller in Apps & features. An upgrade deletes the old
  `_internal` first. User data lives in `%LOCALAPPDATA%\schemagen` and survives uninstall.
- Why: a university or company laptop often has no admin rights; Inno Setup is free and scriptable on CI.

## D74. One build command and a CI installer
- `packaging/build.ps1`: frontend (if npm), the build venv `packaging/.venv` (pinned pywebview and PyInstaller in
  `packaging/requirements.txt`), PyInstaller, the notices, then Inno Setup if `iscc` is found →
  `packaging/dist/schemagen-setup-<version>.exe`. `packaging/smoke.ps1` starts the built exe with a fresh
  `SCHEMAGEN_HOME`, checks `/api/health` and the "schemagen" window, closes it and checks the server stopped.
- `.github/workflows/installer.yml` runs both on `windows-latest` for pushes to `dev/1.0*` and tags `v*`, and uploads the
  installer as an artifact. The installer is not code-signed yet: SmartScreen shows "unknown publisher" on first run.
## D43. Drawings fail loudly and clean up
- Choice: Graphviz `dot` is found on PATH, `SCHEMAGEN_DOT` or the usual install folders; a missing one is the plain
  `graphviz-missing` error, WireViz's own stderr is surfaced on a failed render, and `.tmp` files are always removed.
- Why: a silent empty drawing folder looked like a bug in the tool.

## D44. Never a pass while a bus with loads is unpowered
- Choice: the simulation walks from sources through wires, breakers and closed contacts; a bus with loads that no source
  reaches reads 0 V and the run is not a pass. Not a `check` rule: the demo has a fed-from-nowhere bus on purpose, and
  D66 pins the example's findings; the overlay and `sim` carry it.
- Why: a floating return drop (about 14 V) made an unfed bus look healthy.

## D45. One definition of a source
- Choice: `Ctx.is_source` (battery or DC/DC by kind, part data, else the `sim.sources` names minus `sim.not_sources`:
  battery management systems, chargers, sensors) is used by the workspace rank and the simulation.
- Why: the rank and the simulation disagreed about what a source is.

## D46. Errors are one shape, causes go to a log
- Choice: every non-2xx answer is `{error: {code, message, retry}}`; global handlers turn any exception into `internal`
  and write the traceback to `<user data>/logs/schemagen.log` (rotating, 1 MB x 3). The user data root is
  `SCHEMAGEN_HOME`, else `%LOCALAPPDATA%\schemagen`, else `~/.local/state/schemagen`.
- Why: the frontend shows a sentence and a Retry button; a traceback helps nobody there.

## D47. The app may start with no project
- Choice: `schemagen app` without a project serves the start screen; settings (tour, theme, recent) live in
  `settings.json` under the user data root; the example is copied once to `projects/Example aircraft` and the copy is
  opened (located by `SCHEMAGEN_EXAMPLE`, `sys._MEIPASS`, then the repository); an uploaded sheet gets its own project
  folder. `python-multipart` (Apache-2.0) reads the upload.
- Why: the install folder is read-only, and edits are change sets in the project folder.

## D48. The overlay says why, in one line, per object
- Choice: `sim/overlay.py` judges wires against the protection table (too small for its breaker or current: error;
  3 or more gauges heavier than needed: warn), breakers (too big for the wire: error; over the rating: error; trips;
  80 % loading: warn) and buses (no source: error). W045, CB-XPDR and the cabin bus come out as three different texts.
- Why: `gauge-protection` reports one finding for two different mistakes; the fix differs.

## D49. Sources added in the app are change sets
- Choice: `POST /api/sources` and `DELETE /api/sources/{id}` write `add-source` / `delete-source` ops; the simulation
  reads them with the project's own sources, and they show as rank-0 components. Positions are view state in
  `<project>/layout.json`, not a change set. Export writes under `<project>/out/`.
- Why: a what-if source survives a reload, is undoable, and never rewrites the input sheet.
## D50. Start screen: one choice, no project list as the headline
- Choice: with no project open the screen shows the logo, "Open the example project" (the only primary button), a drop zone
  ("Import your wire sheet", .xlsx or .csv, click or drop) and the recent projects below, quiet.
- Why: a new user has two paths, the example or their own sheet; recent projects are for people who came back.

## D51. A sheet can be dropped anywhere
- Choice: dragging a file over the window shows a full-window overlay; dropping imports it, from the start screen or the
  main screen. A short bar (uploading, then reading) shows progress; diagram, wire list and Issues replace their
  skeletons at once, with no extra clicks.
- Why: the owner's workflow is "drop the sheet and look". Import problems (unreadable cells, skipped rows) are Issues
  from the server, never a modal; only a file that cannot be imported at all is a message with Retry.

## D52. The top bar holds six things
- Choice: logo, project name, Import, Export (Harness drawings, Pinout, Fault sweep, Wire list), Simulate (primary),
  light/dark toggle, a help menu with "Replay the tour". Nothing else, no hotkeys.
- Why: everything else is reachable by clicking an object; fewer controls means fewer decisions.

## D53. One fetch wrapper, plain errors
- Choice: `src/api.ts` is the only place that calls the server. GETs retry three times with backoff when the error says
  `retry`; errors are read from `{"error": {code, message, retry}}`; the UI shows the message and, if retryable, a Retry
  button. "500" and "Failed to fetch" never reach a person. The same module can route to an in-memory server (`src/mock`)
  for the e2e tests and development (`?mock=1`).
- Why: the 0.7 app showed raw status codes; and a mock lets the screens be built and tested before the engine API exists.

## D54. The block diagram: bundles, not wires
- Choice: one React Flow canvas. A component is a card (icon, short name, kind and pin count, status dot, full name in the
  title attribute). All wires between the same two components are one bundle, coloured by class, labelled "3 × 14 V".
  Nodes and edges are memoised and only visible elements render, so 1,000 wires pan smoothly.
- Why: a drawing with one line per wire is unreadable at this size; bundles keep it a diagram of the system.

## D55. Edge labels never overlap
- Choice: a collision pass places each bundle's label on the first free spot of its curve (largest bundles first, cards
  count as obstacles) and hides it when none is free; labels are also hidden below 55 % zoom and shown on hover or when
  the bundle is highlighted.
- Why: overlapping labels were the most visible sloppiness in the 0.7 canvas.

## D56. Layout: power flow left to right, zones as blocks
- Choice: `diagram/layout.ts` places cards in columns by `Node.rank` (sources left, loads right), each zone as a soft
  background block with a label, blocks stacked and wrapped to fit a wide screen, cards ordered by barycentre to reduce
  crossings. It does not use dagre (not a dependency any more): zones and a screen-shaped aspect ratio were the
  requirements dagre does not give. Dragged positions are saved with a debounced `POST /api/positions` and win over the
  automatic layout when restored.
- Why: the zone structure is what the owner reads; a general graph layout loses it.

## D57. Issues: sentences, grouped, clickable
- Choice: the left Issues panel groups findings by severity with counts, each as a plain sentence (title, then the
  message in two lines at most). A click zooms the diagram to the object (animated) and pulses it with `.anim-pulse`.
  The panel collapses to a chip.

## D58. The Wires drawer fits 1366 px
- Choice: bottom drawer, collapsible, at most seven columns (label, name, from, to, gauge, voltage, current) in a grid
  that wraps text instead of scrolling sideways, virtualised with `@tanstack/react-virtual`, with a filter box. A row
  click highlights its bundle and the two cards (and zooms to them).
- Why: the 0.7 table scrolled sideways; a wire list is something you scan.

## D59. Feel and acceptance
- Choice: 13 px Inter, 8 px grid, 1 px borders, 6 px radius, shadows only on popups, skeletons instead of blank areas,
  150 to 200 ms transforms and opacity only. The theme comes only from `src/theme` (tokens and component classes); small
  text uses `--text-2` because `--text-3` fails 4.5:1 on dark. Playwright e2e (with axe, no serious violations), at
  1366x768 and 1920x1080 in both themes, are the acceptance tests for steps 1 to 3.

## D75. The overlay counts root causes and judges wires against their protector
- Choice: `summary.problems` is the number of `summary.groups`, one per root cause: a wire and the breaker it does not
  fit are one group (W045 with CB-LANDING-LT), loads unpowered only because their bus has no source fold into that
  bus's group (their items stay `error`, "no supply: Cabin bus has no source"), a trip is its own group. The text is
  "N problems, M trips" plus ", K unpowered bus(es)" only when K > 0; the unpowered bus is also one of the N problems.
  "Far heavier than needed" (warn only) means: a protected wire whose gauge two steps thinner is still allowed for its
  breaker or fuse by `protection.yml`; an unprotected wire is compared with its current times `heavy_margin`
  (`core/data/sim.yml`, 25, a design default: no standard gives it, and a feeder is sized for drop and faults).
  `oversize_steps` is gone.
- Why: the aircraft example has three mistakes and said "20 problems"; 10 AWG on a 30 A breaker is correct, a wire is
  sized for its protection, not its load. Supersedes the wire-warn rule in D48.
## D76. The diagram is packed to the screen, not stacked in one band
- Choice: `diagram/layout.ts` builds one block per zone (power-flow columns by rank, a short rank sharing the column before
  it, tall columns wrapped), then packs the blocks (skyline, sources and protection first) and searches the row limit per
  block, the strip width and the packing order for the largest fit-to-screen zoom on the canvas size at load. Cards are
  one line (204 x 30 px, icon, name, status dot as a corner badge); kind and pin count moved to the tooltip. Fit zoom on the
  real example at 1366x768 (Issues open, drawer at its default): 0.37 before, 0.86 after; card names 11.2 px on screen.
  The zoom buttons get their own 64 px gutter in fitView so they never cover a card.
- Why: a very wide band made the fit zoom about 0.4 and the text unreadable; names at 13 px need 0.85 or more to reach 11 px.
  Measured in e2e (mock and real) by reading the React Flow viewport transform.

## D77. Calmer edges
- Choice: orthogonal routes with rounded corners (one vertical run in the channel before the target), 55 % opacity at rest
  (GND 40 %), hovering an edge or a card emphasises its bundles and dims the rest, a selected wire does the same. Labels
  stay collision-free (cards and zone names are obstacles) and are hidden below zoom 0.9. Wire colours are drawn by
  `diagram/colour.ts`: the palette colour toned toward the text colour and pulled further until it has 3:1 contrast with its
  surface, so black GND is grey on the dark canvas and yellow is olive on the light one. The table dots and the legend use
  the same function (against the drawer surface).
- Why: beziers over 80 bundles were a hairball; black wires vanished in dark.

## D78. The Wires drawer is compact, resizable and remembered
- Choice: default height is the header and about four rows, at most 28 % of the window (200 px at 768); a grip on its top
  edge resizes it (pointer drag, or arrow keys); the height is kept per viewer in `localStorage` (try/catch, the default when
  storage is blocked). The colour legend moved into the drawer header so it never covers the diagram.
- Why: the drawer took a third of the height and left too little for the diagram.

## D79. Tested against the real server
- Choice: Playwright has two projects: `mock` (in-memory server, built with `--mode mock`; its example is now the real
  example's `/api/workspace`) and `real` (`python -m schemagen app --port 8799 --no-browser`, empty `SCHEMAGEN_HOME`,
  serving the build in `schemagen/app/static`, so run `npm run build` first). `real` covers start, open the example, readable
  fit, reload, axe, imports (synth sheet, the example workbook, a broken file) and a failing request. The screenshots in
  `docs/screens` come from real servers started per run (`e2e/server.ts`).
- Server findings: a broken workbook answers "could not be read as a spreadsheet (BadZipFile)" (the exception class leaks
  into the message); an imported project is named after the file stem ("wires").

## D90. The tour uses driver.js, driven by our own step engine
driver.js (MIT, pinned 1.11.0) does the spotlight and popover placement; the step order, the "advance on the action" logic and
the footer (counter, Skip tour, Next/Done) are ours (`frontend/src/tour/index.tsx`), so the library's own buttons, keyboard
control and overlay clicks are switched off. It is only called through `highlight()`, one step at a time. Cost: about +13 kB gzip JS, +1 kB gzip CSS.

## D91. A step advances when the app announces the action, and Next always works
Each step lists the `schemagen:action` names it waits for; on one it moves on after 450 ms so the result is seen. Next and
Skip tour stay available, so nobody is stuck if an action is impossible. The last step ends with Done (or `import-start`).

## D92. Steps with a missing target are skipped, never broken
Targets are checked when a step is about to show. The step count ("3 of 7") is taken at the start from the targets that exist,
so a missing `data-tour="add-source"` shortens the tour. The card step waits up to about a second for the dialog to render and is skipped if it never opened.
A step may adapt its wording to the screen: the Wires drawer starts open, so the step then asks for a click on a row (`wire-click`) and spotlights the drawer.

## D93. The popover is styled with the design tokens only
`.driver-popover.sg-tour` (`tour.css`) copies the `.dialog` look: surface, border, radius, `--shadow-pop`, Inter, accent primary button, a muted step counter.
The dimming is `--scrim`, so light and dark are both designed. With `prefers-reduced-motion` driver.js animation is off and the view fit does not wait for its animation.

## D94. Seen means finished or skipped
Done, Skip tour and the last-step action all send `POST /api/settings {tour_done: true}`; a failure is ignored, so the tour
may show again next launch. Replay from the help menu works at any time and records the same.

## D80. One dialog, one card at a time
- Choice: clicking a component, a wire row or an edge opens one centred `.dialog` (`data-tour="card"`) over the scrim, with a 200 ms
  pop. Clicking a pin's wire or its other end inside it swaps the object in the same dialog (no close and reopen, so no flash and
  focus stays). `Dialog` traps Tab, closes on Esc or a scrim click, and returns focus to what had it; the card's title and
  footer are portalled into the dialog's header and footer so they can change with the object.
- Why: Linear-style calm: nothing jumps, and the keyboard never escapes the card.

## D81. Card data comes from the card endpoints, the form edits a few fields
- Choice: the card loads `/api/card/component|wire/{id}` (skeleton while loading, plain message with Retry on failure). Component:
  name, kind (a select, not harness) and rating for breakers and fuses; wire: label, name, gauge, current, notes. Only changed fields
  are posted. Save closes the card with a short toast; the returned Workspace replaces the old one without touching the view.
- Why: the contract's edit endpoints take partial bodies, and a closed card after Save shows the diagram change at once.

## D82. A Workspace swap keeps the view
- Choice: the diagram is keyed by project root and lays out once; a later Workspace (an edit, a source) keeps every card position,
  zoom and pan. A card that appears is placed beside what it is wired to, and the view pans to it only when it would be off screen.
- Why: "update in place, no flash". Before, every new Workspace re-ran the layout.

## D83. A bundle click opens its wire
- Choice: an edge with one wire opens that wire's card; a bundle of several shows a small menu of its wires first. Ignored while
  picking a source.
- Why: the diagram shows bundles, the card is per wire; the menu keeps it one click for the common single wire.

## D84. The simulation is drawn on the cards
- Choice: bus cards get a voltage badge (red when unpowered or below 90 % of nominal), breaker cards a loading bar (ok below 80 %,
  amber from 80 %, red from 100 % or tripping), error or warn items a red or amber ring, error or warn conductors a red or amber
  tint on their bundle. Colours are status tokens only.
- Why: the picture answers "which part is the problem" before any text is read.

## D85. Summary with groups, Clear, and stale marking
- Choice: a small panel slides in at the top of the canvas with `summary.text` and one clickable line per group (zoom and pulse, as an
  Issue click). Any edit (card save, source add or remove) marks the result out of date: dimmed overlay and "Results are out of
  date, simulate again". Simulate replaces it; Clear removes it. Opening another project drops it.
- Why: a stale number that looks fresh is worse than none.

## D86. A card shows the simulation's reason as its status line
- Choice: when the server's card carries `sim`, it is the first line under the title (red, amber or neutral), marked "(out of date)"
  when the overlay is stale.
- Why: the reason sentence already exists; the card is where people look next.

## D87. + Source is a pick, then a small dialog
- Choice: the toolbar button enters pick mode (hint chip, crosshair, Esc cancels); clicking any card opens the dialog (type, voltage
  defaulting to the attach point's most common wire voltage, internal resistance for a battery or current limit otherwise, optional
  capacity and name). `POST /api/sources` returns the Workspace; the source is a rank 0 card with an edge to its attach point.
- Why: the attach point is what a person is looking at, so ask for it on the diagram, not in a form.

## D88. A source's card is built from the Workspace and can be removed
- Choice: `/api/card/component` does not know app sources, so their card shows the stored values and a Remove source button
  (`DELETE /api/sources/{id}`). No success toast on adding: the new card and the "out of date" mark are the feedback.
- Why: a source is not in the wire sheet; no extra endpoint was needed.

## D89. Tests and the tour
- Choice: cards, simulate, stale and + Source are one set of flows (`e2e/cards.shared.ts`) run on the mock and on a real server of
  its own (so edits never leak into other specs); on the real example a battery on the Cabin bus makes the cabin problem disappear.
  Footer buttons of the card are "Cancel" so "Close" names only the header's X (the tour test looks for it). While the tour
  spotlights + Source its overlay covers the diagram, so a source cannot be picked during that step (the tour spec presses Next).
- Why: found while merging the tour; the pick needs the tour to let clicks through, which is the tour's call.

## D95. Adding or removing a card pins every position; the Simulate summary is a chip
- Choice: when the set of cards changes (a source added or removed), the diagram posts every card's current position to
  `/api/positions` (removed ids as null). Positions are view state, so the packing is never recomputed around the new node on
  reload: no zone or card moves, and the new card stays where it appeared beside its attach point. The first load is unchanged
  (packed layout, nothing stored until a drag or an edit).
- Choice: the Simulate summary is a chip in the top bar next to Simulate ("3 problems", error dot, chevron, "(out of date)" when
  stale) with Clear beside it; its list drops down over the canvas only while open. Open right after Simulate, collapsed while
  + Source is placed, opened again by the next Simulate. Collapsed, nothing of it is on the canvas, so no card can be covered
  (e2e checks `elementFromPoint` on every card centre at 1366x768). Fit padding stays as it was: a canvas toolbar strip cost
  fit zoom (0.81, card text 10.6 px, under the readability test).
- Why: a reload that rearranges the diagram breaks the no-jumps rule; a panel over the diagram hid the bus a source had to attach to.
- Alternative not taken: a packing order keyed only by zone id and size. It still moves blocks when the attach zone grows.

## D96. A sheet without part data behaves as "everything switched on" in Simulate
- Root cause: with `sim.infer` the batteries are inferred by name (`sim.sources`), but a switch or relay with no part data
  produced no circuit element at all, so the master switch, the battery contactor and every panel switch were open and no
  source reached any bus (every bus 0 V, "3 unpowered buses"). The shipped example only worked because its cards describe those
  parts. A second bug hid behind it: an inferred battery was also modelled as a load of its own conductors' `current` field.
- Choice: in the app's Simulate (infer on) a switch or relay without part data is a closed contact between its two power terminals
  (not coil, not ground); with another number of terminals it stays open, and the assumption says so. Part data and scenario states
  win. Every such assumption is listed in `Overlay.assumptions` ("Battery contactor (relay): no part data, so it is taken as
  closed"). An inferred source gets no load from its own current fields. The CLI's default (infer off) is unchanged.
- Choice: `Workspace.components[].kind` (and the card's `kind`) report "battery" / "dcdc" for components `Ctx.is_source` treats as
  sources (part data or the `sim.sources` name match); the model's own kinds are not changed (`workspace.kind_of`).
- Not changed: an inferred DC/DC takes the highest nominal voltage of its wires (D45), so on the example it is a 400 V source on the
  HV stub, not a 14 V one; it does not feed the main bus. Harmless there, but a guessed rule that a user may want to override.

## D97. A bus with loads and no source is a check rule
- Choice: `no-power-source` (core/rules.py) walks `core/net.py` connectivity from every source (battery, DC/DC, regulated output,
  sources added in the app) with breakers, fuses, switches and relays closed (they stay out of the union-find: the rule joins
  their terminals itself), and reports each bus with loads that is never reached: error, "Cabin bus has no power source", message
  naming the loads, object the bus. With no recognisable source at all it reports one warning, "No power source found", instead.
  It only speaks when a bus has loads. `run_rules(..., sources=)` takes the app's sources; the server passes them.
- Why: D66 left this out because it changed the findings pinned on `examples/demo`. The demo's 24 V bus (BB24) feeds only the
  generator field and no wire brings power into it, so the finding is true and is now in the expected output (`check` on the demo
  exits 1). The aircraft example's three deliberate mistakes are still three, now all three in `check` and the app's Issues.
- An `Issue` has an optional `title` (and a rule may set the severity of one finding); the app shows it instead of the rule's title.

## D98. One sentence for a wire that does not fit its protective device
- Choice: `core/fit.py` decides, from the sheet only: the wire's listed current above what its gauge may carry behind that device
  (FAA AC 43.13-1B Table 11-3) means "W045 is too thin for the 10 A LANDING LT breaker", else "The 15 A XPDR breaker is too big for
  wire W058 (20 AWG, max 7.5 A)". The `gauge-protection` rule and the Simulate overlay both use it; the standard is in the message,
  not the title. Overlay lines now name their subject ("Cabin fan has no supply: ...").
- Why: the overlay flipped its framing for one wire with the simulated current, and the check said "gauge too light" for a fault
  that is really an oversized breaker.

## D99. No guessed "far heavier" threshold
- Choice: the `heavy_margin` test for wires without a protective device is removed (and its data key). It had no standard behind it
  and almost never fired. The breaker-based check (two gauges thinner would still be allowed for the protector) stays.

## D100. A file with no wires is not a project
- Choice: `/api/import` answers `import-failed` (`retry: false`) when no conductor results, removes the folder it made and does
  not add it to recent. The unreadable-file message no longer ends in two full stops.

## D101. Drawings need two tools, and fail cleanly
- Choice: `/api/health` has `drawings: {available, message}` (Graphviz `dot` and `wireviz` both found). The drawings export checks
  both before writing, says "Harness drawings need Graphviz and WireViz, two free programs that are not part of schemagen..." (no
  pip, `retry: false`; the pip hint stays in the log and the CLI), and renders into a temporary folder that is moved into `out/` only
  when everything rendered, so a failure leaves nothing behind.

## D102. The checklist export
- Choice: the per-component export is "Wiring checklist" (project name and date), one table per component with Connected and
  Continuity tick boxes, A4 portrait print CSS (repeating header, heading kept with its table, no external resources); the XLSX has
  the same columns (it keeps its Initials column). The app writes `checklist.html` and `checklist.xlsx`; the CLI `pinout` command
  and its file names are unchanged. Far ends are still traced to reachable terminals, never to a splice.

## D103. Card rows and rating edits
- Choice: card pin rows add `pin_name` and `wire_name`; `other` is display text without codes; a pin with no number shows the
  sheet's text in `pin`. A rating edit renames the component in the same change set when its name holds the old rating as "<old> A".

## D104. Small session additions
- Choice: `POST /api/close`, `POST /api/recent/remove {path}`; `/api/session` leaves out recent projects whose folder is gone.
  `tests/conftest.py` points `SCHEMAGEN_HOME` at a temporary folder for every test so the real settings are never written.

## D105. Review fixes on the screen: nothing added
- Choice: the fixes after the 1.0 product review add no control. A Wires row click only shows the wire (its label is the link to
  its card); Esc, a click on empty canvas or the same issue again clear a selection; toasts sit at the bottom right and expire
  (an error with Retry stays); cards open to read (issues, then the pin table with Pin, Wire, Name, Gauge, Goes to) and an Edit
  button reveals the fields; the logo leads back to the start screen; Recent shows name and date. The tour stays at 8 steps:
  Simulate and + Source are two-phase steps that wait for Next on the result, and every step closes a card left open.
- Why: the review found the tour stuck from step 5 on, a selection that could not be cleared, and toasts over the Export menu.
- Also: plain wording for `side-guessed`, `can-part-data` and `direction-unknown`.

## D106. Direction for 1.1 (owner, 2026-11-11)
- Choice: the main diagram becomes a map: one line per component pair with a wire count, columns in power-flow order, the circuit
  of a component lit on hover, no per-wire labels. Exact wiring is a drawing inside the card of a component or of a line, with one
  "Save as PDF". The app renders that drawing itself: Graphviz and WireViz go, and with them the harness-drawings export (its cut
  list and continuity list move into the checklist export first).
- Not in 1.1: selecting several components, "this circuit / this subsystem" presets, folding breakers into one card.
- Constraint: the drawings must be good enough to rewire the aircraft from, and full-harness and whole-system exports follow
  later, so the drawing takes its scope (component, connection, harness, subsystem) as an input from the start.

## D107. WireViz is an optional extra
- Choice: `wireviz==0.4.1` is no longer in `dependencies`; it is the extra `schema-gen[wireviz]` and part of `dev` (CI and the
  tests still render the demo). Without it `schemagen draw` and the drawings export fail with one plain sentence naming
  `pip install "schema-gen[wireviz]"` (the app shows the D101 message); `--no-render` needs neither WireViz nor Graphviz.
  `render_many` raises `wireviz-missing` for it. Still only ever run as a command, never imported (D72).

## D108. What a drawing of a scope contains
- Choice: `schemagen/drawing/scope.py` builds the scene of a scope (component, connection A~B, harness, selection, subsystem,
  system). Every run is walked in full from the pins of the scope's components through splices and harness connector pins to
  where it lands (one walk, `walk`, also behind the app's first drawing), so nothing between a component and the far device is
  skipped. Components outside the scope where runs land are partial blocks (touched pins only). Every other conductor on a
  drawn core/net.py node (a bus, a splice, a device pin) is drawn when its other end is also drawn, else an off-sheet flag on
  that node naming where it goes; nothing is cut silently. Breakers, fuses, switches and relays stay elements: a run stops at
  their terminal. A connection walks only the runs from A that reach B; B is their far end.
- Also: a subsystem is the components most of whose conductors carry it (splices and harness connectors come in through the
  runs); anchor ids are the issue pin refs `pin:<component>/<connector>/<pin>`; line weights are four classes by AWG.
- Why: the drawings must be good enough to rewire from (D106), so a drawing can omit only what it says it omits.

## D109. The geometry is the only thing renderers read
- Choice: the engine's output is one JSON geometry (docs/drawing-model.md): mm, top-left origin, A3/A4 landscape sheets, 5 mm
  grid, symbols with anchors and a closed set of prims, orthogonal wires, texts with bounding boxes, off-sheet and
  continuation flags; every element names the model object it stands for. SVG, PDF and the app render from it and nothing else.
- Why: one place to check, several renderers, and the renderer stays replaceable (as with WireViz before).

## D110. A drawing is checked by rebuilding its netlist
- Choice: `schemagen/drawing/verify.py` rebuilds (conductor, end, end, label, gauge, colour) from the geometry alone (wire
  model, the anchors' model, the flags' target) and compares it with the model for the same scope, found by an independent
  node closure; `scene_netlist` runs the same check before a layout exists. `validate` checks the contract (grid, orthogonal
  wires, ends on what they reference, text >= 2.5 mm, no overlapping texts, flags used once).
- Why: every later accuracy claim of a drawing rests on this check, not on looking at the picture.

## D111. Many wires on a bus or ground become one summary flag
- Choice: when a drawn bus or ground node carries 4 or more conductors whose other end is not drawn, the scene has one off-sheet flag for the node
  ("+ 22 more wires on GND-BUS (see its own drawing)") with `covers`, the list of the conductors it stands for. Splice flags stay individual. A drawing of
  the same node on another sheet (pagination) uses the same rule for its continuation flags. `verify` reads `covers`, so the round trip still counts every
  conductor; the node's own drawing lists them.
- Why: a load on the aircraft's ground bus got 15 to 25 flags, which hid the wires that matter.
- Amendment (stage 1 of the readable drawings): a bus or ground that is itself in scope (or in a selection) gets no summary flag; every one of its wires
  is drawn.

## D112. Layout, pagination and routing of the built-in engine
- Choice: purpose-built layered layout, no graph library (`layout.py`, `route.py`): columns from the walk out of the scope, rows by barycentre and
  pool-adjacent-violators on the 5 mm grid, tracks per channel with a dogleg for exact row swaps, wires through symbols are never allowed (a loop becomes two
  off-sheet flags). Pagination cuts between columns when too wide (continuation flags): the first sheet takes the scope's components and as many neighbouring columns as fit the
  width, then the columns to the right and to the left, each as wide as fits; between connectors or through the middle when too tall. A sheet is drawn
  with its rows stretched up to 2x and its channels widened to use the area (the grid and the 2.5 mm text stay).
- Why: deterministic, fast (one drawing in milliseconds) and every rule is checkable on the geometry (`checks.report`). Known weak: crossings on big
  harness connectors, and a controller with many pins splits into unrelated mini-sheets.


## D113. The app draws with its own engine; components are selected with shift-click
- Choice: the app's wiring diagrams come from `schemagen/drawing/` (`GET /api/diagram?scope=`, SVG sheets in a viewer, always on white paper), not from
  WireViz. A card's "Wiring diagram" button and a shift-click selection on the map (added at the owner's request on 2026-11-16; D106 had left selection
  out of 1.1) open the viewer for `component:`, `connection:` or `selection:`. Export writes `drawings/<scope>.pdf` for one diagram, and for "Wiring
  diagrams" one PDF per component and harness connector plus one book `wiring-diagrams.pdf` with the symbol sheet first. The WireViz export left the
  app (the CLI `schemagen draw` keeps it), so the app no longer needs Graphviz.
- Why: the drawings must serve a physical rewire (D106), the old row drawing and its print sheet did not, and one engine keeps the viewer, the PDFs and
  the CLI identical.

## D114. Wire table on every drawing, colour in the drawing, plain flag words
- Choice: every sheet carries a wire table (label, wire in words, from, to, tick box) under the drawing when it fits, else on table sheets after the drawing
  sheets of the same drawing; wire text carries the unit (`20 AWG`); wires are drawn in their colour (black casing, coloured core) in the app and in exports;
  flags say `to ...` and `continues on sheet N: ...`; an unwired terminal of a part that is not in scope has a dashed lead. `docs/screens/drawings` and the
  symbol sheet gained a third page, `How to read these drawings`.
- Why: the aircraft is rewired by students who are not electricians (D106): they work wire by wire from the table, label both ends and tick it.

## D115. Geometry rules from a real project, and a drawing that fails does not stop the export
- Choice: the checks above became rules (D114's drawings met a real project: jumpers inside one connector ran through the block, `22 AWG` was printed twice, a battery
  with three terminals crashed the layout). `export_all` logs a drawing that raises, writes the rest and the book, and answers `failed: [component ids]`.
- Why: a defect on one sheet must not cost the whole set, and every defect the owner finds should become a check that runs over every scope.

## D116. No wire-table rows for the wires behind a summary flag
- Choice: the wire table of a drawing lists only the conductors it draws as a wire or a flag. The conductors a summary flag stands for
  (`+ 59 more wires on GND-BUS (drawing GND-BUS)`) get no row; the flag names the bus's drawing, which draws and lists every one of them. The verifier
  accepts a scope wire that is neither drawn nor listed only up to the count the summary flags give. Replaces the row rule of D114 for covered wires.
- Why: on the real LV list a contactor drawing carried two extra table sheets of ground-bus wires and every breaker drawing the other breakers on its
  bus strip; the owner found them unnecessary, and a table that lists wires the sheet does not show is harder to work from.

## D117. Shift-click draws one component's wiring; only what it is wired to can be added
- Choice: the first shift-click picks the component the drawing is about. The components its wires land on (followed through splices and harness
  pins: `peers` on each map node) are outlined as suggestions, every other card is dimmed, and shift-clicking one of those only says it is not wired
  to the first. `selection:A` is all of A's wiring (as `component:A`); `selection:A,B,C` is A's runs that reach B or C, like `connection:` with several
  ends, titled `A to B, C`. Shift-clicking the first pick again starts over. The verifier checks one-component selections; several are filtered like
  a connection and not checked, as before for connections.
- Why: the owner found that selecting unrelated components gave disjointed sheets; the purpose is the full wiring of the clicked component, narrowed
  to the parts it actually connects to. Replaces the "every member in full" meaning of a selection (D113).

## D118. The assurance report: is the wiring sound, layer by layer
- Choice: the diagrams export writes `assurance.html` (exporters/assurance.py) with four layers: 1 the sheet agrees with itself (the rules),
  2 every wire lands on a real pin of the right type (datasheet cards: `pin-not-in-part` for connectors a card marks `complete: true`,
  `pin-type-clash` for swapped CAN lines or CAN on power or ground, plus the existing pin rules, and the share of wire ends a card describes),
  3 it works electrically (the scenarios and a fault sweep, with every assumed value listed), 4 what is built matches the drawings (named, checked
  by check-drawings and the continuity sheets). A layer passes only with no error and nothing resting on an assumption. `schemagen check` prints
  the datasheet coverage line.
- Why: the owner asked how he can know that the wiring will give a working aircraft. No tool proves that; the report says what is checked, what
  fails and what is still assumed, so the gaps are visible instead of silent.

## D119. The overview reroutes its worst wires once everything is placed
- Choice: after every wire of an overview page is routed (parts and page size fixed), each wire with REROUTE_MIN (4) or more crossings is taken off
  and searched again with a crossing priced REROUTE_X (12) cells, most crossings first, two rounds; the new route is kept only when it crosses fewer
  wires. Deterministic. Real LV list: 1351 -> 1139, 112 -> 104 and 2582 -> 1955 crossings on the three pages, same page sizes, about 30 s as before.
- Why: wires were routed one at a time, so an early wire took a lane without knowing the later ones; raising the crossing price for every wire
  halved crossings but made the pages larger and the drawing 2.5x slower.

## D120. A wiring manual by system and sub-system (owner, 2026-12-01, after a meeting with an airline maintenance organisation)
- Choice: schemagen organises the wiring like a wiring diagram manual: every component has a system, a sub-system and a zone (the Components
  tab, docs/subsystems.md); the existing harness connectors are the disconnects between zones (no new ones now, more are rows in the sheet);
  every wire belongs to the sub-system it serves, ground returns and CAN segments included (no DATA or GND sub-system), and lies in one bundle.
- Why: their practice. A drawing per component gave 702 sheets on the real project; a set per sub-system is what a technician looks up, and a
  bundle sheet is what is built or removed between two disconnects.

## D121. Ownership is derived from the runs, hubs never own
- Choice: one run walk (`Net.runs`, also behind the drawings) through splices, harness pins and in-line hubs (breakers, switch and relay
  contacts); buses, breakers, fuses, splices, disconnects, switches, relays, terminators and controllers never own. Owner: the load for power,
  the returning device for grounds, the sensor or actuator for signals, the nearest such device (a leg to a shared splice is the leg's device);
  a controller's own supply is the controller's; feeders and links take the sub-system of the sources upstream; a CAN segment the nearest node
  away from the bus start of direction.py (ties: first stub in the wire list). Two sub-systems left: `owner-ambiguous`, never a guess. A
  Subsystem column in the wire sheet overrides.
- Why: these are the rules the owner gave (D-C); the nearest-device step was added because a device's own return leg to a shared ground
  splice would otherwise be ambiguous too.

## D122. Wire ID = bundle, sub-system, label, gauge; computed, never stored
- Choice: `labels.scheme`, default `{bundle}-{subsystem}-{number}-{gauge}` (CPT2-DSP-W051-20); the Label column stays the sequential number.
  Missing parts print `TBD` (`wire-id-provisional`); links get none; the ID is in capitals so labels differing only in case collide
  (`wire-id-duplicate`); `schemagen labels --printed` records printed IDs in the ledger and `printed-label-changed` flags a later change.
- Why: decisions D-A and D-B of the owner; the wires are not in the aircraft yet, so nothing printed has to be kept.

## D123. Section title rows are headers; the Components tab gives the sub-systems
- Choice: with a Components tab (System / Sub-system / ID columns) section title rows of the readable sheet are only visual headers (kept on
  export). Without one, 1.2 behaviour stays as a fallback with a load warning: the section title is each wire's sub-system and the Wire ID rules
  are silent. Explicit columns win over the ID; disagreement is `component-id-mismatch`; placeholders (`???`) are blanks; nothing is guessed.
- Why: the section titles of the real sheet are seven old groupings, not the team's taxonomy; the team component list is inconsistent, so
  schemagen reports instead of repairing it.

## D124. The team's component list is read as it is; your own file wins
- Choice: `components.list` names a component list owned by another team (every tab, header in the first 10 rows, name / ID / System /
  Sub-system / model columns by header text). Devices are matched by the same name, the ID's code, or a model code in the device name; a
  near match is only reported, with its candidates (`component-unassigned`). `components.skip` is a regex for rows not read.
  `components.mine` is a file the project owner keeps (Component, Zone, ID, System, Sub-system; a dropdown value `CPT - Cockpit` reads as
  `CPT`) that wins over the list and the Components tab. Hubs are matched by their exact name only and are asked for a zone only.
- Why: the project owner cannot edit the team list and does not know every grouping; work must go on with gaps, which become questions
  for the list's owners instead of tasks for him.

## D125. Zone boundaries in the manual: a dashed line through each disconnect (first step)
- Choice: on a sub-system sheet, every disconnect whose halves face different zones gets a dashed vertical line between its halves,
  over the drawing area, with the two zone codes at the top. The layout is not banded by zone; a part whose zone is the other side's
  (or whose box crosses the line) is named in the sheet's notes.
- Why: the owner wants zones split by dashed lines with the disconnects as brackets; this shows it on the existing layout at once. A
  layout banded by zone is the next step if the misplaced parts are too many (first measurement: 15 of 41 lined sheets on the real project).

## D126. Power distribution belongs to the sub-system of the bus it feeds, and is drawn as a one-line diagram
- Choice: wires from a source through breakers, contactors and master switching to a bus, bus-to-bus and bus-to-strip links, the
  conductor from a bus to each breaker or fuse on it, and the coil feeds of the relays on those paths belong to the bus's sub-system
  (its own, else its sources', else the nearest keyed bus's; supersedes D121's "feeders take the sub-system of the sources"). That
  sub-system's drawing is one sheet per bus: what feeds it on rows to the left, a row per breaker to the right ending in a flag to
  the load's sub-system; a bus link is a flag pair naming the other bus and its sheet; then a sheet per relay's coil circuit and one
  for the returns. A sheet that does not fit A3 goes on to the next by branches, nearest the bus first. Everywhere else a breaker or
  fuse is drawn with both terminals: the load side wired, the line side a flag to its bus's sheet.
- Why: an expert reviews a manual by following power from the source; the strip links and source feeders were owner-ambiguous
  (41 on the real project before this rule) and the generic layered layout spread a bus over sheets far wider than A3.

## D127. Shift-click follows a chain: each pick is wired to one already picked
- Choice: after the first shift-click, a component may be added when it is wired to any pick so far (its `peers`), not only to the
  first; the map outlines what every pick is wired to. `selection:A,B,C` with several picks draws the wiring between the picks: each
  pick's runs that reach another pick (A to B and B to C for a chain; A to B and A to C as before when both hang on A). Shift-clicking
  a pick again removes it and every pick that was only joined to the first through it; the first one again starts over. The title
  stays `A to B, C`.
- Why: the owner picked the 24 V battery, then its breaker, and could not go on to the contactor behind the breaker, so the breaker
  looked wired to nothing. Power and signal paths are chains; the drawing of a pick has to be able to reach the end of one.
  Extends D117 (the first pick is still the one the sheet is about and the only one drawn in full when picked alone).

## D128. Pass-throughs: named feed-throughs between two zones, with no connector
- Choice: `pass_throughs: {ID: {name, zones: [A, B], open}}` in schemagen.yml. A wire whose ends are in A and B passes through it:
  no `zone-crossing`, bundle = the pass-through's ID (open or not), and a pass-through that is not open is marked on the wire in
  the drawings. For `disconnect-zone-mismatch` two zones a pass-through joins count as one: a half whose wires lead on through
  it into the next zone is no mismatch. Zones joined by nothing stay findings.
- Why: the owner (09-12) declared the firewall grommets and the tail run as pass-throughs and the middle and back cabin as one
  open space; on the real project they cover all 51 raw zone crossings. One bundle per pass-through, rather than the start
  zone's, keeps a wire's bundle independent of which end the sheet lists first.

## D129. The trunk to a shared splice belongs to the sub-system with the most legs on it
- Choice: a power or return wire whose nearest devices are all on one side, behind a splice they share, and in several
  sub-systems (rule 7 of the owner) goes to the sub-system with the most legs on that splice; a tie goes to the sub-system
  whose leg comes first in the wire list. A wire straight between two devices of two sub-systems stays `owner-ambiguous`.
- Why: a trunk to a shared splice is one wire in one bundle; leaving it without an owner put a `TBD` in its Wire ID and
  the wire on no sub-system's sheet. The majority is the sub-system that needs the trunk most; wire-list order makes ties
  repeatable (1.3d, part D). On the real project it settles the supply trunk of a shared sensor splice; the ten that stay
  are direct wires between devices and two sensor returns that reach the splice through a harness connector.

## D130. A switch, relay, fuse or breaker of no sub-system is drawn in the sub-system that owns most of its wires
- Choice: in the wiring manual, a switch, relay, fuse, breaker or terminator with no sub-system and no bus feed (`power`) is a member
  of the sub-system that owns most of its wires (ties: the first key); a flag to it names that drawing. A flag whose far end is in no
  sub-system at all (a harness pin, a splice, a hub) names the drawing of the wire it goes on in; a wire of no owner leads to
  `unassigned`. Applied to the drawings only: the component stays unassigned in the model and the rules.
- Why: the team's component list leaves most panel switches without a sub-system (10 on the real project). They were drawn in no
  chapter with all their wires, so a flag such as "to POWERTRAIN switch, pin 5" led to no sheet that shows pin 5 (1.3d, part A:
  every flag must name a sheet that exists and draws the wire).

## D131. Cards are read-only; the wire sheet is where a change is made
- Choice: the component, wire and connection cards show and do not edit. Their footer names the rows to change ("Edit in your wire
  sheet: row L73"; a component lists the labels of its wires' rows). `POST /api/component/{id}` and `POST /api/wire/{id}` are gone,
  with their tests and the app's edit fields. A source added with + Source stays removable on its card: it lives only in the app.
  The change-set ops (`component`, `set`) stay, so change sets saved by earlier versions still apply, and `/api/edit` stays for
  scripts.
- Why: the wire sheet is the team's source of truth and is shared outside the app. An edit made in a card lived only in the app's
  change sets: the sheet and the drawings sent for review could disagree with what the app showed, and nobody else saw the change.
  The owner asked for a simpler app (1.3e, part C); pointing at the row keeps one place to edit.

## D132. Contacts are read, never guessed; a power sheet draws a contact and its coil apart
- Choice: `core/contacts.py` gives the contacts and coil of a switch or relay: part data first, else what the sheet writes at the terminals (pole,
  NO, NC, common, coil). Terminals that neither explains are leads to a plain box with nothing drawn between them. The drawings, the simulation, the
  rules and the power paths all use it. On power sheets each pole and the coil is a part of its own, a wire back to a part already drawn becomes two
  flags, and wires that leave one part each get their own track. Drawing the manual checks every sheet and fails on wires drawn on top of
  each other, through a part or off the sheet.
- Why: contacts were paired by the order of the terminals, so a two-pole switch could be drawn joining its two circuits and a relay joining its coil to its
  contact. The tables and the netlist were right, and the round trip (D110) passed because it compares wire ends, not what a symbol shows or which lines
  coincide. The geometry checks that see it existed and had never been run over the manual.

## D133. The verifier reads the wiring manual, and the picture as well as the pin numbers
- Choice: `check-drawings` checks `subsystem:` drawings and cuts both manual books into their chapters by the title blocks, so each book is judged by
  its own pages. Beside what it compared before (ends, labels, gauges, colours, tables, flags) it reads the ink: which terminals a drawn contact joins and
  whether it is closed, what is on a coil, two wires on one line, a wire through a part. What a terminal is, it reads from the words in the sheet itself
  (`verify/roles.py`), not from `core/contacts.py`, so a misreading there shows as a difference. The expected colour of a CAN wire also comes from the row's
  own words. Every wire must be in the chapter of its sub-system, contents and page numbers must be right.
- Where the list does not say something (two wires with one label, a terminal nobody describes) the verifier says so and does not pass the drawing on a guess.
- Drawings it changed: a chapter draws every wire its sub-system owns, also one that touches none of its parts; a switch or relay another sub-system owns shows its
  other wires as flags, as a breaker does (a bare terminal reads as not wired); a flag keeps the bracket that tells two parts
  apart (`supply splice (tail)`); a `+ N more wires` flag repeated on a later sheet stays one; a coil or contact with only its second terminal wired on a sheet
  is mirrored, so its wire does not run through it; an overview wire with no room beside it gets its label at a thin slanted leader.
- Why: the wiring manual is what people wire from and nothing independent had read it. The faults of D132 passed every check that compares wire ends.

## D134. A terminal many wires share, and a page that cannot be drawn
- Choice: the wires of one terminal are fanned out below it only when nothing is in the way; else the part is drawn as a box with a row per wire. More than six wires
  that go on elsewhere from one terminal are one summary flag (`+ 12 more wires on SW1 pin 3`), as at a bus, which names a sheet that shows the terminal. A zone line
  stops at names, parts and flags, and its codes stand where nothing else is written. An overview page or a chapter that cannot be drawn leaves a sheet in
  the book that says so; the rest of the book is written. Without a component list a flag leads to the sub-system chapter too.
- Why: the fan ran over the next terminal, so a switch was drawn with its terminals 3 and 4 joined; in the overview the same thing blocked the wire of the next terminal
  and the whole manual was lost after minutes. A flag per wire on every sheet left no room for the sheet's own wires: on a fictional sheet of 502 wires 264 sheets ran off
  the paper.

## D135. Every export of drawings is checked before it is handed over
- Choice: the app writes an export aside, has `schemagen.verify` read the PDFs back, and moves the files to the output folder with the verdict in `drawing-check.txt`. The
  message after the export is the verdict: the drawings match the sheet, do not use these sheets, or not checked (never silent). A wrong drawing is still delivered, marked;
  a check that fails to run does not fail the export. pdfplumber (MIT) is a core dependency for this and ships in the installer.
- What was corrected in the verifier so that its verdict can be trusted (each was a false alarm on a right drawing, none lets a wrong one pass: the seeded faults of
  `tests/test_verify.py` are still all caught): "mm" inside a name is not a gauge; a contact belongs to the coil its dashed line leads to, not to the nearest name; a shared
  pin of a large box is read by the box; a chapter's name may have spaces; the title block of a low page is looked for in the strip, not in the last quarter;
  a switch drawn as a box that lists its terminals (the drawings per component) is noted as `contact_not_shown`, not as wrong: it claims nothing about the contact.
- Why: the check existed only on the command line, and a wrong drawing (D134) left the app without a word.

## D136. Refresh from the sheet
- Choice: `Refresh` reads the project's sheet again and lists what changed; the button says so when the file on disk is newer. A sheet chosen or dropped while a
  project is open can take the place of the project's sheet: the old one goes to `previous/`, and a sheet that cannot be read changes nothing. A wire is recognised by its label,
  one that only got another label by its name and ends.
- Why: every import made a new project folder, so settings, zones, map positions and sources were lost with each new export of the team's sheet.
- It writes in the project folder only after the user chose it in the dialog (the wire sheet is never written silently).

## D137. What the importer passed over is a finding
- Choice: new rules `row-incomplete` (a row without From or To is left out and named; the rest is read), `column-missing`, `pin-missing`, `voltage-clash` (two voltages on
  one net, through fuses and breakers, or on the two terminals of a battery; ground nets left out; more than a factor 1.3 apart), and `import-note` (what reading the
  sheet warned about; cells that say TBD are one finding). A cell that describes a place ("the red one near left") does not parse. Without a To or connector / pin
  column the sheet is refused, with the name of the column.
- Why: these passed in silence: the importer's warnings were never shown in the app.

## D138. An export of 500 wires in half a minute, its check included
- Target: at most 30 s at the 95th percentile for each export of a 500-wire sheet, checked, on two cores. `benchmarks/exports.py` measures it on fictional sheets, with and
  without a component list. It was up to four and a half minutes, and another minute for the overview's check.
- The overview's search is C (`drawing/_route.c`, `setup.py`), with the same search in Python beside it (`SCHEMAGEN_PURE=1`): both find the same path, a test compares
  them. Without a C compiler the install goes on, slowly; the installer refuses to be built without it. The wheel is per platform for this reason (one for every Python from 3.10).
- A page of more than 150 wires starts with more room between its parts. Before, the router gave up on finding a free way for some wires and drew them on top of others.
- A chapter is cut into sheets once: the second pass, which only fills in sheet numbers, keeps the cut (and cuts again if a sheet no longer fits). How much fits on a power
  sheet is searched for, not counted down one wire at a time, and a trial sheet is measured without its labels.
- The overview of 150 wires or more is drawn and checked in a second process (`app/aside.py`) while the app draws the rest. It reads the project itself and gives up when the files are
  not the ones the app has read; then, or when it fails, the overview is drawn in the app. Its verdict counts only for the file with the same hash.
- The verifier reads the app's PDFs with its own small reader (`verify/fastread.py`), some thirteen times faster than pdfplumber. It knows only what the app writes; anything else
  goes to pdfplumber. A test compares both on whole manuals.
- The verifier now looks for wires on one line, and wires through parts, on the overview too. It had not, and at 500 wires there were hundreds.
- Two false alarms gone: a coil terminal, or a part name on several lines, on a box that lists the terminals; a part's name directly above a wire's label. The seeded faults are
  all still caught.
- On a power sheet the highest terminal of a part goes on along its row, so the others turn down without crossing it, and a wire that leaves by the terminal facing the bus does not
  run back through the part.

## D139. A strip's flags get more lines when two long names do not fit the sheet
- Found on the first real sheet of 500 wires: on a strip (a bus, a splice) two flags of 105 mm or more facing each other ran up to 15 mm off the paper. It was so in 1.3.0 too.
- Such a page, and no other, draws its flags in up to four lines at 20 mm, or six at 30 mm. The names stay whole; the drawing may need one sheet more.
- The verifier read the second line of a stacked label in mm² (`Q78` over `25 mm² BK`) as a label of its own (since D138). A line is a whole label only when it starts with a label
  of the wire list.
- Two wires on a contact of a part with a coil are read as that part, by the rule used for one wire: its name stands under the coil, too far away for the rule for nodes.

## D140. The wiring manual shows a sub-system as one picture and a table, not a sheet per splice
- Why: on a real sheet of 500 wires the manual had some 300 pages, 85 sheets for one sub-system of 190 wires, most with one part on them. Its owner could not follow them.
- A chapter is now a few sheets with all parts of the sub-system and one line per connection, then the wire tables, grouped by those lines (`drawing/summary.py`). The
  lines say what is wired to what; the tables say how: both pins, gauge, colour, splices. So nothing that is needed to wire is lost with the detail sheets, except the
  picture of a switch's or relay's contacts, which the diagram of that component in the app still has.
- A line follows the wires: splices and connectors are walked through, a part is not. Where a splice joins more than two parts, the lines are a star around what feeds them.
- Sheets have the proportions of A3 and are at most 500 x 355 mm; what does not fit is cut in two at the middle of its lines, the parts at the cut on both.
- Both books and the viewer use these chapters. The Export menu lost `Component diagrams` (a PDF per component) and `Overview` (it comes with the manual). The engine for
  single components stays: a component's card shows and saves its diagram, and `schemagen draw --scope` draws any scope.
- The verifier has its own reading of these chapters (`verify/brief.py`). tests/test_summary.py makes thirteen things wrong on them, one by one; each is found.

## D141. The wires of a drawing stand under it
- Why: the first real manual made with D140 had many sheets more than half empty, wire tables on pages of their own, and tables that ran over by a line or two onto one more page.
- The table of a drawing starts in the free room under it. What has no room there goes on under a later drawing or on list sheets at the end; the heading and the notes of the
  drawing name the sheet. The connection a row belongs to is a column (BETWEEN) and no longer a heading row, and is left out when the two ends of the row say it.
- The fewest pages are chosen: with wires of later drawings in the room that is left, or with A3 sheets made as large as the largest (printed on A3 at 84 %), only when that saves one.
- Zone map, disconnects, pass-throughs and zone crossings share a page when they fit.
- The verifier reads a sheet with a drawing and a table, and holds the sheet number a row stands under against the lines on that sheet.

## D143. The main screen stays the map of all parts; the sub-system diagrams and the overview are two exports
- D142 was another main screen: two search fields, a block per sub-system, an answer page per part. It was on `main` for a day (6cb3a36). The owner used it on his own project and
  found it more cluttered than the map, so it was taken back. What he uses is the list of parts and Shift-click. Its search for routes, terminal by terminal, is in the history.
- Kept from it: finding a part. One field in the top bar goes to the part on the map; with Shift it also adds it to the selection. It opens nothing.
- The map has the screen: the wire list is closed when a project opens, and the issues are a pop-up under their button, which always shows how many there are. Neither opens by itself.
  The line of hints of the first open is gone. The name of a group on the map has as many lines as it needs, above its parts.
- The Export menu has `Sub-system wiring diagrams` (`subsystem-wiring-diagrams.pdf`, was `wiring-manual.pdf`), `Whole-project overview` (`whole-project-overview.pdf`, was `overview.pdf`,
  no longer written with the first) and the review edition. Wire sheet, Wiring checklist and Fault sweep left the menu, nobody used them; the server still makes them.

## D144. The pins of a part are listed in the order its wires arrive, where that saves a crossing
- Why: wires from a connector to a part crossed each other, some going round the others, only because the part's pins stood in another order than the connector's.
- `layout.place`: when wires still cross after the rows are ordered, the pins of a part, and its connectors, are put in the order of the far ends; kept only when fewer wires
  cross, first for parts drawn in part, last for a part the drawing is about. A harness connector keeps the order of its pins: both halves are read across.
- The rows are also tried by the heights of the far ends and not only by the place of the box, so a tall part no longer lands on the wrong side of its neighbour.
- `route.tracks` moves a wire past those it never meets; before, it stopped at the first neighbour that made no difference, and wires in the right order still crossed.
- The sub-system sheets do the same with the taps of a bus and the pins of a part (`overview.follow`). No box changes its size. Not the overview: at 500 wires more wires
  crossed with it, and on a real sheet two labels overlapped.
- Crossings on a project of 500 wires: sub-system sheets of the manual 178 to 11, sub-system and selection drawings 252 to 47. Example aircraft: 35 to 4 and 41 to 20.

## D145. A drawing of a few picked parts is one sheet, and it is checked like the others
- Why: two breakers and a bus took two sheets with four wires on them, because the row of parts was a little wider than the paper.
- `layout.paginate`, for a selection only, takes the first way that fits, with the wire table under it if there is one: as it is; with narrow flags; folded (`fold.py`): a row of
  parts too long for the sheet goes on in a row below, its wires running back between the two, and groups with no wire between them stand side by side. When it takes several
  sheets all the same, each is filled the same way before the next is begun.
- Two hundred small selections (two to six parts) of three fictional projects: those of up to three parts on more than one sheet from 64 to 5.
- The verifier did not compare a selection of several parts with the wire list at all: it does now (`expect._between`), ends, gauge, colour and tables. More parts than the title
  block has room for are listed in the first note, where the verifier reads them. A list too long for the notes is still not checked, and the check says so.
- Found on the way: a wire missing from a drawing but listed in the table under it passed the check. It is `missing` now, except in the manual.

## D146. The first import does not wait for the disk
- Goal: at most 3 s (p95) from choosing a sheet of 500 wires to seeing it. Measured in a browser: 0.6 to 0.8 s, 1.8 s with the browser slowed down four times. The first import
  after a start took up to 1.8 s on the server alone, loading the Excel reader and numpy.
- While the start screen is up a thread reads the shipped example and drops it (`server.warm`). The installer's smoke test times five imports in the packaged app and fails over 3 s.

## D147. The map: parts in front, lines behind
- Why: lines ran behind the cards between their ends, all in colour, and the pointer on a part lit the whole circuit up to the battery and faded the rest.
- `diagram/wires.ts` routes the lines through the channels between columns and the gaps between rows, never behind a card or a group's name, and lets lines share a track.
- Lines are grey and thin. The pointer on a part colours its own lines, on a line (after 0.16 s) that line; nothing else changes. A selection still fades the rest.
- Cards have a stronger edge and name; those with no sub-system are no longer dashed. A line's text shows for the line under the pointer and between picked parts.
