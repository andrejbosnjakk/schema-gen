"""The power distribution sheets of the wiring manual (D126): a sub-system that holds buses (Component.power) is drawn a bus per sheet, like a
one-line diagram. A bus's sheet holds what feeds it (sources, their breakers, contactors and the coil circuits of those) on the left and the
breakers on it, each with the load it feeds as a flag, on the right; a wire from one bus to another is on the sheet of the bus it feeds (the one
further from the sources) and a continuation flag on the other. Whatever no bus reaches is on a last sheet. The layout of each sheet is
layout.place: feeds to the left of the bus, what it feeds to the right."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from . import layout as L
from . import route as R
from . import symbols as S
from .geometry import Anchor
from .symbols import _contacts
from .style import GRID, SIZE, areas, ceil_to, text_w

Elem = dict[str, Any]


def _apart(sc: Elem) -> Elem:
    """The scene with every pole and the coil of a switch or relay as a part of its own (`<id>:coil`, `<id>:pole2`): on these sheets a row runs through
    one contact, and a coil circuit is a row of its own, so no wire has to run back through the symbol to reach the other terminals."""
    out: list[Elem] = []
    for it in sc["items"]:
        if it["symbol"] not in ("switch", "relay"): out.append(it); continue
        poles, coil, rest = _contacts(it)  # type: ignore[arg-type]
        known = zip(poles, it["attrs"].get("contacts") or [])
        groups = [(f"pole{i}", [r for r in p if r], dict(it["attrs"], contacts=[c], coil=None)) for i, (p, c) in enumerate(known, 1)]
        if coil: groups.append(("coil", [r for r in coil.values() if r], dict(it["attrs"], contacts=[])))
        if rest: groups.append(("rest", rest, dict(it["attrs"], contacts=[], coil=None)))
        for k, (tag, refs, attrs) in enumerate(groups):
            bl = [b for b in (dict(b, pins=[p for p in b["pins"] if p["anchor"] in refs]) for b in it["blocks"]) if b["pins"]]
            if not bl: continue
            nm = it["name"] or it["code"]
            what = "coil" if tag == "coil" else f"pole {tag[4:]}" if tag.startswith("pole") and len(poles) > 1 else "contact" if coil and tag != "rest" else ""
            out.append(dict(it, id=it["id"] if k == 0 else f"{it['id']}:{tag}", name=f"{nm}, {what}" if what else nm, blocks=bl, attrs=attrs))
    return dict(sc, items=out)


def applies(st: Any, sc: Elem) -> bool:
    """A sub-system scope whose sub-system has the distribution of a bus."""
    if sc["scope"]["kind"] != "subsystem": return False
    k = sc["scope"]["ids"][0]
    return any(c.kind == "bus" and k in c.power for c in st.m.components)


def _groups(st: Any, sc: Elem) -> list[tuple[list[tuple[str, Elem]], str]]:
    """The elements (wires and flags) of each sheet: a group per bus of the sub-system, nearest the sources first, then the coil circuit of
    each relay on a feed (wdm), then the rest (returns to a ground bus, and what no bus reaches)."""
    from ..core.wdm import derive
    items = {it["id"]: it for it in sc["items"]}
    owner = {p["anchor"]: it["id"] for it in sc["items"] for b in it["blocks"] for p in b["pins"]}
    whole = lambda i: i if i + ":coil" not in items else i + ":coil"  # noqa: E731
    coil = {st.m.conductors[i].id: whole(f"component:{st.ctx.comp[r].id}") for i, r in derive(st.ctx).coil.items()}
    gnd = lambda w: "ground" in (items[owner[w["a"]]]["symbol"], items[owner[w["b"]]]["symbol"])  # noqa: E731
    adj: dict[str, set[str]] = defaultdict(set)
    for w in sc["wires"]:
        u, v = owner[w["a"]], owner[w["b"]]
        if u != v and w["id"] not in coil and not gnd(w): adj[u].add(v); adj[v].add(u)
    key = sc["scope"]["ids"][0]
    comp = {f"component:{c.id}": c for c in st.m.components}
    buses = sorted(i for i, it in items.items() if it["symbol"] == "bus" and i in comp and key in comp[i].power)
    hops: dict[str, int] = {i: 0 for i in items if i in comp and st.ctx.is_source(comp[i])}   # from the sources
    q = deque(sorted(hops))
    while q:
        u = q.popleft()
        for v in sorted(adj[u]):
            if v not in hops: hops[v] = hops[u] + 1; q.append(v)
    far = len(items) + 1
    order = sorted(buses, key=lambda b: (hops.get(b, far), L._nat(items[b]["code"])))
    home: dict[str, str] = {b: b for b in order}  # item -> the bus whose sheet draws it: the nearest, not through another bus
    q = deque(order)
    while q:
        u = q.popleft()
        for v in sorted(adj[u], key=lambda v: L._nat(v)):
            if v not in home and v not in buses: home[v] = home[u]; q.append(v)
    out: dict[str, list[tuple[str, Elem]]] = {b: [] for b in order}
    ctl: dict[str, list[tuple[str, Elem]]] = defaultdict(list)   # relay -> its coil circuit
    at_coil: dict[str, str] = {}                                 # anchor or item on a coil circuit -> the relay
    rest: list[tuple[str, Elem]] = []
    for w in sc["wires"]:
        u, v = owner[w["a"]], owner[w["b"]]
        if w["id"] in coil:
            ctl[coil[w["id"]]].append(("w", w))
            for x in (w["a"], w["b"], u, v): at_coil.setdefault(x, coil[w["id"]])
            continue
        hs = [home[x] for x in (u, v) if x in home]
        if not hs or gnd(w): rest.append(("w", w)); continue    # returns: on the last sheet
        if u in out and v in out:                               # bus to bus: a flag on each bus's sheet, naming the other
            for a, o in ((w["a"], w["b"]), (w["b"], w["a"])): out[owner[a]].append(("f", L._flag(sc, w, a, o, None)))
            continue
        out[max(hs, key=lambda b: (hops.get(b, far), order.index(b)))].append(("w", w))
    for f in sc["flags"]:
        u = owner[f["at"]]
        if f["at"] in at_coil: ctl[at_coil[f["at"]]].append(("f", f))
        elif items[u]["symbol"] == "ground": rest.append(("f", f))
        elif u in home: out[home[u]].append(("f", f))
        elif u in at_coil: ctl[at_coil[u]].append(("f", f))
        else: rest.append(("f", f))
    gb = next((i for i, it in items.items() if it["symbol"] == "ground"), "")
    return [(g, r) for g, r in [*((out[b], b) for b in order), *((ctl[r], r) for r in sorted(ctl, key=L._nat)), (rest, gb)] if g]


def _sheet(st: Any, sc: Elem, es: list[tuple[str, Elem]], root: str, nums: dict[str, list[int]] | None = None, me: int = 0,
           sib: set[str] | None = None) -> Elem:
    """The page of some elements with its root and the parts on the root's feeding side (`up`: they reach a source or another bus without it).
    `sib`: the conductors of the root's other sheets, not repeated here as flags."""
    if nums: es = [(k, dict(e, sheet=min((n for n in nums[L._cid(e)] if n != me), default=None)) if k == "f" and e["kind"] == "continuation" else e) for k, e in es]
    pg = L._page(sc, es, nums, me)
    if not root or root not in {it["id"] for it in pg["items"]}: return pg
    comp = {f"component:{c.id}": c for c in st.m.components}
    owner = {p["anchor"]: it["id"] for it in pg["items"] for b in it["blocks"] for p in b["pins"]}
    owner |= {p["anchor"]: it["id"] for it in sc["items"] for b in it["blocks"] for p in b["pins"]}
    from ..core.wdm import derive
    sym = {it["id"]: it["symbol"] for it in sc["items"]}
    coil = {st.m.conductors[i].id for i in derive(st.ctx).coil}
    ends = [(w["id"], owner[w["a"]], owner[w["b"]]) for w in sc["wires"]]
    ends += [(f["model"].removeprefix("conductor:"), owner[f["at"]], owner.get(f.get("target", ""), ""))   # a flag to a part elsewhere stands for it
             for f in pg["flags"]]
    adj: dict[str, set[str]] = defaultdict(set)
    for c, u, v in ends:       # the whole scope, power paths only: a part is upstream when it reaches a source without passing the root
        if u and v and u != v and c not in coil and "ground" not in (sym.get(u), sym.get(v)): adj[u].add(v); adj[v].add(u)
    start = sorted(i for i in adj if i != root and i in comp and st.ctx.is_source(comp[i]))
    up: set[str] = set()
    q = deque(start)
    while q:
        u = q.popleft()
        if u in up or u == root: continue
        up.add(u); q.extend(sorted(adj[u]))
    own = [e for _, e in es]
    held = {a for w in pg["wires"] for a in (w["a"], w["b"])} | {f["at"] for f in pg["flags"] if f in own}
    kept = lambda f: f["at"] not in held and sym.get(owner[f["at"]]) not in ("bus", "ground")  # noqa: E731   (a terminal drawn with nothing else on it)
    if sib: pg = dict(pg, flags=[f for f in pg["flags"] if not (f["id"].startswith("cont:") and owner[f["at"]] == root and L._cid(f) in sib and f not in own and not kept(f))])  # noqa: E501
    gnd = lambda f: sym.get(owner[f["at"]]) == "ground" and owner[f["at"]] != root  # noqa: E731   (a ground bus reached from another root: its other returns
    pg = dict(pg, flags=[f for f in pg["flags"] if not (f["id"].startswith("cont:") and gnd(f) and f not in own)])  # are on its own sheets)
    return dict(pg, root=root, up=sorted(up))


