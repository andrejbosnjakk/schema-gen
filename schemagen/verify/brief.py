"""The chapters of the wiring manual (`summary:<sub-system>`, D140): sheets with one line per connection, then the wire tables. Read from the PDF and held against the wire
list; nothing of the drawing engine.

tables    every wire of the sub-system once, no other wire, with its gauge, its colour and both ends: this is what a person wires from.
lines     a line joins two parts that splices and connectors do join; the wires it names, or how many it says, what they are and the connectors it names are those of the
          wire list between the two.
whole     every connection of a part of the sub-system has a line, and its ground wires a ground mark."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from . import expect as X
from . import inked, legible
from .check import Drawing, _row_vs_model, _title, words
from .overview import _ground
from .parse import WireObs, parse_sheet, title_fields
from .pdfread import Run, Sheet

SCOPE = "summary:"
TEXT = re.compile(r"^(?:(?P<n>\d+) wires|(?P<labels>\S+(?:, \S+)*))(?: \((?P<cls>[^()]+)\))?(?: via (?P<via>\S+(?:, \S+)*))?$")
Groups = list[tuple[set[int], dict[str, set[int]]]]


class Brief(Drawing):
    """A chapter: its sheets as read, the words of every line, and its table rows as the wires it holds."""

    def __init__(self, path: Path, ex: X.Expected, pages: list[Sheet], name: str):
        # (not Drawing.__init__: it reads wires by their labels, these lines have others)
        self.path, self.ex, self.name, self.pages, self.book_pages = path, ex, name, pages, []
        self.by_label = {c.label: c for c in ex.conds}
        self.sheets = [parse_sheet(p, ex.lead, ex.conns) for p in pages]
        self.key = title_fields(pages[0]).get("scope", "").removeprefix(SCOPE)
        self.scope = f"subsystem:{self.key}"
        self.findings, self.manual, self.covered, self.table_only, self.checked = [], True, 0, 0, set()
        self._wire_ids()
        self.recs = defaultdict(list)
        self.table_labels = {r.label for sh in self.sheets for r in sh.rows}
        for sh in self.sheets:
            for r in sh.rows: self.recs[r.label].append((sh.n, None))       # type: ignore[arg-type]


def joined(ex: X.Expected) -> Groups:
    """The wires of the list as splices and connectors make them one: (their indices, {part: the ones that end at it}). A CAN bus is one also where it goes on through the
    pins of a part."""
    net, conds = ex.ctx.net, ex.ctx.m.conductors
    out: Groups = []
    seen: set[int] = set()
    for i in range(len(conds)):
        if i in seen: continue
        on, todo = {i}, [i]
        while todo:
            j = todo.pop()
            more = [k for e in (1, 2) if net.role(conds[j].end(e).device) in ("splice", "harness") for k, _ in net.at[net.node(j, e)]]
            if conds[j].can: more += [k for k, _ in net.net_ends(j) if conds[k].can]
            for k in more:
                if k not in on: on.add(k); todo.append(k)
        seen |= on
        at: dict[str, set[int]] = defaultdict(set)
        for j in on:
            for t in (ex.conds[j].a, ex.conds[j].b):
                if ex.kind.get(t[0]) not in ("splice", "harness"): at[t[0]].add(j)
        out.append((on, dict(at)))
    return out


def _texts(d: Brief, sh: Any) -> dict[int, list[str]]:
    """The words on every line: a text at a line, with the lines of text above and below it that belong to it."""
    boxes = [o for o in sh.page.outlines if o.x1 - o.x0 >= 6 and o.y1 - o.y0 >= 6]
    free = [r for r in sh.page.runs if r.top < (sh.table[1] if sh.table else sh.strip[1]) - 0.2 and not any(o.x0 - 0.2 <= r.x0 and r.x1 <= o.x1 + 0.2 and o.y0 - 0.2 <= r.top and r.bot <= o.y1 + 0.2 for o in boxes)]
    whole: list[tuple[list[Run], str]] = []
    used: set[int] = set()
    for r in sorted(free, key=lambda r: (r.top, r.x0)):
        if id(r) in used: continue
        chain = [r]
        while not TEXT.match(s := " ".join(q.s for q in chain)) or _goes_on(s):
            nxt = next((q for q in free if id(q) not in used and q not in chain and 0 <= q.top - chain[-1].bot < 1.6 and (abs(q.x0 - r.x0) < 0.3 or abs(q.x1 - r.x1) < 0.3)), None)
            if nxt is None or TEXT.match(s) and not s.endswith((",", " via", "+")) and not nxt.s.startswith(("(", "via ", "+", "wires")): break      # the words of another line
            chain.append(nxt)
        whole.append((chain, s)); used |= {id(q) for q in chain}
    from .parse import _leader, _wire_led, _wire_under
    out: dict[int, list[str]] = defaultdict(list)
    for chain, s in whole:
        on = {j for q in chain if (j := _wire_led(p, sh.page) if (p := _leader(q, sh.page)) else _wire_under(q, sh.page)) is not None}
        if len(on) > 1 and len(low := {j for q in chain if (j := _wire_under(q, sh.page, False)) is not None}) == 1: on = low       # it stands on one line and another passes beside it
        if len(on) == 1: out[on.pop()].append(s)
        elif re.match(r"^\d+ wires\b", s) or any(x.rstrip(",") in d.ex.labels for x in s.split("(")[0].split()): d.add("label", f"label text '{s}' is not on one wire", sh.n)
    return out


def _goes_on(s: str) -> bool:
    """The text is not at its end: a list goes on after a comma, and `L05 (14 V)` may be followed by `via X-FW`, `L72` by `(signal)`."""
    return s.endswith((",", " via", "+")) or "(" not in s or " via " not in s


def _end(d: Brief, sh: Any, w: WireObs, k: int) -> str:
    """What a line ends at: a part, `ground`, `CAN`, `-` a bar of something that goes no further; "" when nothing is there."""
    p, q = (w.pts[0], w.pts[1]) if k == 0 else (w.pts[-1], w.pts[-2])
    if _ground(sh.page, p, q): return "ground"
    e = next((e for e in w.ends if abs(e.p[0] - p[0]) < 0.3 and abs(e.p[1] - p[1]) < 0.3), None)
    if e is None: return ""
    if e.kind == "pin": return e.comp if e.comp != "?" else ""
    # a bar: its name stands above it
    dots = [x for x in sh.page.dot_at.near(p[0] - 45, p[1] - 0.3, p[0] + 45, p[1] + 0.3) if any(abs(a[1] - p[1]) < 0.3 and abs(b[1] - p[1]) < 0.3 and min(a[0], b[0]) - 0.3 <= min(x[0], p[0]) and max(x[0], p[0]) <= max(a[0], b[0]) + 0.3 for _, (a, b, _, st) in sh.page.seg_at.near(*p, *p) if st)]
    if not dots: return ""
    x = min(dots, key=lambda c: abs(c[0] - p[0]))
    bar = [(a, b) for _, (a, b, _, st) in sh.page.seg_at.near(*x, *x) if st and abs(a[0] - b[0]) < 0.01 and abs(a[0] - x[0]) < 0.3]
    top = min([min(a[1], b[1]) for a, b in bar] or [x[1]])
    name = [r for r in sorted(sh.page.runs, key=lambda r: r.top) if 0 <= top - r.bot <= 16 and r.x0 - 0.5 <= x[0] <= r.x1 + 0.5 and abs((r.x0 + r.x1) / 2 - x[0]) < 1]
    for i in range(len(name)):
        s = " ".join(r.s for r in name[i:])
        for t in (s, name[i].s):
            c, rest = d.ex.lead(t)
            if c and not rest: return c
        if "goes no further" in s or s == "another pin of the same part": return "-"
        if "CAN" in s.upper(): return "CAN"
    return ""


def _lines(d: Brief, groups: Groups, must: set[int], own: set[str]) -> None:
    ex = d.ex
    drawn: dict[tuple[str, str], list[set[str]]] = defaultdict(list)       # (part, what it is wired to) -> the wires each line names (all between them when it counts)
    ground = {c for c in ex.ground}
    on_sheet: dict[int, set[str]] = defaultdict(set)
    side = lambda at, p: set().union(*(js for c, js in at.items() if c == p))  # noqa: E731
    for sh in d.sheets:
        if not sh.wires: continue
        said = _texts(d, sh)
        for j, w in enumerate(sh.wires):
            a, b = _end(d, sh, w, 0), _end(d, sh, w, 1)
            if a in ("ground", "CAN", "-"): a, b = b, a
            what = " / ".join(sorted(set(said.get(j, []))))
            if not a or not b or a in ("ground", "CAN", "-"): d.add("ends", f"the line '{what}' does not join two parts ({a or 'nothing'}, {b or 'nothing'})", sh.n); continue
            if not what: d.add("label", f"the line between {a} and {b} says nothing", sh.n); continue
            m = TEXT.match(what)
            if m is None: d.add("label", f"the line between {a} and {b} says '{what}'", sh.n); continue
            if b == "ground": of = [(on, at) for on, at in groups if a in at and ground & set(at)]
            elif b == "CAN": of = [(on, at) for on, at in groups if a in at and any(ex.conds[i].cls.startswith("CAN") for i in on)]
            elif b == "-": of = [(on, at) for on, at in groups if set(at) == {a}]
            else: of = [(on, at) for on, at in groups if a in at and b in at]
            if not of: d.add("ends", f"the line '{what}' joins {a} and {b}, which no wire does", sh.n); continue
            only = [(on, at) for on, at in of if on & must and (len(at) == 2 or b in ("ground", "CAN", "-"))]     # wired to each other and to nothing else: the line has all of these
            sides = ([side(at, a) for _, at in of], [side(at, b) for _, at in of])
            full = [set().union(*s) for s in sides if any(s)]
            least = [set().union(*(side(at, p) for _, at in only)) if only else set() for p in (a, b)][:len(full)]
            if m["n"]:
                if not any(len(lo) <= int(m["n"]) <= len(hi) for lo, hi in zip(least, full)): d.add("label", f"the line between {a} and {b} says {m['n']} wires, the wire list has {' or '.join(str(len(h)) for h in full)}", sh.n)
                wires = full[0]
                names = {ex.conds[i].label for h in full for i in h}
            else:
                named = m["labels"].split(", ")
                names = set(named)
                known = [ex.conds[i] for h in full for i in h]
                wires = {c.i for c in known if c.label in named}
                bad = [x for x in named if x not in {c.label for c in known}]
                if bad: d.add("label", f"the line between {a} and {b} names {', '.join(bad)}, which is not between them", sh.n); continue
                have = Counter(named)
                if b == "CAN": bad = [js for _, at in of if (js := {ex.conds[i].label for i in at[a]}) & set(have) and not js <= set(have)]     # one bus of several
                if bad or b != "CAN" and not any({ex.conds[i].label for i in lo} <= set(have) for lo in least): d.add("missing", f"the line between {a} and {b} names {', '.join(named)}, not every wire between them", sh.n)
            drawn[a, b].append(names); drawn[b, a].append(names); on_sheet[sh.n] |= names
            cls = lambda i: "CAN" if ex.conds[i].cls.startswith("CAN") else ex.conds[i].cls or "signal"  # noqa: E731
            if b != "ground" and (m["cls"] is None or not set(m["cls"].split(" + ")) <= {cls(i) for h in full for i in h} or not m["n"] and wires and set(m["cls"].split(" + ")) - {cls(i) for i in wires}):
                d.add("label", f"the line between {a} and {b} says {m['cls']}, the wires are {', '.join(sorted({cls(i) for i in wires}))}", sh.n)
            through = {t[0] for on, _ in of for i in on for t in (ex.conds[i].a, ex.conds[i].b) if ex.kind.get(t[0]) == "harness"}
            if wrong := set((m["via"] or "").split(", ")) - {""} - through: d.add("label", f"the line between {a} and {b} goes through {', '.join(sorted(wrong))}, its wires do not", sh.n)
            if b not in ("ground", "CAN", "-") and only and len([1 for _, at in of if len(at) == 2]) == len(of) and not m["via"] and through: d.add("label", f"the line between {a} and {b} does not say that it goes through {', '.join(sorted(through))}", sh.n)
        inked.lines(d, sh)
        for f in legible.findings(sh): d.add(f.pop("kind"), f.pop("msg"), sh.n)
    of_wire = {i: {ex.conds[k].label for k in on} for on, _ in groups for i in on}
    for sh in d.sheets:                # the list says of every wire which drawing it is on
        for r in sh.rows:
            c = d.by_label.get(r.label)
            if c is not None and r.sheet and not of_wire.get(c.i, set()) & on_sheet[r.sheet]: d.add("table", f"the list puts {r.label} on sheet {r.sheet}, no line there stands for it", sh.n)
    for on, at in groups:              # is every connection there?
        if not on & must: continue
        for p in set(at) & own - ground:
            if not at[p] & must: continue
            others = set(at) - {p}
            mine = {ex.conds[i].label for i in on}
            to = ["ground"] if ground & others else [*others, *(["CAN"] if any(ex.conds[i].cls.startswith("CAN") for i in on) else []), *([] if others else ["-"])]
            ok = any(ns & mine for q in to for ns in drawn.get((p, q), []))
            if not ok: d.add("missing", f"no line shows that {p} is wired to {', '.join(sorted(others)[:3]) or 'nothing further'} ({', '.join(sorted(ex.conds[i].label for i in at[p])[:3])})")


def check_brief(d: Brief, source: dict[str, str] | None, groups: Groups) -> None:
    """All findings of a chapter; they go to d.findings."""
    ex = d.ex
    shown = ex.scope(d.scope)
    _title(d, source)
    if shown is None: d.add("title", f"{d.key} is no sub-system of the wire list"); return
    must = ex.wired(d.key)
    count: Counter[int] = Counter()
    same = Counter(c.label for c in ex.conds)
    for sh in d.sheets:
        for r in sh.rows:
            c = d.by_label.get(r.label)
            if c is None: d.add("table", f"table row {r.label} is not a wire of the wire list", sh.n); continue
            if same[r.label] == 1:
                count[c.i] += 1; d.checked.add(c.i)
                if c.i not in shown: d.add("extra", f"wire {r.label} is in the tables, the wire list does not put it in this sub-system", sh.n)
                want = words(c.colour) if c.colour else ""
                if want and not r.wire.removesuffix(", no wire").endswith(want): d.add("colour", f"table row {r.label}: '{r.wire}', the wire list says {want}", sh.n)
            _row_vs_model(d, r, c, sh.n)
        for f in legible.findings(sh) if not sh.wires else []: d.add(f.pop("kind"), f.pop("msg"), sh.n)
    for i in sorted(must):
        c = ex.conds[i]
        if same[c.label] == 1 and count[i] != 1 or c.label not in d.table_labels: d.add("missing" if not count[i] else "table", f"wire {c.label} is {'not' if not count[i] else f'{count[i]} times'} in the wire tables", conductor=c.id)
    _lines(d, groups, must, {ex.ctx.comp[r].id for r in ex.chapters[d.key]})
