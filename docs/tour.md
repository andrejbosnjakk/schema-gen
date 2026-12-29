# Tour hooks (1.0)

The contract between the main screen (stream B) and the quickstart tour (stream D, `frontend/src/tour/`).

- B renders `<Tour />` once at the root of the app and calls `startTour()` from the help menu ("Replay the tour").
  On first launch, after "Open the example project", B calls `startTour()` when `/api/session` says `tour_done: false`.
  D stores completion or skip with `POST /api/settings {tour_done: true}`.
- B puts these `data-tour` attributes on the controls (one element each):
  `diagram` (the React Flow wrapper), `fit` (fit-to-screen button), `node` (the first component card on the diagram,
  also on every card via `data-tour-node="ID"`), `card` (the popup dialog), `issues` (the button that opens the issues),
  `wires` (the Wires drawer handle), `simulate` (Simulate button), `add-source` (+ Source button),
  `import` (Import button), `export` (Export menu), `colour-by` (the Colour control), `cat-legend` (its legend), `help` (help menu button).
- B dispatches `window.dispatchEvent(new CustomEvent("schemagen:action", {detail: {action}}))` with `action` one of:
  `zoom` (any zoom or pan by the user), `card-open`, `card-close`, `issue-click`, `wires-open`, `wire-click`,
  `simulate-done`, `simulate-clear`, `simulate-need`, `simulate-cancel`, `source-added`, `import-start`, `import-done`, `example-open`,
  `colour-subsystem`, `colour-zone`, `shift-pick` (the first shift-click of a selection).
  A click on a Wires row sends `wire-click` and selects the wire; it no longer opens a card (the row's label does).
  The tour advances a step when the action it asks for arrives.
- Tour library: driver.js (MIT).

## Steps

Five steps on the example project (`examples/aircraft`, the fictional Kestrel E2; its mistakes are in
`examples/aircraft/README.md`), the same five as the line shown the first time a project opens (1.3e): colour, a card,
shift-click, Simulate, Export. Each step points at one `data-tour` element and advances when its action arrives; every step
also has Next / Skip tour. The texts promise only what the screen shows.

| # | target | title | text | advances on |
|---|---|---|---|---|
| 1 | `colour-by` | Colour by sub-system or zone | This is the Kestrel E2's wiring, coloured by sub-system; Key, beside it, names the colours. Click Zone to see where each part sits in the aircraft. | `colour-zone`, `colour-subsystem` |
| 2a | `[data-tour-node="CB-XPDR"]` (fallback `node`) | Click a part for its details | Click the XPDR breaker. | `card-open` (then 2b) |
| 2b | `card` | Everything about one part | Its card shows what is wrong with it and how it is wired. The footer names the rows to change in your wire sheet. Close it when you are done. | `card-close` |
| 3 | `[data-tour-node="MAIN-BATTERY"]` | Shift-click to follow a circuit | Hold Shift and click the main battery. The parts wired to it light up; Shift-click one to follow the circuit, then open its wiring diagram from the bar below. | `shift-pick` |
| 4a | `simulate` | Simulate to check power | Press Simulate to switch the power on. | `simulate-done` (then 4b) |
| 4b | `sim-summary` | What the simulation shows | Red marks a real fault: here a wire too thin and a breaker too big. Grey parts have no power: nothing feeds the cabin bus, so its loads stay off. Press Next. | Next only |
| 5 | `export` | Export the wiring diagrams | Export, then Sub-system wiring diagrams, writes one PDF with a chapter per sub-system. Whole-project overview is a PDF of its own. Import your own wire sheet to do the same with your wiring. Replay this tour from the Help menu. | Done |

- Steps 2 and 4 have phases inside one step: the counter stays "2 of 5" / "4 of 5", the popover re-anchors when a phase's
  action arrives, and the last phase waits for Next. Next in an earlier phase skips to the next step.
- Whenever the tour moves to a new step, the app closes any open card or dialog first (the tour asks with
  `window.dispatchEvent(new CustomEvent("schemagen:tour", {detail: {what: "close"}}))`). Neither request sends an action event.
- The tour steps aside (`source-pick`) while a source is placed and comes back on `source-pick-end` (added, or Esc).
- Steps 2 and 3 need `data-tour-node` on the cards (every card has it); if the node is off screen the tour first fits the view.
- A step whose target is missing is skipped and the counter shrinks ("1 of 4"); Next and Skip tour always work.
- Clicking the logo (back to the start screen) ends the tour without recording it as seen.
- `e2e/tour.spec.ts` walks the tour with the real actions (real server); `e2e/fixes.spec.ts` walks it against the mock;
  screenshots are in `docs/screens/7-tour/`.
