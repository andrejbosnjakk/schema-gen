# Kestrel E2 demonstrator (fictional)

The example project of schemagen 1.0 and the one the quickstart tour walks through. The Kestrel E2 is an invented
two-seat electric aircraft; every name, value and part here is made up.

- `wires.xlsx`: the wire list as a readable sheet (docs/readable.md), 134 wires, and a Components tab that gives every device its
  component ID (system, sub-system, zone, code; docs/subsystems.md). Written by `make_sheet.py`; edit the
  rows there and run `python examples/aircraft/make_sheet.py` (the same rows always give the same bytes).
- `schemagen.yml`: points at the sheet; the firewall connector's `motor side` is the far half; the 400 V stub is its
  own class `HV`, drawn orange. LV is never orange (14 V red, ground black, signal blue, CAN green). The 1.3 part: seven
  systems and their sub-systems, four zones, the tail connector's zones, the cockpit split into two bundles, the EFIS as a
  hub, the Wire ID scheme and one named cable type.
- `label_ledger.json`: one Wire ID marked printed.
- `cards/`: part data for the simulation: the three batteries and the DC-DC converter (source values), the panel
  switches and the battery contactor (contacts, coil), the avionics, motor controller and BMS (loads with `p_w` and
  `v_min`, CAN pins), and the two CAN terminations.

## What is in it

| | |
|---|---|
| sources | main battery 14 V, backup battery 14 V, DC-DC converter 400 V to 13.8 V, HV battery pack (a stub: only the converter input) |
| distribution | main bus, essential bus (avionics, fed from the main bus through the avionics master and from the backup battery), cabin bus, ground bus; 17 breakers, 1 fuse, battery contactor, 7 switches |
| harness connectors (disconnects) | firewall `X-FW` (cockpit side / motor side), wing root `X-WR` (cockpit side / wing side), tail `X-TL` (cockpit side / tail side) |
| zones and bundles | cockpit `CPT` (bundles `CPT1` and `CPT2`, the instrument panel), motor bay `MOT`, wings `WNG`, tail `TAL` |
| tail and fire detection | elevator trim servo, ELT with remote switch and antenna, a shared tail ground splice; a fire detector in the motor bay |
| loads | EFIS, com radio, transponder, GPS; nav, strobe and landing lights; motor controller (LV control and CAN side), BMS, coolant pump; cabin light, USB charger, cabin fan |
| sensors | throttle position, motor and coolant temperature, outside air temperature |
| CAN | one bus, EFIS to motor controller and BMS through the firewall, terminated at the panel and in the motor bay; its segments belong to three sub-systems (AVI-DSP, PRP-MCU, EPS-BMS) |

Counts: 149 conductors, 86 components (36 devices, sources, controllers and terminators, 21 breakers, 1 fuse, 10 switches, 1 relay, 5 buses,
9 splices, 3 harness connectors).

## The three deliberate mistakes

| # | what | where | found by |
|---|---|---|---|
| 1 | **Undersized wire.** The landing light draws 6 A on a correctly sized 10 A breaker, but the wire from the breaker to the landing light switch is 22 AWG (at most 5 A per FAA AC 43.13-1B Table 11-3). The rest of the run is 18 AWG. | `W045` "Landing light switch feed", `CB-LANDING-LT` | `check`: `gauge-protection` (error). Both the check and the app's Simulate say "W045 is too thin for the 10 A LANDING LT breaker". Fix: 18 AWG. |
| 2 | **Oversized breaker.** The transponder draws 1.5 A on 20 AWG, which is fine, but its breaker is 15 A: 20 AWG allows at most 7.5 A, and 15 A is ten times the load. | `W058` "Transponder supply", `CB-XPDR` | `check`: `gauge-protection` (error). Both say "The 15 A XPDR breaker is too big for wire W058 (20 AWG, max 7.5 A)". Fix: a 3 A breaker. |
| 3 | **Load on an unpowered bus.** The cabin bus feeds three breakers (cabin light, USB charger, cabin fan) but nothing feeds the cabin bus: no wire from the main bus or any source. | `BB-CABIN-BUS`; `W113`, `W116`, `W119` and the loads `CABIN-LIGHT`, `USB-CHARGER`, `CABIN-FAN` | `check`: `no-power-source` (error, "Cabin bus has no power source"), so it is in the app's Issues at import; Simulate shows the cabin bus at 0 V and its three loads unpowered. Fix: a feed from the main bus through a breaker. |

