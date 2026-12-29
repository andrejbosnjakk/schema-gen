# Changes to the demo golden files

The golden files in `tests/golden/demo/` were taken from 0.2 before any code change. M1 (typed model) reproduced
them byte for byte. Every later difference is listed here with its reason.

## M2 (rules and views)

| file | difference | why |
|---|---|---|
| X-BH.yml | DSP pin labels `Sensor supply` / `Oil temperature signal` → `SENS 5V` / `AI1 oil temp` | the demo gained a DSP card (pin types, CAN termination), so the card's pin names are used, as for the ECU |
| X-BH.yml, cut list, continuity sheet | `CB-GEN 10 A` → `CB-GEN 7.5 A` | the gauge rule (AC 43.13-1B Table 11-3) found a real error in the demo: 20 AWG may be protected by at most 7.5 A |
| cut list | L11 and L12 run device → ground bus (from and to swapped) | the direction rule found the demo's ECU ground written ground bus → device; fixed with `schemagen fix direction`, labels unchanged |
| index.html | five interface drawings (IF-BAT, IF-CB-ECU, IF-CB-GEN, IF-CB-MAIN, IF-ECU) | 7 demo conductors were in no drawing; every conductor is now in at least one |
| wires.csv | plain column names and the new columns (sides, sources, ...) | M1 neutral table (D4 in decisions.md) |

The demo also gained P (ratings, panel labels), D and O tables.

## 1.1 drawing engine (stream C)

| file | difference | why |
|---|---|---|
| docs/screens/drawings/*.svg (new) | the six reference drawings, compared byte for byte by tests/test_drawing_reference.py | regenerate with `python -m schemagen.drawing.reference` or `UPDATE_GOLDEN=1 pytest tests/test_drawing_reference.py`; change them only with a reason listed here |
| symbol-sheet.svg / .pdf | terminator drawn upright, flag `side`, battery with both leads on one side | symbols needed by the layout |

## Readable drawings, stage 1 (pagination and use of the sheet)

| file | difference | why |
|---|---|---|
| docs/screens/drawings/*.svg, *.pdf | sheets are cut between columns by what fits (the scope's components first), rows stretched up to 2x and channels widened to use the sheet; fewer, fuller sheets (aircraft components: 115 -> 94 sheets) | a sheet is split only when the content does not fit; no near-empty sheets |
| same | a block's name is left out when it only repeats the code (`BATTERY-MANAGEMENT-SYSTEM` / "Battery management system"); the same in flag texts | the repeat made blocks and flags needlessly wide |
| same | flag text wraps at 60 mm (72 mm only when it would be cut off) | narrower flags, more fits on one sheet |
| same | a bus or ground in scope has no "+ N more wires" flag | every wire of the part the sheet is about is drawn |

## Readable drawings, stage 2 (wire table, colour, words)

| file | difference | why |
|---|---|---|
| docs/screens/drawings/*.svg, *.pdf | wire table under the drawing (or on a table sheet), wire text `W052 20 AWG BK`, wires in colour, worked key and colour codes in the notes, flags `to ...` / `continues on sheet N: ...`, dashed leads on unwired terminals of parts, summary flag `+ N more wires on X`, harness name without the repeated code | part 1 and 2 of the readable-drawings brief (D114) |
| symbol-sheet-3.svg (new), symbol-sheet.pdf | third page `How to read these drawings` | part 3 of the brief |

## Drawing defects found on a real project

| file | difference | why |
|---|---|---|
| docs/screens/drawings/*.svg, *.pdf | wire casing 0.4 mm wider than the colour core (core centred at any zoom); a wire with both ends on one part is two off-sheet flags | the coloured line looked doubled on screen; such wires were drawn through the block |
| docs/screens/drawings/*.svg, *.pdf (round 1.2) | Name column in boxes, flags name drawing and sheet, drawings that do not fit one sheet are terminal strips, wire table has a SEE column, title block REV and DATE filled | the verifier needs every flag to say where it goes; strips cut the sheet count and the crossings |
| docs/screens/drawings/*.svg, *.pdf (wrap round) | title block 35 mm high with wrapped cells; wire table once per drawing with wrapped cells; one-line-more flags; one sheet per flag | nothing is cut off any more; the table repeated every wire on every sheet |
| docs/screens/drawings/01-contactor-circuit.svg (1.2 overview) | a breaker with one wired terminal has no lead on the other side and says `LINE: not in wire list` under it | a lead with no wire looked like a wire that goes nowhere |
| docs/screens/drawings/01-contactor-circuit.*, 06-multi-sheet.* (D116) | no wire-table rows for the wires behind a `+ N more wires` summary flag | they belong to the bus, whose own drawing lists them; the tables listed wires the sheet does not show |
| docs/screens/drawings/01-contactor-circuit.svg, 03-controller-40-pin-*.svg, 06-multi-sheet-*.svg (D126) | a long breaker name goes on to a second line; a breaker drawn with both sides: its line side is a flag to the bus that feeds it (`to Main bus (drawing BB-MAIN-BUS)`); the wire table and flags below move down; one more ground wire behind the summary flag (the example's panel light) | a breaker on a load's sheet led nowhere; the expert review follows power back to its bus |
| docs/screens/drawings/01-contactor-circuit.*, 06-multi-sheet.* (1.3d example) | one more wire behind the ground bus summary flag; the EFIS drawing has the battery temperature sensor's wires (W146, W147) | the example aircraft's 1.3d planted cases |
| docs/screens/drawings/01-contactor-circuit.* (D132) | the note says contacts are drawn at rest | normally closed contacts are now drawn closed, so "switches open" was no longer true |
| docs/screens/drawings/02-harness-25-pin-1, 04-can-bus, 05-can-pair-* (D144) | rows and tracks in another order | no wire crosses another on them any more |

## 1.3.0: a test limit lowered

| test | difference | why |
|---|---|---|
| frontend/e2e/real.spec.ts, fit-to-screen of the example | zoom at least 0.7 and card names at least 9 px (were 0.8 and 11 px) | the example grew from 61 to 81 cards with the 1.3 sub-systems and planted cases. At 0.8 the 1366 x 768 canvas holds 5 columns of 16 cards, 80, before zone headings and gaps, so no layout can reach it; it was red in CI since 1.3 part A. The map with the cards of 1.0 (app.spec.ts) is still held to 0.8 and 11 px. A larger project is read zoomed in |