def _fit(st: Any, sc: Elem, g: list[tuple[str, Elem]], root: str, size: str, sib: set[str]) -> bool:
    memo, key = sc.setdefault("_fits", {}), (root, frozenset((k, e["id"]) for k, e in g), frozenset(sib))       # (sc is a copy of its own, _apart)
    if key in memo: return bool(memo[key])
    _, _, aw, ah = areas(size)["area"]
    elsewhere: dict[str, list[int]] = defaultdict(lambda: [99])      # with the flags to the other sheets, which take room too
    elsewhere[""]                                                    # (an empty map means: no other sheets)
    r = L.place(dict(_sheet(st, sc, g, root, elsewhere, 0, sib), draft=True), size)
    memo[key] = bool(r["w"] <= aw and r["h"] <= ah)
    return bool(memo[key])


def _most(top: int, guess: int, ok: Any) -> int:
    """The most things (1 to top) for which ok holds, one being taken as given; ok is asked near `guess` first, it lays out a sheet each time."""
    lo, hi = 1, top + 1             # ok(lo), not ok(hi)
    k, d = min(max(guess, 1), top), 1
    while hi - lo > 1:
        k = min(max(k, lo + 1), hi - 1)
        if ok(k): lo = k; k, d = (lo + d if hi == top + 1 else (lo + hi) // 2), 2 * d
        else: hi = k; k, d = (hi - d if lo == 1 else (lo + hi) // 2), 2 * d
    return lo


def _split(st: Any, sc: Elem, g: list[tuple[str, Elem]], root: str, size: str) -> list[tuple[list[tuple[str, Elem]], str]]:
    """A sheet that does not fit: its branches (what hangs off one tap of the root) packed in order onto sheets, what feeds the root first."""
    sib = {L._cid(e) for _, e in g}
    if len(g) < 2 or _fit(st, sc, g, root, size, sib): return [(g, root)]
    up = set(_sheet(st, sc, g, root).get("up", []))
    owner = {p["anchor"]: it["id"] for it in sc["items"] for b in it["blocks"] for p in b["pins"]}
    par: dict[str, str] = {}

    def find(x: str) -> str:
        return x if par.setdefault(x, x) == x else find(par[x])
    ends = [[owner[x] for x in ((e["a"], e["b"]) if k == "w" else (e["at"],))] for k, e in g]
    for i, es in enumerate(ends):
        ns = [x for x in es if x != root] or [f"#{i}"]          # a flag on the root is a branch of its own
        for x in ns[1:]: par[find(x)] = find(ns[0])
        ends[i] = ns
    br: dict[str, list[tuple[str, Elem]]] = defaultdict(list)
    for (k, e), es in zip(g, ends): br[find(es[0])].append((k, e))
    feed = {r for r in br if any(find(x) == r for x in up if x in par)}
    order = sorted(br, key=lambda r: (r not in feed, g.index(br[r][0])))
    out: list[list[tuple[str, Elem]]] = [[]]
    i, step = 0, 4
    while i < len(order):       # as many branches as fit, starting from as many as fitted on the sheet before
        rest = order[i:]
        step = _most(len(rest), step, lambda k: _fit(st, sc, [ke for r in rest[:k] for ke in br[r]], root, size, sib))      # noqa: B023
        if i: out.append([])
        out[-1] += [ke for r in rest[:step] for ke in br[r]]
        i += step
    if len(out) > 1 or len(br) > 1: return [q for c in out for q in ([(c, root)] if _fit(st, sc, c, root, size, sib) else _split(st, sc, c, root, size))]
    depth = {root: 0}                       # one branch too big for a sheet: the parts nearest the root here, the rest on the next sheet
    q = deque([root])
    adj: dict[str, set[str]] = defaultdict(set)
    for es in ends:
        for x in es: adj[x] |= set(es) - {x}
    for k, e in g:
        if k == "w" and root in (owner[e["a"]], owner[e["b"]]): adj[root] |= {owner[e["a"]], owner[e["b"]]} - {root}
    while q:
        u = q.popleft()
        for v in sorted(adj[u]):
            if v not in depth: depth[v] = depth[u] + 1; q.append(v)
    far = len(depth) + 1
    ranked = sorted(g, key=lambda ke: max(depth.get(x, far) for x in ([owner[ke[1]["a"]], owner[ke[1]["b"]]] if ke[0] == "w" else [owner[ke[1]["at"]]])))
    n = _most(len(ranked) - 1, 12, lambda k: _fit(st, sc, ranked[:k], root, size, sib))
    return [(ranked[:n], root), *_split(st, sc, ranked[n:], root, size)]


def _reach(sc: Elem, es: list[tuple[str, Elem]], root: str) -> tuple[list[tuple[str, Elem]], list[tuple[str, Elem]]]:
    """The elements joined to the root through the others, and the rest: a power sheet's rows grow from its root, so what does not reach it
    (parts no bus reaches, on the ground bus's sheet) goes on a sheet of its own."""
    owner = {p["anchor"]: it["id"] for it in sc["items"] for b in it["blocks"] for p in b["pins"]}
    ends = [{owner[x] for x in ((e["a"], e["b"]) if k == "w" else (e["at"],))} for k, e in es]
    seen, grew = {root}, True
    while grew:
        grew = False
        for s in ends:
            if s & seen and not s <= seen: seen |= s; grew = True
    return [ke for ke, s in zip(es, ends) if s & seen], [ke for ke, s in zip(es, ends) if not s & seen]


def pages(st: Any, sc: Elem, size: str = "A3", plan: dict[str, Any] | None = None) -> list[Elem]:
    """The sheets of a distribution scope (see the module)."""
    whole, sc = sc, _apart(sc)
    roots: list[str] = []

    def cut() -> list[Any]:
        made = [q for g0, root in _groups(st, sc) for g, r in zip(_reach(sc, g0, root) if root else (g0, []), (root, "")) if g for q in _split(st, sc, g, r, size)]
        roots[:] = [r for _, r in made]
        return [es for es, _ in made]
    es_ = L.kept(plan, [("w", w) for w in sc["wires"]] + [("f", f) for f in sc["flags"]], cut)
    if plan is not None: roots = plan.setdefault("roots", roots)
    parts = list(zip(es_, roots))
    nums: dict[str, list[int]] = defaultdict(list)
    for n, (es, _) in enumerate(parts, 1):
        for _, e in es: nums[L._cid(e)].append(n)
    sib: dict[str, set[str]] = defaultdict(set)
    for es, root in parts: sib[root] |= {L._cid(e) for _, e in es}
    _, _, aw, ah = areas(size)["area"]
    out = []
    for n, (es, root) in enumerate(parts, 1):
        pg = dict(_sheet(st, sc, es, root, nums, n, sib[root]), n=n)
        r = L.place(dict(pg, draft=True), size)
        out.append(pg if r["w"] <= aw and r["h"] <= ah else dict(pg, narrow=True))
    if L.stale(plan, [bool(p.get("narrow")) for p in out]): return pages(st, whole, size, plan)
    return out


# ---------------------------------------------------------------- the row layout of a power sheet
GAP = 5.0       # between rows, and from a part to a flag tucked under it


class _N:
    """A part or a flag placed in a row: side of the root (L/R), column outward from it, row; `tuck`: a flag under its part, not in a column."""
    def __init__(s, id: str, side: str, col: int, row: int, item: Elem | None = None, flag: Elem | None = None, under: _N | None = None) -> None:
        s.id, s.side, s.col, s.row, s.item, s.flag, s.under = id, side, col, row, item, flag, under
        s.x = s.y = s.w = s.h = 0.0
        s.anc: dict[str, tuple[float, float, str]] = {}   # anchor id -> (dx, dy, side)
        s.tucked: list[_N] = []
        s.sy: Any = None
        s.tx: list[Any] = []


def place_rows(page: Elem, size: str = "A3", reserve: float = 0.0, tuck: bool = False) -> Elem:
    """A power sheet as rows (see the module): the root (a bus, a relay, a ground bus) is a vertical bar or part, what feeds it is on rows to
    its left, what it feeds on rows to its right; a row runs outward from the root, a second branch starts a new row below; a flag off a part
    that is not the row's last goes under the part. Returns what layout.place returns."""
    items = {it["id"]: it for it in page["items"]}
    owner = {p["anchor"]: it["id"] for it in page["items"] for b in it["blocks"] for p in b["pins"]}
    root, up = page["root"], set(page.get("up", []))
    inc: dict[str, list[tuple[str, Elem, str | None]]] = defaultdict(list)     # item -> (its anchor, element, the other end's anchor)
    for w in page["wires"]:
        inc[owner[w["a"]]].append((w["a"], w, w["b"])); inc[owner[w["b"]]].append((w["b"], w, w["a"]))
    for f in page["flags"]: inc[owner[f["at"]]].append((f["at"], f, None))
    for lst in inc.values(): lst.sort(key=lambda t: (L._nat(t[1]["id"]), t[0]))
    cnt: dict[str, int] = defaultdict(int)
    for lst in inc.values():
        for a, _, _ in lst: cnt[a] += 1
    bar = items[root]["symbol"] in L.BARS
    key = lambda a, e: f"{a}#{e['id']}" if (bar and owner[a] == root) or cnt[a] > 1 else a  # noqa: E731   (as layout.place: an anchor per wire)
    nodes: dict[str, _N] = {}
    rows: dict[str, list[list[_N]]] = {"L": [], "R": []}
    links: list[tuple[Elem, _N, str, _N, str, str]] = []     # (element, from node, key there, to node, key there, how: row|branch|back|tuck)
    seen: set[str] = set()
    backed: set[str] = set()                                  # wires already linked back

    def visit(iid: str, side: str, col: int, row: int, came: str) -> _N:
        n = nodes[iid] = _N(iid, side, col, row, item=items[iid]); rows[side][row].append(n); seen.add(iid)
        first = True
        at = next((a for a, e, _ in inc[iid] if e["id"] == came), "")      # the terminal that faces the root
        if len(inc[iid]) > 2 and items[iid]["symbol"] not in L.BARS:       # the highest terminal goes on along the row: the others turn down and do not cross it
            pr, _ = S.build(items[iid], 0, 0, {a: ("R" if side == "L" else "L") if a == at else side for a, _, _ in inc[iid]})
            ay_ = {a["id"]: a["y"] for a in pr["anchors"]}
            inc[iid].sort(key=lambda t: (t[0] == at, ay_.get(t[0], 0.0)))
        for a, e, b in inc[iid]:
            if e["id"] == came: continue
            if b is None:                                   # a flag: the row's next cell when nothing else goes on, else under the part
                f = _N(e["id"], side, col + 1, row, flag=e)
                nodes[e["id"]] = f
                if first and not tuck and a != at and not any(bb is not None and owner[bb] not in seen and ee["id"] != came for _, ee, bb in inc[iid]):
                    rows[side][row].append(f); links.append((e, n, key(a, e), f, "f", "row")); first = False
                else: f.under = n; n.tucked.append(f); links.append((e, n, key(a, e), f, "f", "tuck"))
                continue
            v = owner[b]
            if v in seen:                                   # a wire back to a part already drawn, once (a loop meets it from both ends);
                if v != root and e["id"] not in backed:     # one back to the root is the root's tap, below
                    backed.add(e["id"]); links.append((e, n, key(a, e), nodes[v], key(b, e), "back"))
                continue
            if first: m = visit(v, side, col + 1, row, e["id"]); how = "row"; first = False
            else: rows[side].append([]); m = visit(v, side, col + 1, len(rows[side]) - 1, e["id"]); how = "branch"
            links.append((e, n, key(a, e), m, key(b, e), how))
        return n
    rn = nodes[root] = _N(root, "", 0, 0, item=items[root]); seen.add(root)
    taps: list[tuple[str, Elem, str]] = []
    backs: list[tuple[str, Elem, str]] = []                   # a second wire from the root to a part already drawn: a tap below the rows
    face: dict[str, str] = {}                                 # a root that is a part: the side its symbol gives each terminal, rows from the top down
    if not bar:
        like = {a: "L" if b is not None and owner[b] in up else "R" for a, _, b in reversed(inc[root])}
        probe0, _ = S.build(items[root], 0, 0, like)
        face = {a["id"]: a["side"] for a in probe0["anchors"]}
        ay0 = {a["id"]: a["y"] for a in probe0["anchors"]}
        inc[root].sort(key=lambda t: (ay0.get(t[0], 0.0), L._nat(t[1]["id"])))
    for a, e, b in inc[root]:
        if b is not None and owner[b] in seen:
            if e["id"] not in backed:
                backed.add(e["id"]); links.append((e, rn, key(a, e), nodes[owner[b]], key(b, e), "back")); backs.append((a, e, nodes[owner[b]].side or "R"))
            continue
        sd = face.get(a) or ("L" if b is not None and owner[b] in up else "R")
        rows[sd].append([])
        if b is None:
            f = nodes[e["id"]] = _N(e["id"], sd, 1, len(rows[sd]) - 1, flag=e); rows[sd][-1].append(f); links.append((e, rn, key(a, e), f, "f", "tap"))
        else:
            m = visit(owner[b], sd, 1, len(rows[sd]) - 1, e["id"]); links.append((e, rn, key(a, e), m, key(b, e), "tap"))
        taps.append((a, e, sd))
    ring = {e["id"] for e, _, _, _, _, how in links if how == "back"}
    if ring: return place_rows(L.stubs(page, ring), size, reserve, tuck)      # a wire back to a part already drawn: two flags naming each other (as layout.place)
    # ---- sizes: anchors toward the root face it, the others face away
    toward: dict[str, set[str]] = defaultdict(set)
    for e, u, ku, v, kv, how in links:
        if how in ("row", "branch", "tap") and v.item is not None: toward[v.id].add(kv)

    def build(n: _N, x: float, y: float) -> None:
        it = n.item
        assert it is not None
        mine = [(key(a, e), a) for a, e, _ in inc[n.id]]
        multi: dict[str, list[str]] = defaultdict(list)
        for k, a in dict.fromkeys(mine):
            if k != a: multi[a].append(k)
        near = "R" if n.side == "L" else "L"
        if n.side: sides = {a: near if any(k in toward[n.id] for k, b in mine if b == a) else n.side for _, a in mine}
        else: sides = {a: next((sd for aa, ee, sd in taps if aa == a), "R") for _, a in mine}     # the root: each terminal toward its row
        if it["symbol"] in L.BARS and n is not rn and len(set(mine)) > 1:      # a bus or ground reached from another root: a tap per wire
            sy, tx = S.build(it, x, y, None, [dict(id=k, model=a, side=near if k in toward[n.id] else n.side, text="") for k, a in dict.fromkeys(mine)])
            multi = {}
        else: sy, tx = S.build(it, x, y, sides)
        through = {k for e, u, ku, v, kv, how in links if u is n and n is not rn and how in ("row", "branch") for k, a in mine
                   if k == ku and sides[a] != n.side}      # a wire outward from the terminal that faces the root: it would run through the symbol
        if multi and it["symbol"] not in L.BARS and (through or not S.fan_clear(sy["anchors"], multi)):    # a box with a row per wire (D134)
            sy, tx = S.build(S.boxed(it, multi), x, y, {k: n.side if k in through else sides[a] for k, a in mine})
            sy["id"], multi = it["id"], {}
        for ref, ks in multi.items():
            a0 = next((a for a in sy["anchors"] if a["id"] == ref), None)
            if a0 is None: continue
            stack = [Anchor(id=k, model=a0["model"], x=a0["x"], y=a0["y"] + GRID * i, side=a0["side"]) for i, k in enumerate(ks)]
            sy["anchors"] = [b for b in sy["anchors"] if b is not a0] + stack
            sy["prims"] += [dict(kind="line", stroke="normal", x1=a0["x"], y1=a0["y"], x2=a0["x"], y2=a0["y"] + GRID * (len(ks) - 1))]
            sy["prims"] += [dict(kind="circle", stroke="normal", fill="black", cx=a0["x"], cy=a0["y"] + GRID * i, r=0.9) for i in range(len(ks))]
            sy["h"] = max(sy["h"], ceil_to(a0["y"] - y + GRID * (len(ks) - 1) + 2.5))
        n.sy, n.tx, n.w, n.h = sy, tx, sy["w"], sy["h"]
        n.anc = {a["id"]: (a["x"] - x, a["y"] - y, a["side"]) for a in sy["anchors"]}

    def fbuild(n: _N, side: str) -> None:
        f = n.flag
        assert f is not None
        n.sy = S.flag(f["id"], f["model"], f["kind"], f["text"], f["target"], f.get("sheet"), 0, 0, side,
                      f.get("drawing", "") if f["kind"] == "continuation" else "")
        n.w, n.h = n.sy["w"], n.sy["h"]
        n.anc = {"f": (0.0 if side == "L" else n.w, n.h / 2, side)}
    for n in nodes.values():
        if n.item is not None and n is not rn: build(n, 0, 0)
    for n in nodes.values():
        if n.flag is not None:
            if n.under is not None:   # under its part, on the side its wire leaves the part
                k = next(ku for e, u, ku, v, kv, how in links if v is n)
                fbuild(n, "R" if n.under.anc[k][2] == "L" else "L")
            else: fbuild(n, "L" if n.side == "R" else "R")
    track: dict[str, int] = {}                                # element -> grid steps from its terminal to its way down: the top terminal furthest out,
    for n in nodes.values():                                  # so that the wires that leave a part for a flag under it or a row below it share no track
        n.tucked.sort(key=lambda f: n.anc[next(ku for e, u, ku, v, kv, how in links if v is f)][1])
        for s_ in "LR":
            down = sorted((n.anc[ku][1], e["id"]) for e, u, ku, v, kv, how in links if u is n and n is not rn and how in ("tuck", "branch") and n.anc[ku][2] == s_)
            track.update({i: len(down) - k for k, (_, i) in enumerate(down)})
    def room(n: _N) -> float:                                 # flags under a part on the side of the root need their width between the part and the root's side
        near = "R" if n.side == "L" else "L"
        return max((GRID * track[f.id] + chan(f.flag) + f.w + 2 * GAP for f in n.tucked if f.flag and n.anc[next(ku for e, u, ku, v, kv, how in links if v is f)][2] == near), default=0.0)  # noqa: E501
    # ---- columns of each row, outward from the root: a channel wide enough for the wire's text
    def chan(e: Elem, extra: int = 0) -> float:
        return ceil_to(max(25.0, text_w(R.label_text(e), SIZE) + 10) + GRID * extra)
    into = {v.id: (e, u, ku, kv, how) for e, u, ku, v, kv, how in links if how in ("row", "branch", "tap") or (how == "f" and v.under is None)}
    into.update({v.id: (e, u, ku, kv, how) for e, u, ku, v, kv, how in links if how in ("row", "branch", "tap")})
    fan: dict[str, int] = defaultdict(int)                      # branches already leaving a part: each gets its own vertical track
    ntap: dict[str, int] = defaultdict(int)
    span: dict[str, float] = {}                                 # node -> distance of its near edge from the root's edge
    for sd in "LR":
        for row in rows[sd]:
            for n in row:
                e, u, _, _, how = into[n.id]
                if u is rn:
                    ntap[sd] += not bar
                    span[n.id] = max(room(n), chan(e, max(0, sum(1 for _, _, s in taps if s == sd) - 1) if not bar else 0))
                else:
                    kf = fan[u.id] = fan[u.id] + (how == "branch")
                    span[n.id] = span[u.id] + u.w + max(room(n), chan(e, kf))
    # ---- rows top to bottom: the line of a row is where its first part's wire to the root is; tucked flags below their part
    def drop(n: _N) -> float:
        return max([n.h, *(n.h + GAP + sum(f.h + GAP for f in n.tucked[:i]) + f.h for i, f in enumerate(n.tucked))])
    line: dict[str, list[float]] = {"L": [], "R": []}
    for sd in "LR":
        y = 0.0
        for row in rows[sd]:
            offs = [n.anc[into[n.id][3]][1] if n.item is not None else n.h / 2 for n in row]
            ly = ceil_to(y + max(offs))
            line[sd].append(ly)
            y = max(ly - o + drop(n) for n, o in zip(row, offs)) + GAP
            for n, o in zip(row, offs): n.y = ly - o
    for n in nodes.values():
        if n.under is not None:
            i = n.under.tucked.index(n)
            n.y = n.under.y + n.under.h + GAP + sum(f.h + GAP for f in n.under.tucked[:i])
    # ---- the root: a bar with a tap per row (at the row's line), or a part
    ry = 0.0
    if bar:
        tl: list[Any] = [dict(id=key(a, e), model=a, side=sd, text="", dy=0.0) for a, e, sd in taps]
        lines = {key(a, e): line[sd][nodes[next(v.id for ee, u, _, v, _, how in links if ee is e and u is rn)].row] for a, e, sd in taps}
        top = min(lines.values(), default=0.0)
        for t in tl: t["dy"] = lines[t["id"]] - top
        bot = max([0.0, *(t["dy"] for t in tl)])
        tl += [dict(id=key(a, e), model=a, side=sd, text="", dy=bot + GRID * (i + 1)) for i, (a, e, sd) in enumerate(backs)]
        probe, _ = S.build(items[root], 0, 0, None, tl)
        y0 = min((a["y"] for a in probe["anchors"]), default=0.0)
        ry = top - y0
        sy, tx = S.build(items[root], 0, ry, None, tl)
        rn.sy, rn.tx, rn.w, rn.h = sy, tx, sy["w"], sy["h"]
        rn.anc = {a["id"]: (a["x"], a["y"] - ry, a["side"]) for a in sy["anchors"]}
    else:
        build(rn, 0, 0)
        ry = min((line[v.side][v.row] - rn.anc[ku][1] for e, u, ku, v, kv, how in links if u is rn and how == "tap"), default=0.0)   # no row above its terminal
    rn.y = ry
    # ---- x: the root at the middle of the extents
    lw = max([span[n.id] + n.w for n in nodes.values() if n.side == "L" and n.id in span] + [0.0])
    lw = max([lw] + [span[n.under.id] + n.w for n in nodes.values() if n.under is not None and n.side == "L" and n.under.id in span])
    rn.x = ceil_to(lw)
    for n in nodes.values():
        if n.id not in span: continue
        n.x = rn.x + rn.w + span[n.id] if n.side == "R" else rn.x - span[n.id] - n.w
    for n in nodes.values():
        if n.under is None: continue
        k = next(ku for e, u, ku, v, kv, how in links if v is n)
        ax = n.under.x + n.under.anc[k][0]
        assert n.flag is not None
        far_ = GRID * track[n.id] + chan(n.flag)
        n.x = ax + far_ if n.under.anc[k][2] == "R" else ax - far_ - n.w
    allx = [v for n in nodes.values() for v in (n.x, n.x + n.w)]
    ally = [v for n in nodes.values() for v in (n.y, n.y + n.h)]
    x0, y0_ = min(allx), min(ally)
    W, H = max(allx) - x0, max(ally) - y0_
    ax_, ay_, aw, ah = areas(size)["area"]
    ah -= reserve
    ox = ceil_to(ax_ + max(0.0, (aw - W) / 2) - x0) if W <= aw else ceil_to(ax_ - x0)
    oy = ceil_to(ay_ + max(0.0, (ah - H) / 2) - y0_) if H <= ah else ceil_to(ay_ - y0_)
    # ---- geometry
    syms: list[Any] = []; texts: list[Any] = []; flags: list[Any] = []; wires: list[Any] = []
    for n in sorted(nodes.values(), key=lambda n: n.id):
        n.x, n.y = n.x + ox, n.y + oy
        if n.item is not None:
            if n is rn and bar: sy, tx = S.build(items[root], n.x, n.y, None, tl)
            else:
                build(n, n.x, n.y); sy, tx = n.sy, n.tx
            used = {k for e, u, ku, v, kv, how in links for k, m in ((ku, u), (kv, v)) if m is n}
            if n.item["role"] != "in_scope" and n.item["symbol"] not in ("block", "harness", *L.BARS):
                for an in (x for x in sy["anchors"] if x["id"] not in used):
                    for pr in sy["prims"]:
                        if pr["kind"] == "line" and ((pr["x1"], pr["y1"]) == (an["x"], an["y"]) or (pr["x2"], pr["y2"]) == (an["x"], an["y"])): pr["dash"] = True
            back = {k: a for a, e, _ in inc[n.id] for k in (key(a, e),)}
            for an in sy["anchors"]: an["model"] = back.get(an["id"], an["model"])
            syms.append(sy); texts += tx
        else:
            f = n.flag
            assert f is not None
            side = n.anc["f"][2]
            flags.append(S.flag(f["id"], f["model"], f["kind"], f["text"], f["target"], f.get("sheet"), n.x, n.y, side,
                                f.get("drawing", "") if f["kind"] == "continuation" else ""))
            if f.get("covers"): flags[-1]["covers"] = f["covers"]
    pos = {a["id"]: (a["x"], a["y"], a["side"]) for s_ in syms for a in s_["anchors"]}
    fpos = {f["id"]: (f["x"] + (0.0 if f["side"] == "L" else f["w"]), f["y"] + f["h"] / 2) for f in flags}
    low = max(ally) + oy + GAP                                  # back wires run below everything, a lane each
    for e, u, ku, v, kv, how in links:
        ax, ay, asd = pos[ku]
        bx, by = fpos[v.id] if v.flag is not None else pos[kv][:2]
        out = GRID if asd == "R" else -GRID
        if how == "tuck": pts = [(ax, ay), (ax + out * track[e["id"]], ay), (ax + out * track[e["id"]], by), (bx, by)]
        elif how == "back":
            bsd = pos[kv][2]
            low += GRID
            pts = [(ax, ay), (ax + out, ay), (ax + out, low), (bx + (GRID if bsd == "R" else -GRID), low), (bx + (GRID if bsd == "R" else -GRID), by), (bx, by)]
        elif how == "tap" and not bar:                          # off a part: the top terminal turns down furthest out, so no two wires share a track or cross
            xm = ax + out * (len(rows[v.side]) - v.row) if by != ay else bx
            pts = [(ax, ay), (xm, ay), (xm, by), (bx, by)]
        else:
            xm = ax + out * track[e["id"]] if how == "branch" else bx - GRID * (1 if bx > ax else -1)
            pts = [(ax, ay), (xm, ay), (xm, by), (bx, by)]
        p = R.trace(pts)
        if v.flag is not None:
            wires.append(dict(id=e["model"].removeprefix("conductor:"), model=e["model"], label=e["label"], gauge=e["gauge"], colour=e["colour"], hex=e["hex"],
                              weight=e["weight"], points=p, a=ku, b=e["id"], pair="", shield="", fault=None, silent="covers" in e,
                              **({"through": e["through"]} if e.get("through") else {})))
        else:
            fwd = owner[e["a"]] == u.id and (e["a"] == ku or ku.startswith(e["a"] + "#")) if u is not v else True
            wires.append(dict(id=e["id"], model=e["model"], label=e["label"], gauge=e["gauge"], colour=e["colour"], hex=e["hex"], weight=e["weight"],
                              points=p if fwd else p[::-1], a=ku if fwd else kv, b=kv if fwd else ku, pair=e["pair"], shield=e["shield"], fault=e["fault"],
                              **({"through": e["through"]} if e.get("through") else {})))
    sh: dict[str, Any] = dict(symbols=syms, wires=wires, texts=texts, flags=flags)
    sh["texts"] = texts if page.get("draft") else texts + R.labels(sh)
    for w in wires: w.pop("silent", None)
    if W > aw and not tuck: return place_rows(page, size, reserve, True)     # too wide: every flag under its part, none at a row's end
    if (W > aw or H > ah) and H <= 1.6 * ah:                 # still too large: the general layout when that one fits (never for rows much too high)
        alt = L.place({k: v for k, v in page.items() if k not in ("root", "up")}, size, None, 1, reserve)
        if alt["w"] <= aw and alt["h"] <= ah and not alt["bad"]: return alt
    return dict(sh, w=W, h=H + (low - (max(ally) + oy + GAP)), bad=0)
