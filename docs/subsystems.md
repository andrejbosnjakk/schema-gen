# Subsystems, zones, bundles and Wire IDs (1.3 contract)

How schemagen organises a wire list the way a wiring diagram manual (WDM) does: every component belongs to a system, a
sub-system and a zone; harness connectors are the disconnects between zones; every wire belongs to the sub-system it
serves and lies in one bundle; its printed Wire ID says both. Code: `core/wdm.py` (derivation), `core/rules.py` (rules),
`importers/readable.py` (the Components tab). Drawings and the app read the resolved fields below; they never derive them again.

## Inputs

### Components tab (readable sheet)

A tab named `Components` (or `readable: {components: <tab name>}`), header row anywhere in its first 10 rows, columns by
header text (case and spacing ignored; any order; all optional except Device):

| column | field | notes |
|---|---|---|
| Device (also: Name, Component Name) | the device as written in From / To | matched like the wire list's names (case, spacing and punctuation ignored) |
| an ID column: header `ID` or ending in ` ID` (`Component ID`) | `Component.ident` | `SYS-SUB-ZONE-CODE[-Name]` or `SYS-SUB-ZONE-CODE[:Name]` |
| System | `Component.system` | a code, or a name configured under `systems:` |
| Sub-system (also: Subsystem) | `Component.subsystem` | a code, or a configured name |
| Zone (also: Location) | `Component.zone` | a zone code |
| Ref | `Component.ref` | the short code (`EFIS`) |
| Kind, Code, Part | as before (1.0 Components tab) | kind and code overrides, part id |

- Blank System / Sub-system / Zone / Ref are filled from the ID. Explicit columns win; a column that disagrees with the
  ID is the rule `component-id-mismatch` (a column matches its ID part when equal to the code or to that code's configured
  name). An ID that is not of the form is reported by the same rule and fills nothing.
- Placeholders (`???`, `?`, `TBD`, `-`, `n/a`) count as blank. Nothing is guessed.
- Names given under `systems:` are turned into codes (`Avionics` -> `AVI`); a value that is neither a code nor a name stays as written.
- **Subsystem mode** is on when any component has a system or sub-system (from this tab, or a Components sheet of another
  source format). Without it schemagen works as in 1.2 (fallback, one load warning): the section title rows give each
  wire's `subsystem`, a component's sub-system is the one most of its wires carry, and the Wire ID rules are silent.
  In subsystem mode section title rows are only visual headers (kept for export).

### Component list and your own components file (schemagen.yml `components:`)

```yaml
components:
  list: ../equipment/Component list.xlsx   # a team's list, read as it is (never written)
  skip: '(?i)fuel cell'                    # regex on 'tab | system | subsystem | name | ident': rows not read
  mine: Component_zones.xlsx               # your own file (first tab): wins over the list and the Components tab
```

- The list: every tab; the header row (in the first 10) has a name column (`Component Name`, `Name`, `Device`); other columns by
  header: System, Sub-system, an ID column (`... ID ...`), a model column (`Model`, `Product code`, `Part number`). Other columns are ignored.
- A device without its own ID, system or sub-system is matched: the same name (or the name in the ID), the ID's code, a model code in
  the device name. A match gives its ID and the System / Sub-system columns when they are codes (a name such as `Airframe` is left to
  the ID). A near match (similar words) gives nothing; `component-unassigned` lists the candidates. Hubs match by the same name only.
- Your own file has the Components tab's columns (`Component` or `Device`, `Zone`, an ID column, `System`, `Sub-system`); a zone
  written `CPT - Cockpit` (a dropdown) reads as `CPT`.

### Wire sheet columns (optional)

| column | field | effect |
|---|---|---|
| Subsystem | `Conductor.subsystem` | the owner, overriding the derivation (`SYS-SUB` key, or a sub-system code unique among systems) |
| Bundle | `Conductor.bundle` | the bundle, overriding the derivation |

### schemagen.yml

```yaml
systems:                       # names for codes; used for headings and to read names in the Components tab
  EPS: {name: Electrical power, subsystems: {PWR: Power generation, DST: Power distribution}}
zones:                         # zone codes (unknown codes are reported); name and xy as before
  CPT: {name: Cockpit}
disconnects:                   # optional: the zone each half of a harness connector faces (else derived)
  X-TL: {cockpit side: CPT, tail side: TAL}     # by half name, or near: / far:
pass_throughs:                 # optional: named feed-throughs between two zones with no connector (D128)
  FWF: {name: Front firewall pass-through, zones: [NOS, CPT]}
  MBC: {name: Middle to back cabin, zones: [HYC, BHC], open: true}   # open: no wall between the zones
bundles:                       # optional: split a zone into bundles; first entry whose regex matches an end device wins
  CPT: [{id: CPT2, devices: 'panel|EFIS'}, {id: CPT1}]   # an entry without devices: the default (else <zone>1)
ownership:
  hubs: ['^EFIS$']             # regexes on component id or name: never own a wire (also cards with controller: true)
labels:
  scheme: '{bundle}-{subsystem}-{number}-{gauge}'
  gauge_codes: {'RG-?400': RG400, 'XEN-?84': XEN84, 'coax': COAX}  # regex on the gauge text -> code
readable:
  components: Components       # the tab name
```

