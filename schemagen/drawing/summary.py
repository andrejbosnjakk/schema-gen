"""The chapter of a sub-system in the wiring manual (D140): its parts on a few sheets with one line per connection instead of one per wire, then the wires of every
line in a table, with both pins, gauge and colour.

boxes     every part of the sub-system, and the parts of others it is wired to with a broken edge and the name of their sub-system. Splices and connectors have no box:
          a line runs from part to part and says which connectors it goes through.
lines     `L05 (14 V)`, `6 wires (signal) via HPW`: the wires counted where they leave the part. Where a splice joins more than two parts the lines are a star around
          what feeds them; a CAN bus is a bar all its parts are on. Ground is a mark at the part with its ground wires.
sheets    the proportions of A3, at most BIG (printed on A3 at 84 %); what does not fit goes on to a further sheet, a part on both when lines of it are on both.
tables    the wires by connection under the drawing they are on; what has no room there goes on under a later drawing or on list sheets after them, and both say so."""  # noqa: E501
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any

from ..app.workspace import _natural
from . import overview as O
from . import symbols as S
from .scope import adopted, scene, symbol
from . import table as T
from .style import GRID, SIZE, areas, dims, text_w, wrap_all

Elem = dict[str, Any]
A3 = (420.0, 297.0)
BIG = (500.0, 355.0)
FULL = 16         # boxes on a sheet
PAD_ = 5.0        # half the room between two boxes above each other
WIDTH = 390.0     # blocks of parts stand side by side up to this width
MOST = 24         # and at most when two sheets that fit together become one
HUB = 7           # a part wired to more others than this is repeated on the sheets instead of holding them together
LEAST = 25.0      # room under a drawing (mm) from which the wire list goes on there
SHARE = (10, 10, 7)          # the widths of FROM, TO and BETWEEN
FEEDS = {"battery": 0, "dcdc": 1, "breaker": 2, "fuse": 2, "relay": 3, "switch": 4, "controller": 5}


def joined(net: Any, i: int) -> set[int]:
    """The wires that splices and connectors make one with wire i. It stops at every part, so a chain from part to part stays the chain that is wired."""
    on, todo = {i}, [i]
    for j in todo:
        for e in (1, 2):
            if net.role(net.c[j].end(e).device) in ("splice", "harness"):
                for k, _ in net.at[net.node(j, e)]:
                    if k not in on: on.add(k); todo.append(k)
    return on


