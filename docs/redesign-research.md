# Redesign research

For the two versions in `docs/redesign-brief.md`, whose rules win over this page. Collected by Gemini on 2026-12-28. The orchestrator
looked up the main claims again through search summaries, not by reading each page in full. What could not be traced is marked or left out.

## Finding the connection between two things

- **Two ends, one action.** With exactly two objects selected, Foundry's graph tool Vertex offers the shortest path between them. The user
  never has to name what lies in between. It stops at the first result, which is not enough here: the brief wants every route named.
  [Vertex](https://palantir.com/docs/foundry/vertex/explore-object-relationships/)
- **Treat hubs apart.** Graph tools guard "supernodes", things linked to nearly everything, because expanding them floods the screen.
  Linkurious has a threshold for them and asks before it opens one.
  [Linkurious](https://doc.linkurious.com/admin-manual/4.0/advanced-settings) Here ground is such a hub. Applying this to routes is our
  own conclusion, not something its manual describes: leave ground out of the search, and say so when it is the only link.
- **Dim, don't delete.** Altium keeps the highlighted net in colour and shades the rest, so you keep your place on the sheet.
  [Altium](https://www.altium.com/documentation/altium-designer/sch-pcb/using-net-highlight-color) One key (Esc) should clear it.

## Showing a lot, calmly

- **Closed groups carry a count.** KeyLines starts its groups closed, with a badge for the number of items inside, and joins the links
  between groups into one line that can show how many it holds.
  [Combos](https://developers.cambridge-intelligence.com/docs/keylines/combos),
  [link aggregation](https://developers.cambridge-intelligence.com/examples/keylines/linkaggregation) We add the worst problem inside.
- **Show less when zoomed out, never smaller.** yFiles switches to simpler drawings of a node by zoom level and hides labels that would
  become too small. [Large graphs](https://docs.yworks.com/yfiles-html/dguide/large_graph_performance/),
  [level of detail](https://live.yworks.com/demos/style/level-of-detail-style/) A hidden label still needs a way to be found, and a hidden
  part still counts in a number on the screen.
- **Grey first, colour with a meaning.** Blueprint uses its grey scale for structure and keeps the core colours for what needs attention,
  each tied to an intent (primary, success, warning, danger). [Colours](https://app.unpkg.com/@blueprintjs/core@6.22.0/files/src/docs/colors.mdx)
- **One strong button.** Blueprint has solid, outlined and minimal buttons, from most to least prominent. Give the solid one to the main
  job and make the rest minimal. [Buttons](https://app.unpkg.com/@blueprintjs/core@6.22.0/files/src/components/button/buttons.mdx)
- **One panel for the selected object.** Foundry has a full view of an object and a small panel view for use beside other work, which
  holds only what matters most there. [Object views](https://palantir.com/docs/foundry/object-views/config-overview/)

## Avoid

- Everything at equal weight and every line drawn at once.
- Bundled lines without a count, or with a problem inside that the bundle does not show.
- A route through ground presented as a connection, or one route picked silently when there are more.
- Force-directed layout: it does not keep the left-to-right power flow, and the picture can change between refreshes.
- Several colour meanings on top of each other, and the same problem explained in three places.

## Plausible, but not checked

Harness tools (Zuken E3.series, Siemens Capital, RapidHarness) are said to draw breakers and fuses as small symbols on the line. No page
that shows this was found, so take it as an idea, not as evidence.