## Resolved fields (stored in the model)

| field | meaning |
|---|---|
| `Component.system`, `.subsystem`, `.zone`, `.ref`, `.ident` | as above; `zone` falls back to the conductors' Zone column (1.2) |
| `Component.key` (property) | sub-system key: `SYS-SUB`, else whichever of the two is set, else "" |
| `ConnectorHalf.zone` | the zone the half faces |
| `Conductor.owner` | the owning sub-system key, "" when undetermined |
| `Conductor.bundle_id` | the bundle the wire row lies in, "" when undetermined |
| `Conductor.wire_id` | the Wire ID (provisional parts read `TBD`); "" for links and in fallback mode |
| `Model.subsystems` | `[{key, system, code, name, system_name}]` sorted by key: every key used by a component or owner |
| `Model.bundles` | `[{id, zone, conductors, ends}]`: `ends` the disconnect halves and device connectors at its ends |

## Derivation

**Hubs** never own a wire: buses (and ground buses), breakers, fuses, splices, harness connectors, switches, relays,
terminators, controllers (part `controller: true`, or a component matching `ownership.hubs`).

**Runs.** `Net.runs(i, e, through)` (core/net.py; `drawing.scope.walk` is the same walk without `through`) walks from end
e of conductor i through splices and harness pins and, for ownership, through in-line hubs: a breaker or fuse to its other
terminals, a switch or relay through its contacts (part data, else to every other terminal; never from or to a coil).
It stops at buses, controllers, terminators and every other terminal. The **candidates** of a conductor are the non-hub
components where the runs through it land, on both sides.

**Power distribution** (D126). From every bus (not a ground bus) a walk goes upstream through breakers and fuses (load to line
side only), relay contacts and switches, and stops at the next bus or non-hub device: the sources it reaches and the buses next to
it. A bus takes the sub-system of its own component, else of its sources (when it has several, those that feed only this bus); a
bus with neither takes the one of the nearest bus that has one (two different at the same distance: none). The wires on those
paths are the **distribution** of that sub-system: source to bus, bus to the downstream bus (strip links included), bus to each
breaker or fuse on it. The coil feed of a relay or contactor on a distribution path (from the coil to the nearest distribution
node of the same sub-system, or to a ground bus) is distribution too. Every bus, breaker, fuse, relay and switch on those paths
has the sub-system in its resolved `power` field.

**Owner** (first that applies):
1. the wire sheet's Subsystem column;
2. fallback mode: the section title (1.2);
2a. a distribution wire: the sub-system of its bus;
3. CAN (function class CAN): the bus start is the terminator direction.py starts from. The owner is the nearest non-hub
   node (fewest conductors) on the side away from the start; a terminator lead at the far end takes the nearest node on
   the other side. Ties: the node whose stub comes first in the wire list. A controller counts as a node here (it is
   what the stub serves). Without two terminations: the nearest node on either side, ties are ambiguous;