def connections(st: Any, key: str) -> tuple[dict[str, Any], list[Elem], dict[str, set[frozenset[str]]]]:
    """The parts of the drawing of sub-system `key` ({raw name: component}), its connections [{a, b, wires, cls, via}] (b: a raw name, `can:<bus>` or `ground`)
    and, for every wire of the chapter, the connections ({a, b}) it is a part of."""
    ctx, net, conds = st.ctx, st.ctx.net, st.m.conductors
    sc = scene(st, f"subsystem:{key}")
    role = {i["id"].partition(":")[2]: i["role"] for i in sc["items"]}
    mine = {c.raw for c in st.m.components if role.get(c.id) == "in_scope"}
    shown = {c.raw for c in st.m.components if c.id in role and c.kind not in ("splice", "harness")}
    ids = {w["id"] for w in sc["wires"]}
    con: dict[tuple[str, str], Elem] = {}
    seen: set[Any] = set()
    behind: dict[str, set[frozenset[str]]] = defaultdict(set)
    on: set[int] = set()

    def add(a: str, b: str, js: list[tuple[int, int]], via: set[str], there: list[tuple[int, int]] = []) -> None:  # noqa: B006
        for k in on: behind[conds[k].id].add(frozenset((a, b)))
        if b in mine and a not in mine: a, b = b, a
        x = con.setdefault((b, a) if (b, a) in con else (a, b), dict(a=a, b=b, wires={}, cls=set(), via=set(), at=defaultdict(set)))
        for j, e in js:
            x["wires"][conds[j].id] = conds[j]
            x["cls"].add("CAN" if conds[j].can else conds[j].kind or "signal")
        for j, e in [*js, *there]:
            t = conds[j].end(e)
            x["at"][t.device].add(t.connector or (f"pin {t.pin}" if t.pin else ""))
        x["via"] |= via
    for i, cd in enumerate(conds):
        if cd.id not in ids or i in seen: continue
        on = joined(net, i)
        if any(conds[j].can for j in on): on = set().union(*(joined(net, j) for j, _ in net.net_ends(i) if conds[j].can))       # a CAN bus is one bar, also where it goes on from a part's own pins  # noqa: E501
        seen |= on
        ends = [(j, e) for j in sorted(on) for e in (1, 2)]
        parts: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for j, e in ends:
            t = conds[j].end(e)
            if net.role(t.device) not in ("splice", "harness"): parts[t.device].append((j, e))
        via = {net.hcode[conds[j].end(e).device] for j, e in ends if net.role(conds[j].end(e).device) == "harness"}
        bars = [p for p in parts if ctx.comp.get(p) and ctx.comp[p].kind == "bus"]
        here = {p: js for p, js in parts.items() if p in shown and p not in bars}
        far = lambda j, e: {net.hcode[conds[k].end(3 - f).device] for r in net.runs(j, e) for k, f in r if net.role(conds[k].end(3 - f).device) == "harness"}  # noqa: E731
        if any(symbol(st, ctx.comp[b]) == "ground" for b in bars):
            for p, js in here.items():
                if p in mine or any(conds[j].id in ids for j, _ in js): add(p, "ground", js, {v for j, e in js for v in far(j, e)})
        elif bars:
            for b in bars:
                for p, js in [*here.items(), *((q, parts[q]) for q in bars if q > b)]:
                    if p in mine or b in mine or any(conds[j].id in ids for j, _ in js): add(p, b, js, {v for j, e in js for v in far(j, e)})
        elif any(conds[j].can for j in on) and len(parts) > 2:
            said_by = [x for j in sorted(on) for x in (conds[j].bus, conds[j].name, conds[j].func, conds[j].from_.device, conds[j].to.device)]
            names = Counter(m.group(1).upper() for x in said_by if (m := re.search(r"\b(\w{0,3}CAN\s?\d*)\b", x or "", re.I)))
            bus = min(names, key=lambda k: (not re.search(r"\d", k), -names[k], k)).strip() if names else "CAN"
            for p, js in here.items(): add(p, f"can:{bus}", js, set())
        elif len(here) > 1:
            hub = min(here, key=lambda p: (p not in mine and ctx.comp[p].kind not in FEEDS, FEEDS.get(ctx.comp[p].kind, 9) if len(here) > 2 else 0, -len(here[p]), _natural(p)))  # noqa: E501
            for p, js in here.items():
                if p != hub and (p in mine or hub in mine or len(here) == 2 or any(conds[j].id in ids for j, _ in js)): add(p, hub, js, {v for j, e in js for v in far(j, e)} if len(here) > 2 else via, here[hub])  # noqa: E501
        elif here:          # it ends at a splice or a connector from which nothing goes on, or at the part it comes from
            dead = sorted({conds[j].end(e).device for j, e in ends if net.role(conds[j].end(e).device) in ("splice", "harness")} | (set(parts) - set(here)))
            what = f"{ctx.comp[dead[0]].id if dead[0] in ctx.comp else dead[0]}, goes no further" if dead else "another pin of the same part"
            for p, js in here.items(): add(p, f"open:{what}", js, set())
    return {p: ctx.comp[p] for p in shown}, list(con.values()), {i: behind[i] for i in ids}


def sheets(cons: list[Elem]) -> list[list[Elem]]:
    """The connections of every sheet: parts wired together stay together, but not through a HUB."""
    near: dict[str, set[str]] = defaultdict(set)
    for x in cons:
        if x["b"] != "ground": near[x["a"]].add(x["b"]); near[x["b"]].add(x["a"])
    hubs = {p for p, n in near.items() if len(n) > HUB} if len(near) > FULL else set()
    left = sorted((p for p in near if p not in hubs), key=lambda p: (-len(near[p]), _natural(p)))
    groups: list[list[str]] = []
    done: set[str] = set()
    for p in left:
        if p in done: continue
        g = [p]; done.add(p)
        for q in g:
            for r in sorted(near[q] - hubs - done, key=_natural):
                if len(g) < FULL - 2: g.append(r); done.add(r)
        groups.append(g)
    groups.sort(key=lambda g: (sorted(near[g[0]] & hubs), -len(g)))
    pages: list[list[str]] = []
    size = lambda g: len(set(g) | {h for p in g for h in near[p] & hubs})  # noqa: E731
    for g in groups:
        page = next((q for q in pages if size(q + g) <= FULL), None)
        if page is None: pages.append(list(g))
        else: page += g
    out = [[x for x in cons if x["b"] != "ground" and (x["a"] in g or x["b"] in g)] for g in map(set, pages)]
    lone = [x for x in cons if x["b"] != "ground" and x["a"] in hubs and x["b"] in hubs]
    if out: out[0] += lone
    put: set[int] = set()
    for pg in out:               # a connection is on one sheet, the ground of a part on the first sheet it is on
        pg[:] = [x for x in pg if id(x) not in put]
        put |= {id(x) for x in pg}
    first: dict[str, int] = {}
    for n, pg in enumerate(out):
        for x in pg: first.setdefault(x["a"], n); first.setdefault(x["b"], n)
    for x in cons:
        if x["b"] == "ground":
            if not out: out.append([])
            out[first.get(x["a"], 0)].append(x)
    return [pg for pg in out if pg]


