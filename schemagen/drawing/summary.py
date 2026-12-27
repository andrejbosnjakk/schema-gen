"""The summary of a sub-system: its parts on one sheet (a few when there are many), one line per connection instead of one per wire. SAMPLE, not part of an export yet.

boxes     every part of the sub-system, and the parts of others it is wired to with a broken edge and the name of their sub-system. Splices and connectors have no box:
          a line runs from part to part and says which connector it goes through.
lines     `L05 (14 V)`, `6 wires (signal) via HPW`: the wires counted where they leave the part. Where a splice joins more than two parts the lines are a star around what feeds them; a CAN bus is
          a bar all its parts are on. Ground is a mark at the part with the number of its ground wires.
sheets    at most FULL boxes; a part wired to very many others (a controller) is on each sheet that needs it."""  # noqa: E501
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from ..app.workspace import _natural
from . import overview as O
from . import symbols as S
from .scope import adopted, scene, symbol
from .style import SIZE, text_w

Elem = dict[str, Any]
FULL = 16         # boxes on a sheet
PAD_ = 5.0        # half the room between two boxes above each other
WIDTH = 390.0     # blocks of parts stand side by side up to this width
HUB = 7           # a part wired to more others than this is repeated on the sheets instead of holding them together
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


def connections(st: Any, key: str) -> tuple[dict[str, Any], list[Elem], set[str]]:
    """The parts of the drawing of sub-system `key` ({raw name: component}), its connections [{a, b, wires, cls, via}] (b: a raw name, `can:<bus>` or `ground`)
    and the wires they stand for."""
    ctx, net, conds = st.ctx, st.ctx.net, st.m.conductors
    sc = scene(st, f"subsystem:{key}")
    role = {i["id"].partition(":")[2]: i["role"] for i in sc["items"]}
    mine = {c.raw for c in st.m.components if role.get(c.id) == "in_scope"}
    shown = {c.raw for c in st.m.components if c.id in role and c.kind not in ("splice", "harness")}
    ids = {w["id"] for w in sc["wires"]}
    con: dict[tuple[str, str], Elem] = {}
    seen: set[Any] = set()
    said: set[str] = set()

    def add(a: str, b: str, js: list[tuple[int, int]], via: set[str], there: list[tuple[int, int]] = []) -> None:  # noqa: B006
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
        if any(conds[j].can for j in on): on = {j for j, _ in net.net_ends(i)}       # a CAN bus is one bar, also where it goes on from a part's own pins
        seen |= on
        ends = [(j, e) for j in sorted(on) for e in (1, 2)]
        parts: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for j, e in ends:
            t = conds[j].end(e)
            if net.role(t.device) not in ("splice", "harness"): parts[t.device].append((j, e))
        via = {net.hcode[conds[j].end(e).device] for j, e in ends if net.role(conds[j].end(e).device) == "harness"}
        bars = [p for p in parts if ctx.comp.get(p) and ctx.comp[p].kind == "bus"]
        here = {p: js for p, js in parts.items() if p in shown and p not in bars}
        said |= {conds[j].id for j in on} & ids
        far = lambda j, e: {net.hcode[conds[k].end(3 - f).device] for r in net.runs(j, e) for k, f in r if net.role(conds[k].end(3 - f).device) == "harness"}  # noqa: E731
        if any(symbol(st, ctx.comp[b]) == "ground" for b in bars) or not bars and all(conds[j].kind == "GND" for j in on) and len(parts) < 2:
            for p, js in here.items():
                if p in mine or any(conds[j].id in ids for j, _ in js): add(p, "ground", js, {v for j, e in js for v in far(j, e)})
        elif bars:
            for b in bars:
                for p, js in here.items():
                    if p in mine or b in mine: add(p, b, js, {v for j, e in js for v in far(j, e)})
        elif any(conds[j].can for j in on) and len(parts) > 2:
            said_by = [x for j in sorted(on) for x in (conds[j].bus, conds[j].name, conds[j].func, conds[j].from_.device, conds[j].to.device)]
            names = Counter(m.group(1).upper() for x in said_by if (m := re.search(r"\b(\w{0,3}CAN\s?\d*)\b", x or "", re.I)))
            bus = min(names, key=lambda k: (not re.search(r"\d", k), -names[k], k)).strip() if names else "CAN"
            for p, js in here.items(): add(p, f"can:{bus}", js, set())
        elif len(here) > 1:
            hub = min(here, key=lambda p: (p not in mine and ctx.comp[p].kind not in FEEDS, FEEDS.get(ctx.comp[p].kind, 9) if len(here) > 2 else 0, -len(here[p]), _natural(p)))  # noqa: E501
            for p, js in here.items():
                if p != hub and (p in mine or hub in mine or len(here) == 2): add(p, hub, js, {v for j, e in js for v in far(j, e)} if len(here) > 2 else via, here[hub])  # noqa: E501
    return {p: ctx.comp[p] for p in shown}, list(con.values()), said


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
                    want = {p: sum(y[q] for q in near[p]) / len(near[p]) if near[p] else y[p] for p in ps}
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


