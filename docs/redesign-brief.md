# SchemaGen redesign brief

The owner likes the direction of the app but finds the main screen cluttered and hard to read. Two agents each build their own
version of the main screen. The owner looks at both and chooses. Only the chosen one gets finished.

Read `CLAUDE.md` first. Its rules win over this brief. This repository is public: use only the fictional examples.

## What the owner does with it

This matters more than anything else in this brief. In the owner's words:

> I usually open it and render things immediately. [...] I rarely ever use [Simulate]. I've never once looked at the issues panel, and
> usually search for wiring between two components in most cases.

"Render" means both: wiring diagrams as PDF, and checking the wiring from one part to another. So there are two main jobs:

1. **Look up:** show me the wiring between these two parts, and draw it.
2. **Print:** give me wiring diagrams as PDF, of what I just looked up or of the whole project.

The app makes the first one hard today, and hides the second in an Export menu of five:

- Parts can't be searched. The only search box filters the wires table at the bottom.
- With Shift-click you have to know every part in between. Pick the main battery and then the transponder, and the app only says
  "Transponder is not wired to Main battery", although a chain of parts connects them.
- The first screen is given to the issues list, which is never read, and the only blue button is Simulate, which is rarely used.

## The look

The reference is Palantir's Foundry and AIP: calm, neutral, exact, made for people who work in it all day. The owner said of an
earlier version that it "looks like Foundry (to some extent), but doesn't feel like Foundry at all". So this is about how it works,
more than about colours. What to take from that style:

- **Objects first.** You select a thing, and one place tells you about it and offers what you can do with it.
- **Quiet until it matters.** Neutral greys at rest. Colour means something is selected, wrong or dangerous.
- **Detail on demand.** Start with the overview, and open more only where you look.
- **Dense is fine, crowded is not.** Aligned, consistent and grouped beats big and empty.

Don't use Palantir names, logos or copied screens. The app has its own design system in `docs/design-tokens.md`: keep using it.
It does not use the Blueprint library, and shouldn't start to.

## What is wrong now

Measured on 1.3.0 in the running app, 1366 x 768, light theme, first open. The main screen has the same layout in 1.5.0, but measure again before
you compare numbers. `docs/screens/` is older than 1.3, so don't judge by it.

| Problem | Now |
|---|---|
| Space | Issues, map and wires table are all open. The map gets 53% of the window |
| Small text | The aircraft example is zoomed out to 0.72, so part names are about 9 px. With 450 wires it is 0.52, about 7 px |
| Everything has the same weight | 77 parts as equal cards. 33 of them are breakers, switches, fuses and relays. They look as important as a battery or a bus |
| Lopsided grouping | 56 of the 77 parts sit in one zone, Cockpit, so the zone boxes hardly help |
| Colours compete | Sub-system colours on every card, 6 wire colours and red/amber dots, all at the same time |
| Lines | 103 connections, all drawn at once, running together in the same narrow channels |
| Overlap | The "how to start" line covers the Colour buttons and, with the toolbar, the top row of parts |
| Repetition | After Simulate, one breaker problem is in the Issues list, in the summary and twice on its card |
| Little use of the table | It takes a quarter of the height to show four rows |

## What a good version does

**The main test, for both versions.** Starting from first open:

- Typing a few letters of a part's name or ID finds it, from anywhere, also with the keyboard alone.
- Choosing two parts shows every wire and part between them, with the rest out of the way. Try main battery and transponder (a chain),
  Essential bus and the XPDR breaker (one wire), and two parts that only share ground.
- One more click opens the wiring diagram of exactly that. Four actions at most from first open to the diagram.
- From that diagram, one click saves it as PDF.
- From first open, two clicks at most start the PDF of the whole project (the wiring manual). It is named so that you recognise it as
  the wiring diagrams. The other exports stay in the menu.
- If there are several routes, say so and let the user choose. If the only link is a shared ground, say that instead of drawing it as a
  route: otherwise everything is connected to everything. If there is no link, say so. Never guess one.
- Problems on the wiring you found are shown right there. That is how an issue reaches someone who never opens the list.

`peers` on each part and `cls` on each edge in the workspace data say what is wired to what, and `selection:A,B,C` already draws a chain
(D127). So this should need no change to the server.