Everything else is clean: `schemagen check examples/aircraft` reports the two `gauge-protection` errors and the `no-power-source` error above,
one info, `direction-unknown` for the three antenna coax cables (an antenna and a radio have no one-way signal), and the 1.3 cases below.

## The 1.3 planted cases (sub-systems, zones, bundles, Wire IDs)

Each new rule of docs/subsystems.md fires on its case below and nowhere else (`tests/test_subsystems.py`).

| rule | the case | also shows |
|---|---|---|
| `component-unassigned` | the OAT probe's ID has `???` for its zone | |
| `component-id-mismatch` | the coolant temperature sensor's Sub-system column says MCU, its ID says CLG (the column is used) | |
| `owner-ambiguous` | `W149`: the cabin light's dimmer link goes straight to the map light, CAB-CMF to LGT-INT | `wire-id-provisional` (no sub-system) |
| shared splice trunk (D129) | `W132`, `W133`: the tail ground run from the shared splice serves the trim servo (FLT-TRM, one leg) and the ELT (EMG-ELT, two legs with `W148`): it is the ELT's | without `W148` the tie goes to the trim servo, whose leg comes first |
| `zone-crossing` | `W134`: the fire detector in the motor bay is wired straight to the EFIS, through the firewall without a connector | `wire-id-provisional` (no bundle) |
| `disconnect-zone-mismatch` | the coolant pump's ID puts it in the cockpit, but it is wired on the firewall connector's motor side | `zone-crossing` on its two wires `W094`, `W095` |
| `wire-id-provisional` | `W128`: the ELT remote wire's gauge is `TBD` | `gauge-tbd`, `gauge-change` at X-TL pin 4 |
| `wire-id-duplicate` | the trim position wire is labelled `w124`, which prints as `W124`, the trim servo supply's label | |
| `printed-label-changed` | the ledger says `W051` was printed as `CPT1-DSP-W051-20`; since the instrument panel became bundle `CPT2` it is `CPT2-DSP-W051-20` | |

| power distribution (D126) | the panel bus strip on the main bus (`W135`), linked to its `PANEL LT` breaker and a `SPARE` breaker with no load (`W136`, `W137`, gauge `bus strip`); the panel light behind `PANEL LT` (`W138`) is LGT-INT | the feeders, strip links and bus-to-breaker wires all belong to EPS-DST, the bus's sub-system |
| pass-through (D128) | `W140`: the stall warning switch in the wing is wired straight to the EFIS through `WRT`, the wing root grommet declared in `pass_throughs:` | no `zone-crossing`; bundle `WRT`; the drawing marks the crossing |

## The 1.3d planted cases (the wiring manual's review edition)

`tests/test_manual.py`: every sheet of the manual says what the model says, no terminal is drawn with nothing on it, every flag
names a sheet that draws its wire.

| case | what it shows |
|---|---|
| `W142`, `W143`: the map light switch `MAP LT` has a zone only, no sub-system | D130: it is drawn in LGT-INT, which owns both its wires, so the flag on the breaker's sheet leads to a sheet that has the switch |
| `W145`: a map light dimmer provision wired to `X-TL` pin 5 on the cockpit side only | `open-end` (error); the tail half's pin 5 is drawn spare |
| `W146`, `W147`: a battery temperature sensor of EPS-DST wired to the EFIS only | no bus reaches it: on the distribution drawing it gets a sheet of its own |
| the battery contactor's coil, wired on another sheet of EPS-DST than its contacts | a continuation flag on each coil terminal |
| the `SPARE` breaker (1.3b) | its load side has no wire and is drawn without one |

The ELT antenna coax (`W131`) is `RG-400`, a named cable type: `labels.gauge_codes` turns it into `RG400` in its Wire ID.