4. no candidate: the controllers where the runs land (a controller's own supply and ground); none either: follow the
   hubs upstream (through breakers and buses) to sources;
5. power and returns (not signal): drop sources when a load or a returning device is left;
6. keep the nearest candidates (fewest conductors from this one: a leg from a device to a shared splice is that
   device's); all in one sub-system: that one;
6a. power and returns whose nearest candidates are all on one side, behind a shared splice (the trunk to it): the
   sub-system with the most legs on the splice; ties: the one whose leg comes first in the wire list (D129);
7. still more than one sub-system: no owner, rule `owner-ambiguous` listing the candidates.

**Zone of an end**: a harness half's zone; a splice's zone (Components tab, else the zone most of the terminals
reachable through splices have; a tie leaves it blank); else the component's zone.

**Half zones**: `disconnects:` if set; else the zone most components wired to that half have (walked through splices,
not through other harness connectors). A configured zone that disagrees with the derived one, components on one half in
several zones, or no zone at all: rule `disconnect-zone-mismatch`. Two zones a pass-through joins count as one here: a half
set to HYC whose wires lead on into BHC through the open MBC is no mismatch.

**Bundle** of a wire row (= conductor): the Bundle column; else, when the zones of its two ends (blank ones ignored)
are one zone Z, the first `bundles: Z` entry whose `devices` regex matches the id or name of a component reached from
the wire through splices, else `Z1`. Two different zones that a pass-through joins: the wire passes through it (there is no disconnect between its ends, or
they would be in one zone) and lies in the bundle named after the pass-through (`FWF`; an open one too: one bundle for the wires
across it, whichever zone they start in). A pass-through that is not open is marked on the wire in the drawings. Two different
zones and no pass-through: no bundle, rule `zone-crossing`. No zone: no bundle.

**Wire ID**: `labels.scheme` formatted with
- `{number}`: the Label cell (blank: `TBD`);
- `{subsystem}`: the owner's sub-system code, else its system code (none: `TBD`);
- `{bundle}`: the bundle id (none: `TBD`);
- `{gauge}`: AWG number (`20 AWG` -> `20`), a cross-section in mm² (`70 mm²`, `70mm2`) -> `70MM`, a match in
  `labels.gauge_codes` -> its code; anything else -> `TBD`;
- also `{system}` and `{zone}`.

The ID is written in capitals: labels that differ only in case print alike, so `wire-id-duplicate` catches them.

Any `TBD` makes the ID provisional (rule `wire-id-provisional`). Links (`is_link`) get no Wire ID.

## Rules

| id | severity | fires when |
|---|---|---|
| `component-unassigned` | warning | subsystem mode: a component (not a splice or harness connector) has no system, sub-system or zone (a hub: no zone), or a zone code not in `zones:` (when `zones:` is set) |
| `component-id-mismatch` | warning | a Components column disagrees with its ID part, or the ID is not of the form |
| `owner-ambiguous` | warning | rule 7 above, or no candidate and no source upstream |
| `zone-crossing` | warning | a wire row's ends are in two zones with no disconnect and no pass-through between them |
| `wire-id-provisional` | info | a Wire ID has a `TBD` part (the message names the parts) |
| `wire-id-duplicate` | error | two wire rows share a complete (non-provisional) Wire ID |
| `printed-label-changed` | error | a ledger entry marked printed records a Wire ID that differs from the current one |
| `disconnect-zone-mismatch` | warning | see half zones |

Object refs: `component:<id>`, `conductor:<id>`, `connector:<id>`, `subsystem:<key>`, `bundle:<id>`.

## Printed labels

`schemagen labels <project> --printed [LABEL ...]` records the current Wire ID of those wires (all when none is given)
in the ledger (`LabelEntry.wire_id`, `printed: true`). After that, a change to the wire's bundle, owner, label or gauge
changes its computed Wire ID and raises `printed-label-changed`; the fix is to reprint the label (`--printed` again) or
undo the change.

## Scopes (for the drawings)

- `subsystem:<key>`: the components whose `key` is `<key>` drawn in full, every conductor whose `owner` is `<key>`.
- `bundle:<id>`: every conductor whose `bundle_id` is `<id>`, its end connectors and disconnect halves.

## The review edition (1.3d)

`schemagen draw <project> --manual --edition review` writes `wiring-manual-review.pdf`, the manual as one book for a design
review: cover (project, revision, date, wire list name and sha256, the scope line from `manual: {scope: ...}` in
schemagen.yml), how to read, the zone map with the disconnect and pass-through table, power distribution (the sub-systems that
feed a bus), the other sub-systems in `systems:` order, "To be assigned" (only the unowned components and wires, one line each
saying why, then their drawing), zone crossings (left out when there are none) and the open findings (errors, plus
`gauge-protection`, `gauge-tbd` on a gauge that is blank or TBD, `component-unassigned` and `owner-ambiguous`). PDF bookmarks per
part, per chapter and per sheet; every title block reads `n of N · p of P`, the sheet of its chapter and the page of the
book. The normal manual has the same chapters without the front and back matter.

## The chapter of a sub-system (1.5, D140)

A few sheets with the parts of the sub-system and one line per connection (`6 wires (signal) via HPW`), and under each drawing the table of its wires, with gauge,
colour and both pins, splices included; what has no room there goes on on a sheet the heading names (D141). `subsystem:<key>` in the app and in both books is this chapter (`schemagen/drawing/summary.py`; its title block scope is
`summary:<key>`). `schemagen draw --scope subsystem:<key>` still draws every wire on sheets of its own, as the manual did up to 1.4.

A switch, relay, fuse, breaker or terminator with no sub-system and no power is drawn in the sub-system that owns most of
its wires (D130). `schemagen check-drawings` reads the sub-system drawings and both books back and compares them with the wire list (D133, D140): every
wire in the chapter of its sub-system, its ends, label, Wire ID, gauge, colour and pass-through, the contacts and coils drawn, wires on one line or
through a part, flags, tables, contents and page numbers. It reports a terminal with neither a wire nor a dashed lead (`dangling`).
