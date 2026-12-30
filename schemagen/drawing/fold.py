"""A drawing of a few parts on one sheet (D145): when a row of parts is too long for the sheet it goes on in a row below, the wires between the two running back
along the edge; groups of parts with no wire between them stand side by side. Used before a drawing is cut into sheets (`layout.paginate`)."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import Any

from .style import GRID, areas

Elem = Any
MARGIN = 2 * GRID        # between two groups side by side, and between two rows beside the lanes of their wires
MOST = 4                 # rows a group is folded into at most


def owners(pg: Elem) -> dict[str, str]:
    return {p["anchor"]: it["id"] for it in pg["items"] for b in it["blocks"] for p in b["pins"]}


def groups(pg: Elem) -> list[Elem]:
    """The page cut into the parts that wires join, in the order of its items."""
    own = owners(pg)
    par = {it["id"]: it["id"] for it in pg["items"]}

    def find(x: str) -> str:
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for w in pg["wires"]: par[find(own[w["a"]])] = find(own[w["b"]])
    out: dict[str, Elem] = {}
    for it in pg["items"]: out.setdefault(find(it["id"]), dict(pg, items=[], wires=[], flags=[]))["items"].append(it)
    for w in pg["wires"]: out[find(own[w["a"]])]["wires"].append(w)
    for f in pg["flags"]: out[find(own[f["at"]])]["flags"].append(f)
    return list(out.values())


def moved(sh: Elem, dx: float, dy: float) -> Elem:
    """The geometry of a layout, moved."""
    def go(o: Any) -> Any:
        o = dict(o)
        for k in ("x", "x1", "x2", "cx"):
            if isinstance(o.get(k), int | float): o[k] += dx
        for k in ("y", "y1", "y2", "cy"):
            if isinstance(o.get(k), int | float): o[k] += dy
        if "points" in o: o["points"] = [[x + dx, y + dy] for x, y in o["points"]]
        for k in ("prims", "anchors", "texts"):
            if k in o: o[k] = [go(q) for q in o[k]]
        return o
    return {k: [go(o) for o in sh[k]] for k in ("symbols", "wires", "texts", "flags", "ports")}


def crossings(sh: Elem) -> int:
    """Pairs of wires that cross."""
    seg = [(w["id"], *p, *q) for w in sh["wires"] for p, q in zip(w["points"], w["points"][1:])]
    hor = [(i, min(x0, x1), max(x0, x1), y0) for i, x0, y0, x1, y1 in seg if y0 == y1]
    return sum(i != j and a < x0 < b and min(y0, y1) < y < max(y0, y1) for j, x0, y0, x1, y1 in seg if x0 == x1 for i, a, b, y in hor)


def _agreed(rows: list[Any], again: Any) -> list[list[Any]]:
    """The rows as they are, and with the ends of the wires between them in one order: that of the row above, or that of the row below."""
    out = [rows]
    for seq in (range(1, len(rows)), range(len(rows) - 2, -1, -1)):
        new = list(rows)
        for k in seq:
            o = {p["id"]: p["points"][-1][1] for p in new[k - seq.step]["ports"]}
            wish = {p["id"]: o[p["id"]] for p in new[k]["ports"] if p["id"] in o}
            r = again(k, wish) if len(wish) > 1 else None
            if r and len(r["ports"]) == len(new[k]["ports"]): new[k] = r
        out.append(new)
    return out


def _strip(pg: Elem, cols: Any, a: int, b: int, wish: dict[str, float] | None = None) -> Elem:
    """The columns a..b of a page: a wire that leaves them ends in a port at the edge it leaves by. wish: the order of the ports, by wire."""
    col = cols[0]
    own = owners(pg)
    here = {i for i, c in col.items() if a <= c <= b}
    wires, flags = [], [f for f in pg["flags"] if own[f["at"]] in here]
    for w in pg["wires"]:
        ins = [e for e in "ab" if own[w[e]] in here]
        if len(ins) == 2: wires.append(w)
        elif ins:
            e, o = ins[0], "b" if ins[0] == "a" else "a"
            out = col[own[w[o]]] > b
            flags.append(dict(w, id=f"port:{w['id']}", kind="port", at=w[e], target="", text="", side="R" if out else "L", **({} if out else dict(label="", gauge="", colour="", through="")),  # noqa: E501
                              **({"wish": wish[w["id"]]} if wish and w["id"] in wish else {})))
    return dict(pg, items=[i for i in pg["items"] if i["id"] in here], wires=wires, flags=flags, cols=cols)


def _lay(pg: Elem, size: str) -> Elem:
    from .layout import place
    return place(dict(pg, draft=True, fold=False), size)


def _fold(pg: Elem, size: str, ah: float) -> Elem | None:
    """A group of parts too long for the sheet, in as few rows as it takes; of the ways to cut it the one that cuts the fewest wires."""
    from .layout import columns
    aw = areas(size)["area"][2]
    cols = columns(pg)
    col, own = cols[0], owners(pg)
    top = max(col.values(), default=0)
    laid: dict[tuple[int, int], Elem | None] = {}
    wide: set[tuple[int, int]] = set()
    over = lambda r: (r["w"] > aw, r["h"] > ah)  # noqa: E731

    def lay(a: int, b: int) -> Elem | None:
        if (a, b) not in laid:
            s = _strip(pg, cols, a, b)
            r = _lay(s, size) if s["items"] and (b == a or lay(a, b - 1) or (a, b - 1) not in wide) else None
            if r is None and b > a and (a, b - 1) in wide or r and r["w"] > aw: wide.add((a, b)); r = None        # a wider row is not laid out at all
            laid[a, b] = r if r and len(r["ports"]) == sum(f["kind"] == "port" for f in s["flags"]) else None
        return laid[a, b]
    cut = [sum((col[own[w["a"]]] < c) != (col[own[w["b"]]] < c) for w in pg["wires"]) for c in range(top + 2)]
    for n in range(2, min(MOST, top + 1) + 1):
        for cs in sorted(combinations(range(1, top + 1), n - 1), key=lambda cs: (sum(cut[c] for c in cs), cs)):
            ends = [0, *cs, top + 1]
            rows = [lay(a, b - 1) for a, b in zip(ends, ends[1:])]
            if any(r is None for r in rows): continue
            for gap in (MARGIN, GRID):
                if any(over(_join(pg, rows, gap))): continue
                ways = [_join(pg, v, gap) for v in _agreed(rows, lambda k, wish: _lay(_strip(pg, cols, ends[k], ends[k + 1] - 1, wish), size))]  # noqa: B023
                return min((r for r in ways if not any(over(r))), key=crossings)
    return None


def _join(pg: Elem, rows: list[Any], gap: float = MARGIN) -> Elem:
    """The rows under each other. A wire from one row to a later one leaves at the right, runs back between the rows and enters at the left; the lanes are nested,
    so wires that keep their order do not cross."""
    port: dict[str, list[tuple[int, Any]]] = defaultdict(list)      # wire -> (row, its port)
    for k, r in enumerate(rows):
        for p in r["ports"]: port[p["id"]].append((k, p))
    runs = {i: sorted(v, key=lambda t: t[0]) for i, v in port.items()}
    out = [sorted((i for i, v in runs.items() if v[0][0] == k), key=lambda i: v_y(runs[i][0])) for k in range(len(rows))]     # from the top
    left = sorted(runs, key=lambda i: (runs[i][1][0] - runs[i][0][0] > 1, v_y(runs[i][1])))      # the innermost track at the left first
    nr = max(map(len, out))
    # tracks at the left: of the wires into one row the lowest is outermost; two rows' wires share tracks when they do not meet
    xl: dict[str, int] = {}
    for i in left: xl[i] = next(t for t in range(len(left)) if all(xl[j] != t or runs[j][1][0] < runs[i][0][0] or runs[j][0][0] > runs[i][1][0] for j in xl))
    nl = max(xl.values(), default=-1) + 1
    x0, x1 = GRID * nl + (GRID if nl else 0), max(r["w"] for r in rows)
    sh: dict[str, list[Any]] = {k: [] for k in ("symbols", "wires", "texts", "flags")}
    pts: dict[str, list[Any]] = {}
    y, lane = 0.0, {}
    where = []
    for k, r in enumerate(rows):
        bx = r["box"]
        m = moved(r, x0 - bx[0], y - bx[1])
        where.append(m)
        for q in sh: sh[q] += m[q]
        y += bx[3] + (gap if k < len(rows) - 1 else 0.0)
        for n, i in enumerate(sorted(out[k], key=lambda i: (-xl[i], -v_y(runs[i][0])))): lane[i] = y + GRID * n
        if out[k]: y += GRID * (len(out[k]) - 1) + gap
    right = max((q["points"][-1][0] for m in where for q in m["ports"] if q["points"][-1][0] > x0 + 1e-6), default=0.0)
    right = max(right, x0 + x1)
    for k, ids in enumerate(out):
        for n, i in enumerate(sorted(ids, key=lambda i: lane[i])):          # the uppermost lane turns down innermost
            (ka, _), (kb, _) = runs[i]
            pa, pb = (next(p["points"] for p in where[j]["ports"] if p["id"] == i) for j in (ka, kb))
            xr, xi = right + GRID * n, x0 - GRID * (xl[i] + 1)
            pts[i] = [*map(tuple, pa), (xr, pa[-1][1]), (xr, lane[i]), (xi, lane[i]), (xi, pb[-1][1]), *map(tuple, pb[::-1])]
    from . import route as R
    first = {i: v[0][1] for i, v in runs.items()}
    for w in pg["wires"]:
        if w["id"] not in pts: continue
        p = R.trace(pts[w["id"]])
        fa, fb = first[w["id"]], runs[w["id"]][1][1]
        ends = {fa["ref"]: fa["key"], fb["ref"]: fb["key"]}
        if fa["ref"] != w["a"]: p = p[::-1]
        sh["wires"].append(dict(id=w["id"], model=w["model"], label=w["label"], gauge=w["gauge"], colour=w["colour"], hex=w["hex"], weight=w["weight"], points=p,
                                a=ends[w["a"]], b=ends[w["b"]], pair=w["pair"], shield=w["shield"], fault=w["fault"], **({"through": w["through"]} if w.get("through") else {})))  # noqa: E501
    return dict(sh, ports=[], w=right + GRID * max(0, nr - 1), h=y, box=(0.0, 0.0, right + GRID * max(0, nr - 1), y), bad=0)


def v_y(run: tuple[int, Any]) -> float:
    return float(run[1]["points"][-1][1])


def fold(pg: Elem, size: str = "A3", reserve: float = 0.0) -> Elem | None:
    """The whole page on one sheet, its groups of parts folded and side by side: the layout, at the middle of the sheet; None when it does not fit."""
    ax, ay, aw, ah = areas(size)["area"]
    ah -= reserve
    done = []
    for g in groups(pg):
        r: Elem | None = _lay(g, size)
        if r is None or r["w"] > aw or r["h"] > ah: r = _fold(g, size, ah)
        if r is None or r["h"] > ah: return None
        done.append(r)
    shelves: list[tuple[list[tuple[Any, float]], float, float]] = []       # (group, x), width, height
    for r in sorted(done, key=lambda r: -r["box"][3]):                      # tall ones first, so a shelf is filled evenly
        bw, bh = r["box"][2:]
        for k, (on, w, h) in enumerate(shelves):
            if w + 2 * MARGIN + bw <= aw: on.append((r, w + 2 * MARGIN)); shelves[k] = (on, w + 2 * MARGIN + bw, h); break
        else: shelves.append(([(r, 0.0)], bw, bh))
    H, W = sum(h for *_, h in shelves) + MARGIN * (len(shelves) - 1), max(w for _, w, _ in shelves)
    if H > ah or W > aw: return None
    gap = min(3 * GRID, (ah - H) / max(1, len(shelves)) // GRID * GRID)
    ox, y = ax + (aw - W) // 2 // GRID * GRID, ay + (ah - H - gap * (len(shelves) - 1)) // 2 // GRID * GRID
    sh: dict[str, list[Any]] = {k: [] for k in ("symbols", "wires", "texts", "flags")}
    for on, _, h in shelves:
        for r, x in on:
            m = moved(r, ox + x - r["box"][0], y - r["box"][1])
            for q in sh: sh[q] += m[q]
        y += h + MARGIN + gap
    for q in ("symbols", "wires", "flags"): sh[q].sort(key=lambda o: str(o["id"]))
    return dict(sh, ports=[], w=W, h=H, bad=0)


