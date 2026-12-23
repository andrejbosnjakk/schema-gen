# Roadmap

What is open. Released work is in `CHANGELOG.md`, reasons are in `docs/decisions.md`, the plans up to 1.1 are in
`docs/history/roadmap-to-1.1.md`.

## Now: 1.3.0

The wiring manual by system and sub-system, its review edition, a verifier that reads both (D133), and a simpler app. Open after the release:

- Text that sits on a symbol or zone line on dense manual sheets (`text_on_line`, `text_overlaps_text` in `check-drawings`)
- Use of the release on a real project by the owner

## Later, no order

- A sheet layout banded by zone, if the dashed zone lines are not enough (D125)
- Wire lengths from zones and route segments, with service loops; then voltage drop on real lengths
- Transients in the simulation (inrush of contactors, motors and capacitive loads)
- Importer for KiCad netlists; exporters for label printers, harness testers and routing tools
- A 2D map of the vehicle
- Code signing of the installer
