# Roadmap

What is open. Released work is in `CHANGELOG.md`, reasons are in `docs/decisions.md`, the plans up to 1.1 are in
`docs/history/roadmap-to-1.1.md`.

## Now: 1.4.0

Drawings you can rely on (D134 to D137), on branch `dev/1.4`. Open before the release: use on a real project by the owner, the Windows build with the PDF reader.

## Next: speed

- The overview's router: most of the time of a manual of 500 wires. With that, room for every label on its all-wires page (at 500 wires three have none; the check says so)
- Every chapter is laid out twice, and once more by `draw --manual`; draw again only what a refresh changed

## Later, no order

- A sheet layout banded by zone, if the dashed zone lines are not enough (D125)
- Wire lengths from zones and route segments, with service loops; then voltage drop on real lengths
- Transients in the simulation (inrush of contactors, motors and capacitive loads)
- Importer for KiCad netlists; exporters for label printers, harness testers and routing tools
- A 2D map of the vehicle
- Code signing of the installer