def details(st: Any, key: str) -> dict[str, str]:
    """{component id: the sheets of the chapter of `key` it is drawn on}: `sheets 3-9, 12`, the first few when there are many."""
    from .engine import draw as chapter
    on: dict[str, set[int]] = defaultdict(set)
    for sh in chapter(st, f"subsystem:{key}")["sheets"]:
        for y in sh["symbols"]: on[y["model"].partition(":")[2]].add(sh["n"])
    out = {}
    for c, ns in on.items():
        runs: list[list[int]] = []
        for n in sorted(ns):
            if runs and n == runs[-1][1] + 1: runs[-1][1] = n
            else: runs.append([n, n])
        out[c] = ("sheet " if len(ns) == 1 else "sheets ") + ", ".join(f"{a}-{b}" if b > a else f"{a}" for a, b in runs[:3]) + (", ..." if len(runs) > 3 else "")
    return out


def draw(st: Any, key: str, meta: dict[str, str] | None = None, where: dict[str, str] | None = None) -> tuple[Any, set[str]]:
    """The summary sheets of sub-system `key` as a geometry, and the wires they stand for. where: {component id: the sheets of its details}."""
    parts, cons, said = connections(st, key)
    ad = adopted(st)
    where = details(st, key) if where is None else where
    pages = sheets(cons)
    out: list[Any] = []
    info: dict[str, str] = {}
    whole = scene(st, f"subsystem:{key}")
    mine = {i["id"].partition(":")[2] for i in whole["items"] if i["role"] == "in_scope"}
    for n, pg in enumerate(pages, 1):
        pins: dict[str, list[Elem]] = defaultdict(list)
        wires = []
        for k, x in enumerate(pg):
            ref = {e: f"pin:{x[e]}/{k}" for e in "ab"}
            for e in "ab":
                conn = ", ".join(sorted((c for c in x["at"].get(x[e], ()) if c), key=_natural)) if x[e] in parts and parts[x[e]].kind != "bus" else ""
                pins[x[e]].append(dict(n="", name=conn if len(conn) < 34 else conn[:31] + "...", type="", anchor=ref[e], spare=False))
            can = x["cls"] == {"CAN"}
            power = not x["cls"] & {"CAN", "signal"}
            wires.append(dict(id=f"c{k}", model="", label=words(x), gauge="", colour="", hex="#0060c0" if can else "#c00000" if power else "#000000", cls="CAN" if can else "power",  # noqa: E501
                              weight="medium" if len(x["wires"]) > 2 else "light", a=ref["a"], b=ref["b"], pair="", shield="", fault=None))
        items: list[Elem] = []
        for p, ps in pins.items():
            c = parts.get(p)
            sym = "ground" if p == "ground" else "bus" if p.startswith("can:") or c and c.kind == "bus" else "block"
            own = c is not None and c.id in mine
            if sym == "bus": ps = [dict(q, name="") for q in ps]
            see = "" if not c else where[c.id] if c is not None and own and c.id in where else "" if own else f"see {home}" if (home := c.key or ad.get(c.raw) or next(iter(c.power), "")) else "other sub-system"  # noqa: E501
            items.append(dict(id=f"component:{c.id if c else p}", model=f"component:{c.id if c else p}", role="in_scope", symbol=sym, kind=c.kind if c else "bus", code=see,  # noqa: E501
                              name=(c.name or c.id) if c else p.partition(":")[2] or p, part="", location="", partial=not own and sym == "block", column=0,
                              blocks=[dict(id="", part="", mate="", side="", pins=ps)], attrs={}))
        sc = dict(items=sorted(items, key=lambda i: i["id"]), wires=wires, project=whole["project"], pad=PAD_,
                  place=place(pg, {p: f"component:{parts[p].id if p in parts else p}" for p in pins}, {f"component:{c.id}": c.kind for c in parts.values()}),
                  least=(420.0, 297.0))
        title = whole["title"] + " - summary"
        best = None
        for scale in (1.0, 1.3, 1.7, 2.2, 3.0):
            try: sh, info = O._page(sc, "all", title, meta or {}, n, len(pages), scale)
            except O.NoRoute: continue
            if best is None or sh["unlabeled"] < best["unlabeled"]: best = sh
            if not best["unlabeled"]: break
        if best is None: raise ValueError(f"the summary of {key} could not be drawn")
        size = best["size"]
        best.update(S.furniture(info, size, n, len(pages), [], [
            "One line is one connection of one or more wires, named or counted; black: signals, red: power, blue: CAN. Splices are left out: where one joins several parts, the lines start at the part that feeds them.",  # noqa: E501
            "A box with a broken edge belongs to another sub-system. A ground mark carries the part's ground wires."]))
        out.append(best)
    return dict(version=1, drawing=dict(info, title=whole["title"] + " - summary"), sheets=out), said