Both versions are also judged by this list, on the aircraft example and on a made-up project of 450 wires.

1. On first open at 1366 x 768, the map gets at least 75% of the window.
2. Every name you can see on first open is at least 11 px on screen, with 450 wires too. Show less at once instead of shrinking it.
3. Nothing covers a part or a button: not on first open, not after Simulate, not with details open.
4. At rest, the map has one colour meaning at a time. Status and high voltage always stay recognisable.
5. A problem is explained in one place. Other places may point to it.
6. Besides the map, at most one panel is open at a time.
7. Someone new sees within five seconds how to look up a connection, and how many errors there are.
8. Light and dark are both finished.

## What must stay

- **Never hide a fact to look calm.** People rewire a real aircraft with this. The number of errors is always visible. When parts or
  wires are grouped, the group says how many it holds and shows the worst problem inside. Nothing is left out silently.
- Issues and Simulate stay, but step back. Issues can be closed at the start, as long as the number of errors stays visible. Simulate
  becomes an ordinary button. The most prominent controls belong to the two main jobs.
- Everything you can do today, within two clicks: import, refresh from the sheet, export menu, simulate, clear and flip switches, add a source, colour by
  sub-system or zone with its key, issues, wires table with filter, details of a part and of a wire, shift-click along a circuit,
  wiring diagram viewer, zoom and fit, light/dark, tour, back to the start screen.
- Details stay read-only and name the rows in the wire sheet (D131).
- Orange means high voltage, never the default for a low-voltage wire. Red is only for real faults. Unpowered is grey and dashed.
- Keyboard use, contrast and `prefers-reduced-motion` keep working.
- The `data-tour` attributes and action events in `docs/tour.md`. If a control moves, its attribute moves along.

## Version A: ask first

The app opens with one clear question at the top: from which part, to which part? Behind it lies a calm overview: one block per
sub-system, with bundled lines and counts. Fill in two parts and the screen becomes the answer: those parts, what is between them, and
the button for the diagram. The other blocks stay small around it. With one part filled in, you see everything wired to it. Clicking a
block opens it in place.

Watch out for: a problem inside a closed block, a route through several blocks, and parts without a sub-system. The owner has always
wanted the whole project in one diagram, so this stays one diagram, not separate pages.

## Version B: the quiet map

All parts stay on one map, but it is calm. Batteries, converters, buses and loads are cards. Breakers, switches, fuses and relays become
small symbols on the line they protect or switch. Everything is neutral at rest. Click a part, or find it with the search box, and its
circuit lights up while the rest fades. Shift-click or search a second part, wired directly or not, and only the route between them stays
lit. One panel on the right shows what is selected (a part, a wire, a route, an issue or the simulation result), with the button for the
diagram at the top.

Watch out for: a part that is on several lines, and 450 wires, where even small symbols need a plan.

## For the agent that builds a version

- Build only the version you were given, in the real app, with working data. This is a version to judge, not to ship.
- Work in `frontend/src`. Leave Python, `schemagen/app/static`, tests and other docs alone. Add no dependencies.
- Start with `docs/design-tokens.md`, `frontend/src/App.tsx`, `frontend/src/panels.tsx`, `frontend/src/cards.tsx` and
  `frontend/src/diagram/`. For why something is the way it is, look up D42, D76, D77, D78, D95, D105 and D131 in `docs/decisions.md`.
- Your copy has no `node_modules`. If you can't download packages, copy the folder from the owner's checkout. The task names the
  path. Copy it, don't link it. Then `npx tsc --noEmit` and `npx vite build --mode mock --outDir e2e-dist` work without Python.
- Read nothing else outside this repository. Folders next to the owner's checkout are confidential.
- Tests that check the old layout may fail. Name them and say why. Any other failing test is a mistake.
- If you run short of time, finish the main test (find two parts, see the route, open the diagram, save it as PDF) before anything else.
- End with: how the main test went, what you did per point of the list, with numbers for 1, 2 and 6, what doesn't work yet, and what you couldn't check.

## For the orchestrator (Claude Code)

The owner is using tokenmaxxer for the first time in this project. Say in one line what you are about to do at each step. Don't build a
version yourself, and never merge, push or delete a version without the owner's yes.