def place(pg: list[Elem], ident: dict[str, str], kind: dict[str, str]) -> Any:
    """Where the parts of a sheet stand: what is wired together as a block in columns, supply to load from left to right, or the best connected part in the middle and
    the others on both sides of it; the blocks side by side as far as the sheet is wide. Returns nodes -> [(x, y) of their middles] (overview._page)."""  # noqa: E501
    near: dict[str, set[str]] = defaultdict(set)
    said: dict[tuple[str, str], float] = {}
    for x in pg:
        a, b = ident[x["a"]], ident[x["b"]]
        if x["b"] == "ground": near[a] |= set(); continue
        near[a].add(b); near[b].add(a)
        said[a, b] = said[b, a] = text_w(words(x), SIZE)
    feed = lambda p: FEEDS.get(kind.get(p, ""), 9)  # noqa: E731

    def at(ns: list[Any]) -> list[tuple[float, float]]:
        node = {n.id: n for n in ns}
        left, blocks = set(node), []
        while left:
            some = min(left, key=lambda p: (-len(near[p]), _natural(p)))
            comp, todo = {some}, [some]
            for p in todo:
                for q in near[p] - comp: comp.add(q); todo.append(q)
            left -= comp
            hub = len(near[some]) > 3
            root = some if hub else min(comp, key=lambda p: (feed(p), -len(near[p]), _natural(p)))
            col, todo = {root: 0}, [root]
            high = {-1: 0.0, 1: 0.0}
            for p in todo:
                for q in sorted(near[p] - set(col), key=lambda q: (-len(near[q]), feed(q), _natural(q))):
                    side = (1 if col[p] > 0 else -1) if col[p] else 1 if not hub else -1 if feed(q) < 4 and high[-1] <= high[1] + 60 else 1 if high[1] <= high[-1] else -1  # noqa: E501
                    high[side] += node[q].h + 2 * PAD_
                    col[q] = col[p] + side
                    todo.append(q)
            cols = [sorted((p for p in comp if col[p] == c), key=_natural) for c in range(min(col.values()), max(col.values()) + 1)]
            y: dict[str, float] = {}
            for ps in cols:
                t = 0.0
                for p in ps: y[p] = t + node[p].h / 2; t += node[p].h + 2 * PAD_
                for p in ps: y[p] -= t / 2
            for _ in range(12):                 # every part to the height of those it is wired to, in turn, the order in a column following
                for ps in cols:
                    want = {p: sum(y[q] for q in sorted(near[p])) / len(near[p]) if near[p] else y[p] for p in ps}
                    ps.sort(key=lambda p: (want[p], y[p], _natural(p)))
                    top, ys = -1e9, []
                    for p in ps: top = max(want[p], top + node[p].h / 2); ys.append(top); top += node[p].h / 2 + 2 * PAD_
                    off = sum(want[p] - v for p, v in zip(ps, ys)) / len(ps)
                    y |= {p: v + off for p, v in zip(ps, ys)}
            xs, x0 = [], 0.0
            for i, ps in enumerate(cols):
                w = max(node[p].w for p in ps)
                if i:
                    mark = max([max(node[p].stub["L"], node[p].stub["R"]) for p in ps + cols[i - 1]] + [0.0])
                    x0 += max([said[p, q] for p in ps for q in near[p] if q in cols[i - 1]] + [mark]) + 15 + 5 * min(8, sum(q in cols[i - 1] for p in ps for q in near[p]) // 2)  # noqa: E501
                xs.append(x0 + w / 2); x0 += w
            mk = max([max(n.stub.values()) for p in comp if (n := node[p])] + [0.0])
            lo = min(y[p] - node[p].h / 2 for p in comp)
            blocks.append((x0 + mk, max(y[p] + node[p].h / 2 for p in comp) - lo, {p: (xs[i], y[p] - lo) for i, ps in enumerate(cols) for p in ps}))
        blocks.sort(key=lambda b: (-b[1], -b[0]))
        out: dict[str, tuple[float, float]] = {}
        X = Y = row = 0.0
        for w, h, pos in blocks:
            if X and X + w > WIDTH: X, Y, row = 0.0, Y + row + 4 * PAD_, 0.0
            out |= {p: (X + a, Y + b) for p, (a, b) in pos.items()}
            X += w + 30; row = max(row, h)
        return [out[n.id] for n in ns]
    return at


def words(x: Elem) -> str:
    """What a line says."""
    ws = sorted(x["wires"], key=_natural)
    cls = sorted(x["cls"] - {"signal"}, key=_natural) + (["signal"] if "signal" in x["cls"] else [])
    n = ", ".join(x["wires"][w].label for w in ws) if len(ws) < 3 else f"{len(ws)} wires"
    if x["b"] == "ground": return n
    return f"{n} ({' + '.join(cls)})" + (f" via {', '.join(sorted(x['via'], key=_natural))}" if x["via"] else "")


NOTES = ["One line is one connection, with its wires or their number. Black: signals and ground, red: power, blue: CAN. Splices are left out: where one joins several parts, "  # noqa: E501
         "the lines start at the part that feeds them. A box with a broken edge belongs to another sub-system. A ground mark carries the part's ground wires.",
         "The list has every wire of the sub-system with both ends, by the drawing it is on. LABEL is what is printed on the wire; BETWEEN says which parts it connects "  # noqa: E501
         "when its ends are splices or connectors."]


def ink(cls: set[str]) -> str:
    """The colour of a line: CAN blue, power red, signals and ground black."""
    return "#0060c0" if cls == {"CAN"} else "#000000" if cls & {"CAN", "signal"} or cls == {"GND"} else "#c00000"


class Chapter:
    """What the sheets of one sub-system are drawn from."""

    def __init__(self, st: Any, key: str, meta: dict[str, str]):
        self.meta, self.whole = meta, scene(st, f"subsystem:{key}")
        self.parts, self.cons, self.behind = connections(st, key)
        self.mine = {i["id"].partition(":")[2] for i in self.whole["items"] if i["role"] == "in_scope"}
        self.ends = {c.id: {c.from_.device, c.to.device} for c in st.m.conductors}
        self.ground = {c.raw for c in st.m.components if c.kind == "bus" and symbol(st, c) == "ground"}
        ad = adopted(st)
        self.home = {p: c.key or ad.get(p) or next(iter(c.power), "") for p, c in self.parts.items()}
        self.feeds: dict[str, set[str]] = defaultdict(set)          # a breaker or a bus of this sub-system: the others it feeds
        at = {p["anchor"]: i["id"].partition(":")[2] for i in self.whole["items"] for b in i["blocks"] for p in b["pins"]}
        for f in self.whole["flags"]:
            for d in ([c["drawing"] for c in f["covers"]] if f.get("covers") else [f.get("drawing", "")]):
                if d and d != key: self.feeds[at.get(f["at"], "")].add(d)

    def item(self, p: str, pins: list[Elem]) -> Elem:
        c = self.parts.get(p)
        i = f"component:{c.id if c else p}"
        if c is None or c.kind == "bus":
            return dict(id=i, model=i, role="in_scope", symbol="ground" if p == "ground" else "bus", kind="bus", code="", name=(c.name or c.id) if c else p.partition(":")[2] or p,  # noqa: E501
                        part="", location="", partial=False, column=0, blocks=[dict(id="", part="", mate="", side="", pins=[dict(q, name="") for q in pins])], attrs={})  # noqa: E501
        own = c.id in self.mine
        fed = sorted(self.feeds.get(c.id, ()), key=_natural) if own else []
        return dict(id=i, model=i, role="in_scope", symbol="block", kind=c.kind, code=(f"zone {c.zone}" if c.zone else "") if own else f"see {self.home[p]}" if self.home[p] else "other sub-system",  # noqa: E501
                    name=c.name or c.id, part=("also wired in " + ", ".join(fed[:3]) + (", ..." if len(fed) > 3 else "")) if fed else "", location="", partial=not own, column=0,  # noqa: E501
                    blocks=[dict(id="", part="", mate="", side="", pins=pins)], attrs={})

    def sheet(self, pg: list[Elem], least: tuple[float, float]) -> dict[str, Any]:
        """The sheet with these connections, at least that large."""
        pins: dict[str, list[Elem]] = defaultdict(list)
        wires = []
        for k, x in enumerate(pg):
            for e in "ab":
                p = x[e]
                at = sorted((c for c in x["at"].get(p, ()) if c), key=_natural) if p in self.parts else []
                full = len(at)
                while len(at) > 1 and len(", ".join(at)) > 34: at.pop()
                if len(at) < full: at[-1] += f" and {full - len(at)} more"
                pins[p].append(dict(n="", name=", ".join(at), type="", anchor=f"pin:{p}/{k}", spare=False))
            can = x["cls"] == {"CAN"}
            wires.append(dict(id=f"c{k}", model="", label=words(x), gauge="", colour="", hex=ink(x["cls"]), cls="CAN" if can else "power",  # noqa: E501
                              weight="medium" if len(x["wires"]) > 2 else "light", a=f"pin:{x['a']}/{k}", b=f"pin:{x['b']}/{k}", pair="", shield="", fault=None))
        items = [self.item(p, ps) for p, ps in pins.items()]
        ident = {p: i["id"] for p, i in zip(pins, items)}
        sc = dict(items=sorted(items, key=lambda i: i["id"]), wires=wires, project=self.whole["project"], pad=PAD_, least=least,
                  place=place(pg, ident, {ident[p]: self.parts[p].kind for p in pins if p in self.parts}))
        best: dict[str, Any] | None = None
        for scale in (1.0, 1.3, 1.7, 2.2, 3.0):         # a line with no room for its words: the parts farther apart
            try: sh, self.info = O._page(sc, "all", self.whole["title"], self.meta, 1, 1, scale)
            except O.NoRoute: continue
            if best is None or sh["unlabeled"] < best["unlabeled"]: best = sh
            if not best["unlabeled"]: break
        if best is None: raise ValueError(f"the sheets of {self.whole['title']} could not be drawn")
        return best

    def fit(self, pg: list[Elem]) -> dict[str, Any] | None:
        """The sheet when it is no larger than BIG and every line has its words."""
        for size in (A3, BIG):
            sh = self.sheet(pg, size)
            if sh["w_mm"] <= size[0] and sh["h_mm"] <= size[1] and not sh["unlabeled"]: return sh
        return None

    def cut(self, pg: list[Elem]) -> list[tuple[list[Elem], dict[str, Any]]]:
        """The connections as sheets that fit: a sheet that is too wide or too high is cut in two there, at the middle of its lines."""
        sh = self.fit(pg)
        wired = {x[e] for x in pg if x["b"] != "ground" for e in "ab"}
        lines = [k for k, x in enumerate(pg) if x["b"] != "ground" or x["a"] not in wired]
        if sh is not None: return [(pg, sh)]
        sh = self.sheet(pg, A3)
        if len(lines) < 2: return [(pg, sh)]
        ax = 0 if sh["w_mm"] / BIG[0] >= sh["h_mm"] / BIG[1] else 1
        mid = {w["id"]: min(p[ax] for p in w["points"]) + max(p[ax] for p in w["points"]) for w in sh["wires"]}
        lines.sort(key=lambda k: (mid[f"c{k}"], k))
        first = set(lines[:len(lines) // 2])
        one, two = [pg[k] for k in sorted(first)], [pg[k] for k in sorted(set(lines) - first)]
        here = {x[e] for x in one for e in "ab"}
        for k, x in enumerate(pg):
            if k not in lines: (one if x["a"] in here else two).append(x)
        return self.cut(one) + self.cut(two)

    def pages(self) -> list[tuple[list[Elem], dict[str, Any]]]:
        out = [q for pg in sheets(self.cons) for q in self.cut(pg)]
        boxes = lambda pg: {x[e] for x in pg for e in "ab" if x[e] in self.parts}  # noqa: E731
        i = 0
        while i < len(out):                    # two sheets that fit on one become one, the ones with a part in common first
            tries = sorted(range(i + 1, len(out)), key=lambda k: (-len(boxes(out[i][0]) & boxes(out[k][0])), k))
            for k in tries:
                both = out[i][0] + out[k][0]
                if len(boxes(both)) <= MOST and (sh := self.fit(both)) is not None: out[i] = (both, sh); del out[k]; break
            else: i += 1
        return out

    def name(self, p: str) -> str:
        c = self.parts.get(p)
        return (c.name or c.id) if c else "ground" if p == "ground" else p.partition(":")[2]

    def groups(self, pages: list[list[Elem]]) -> list[tuple[int, str, list[Elem]]]:
        """The rows of the wire table by the connection they belong to, in the order of the sheets: (sheet, the parts it is between, rows). No parts when the two
        ends of every row say them."""
        on = {frozenset((x["a"], x["b"])): (n, k) for n, pg in enumerate(pages, 1) for k, x in enumerate(pg)}
        by: dict[Any, list[Elem]] = defaultdict(list)
        for row in T.rows(dict(items=self.whole["items"], wires=self.whole["wires"], flags=[])):
            by[frozenset(self.behind[row["id"]])].append(row)
        out = []
        for cons in sorted(by, key=lambda cs: (not cs, min((on[c] for c in cs), default=(0, 0)), sorted(sorted(c) for c in cs))):
            if not cons: out.append((0, "leads to no other part", by[cons])); continue
            all_ = {p for c in cons for p in c}
            hub = next(iter(sorted((p for p in all_ if all(p in c for c in cons)), key=lambda p: (p == "ground", p not in self.parts or self.parts[p].id not in self.mine, _natural(p)))), "")  # noqa: E501
            rest = [self.name(p) for p in sorted(all_ - {hub}, key=_natural)]
            more = f" and {len(rest) - 3} more" if len(rest) > 4 else ""
            if more: rest = rest[:3]
            text = f"{self.name(hub) + ' - ' if hub else ''}{', '.join(rest)}{more}"
            direct = len(cons) == 1 and all(self.ends[r["id"]] == all_ or "ground" in all_ and self.ends[r["id"]] & all_ and self.ends[r["id"]] & self.ground for r in by[cons])  # noqa: E501
            out.append((min(on[c] for c in cons)[0], "" if direct else text, by[cons]))
        return out

    def fill(self, left: list[tuple[int, str, list[Elem]]], cap: float, cols: tuple[float, ...]) -> tuple[list[tuple[str, Any]], list[tuple[int, str, list[Elem]]]]:
        """The lines of a table of at most cap mm from what is left of the groups, and what is left after it."""
        lines: list[tuple[str, Any]] = []
        used, now = T.ROW, -1                      # the caption row
        for g, (n, text, rs) in enumerate(left):
            say = wrap_all(text, cols[6] - cols[5] - 2, SIZE) if text else []
            for i, r in enumerate(rs):
                r = {**r, "see": ""}
                k = round(T.row_h(r, cols) / T.ROW)
                row = dict(r, span=say[:k] if i < len(rs) - 1 else say, open=i < len(rs) - 1)
                say = say[k:]
                need = T.row_h(row, cols) + (T.ROW if n != now else 0)
                if used + need > cap + 1e-6:
                    if lines and lines[-1][0] == "row": lines[-1][1]["open"] = False
                    return lines, [(n, text, rs[i:]), *left[g + 1:]]
                if n != now: lines.append(("head", f"Sheet {n}" if n else "Not on a sheet")); now = n
                lines.append(("row", row)); used += need
        return lines, []

    def book(self, pages: list[tuple[list[Elem], dict[str, Any]]]) -> list[dict[str, Any]]:
        """The pages of the chapter: every drawing with its own wires under it, then those the drawings before it had no room for, and list sheets for the rest. The
        fewest pages: when it saves one, wires of later drawings fill the room that is left (`ahead`) or some sheets are larger (BIG, printed on A3 as well)."""
        groups = self.groups([pg for pg, _ in pages])
        rs = [r for _, _, x in groups for r in x]
        low = [_bottom(sh) for _, sh in pages]
        big = f"{BIG[0]:g}x{BIG[1]:g}"
        cols = {z: T.columns(rs, z, SHARE) for z in {"A3", big, *(sh["size"] for _, sh in pages)}}
        small = [k for k, (_, sh) in enumerate(pages) if areas(sh["size"])["area"][3] < areas(big)["area"][3]]
        best: tuple[list[str], list[tuple[list[tuple[str, Any]], float]]] | None = None
        for grown, ahead in ((g, a) for g in range(len(small) + 2) for a in (False, True)):
            sizes = [big if k in small[:grown] else sh["size"] for k, (_, sh) in enumerate(pages)]
            rest = big if grown > len(small) else "A3"
            left, made = groups, []
            for k, z in enumerate(sizes):
                y = math.ceil((low[k] + T.GAP) / GRID) * GRID
                cap = areas(z)["area"][1] + areas(z)["area"][3] - y
                own, early, late = [g for g in left if g[0] == k + 1], [g for g in left if 0 < g[0] <= k], [g for g in left if g[0] > k + 1 or not g[0]]
                lines: list[tuple[str, Any]] = []
                if cap >= LEAST and (now := own + early + (late if ahead else [])):
                    lines, over = self.fill(now, cap, cols[z])
                    left = sorted(over + ([] if ahead else late), key=lambda g: g[0] or 10 ** 6)
                made.append((lines, y))
            while left:
                lines, left = self.fill(left, areas(rest)["area"][3], cols[rest])
                sizes.append(rest); made.append((lines, areas(rest)["area"][1]))
            if best is None or len(made) < len(best[1]): best = (sizes, made)
        assert best is not None
        at: dict[str, list[int]] = defaultdict(list)          # `Sheet 2` -> the pages with its wires
        for k, (lines, _) in enumerate(best[1], 1):
            for a, v in lines:
                if a == "head": at[v].append(k)
        out = []
        for k, (z, (lines, y)) in enumerate(zip(best[0], best[1]), 1):
            w, h = dims(z) or A3
            sh: dict[str, Any] = dict(pages[k - 1][1]) if k <= len(pages) else dict(grid_mm=5.0, symbols=[], wires=[], texts=[], flags=[])
            said = [(a, v + (" (continued)" if at[v][0] < k else "") + (f", goes on on sheet {min(n for n in at[v] if n > k)}" if at[v][-1] > k else "") if a == "head" else v) for a, v in lines]  # noqa: E501
            rules, texts = T.draw(said, z, y, cols[z], "BETWEEN") if lines else ([], [])
            else_ = [str(n) for n in at.get(f"Sheet {k}", []) if n != k] if k <= len(pages) else []
            out.append(dict(sh, size=z, w_mm=w, h_mm=h, texts=[*sh["texts"], *texts], rules=[*sh.get("rules", []), *rules], table=dict(sheet=0, rows=T.row_data([v for a, v in lines if a == "row"])),  # noqa: E501
                            elsewhere=f"The {'other ' if k in at.get(f'Sheet {k}', []) else ''}wires of this drawing are listed on sheet {' and '.join(else_)}." if else_ else ""))  # noqa: E501
        return out


def _bottom(sh: dict[str, Any]) -> float:
    """The lowest ink of a drawing."""
    ys = [y for w in sh["wires"] for _, y in w["points"]] + [t["y"] + t["h"] for t in sh["texts"]]
    for s in sh["symbols"]:
        ys += [t["y"] + t["h"] for t in s.get("texts", [])]
        for p in s["prims"]: ys += [p[k] for k in ("y1", "y2") if k in p] + ([p["y"] + p["h"]] if "h" in p else []) + ([p["cy"] + p["r"]] if "cy" in p else []) + [q[1] for q in p.get("points", [])]  # noqa: E501
    return float(max(ys, default=0.0))


def draw(st: Any, key: str, meta: dict[str, str] | None = None) -> Any:
    """The chapter of sub-system `key` as a geometry: its sheets, then its wire tables."""
    ch = Chapter(st, key, meta or {})
    pages = ch.pages()
    if not pages: ch.info = O._info(ch.whole, ch.whole["title"], ch.meta)
    out = ch.book(pages)
    info = dict(ch.info, title=ch.whole["title"], scope=f"summary:{key}")
    for n, sh in enumerate(out, 1):
        sh.pop("unlabeled", None); more = sh.pop("elsewhere", "")
        sh.update(n=n, of=len(out), table=dict(sh["table"], sheet=n))
        sh.update(S.furniture(info, sh["size"], n, len(out), [], ([more] if more else []) + NOTES if sh["symbols"] else NOTES[1:]))
    return dict(version=1, drawing=info, sheets=out)