1. **Prepare.** `git status` must be clean, apart from this file. Make a branch `dev/ui-redesign` from `main`, put this file at
   `docs/redesign-brief.md` and commit it. Agents start from the last commit, so they can only read the brief once it is committed.
2. **Check the tools and get the research.** Run `status --json` as the delegate skill describes, then send these two together:

   ```json
   [{"task": "Create the file frontend/TRIAL.md with the word ready. Then run npm ci in frontend and npx tsc --version there, and add the version or the error to the file.",
     "agent": "claude", "model": "sonnet", "kind": "code", "write": true, "timeout": 600},
    {"task": "Read docs/redesign-brief.md. Research how good tools let people find the connection between two things in a large network, and how Palantir's Foundry and Blueprint keep dense screens calm. Look at circuit and harness tools, network maps and graph explorers. Give at most one page: concrete patterns we can use, each with its source, and what to avoid. Don't write code.",
     "agent": "gemini", "kind": "research", "timeout": 1200}]
   ```

   No Claude worker has run on this computer before. If the trial gives no branch, tell the owner why and send version B to Codex too.
   Remove the trial branch with `clean` and its name. Read the research critically, keep what is useful in `docs/redesign-research.md`
   (one page, with sources) and commit it. If Gemini gives nothing useful, go on without it.
3. **Send both** with `fan`, in the background, using exactly these tasks. Fill in the real path. `timeout` is in seconds: the
   default of 30 minutes may be too short for this.

   ```json
   [{"task": "Read docs/redesign-brief.md, and docs/redesign-research.md if it exists. Build version A, ask first. node_modules can be copied from <path>/frontend/node_modules.",
     "agent": "codex", "kind": "code", "effort": "high", "write": true, "timeout": 5400,
     "check": "cd frontend && npm ci --no-audit --no-fund && npm run build"},
    {"task": "Read docs/redesign-brief.md, and docs/redesign-research.md if it exists. Build version B, the quiet map. Run npm ci in frontend first, you have no node_modules.",
     "agent": "claude", "model": "sonnet", "kind": "code", "effort": "high", "write": true, "timeout": 5400,
     "check": "cd frontend && npm ci --no-audit --no-fund && npm run build"}]
   ```

   The check only proves that it builds. If one fails, read why. One new try with the error added is fine, after that ask the owner.
   The Claude worker shares your limits. While it runs, do nothing yourself but wait. If it comes back as `reserved`, tokenmaxxer
   stopped it to keep the last part of the limit for you. Its work is on its branch: tell the owner, and ask whether to wait for the
   reset or let Codex finish it.
4. **Look before the owner does.** Give each branch its own `git worktree`, in a new folder outside the folder that holds this checkout.
   In each: `npm ci` and `npm run build` in `frontend`, then start the app from that folder with this checkout's Python
   (`.venv`, `python -m schemagen app --no-browser`), on ports 8781 and 8782, each with its own empty `SCHEMAGEN_HOME`. Take the same
   screenshots of both: first open, one part chosen, two parts chosen, the diagram, the way to the PDFs, after Simulate and an issue selected, at 1366 x 768 and 1920 x 1080, plus first open
   in dark. Repeat first open with a project from `schemagen synth --wires 450 --seed 3`. Really look at them.
5. **Report to the owner:** the two addresses to click through, the screenshots side by side on one local HTML page, and one table
   with the main test and the eight points for A and B: met or not, with what you measured yourself. Do the main test by hand in both
   and count the actions. Save the same two parts as PDF in both, open the files and compare them with the same export from `main`: they must be the same. Say which one you would choose and why. The
   agents' own reports are claims, not proof. Then stop and wait.
6. **After the owner's choice** (A, B, or a mix), make a short plan and get a yes. Then finish it: tests brought in line with the
   new design, each change with its reason, the tour, `docs/design-tokens.md`, a new entry in `docs/decisions.md`, `CHANGELOG.md`, the
   built files in `schemagen/app/static`, and every check in `CLAUDE.md`. Let the agent that didn't write it review the result, and Gemini
   as a second reader if you want one. Gemini doesn't write code in this project.
