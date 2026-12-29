"""The overview: ONE sheet with the whole LV system, every conductor drawn exactly once (the "P&ID" view; contract in docs/drawing-model.md).

placement every component is a box; boxes are placed by a deterministic force layout that minimises the total wire length (springs along the wires,
          weighted by wire count; boxes repel only where they would touch; a faint left-to-right pull from the batteries), then moved apart on the grid
          so that every box keeps room for the wires around it. Parts wired together end up next to each other; there are no groups or frames.
sides     a terminal faces the side its wire goes to; an in-line part (breaker, switch, relay contacts, battery) is mirrored to face its neighbours;
          a harness connector is a slim bar with one tap per used pin and half, a splice a bar with a dot per wire, ground a mark at the end of a short
          stub at its pin (no routed ground bus), a relay's coil its own symbol, CAN wires are dashed.
routing   orthogonal on a 5 mm grid, wire by wire (short ones first), A* with a price for bends and crossings: a wire never enters a symbol, never runs
          on another wire, crosses only at right angles and only on a straight cell, and turns only on a free cell. Labels go above a free stretch of
          the wire (again every ~300 mm on long wires); one that finds no stretch is stacked on two lines or put below.
The sheet is as big as the content needs. Deterministic: sorted everywhere, no randomness."""
from __future__ import annotations

import re
import heapq
import math
from array import array
from collections.abc import Iterator
from collections import defaultdict, deque
from operator import add as add_
from typing import Any

import numpy as np

from ..app.workspace import _natural
from . import _native
from . import route as R
from . import symbols as S
from .geometry import Anchor, Geometry
from .scope import scene
from .style import GRID, MARGIN, PAD, SIZE, STRIP_H, baseline_dy, ceil_to, text_h, text_w

BARS = ("splice", "bus")
BARISH = (*BARS, "harness")                  # symbols with an anchor per wire, any side
FREE = ("block", "dcdc", *BARISH)            # terminals face whichever side their wire goes to
INLINE = ("breaker", "fuse", "switch", "relay", "battery", "terminator", "coil")      # two sides, mirrored as a whole
Elem = dict[str, Any]
Edge = tuple[Elem, str, str, str, str]       # (wire, node u, key at u, node v, key at v)
LONG, EVERY = 150.0, 300.0                   # a wire longer than LONG carries its label at both ends and every ~EVERY mm
REROUTE_X, REROUTE_PASSES = 12, 2            # the reroute pass: price of a crossing, rounds (a round that improves nothing ends it) ...
REROUTE_MIN, REROUTE_CAP = 4, 400            # ... for the wires with at least this many crossings, searching at most this many cells per cell of distance
PROBE_X = 8                                  # a straight-shaped wire with at most this many crossings is taken without a search
BEND, CROSS, ADJ = 2, 3, 0                   # prices of a bend, of a crossing and of a cell next to a parallel wire (room for labels between wires) in cells of wire
# the searches for a wire, one after the other: (keep off the room reserved for other pins, cells around the two ends, cells looked at per cell of distance)
NARROW = ((True, 10, 100), (True, 80, 120), (False, 80, 200), (False, 10000, 200))
WIDE = ((True, 10000, 20000), (False, 10000, 20000))      # a page of more than RETRY wires: giving up early costs more there, in wires taken off and routed again
ROOMY = 1.5                                  # ... and such a page starts with its parts this much farther apart: at 1 the wires get stuck (D138)
G = (1 << 24) - 1                            # the heap key holds g as G - g
HW = 1.0                                     # weight of the heuristic in the search: a little longer wires, far fewer cells looked at
PITCH = 10.0                                 # distance between the taps of a harness connector: room for a label between two wires that leave it side by side
RETRY = 150                                  # a page of at most this many wires gets a retry with more room between the parts when a wire found no room for its label  # noqa: E501
POCKET = 40                                  # a pin whose free neighbourhood is smaller than this many cells cannot be reached
MARK = 5.0                                   # length of the ground mark (lead excluded)


class Node:
    """A symbol of the overview: its item, size, position, the anchors (`off`: key -> offset from the top left, `act`: key -> side) and its ends."""

    def __init__(s, id: str, item: Elem) -> None:
        s.id, s.item, s.w, s.h = id, item, 0.0, 0.0
        s.x = s.y = 0.0
        s.off: dict[str, tuple[float, float]] = {}
        s.act: dict[str, str] = {}
        s.ends: list[tuple[str, str, str, str]] = []   # (end key, side, wire id, pin ref)
        s.req: dict[str, str] = {}
        s.item2: Elem | None = None
        s.fan: dict[str, list[str]] = {}
        s.taps: list[Elem] | None = None
        s.stub = {"L": 0.0, "R": 0.0}                  # length of the ground stubs on each side

    @property
    def sym(s) -> str:
        return s.item["symbol"]

    @property
    def cx(s) -> float:
        return s.x + s.w / 2

    @property
    def cy(s) -> float:
        return s.y + s.h / 2


def _trim(it: Elem, touched: set[str]) -> Elem:
    """The item with the pins `touched` by the page's wires only and no part numbers; a harness keeps both halves of every pin in use; a splice has no label."""
    live = lambda p: p["anchor"] in touched and not p["spare"]  # noqa: E731
    if it["symbol"] == "harness":
        used = {p["n"] for b in it["blocks"] for p in b["pins"] if live(p)}
        bl = [dict(b, part="", mate="", pins=[p for p in b["pins"] if p["n"] in used and live(p)]) for b in it["blocks"]] if used else []      # no wire of this page: not on it  # noqa: E501
    else: bl = [b for b in (dict(b, part="", mate="", pins=[p for p in b["pins"] if live(p)]) for b in it["blocks"]) if b["pins"]]
    return dict(it, part="", location="", blocks=bl, **({"code": ""} if it["symbol"] == "splice" else {}))


def _split_relay(it: Elem) -> list[Elem]:
    """A relay as its contacts and its coil, its own item `<id>:coil`; a part whose contacts are not wired is its coil alone."""
    coil = it["attrs"].get("coil")
    if not coil: return [it]
    refs = {coil["a1"], coil["a2"]}
    pick = lambda keep: [b for b in (dict(b, pins=[p for p in b["pins"] if (p["anchor"] in refs) == keep]) for b in it["blocks"]) if b["pins"]]  # noqa: E731
    out = []
    if pick(False): out.append(dict(it, blocks=pick(False), attrs=dict(it["attrs"], coil=None)))
    if pick(True): out.append(dict(it, id=it["id"] + ":coil", name=(it["name"] or it["code"]) + " coil", symbol="coil", blocks=pick(True), attrs={}))
    return out


def _coil(it: Elem, x: float, y: float, sides: dict[str, str]) -> tuple[Elem, list[Any]]:
    """A relay's coil: a small box between its two terminals (first L, other R unless `sides` says otherwise) with the relay's name under it."""
    ps = [p for b in it["blocks"] for p in b["pins"]][:2]
    title, _ = S._head(it)
    B = S._B(it, x, y)
    W = ceil_to(max(20.0, S._tw(title, "name") + 2))
    s = [sides.get(p["anchor"], "L" if i == 0 else "R") for i, p in enumerate(ps)]
    if len(s) == 2 and s[0] == s[1]: s[1] = "R" if s[0] == "L" else "L"
    B.rect(5, 2.5, W - 10, 5, S.N, "white")
    B.line(0, 5, 5, 5); B.line(W - 5, 5, W, 5)
    for p, sd in zip(ps, s): B.anchor(p["anchor"], 0 if sd == "L" else W, 5, sd)
    B.text(title, W / 2, 11, "centre", "name")
    return dict(id=it["id"], kind="coil", model=it["model"], x=x, y=y, w=W, h=15.0, anchors=B.anchors, prims=B.prims), B.texts


def _bar(it: Elem, x: float, y: float, taps: list[Elem]) -> tuple[Elem, list[Any]]:
    """A harness connector: a slim bar, one tap per used pin and half, the pin number at the tap, the name above. A pin's taps on the two sides share a row."""
    title, code = S._head(it)
    hd = [(title, "name")] + ([(code, "part")] if code else [])
    half = ceil_to(max([5.0, *(S._tw(t["text"]) + 3 for t in taps), *((S._tw(t, r) + 2) / 2 for t, r in hd)]))
    B = S._B(it, x, y)
    y0 = 5 * len(hd) + 10
    rows: list[tuple[Elem | None, Elem | None]] = []
    for pin in dict.fromkeys(t["pin"] for t in taps):
        ls = [t for t in taps if t["pin"] == pin and t["side"] == "L"]
        rs = [t for t in taps if t["pin"] == pin and t["side"] == "R"]
        rows += [(ls[i] if i < len(ls) else None, rs[i] if i < len(rs) else None) for i in range(max(len(ls), len(rs)))]
    for i, (t, r) in enumerate(hd): B.text(t, half, 3.75 + 5 * i, "centre", r)
    if rows: B.line(half, y0 - 2.5, half, y0 + PITCH * (len(rows) - 1) + 2.5)
    for i, row in enumerate(rows):
        yy = y0 + PITCH * i
        for tp in row:
            if tp is None: continue
            L = tp["side"] == "L"
            B.line(half, yy, 0 if L else 2 * half, yy)
            B.text(tp["text"], half - 1.5 if L else half + 1.5, yy - 2.5, "right" if L else "left", "pin", model=tp["model"])
            B.anchor(tp["id"], 0 if L else 2 * half, yy, tp["side"], tp["model"])
    return dict(id=it["id"], kind="harness", model=it["model"], x=x, y=y, w=2 * half, h=ceil_to(y0 + PITCH * max(0, len(rows) - 1) + 2.5), anchors=B.anchors, prims=B.prims), B.texts  # noqa: E501


class Env:
    """What building symbols needs: how many wire ends each pin has, which in-line parts are mirrored."""

    def __init__(s, cnt: dict[str, int]) -> None:
        s.cnt = cnt
        s.flip: dict[str, bool] = {}

    def key_at(s, n: Node, ref: str, wid: str) -> str:
        """The key of a wire's end: the pin ref, or ref#id where the symbol has an anchor per wire (bars, shared pins)."""
        return f"{ref}#{wid}" if n.sym in BARISH or s.cnt[ref] > 1 else ref

    def defaults(s, it: Elem) -> dict[str, str]:
        sy = _coil(it, 0, 0, {})[0] if it["symbol"] == "coil" else S.build(it, 0, 0)[0]
        return {a["id"]: a["side"] for a in sy["anchors"]}

    def build(s, n: Node, pos: dict[str, float]) -> None:
        """Sizes the item's symbol from the sides its ends want; `pos` (key -> y of the far end) orders the taps of a bar."""
        it = n.item
        sd: dict[str, str] = {}
        rowwise = it["symbol"] in ("block", "dcdc")
        for k, s_, _, ref in n.ends: sd.setdefault(k if rowwise or it["symbol"] in BARISH else ref, s_)
        multi: dict[str, list[str]] = defaultdict(list)
        for k, _, wid, ref in sorted(n.ends, key=lambda e: (pos.get(e[0], 0.0), _natural(e[2]))):
            if k != ref and it["symbol"] not in BARISH: multi[ref].append(k)
        n.item2, n.fan, n.taps = None, {}, None
        if multi and rowwise:   # one row per wire at a shared pin
            n.item2 = dict(it, blocks=[dict(b, pins=[q for p in b["pins"] for q in ([dict(p, anchor=k) for k in multi[p["anchor"]]] if p["anchor"] in multi else [p])]) for b in it["blocks"]])  # noqa: E501
        elif multi:
            if it["symbol"] == "coil" or S.fan_clear(S.build(it, 0, 0, sd)[0]["anchors"], multi): n.fan = multi  # type: ignore[arg-type]
            else:   # no room below the pin: a box with a row per wire
                n.item2 = S.boxed(it, multi)
                sd = {k: s_ for k, s_, _, _ in n.ends}
        n.req = sd
        if it["symbol"] in BARS:   # an anchor per wire, in the order of the far ends
            pins = {p["anchor"]: p for b in it["blocks"] for p in b["pins"]}
            n.taps = []
            for s_ in "LR":
                for k, _, wid, ref in sorted((e for e in n.ends if e[1] == s_), key=lambda e: (pos.get(e[0], 0.0), _natural(e[2]))):
                    p = pins.get(ref, {})
                    n.taps.append(dict(id=k, model=ref, side=s_, text=p.get("n") or ("" if len(pins) < 2 else p.get("name", ""))))
        elif it["symbol"] == "harness":   # a tap per wire, the pins in order
            info = {p["anchor"]: (p["n"], i) for i, b in enumerate(it["blocks"]) for p in b["pins"]}
            n.taps = [dict(id=k, model=ref, side=s_, text=info[ref][0], pin=info[ref][0], half=info[ref][1], wid=wid) for k, s_, wid, ref in n.ends]
            n.taps.sort(key=lambda t: (_natural(t["pin"]), t["half"], _natural(t["wid"])))
        sy, _ = s.symfor(n, 0, 0)
        n.w, n.h = sy["w"], sy["h"]
        n.off = {a["id"]: (a["x"], a["y"]) for a in sy["anchors"]}
        n.act = {a["id"]: a["side"] for a in sy["anchors"]}

    def symfor(s, n: Node, x: float, y: float) -> tuple[Any, list[Any]]:
        """The node's symbol at (x, y), models back to the pin refs."""
        it = n.item2 or n.item
        if it["symbol"] == "coil": sy, tx = _coil(it, x, y, n.req)
        elif it["symbol"] == "harness": sy, tx = _bar(it, x, y, n.taps or [])
        else: sy, tx = S.build(it, x, y, n.req, n.taps)  # type: ignore[arg-type,assignment]
        for ref, ks in n.fan.items():
            a = next(a for a in sy["anchors"] if a["id"] == ref)
            sy["anchors"] = [b for b in sy["anchors"] if b is not a] + [Anchor(id=k, model=a["model"], x=a["x"], y=a["y"] + GRID * i, side=a["side"]) for i, k in enumerate(ks)]  # noqa: E501
            sy["prims"] += [dict(kind="line", stroke="normal", x1=a["x"], y1=a["y"], x2=a["x"], y2=a["y"] + GRID * (len(ks) - 1))]  # type: ignore[list-item]
            sy["prims"] += [dict(kind="circle", stroke="normal", fill="black", cx=a["x"], cy=a["y"] + GRID * i, r=0.9) for i in range(len(ks))]  # type: ignore[misc]
            sy["h"] = max(sy["h"], ceil_to(a["y"] - y + GRID * (len(ks) - 1) + 2.5))
        back = {k: ref for ref, ks in n.fan.items() for k in ks} | {e[0]: e[3] for e in n.ends}
        for a in sy["anchors"]: a["model"] = back.get(a["model"], a["model"])
        for t in tx: t["model"] = back.get(t["model"], t["model"])
        return sy, tx


# ---------------------------------------------------------------- placement
def _box(n: Node, pad: float) -> tuple[float, float, float, float]:
    """(left, top, right, bottom) of a node with its ground stubs and `pad` mm around."""
    return n.x - n.stub["L"] - pad, n.y - pad, n.x + n.w + n.stub["R"] + pad, n.y + n.h + pad


def _spread(ns: list[Node], pads: list[float], P: np.ndarray, gap: float, rounds: int, snap: bool) -> None:
    """Moves the boxes (centres P) apart, pairwise along the axis of the smaller overlap, until none overlaps by more than `gap` less than their pads."""
    hw = np.array([(n.w + n.stub["L"] + n.stub["R"]) / 2 + p for n, p in zip(ns, pads)])
    hh = np.array([n.h / 2 + p for n, p in zip(ns, pads)])
    sh = np.array([(n.stub["R"] - n.stub["L"]) / 2 for n in ns])      # the stubs make the box off-centre
    HX, HY = hw[:, None] + hw[None, :], hh[:, None] + hh[None, :]
    np.fill_diagonal(HX, -np.inf)
    n = len(ns)
    dx, dy, ox, oy, full = (np.empty((n, n)) for _ in range(5))       # written over in every round
    for _ in range(rounds):
        cx, cy = P[:, 0] + sh, P[:, 1]
        np.subtract(cx[None, :], cx[:, None], out=dx); np.subtract(cy[None, :], cy[:, None], out=dy)       # [i, j]: from i to j
        np.subtract(HX, np.abs(dx, out=ox), out=ox); np.subtract(HY, np.abs(dy, out=oy), out=oy)
        ox -= gap; oy -= gap
        i, j = np.nonzero((ox > 0) & (oy > 0))
        if not len(i): break
        ax, ay, ux, uy = ox[i, j], oy[i, j], dx[i, j], dy[i, j]
        first = np.where(i < j, 1.0, -1.0)
        alongx = ax <= ay
        F = np.empty_like(P)
        for k, push in enumerate((np.where(alongx, ax * np.where(ux != 0, np.sign(ux), first), 0.0), np.where(alongx, 0.0, ay * np.where(uy != 0, np.sign(uy), first)))):  # noqa: E501
            full.fill(0.0); full[i, j] = push
            F[:, k] = -full.sum(1) / 2 * 0.55
        P += np.clip(F, -40, 40)
        if snap: P[:] = np.round(P / GRID) * GRID


def _overlap(ns: list[Node]) -> bool:
    """Two boxes (with their ground stubs) overlap."""
    L = np.array([_box(n, 0)[0] for n in ns]); T = np.array([_box(n, 0)[1] for n in ns]); R = np.array([_box(n, 0)[2] for n in ns]); Bt = np.array([_box(n, 0)[3] for n in ns])  # noqa: E501
    hit = (L[:, None] < R[None, :] - 0.01) & (L[None, :] < R[:, None] - 0.01) & (T[:, None] < Bt[None, :] - 0.01) & (T[None, :] < Bt[:, None] - 0.01)
    np.fill_diagonal(hit, False)
    return bool(hit.any())


def _place(ns: list[Node], edges: list[tuple[int, int, float]], x0: np.ndarray) -> np.ndarray:
    """Centres of the boxes: springs along the wires (weighted), a pull from the left for the sources, overlap pushed apart; fixed iteration count."""
    n = len(ns)
    P = x0.copy()
    deg = np.zeros(n)
    for i, j, w in edges: deg[i] += w; deg[j] += w
    pads = [6.0 + 2.5 * min(d, 40) for d in deg]
    ei = np.array([e[0] for e in edges], dtype=int); ej = np.array([e[1] for e in edges], dtype=int); ew = np.array([e[2] for e in edges])
    for it in range(500):
        step = 0.8 * (1 - it / 700)
        F = np.zeros_like(P)
        if len(edges):
            d = P[ej] - P[ei]
            np.add.at(F, ei, d * ew[:, None]); np.add.at(F, ej, -d * ew[:, None])
        F /= np.maximum(deg, 1)[:, None]                     # a node moves towards the weighted mean of its neighbours
        P += F * step
        P -= (P - x0.mean(0)) * 0.03                     # a faint gravity: a part with no wire stays near the others
        _spread(ns, pads, P, 2.0, 1, False)
    _spread(ns, pads, P, 2.0, 300, False)
    P[:] = np.round(P / GRID) * GRID
    _spread(ns, pads, P, 0.0, 300, True)
    return P


# ---------------------------------------------------------------- routing
class NoRoute(RuntimeError):
    """A page on which some wire finds no way to its other end."""


class Grid:
    """The routing grid (5 mm): blocked cells (symbols, stubs), reserved cells (a pin's first cell belongs to its wire), and what routed wires use of the rest."""

    def __init__(s, x0: float, y0: float, x1: float, y1: float) -> None:
        s.x0, s.y0 = x0, y0
        s.W, s.H = int((x1 - x0) / GRID) + 3, int((y1 - y0) / GRID) + 3
        s.blk = bytearray(s.W * s.H)
        s.nores = array("i", bytes(4 * s.W * s.H))
        s.use: dict[int, dict[str, int]] = {}      # cell -> wire -> what it uses of it
        s.paths: dict[str, list[int]] = {}
        s.full: dict[str, list[tuple[int, int]]] = {}  # wire id -> its cells with the direction of travel
        s.spent = 0                                # cells looked at by the search so far (a budget, so the drawing time stays bounded and deterministic)
        s.occ = bytearray(s.W * s.H)               # 1 a wire passes horizontally, 2 vertically, 4 a wire ends or turns here
        s.ids: dict[str, int] = {}                 # wire id -> a number (the reservations hold numbers)
        s.res = array("i", bytes(4 * s.W * s.H))                  # the two cells in front of a pin belong to its wire ...
        s.res2 = array("i", bytes(4 * s.W * s.H))                 # ... and the row farther out: nobody else runs along it or turns on it (crossing is fine)
        s.res1 = array("i", bytes(4 * s.W * s.H))                 # the first cell only: the reservation of a wire that cannot get through otherwise
        for ix in range(s.W): s.blk[ix] = s.blk[(s.H - 1) * s.W + ix] = 1
        for iy in range(s.H): s.blk[iy * s.W] = s.blk[iy * s.W + s.W - 1] = 1
        s.delta = (1, -1, s.W, -s.W)                # E W S N
        s.cx: list[int] = []
        s.cy: list[int] = []
        s.scratch: list[Any] | None = None         # the compiled search's arrays (_native.py)
        s.turn = 0

    def cell(s, x: float, y: float) -> int:
        return (round((y - s.y0) / GRID) + 1) * s.W + round((x - s.x0) / GRID) + 1

    def xy(s, c: int) -> tuple[float, float]:
        return s.x0 + (c % s.W - 1) * GRID, s.y0 + (c // s.W - 1) * GRID

    def block(s, x0: float, y0: float, x1: float, y1: float) -> None:
        for iy in range(round((y0 - s.y0) / GRID) + 1, round((y1 - s.y0) / GRID) + 2):
            for ix in range(round((x0 - s.x0) / GRID) + 1, round((x1 - s.x0) / GRID) + 2): s.blk[iy * s.W + ix] = 1

    def sealed(s, c: int, me: int, res: Any) -> bool:
        """The cell lies in a pocket of fewer than POCKET free cells (symbols and the pin reservations of other wires close it): no wire gets out of it."""
        blk, W = s.blk, s.W
        seen = {c}
        todo = [c]
        while todo and len(seen) < POCKET:
            u = todo.pop()
            for v in (u + 1, u - 1, u + W, u - W):
                if v not in seen and not blk[v] and res[v] in (0, me): seen.add(v); todo.append(v)
        return len(seen) < POCKET

    def route(s, wid: str, start: int, d0: int, goal: int, dg: int, margin: int, strict: bool = True, cap: int = 1500000,
              cross: int = 0) -> list[tuple[int, int]] | None:
        """Cells (with the direction of travel) from `start` (leaving in d0) to `goal` (arriving in dg); None when there is no way inside the window.
        cross: the price of a crossing (default CROSS)."""
        xc = cross or CROSS
        W, res = s.W, s.res if strict else s.res1
        res2 = s.res2 if strict else s.nores
        me = s.ids.setdefault(wid, len(s.ids) + 1)
        if s.sealed(start, me, res) or s.sealed(goal, me, res): return None          # a search would only look at the whole window to find that out
        sx, sy, gx, gy = start % W, start // W, goal % W, goal // W
        box = (min(sx, gx) - margin, max(sx, gx) + margin, min(sy, gy) - margin, max(sy, gy) + margin)
        path = (_native.search if _native.lib else Grid._search)(s, start * 4 + d0, goal * 4 + dg, me, res, res2, box, cap, xc)
        return [(q >> 2, q & 3) for q in reversed(path)] if path else None

    def _search(s, first: int, goal_state: int, me: int, res: Any, res2: Any, box: tuple[int, int, int, int], cap: int, xc: int) -> list[int] | None:
        """The states (cell * 4 + direction) from the goal back to the first; None when there is no way or more than `cap` states were looked at. `_route.c` is the
        same search and is used when it is there: change both, tests/test_router.py compares them."""
        W, blk, occ, delta = s.W, s.blk, s.occ, s.delta
        start, goal = first >> 2, goal_state >> 2
        sx, sy, gx, gy = start % W, start // W, goal % W, goal // W
        lo_x, hi_x, lo_y, hi_y = box
        if not s.cx: s.cx, s.cy = [c % W for c in range(W * s.H)], [c // W for c in range(W * s.H)]      # column and row of every cell
        cx, cy = s.cx, s.cy
        hx = [abs(x - gx) for x in range(W)]                # the distance to the goal by column and by row: no division in the loop
        hy = [abs(y - gy) for y in range(s.H)]
        g0 = {first: 0}
        heap = [((hx[sx] + hy[sy]) << 48 | G << 24 | first)]       # f, then deeper first (larger g), then the state: one integer, the order of the tuples before  # noqa: E501
        came: dict[int, int] = {}
        n = 0
        pop, push, get = heapq.heappop, heapq.heappush, g0.get
        while heap:
            key = pop(heap)
            st = key & 0xFFFFFF
            g = G - (key >> 24 & 0xFFFFFF)
            if g > get(st, 1 << 30): continue
            if st == goal_state:
                path = [st]
                while path[-1] in came: path.append(came[path[-1]])
                s.spent += n
                return path
            n += 1
            if n > cap: s.spent += n; return None
            c, d = st >> 2, st & 3
            c2 = c + delta[d]
            if not blk[c2] and res[c2] in (0, me) and (d > 1 or res2[c2] in (0, me)) and lo_x <= cx[c2] <= hi_x and lo_y <= cy[c2] <= hi_y:
                b = occ[c2]
                if d < 2: ok, cost = not (b & 5), 1 + (xc if b & 2 else 0) + (ADJ if (occ[c2 + W] | occ[c2 - W]) & 1 else 0)
                else: ok, cost = not (b & 6), 1 + (xc if b & 1 else 0) + (ADJ if (occ[c2 + 1] | occ[c2 - 1]) & 2 else 0)
                if ok:
                    st2, g2 = c2 * 4 + d, g + cost
                    if g2 < get(st2, 1 << 30):
                        g0[st2] = g2; came[st2] = st
                        push(heap, (g2 + hx[cx[c2]] + hy[cy[c2]]) << 48 | (G - g2) << 24 | st2)
            if not occ[c] and res[c] in (0, me) and res2[c] in (0, me):     # turn here: a free cell only
                g2, f = g + BEND, g + BEND + hx[cx[c]] + hy[cy[c]]
                for nd in ((2, 3) if d < 2 else (0, 1)):
                    st2 = c * 4 + nd
                    if g2 < get(st2, 1 << 30):
                        g0[st2] = g2; came[st2] = st
                        push(heap, f << 48 | (G - g2) << 24 | st2)
        s.spent += n
        return None

    def probe(s, wid: str, start: int, d0: int, goal: int, dg: int, strict: bool = True) -> tuple[int, list[tuple[int, int]]] | None:
        """The cheapest wire of the shape out - across - in (one vertical run) or a straight run, tried column by column from the middle; (crossings, cells)."""
        W, blk, occ = s.W, s.blk, s.occ
        res, res2 = (s.res, s.res2) if strict else (s.res1, s.nores)
        me = s.ids.setdefault(wid, len(s.ids) + 1)
        sx, sy, gx, gy = start % W, start // W, goal % W, goal // W
        dx0, dxg = (1 if d0 == 0 else -1), (1 if dg == 0 else -1)

        def hrun(y: int, x0: int, x1: int) -> int:
            """Crossings of a horizontal run from x0 to x1 inclusive, -1 when a cell is not free for it."""
            n = 0
            for x in range(min(x0, x1), max(x0, x1) + 1):
                c = y * W + x
                b = occ[c]
                if blk[c] or res[c] not in (0, me) or res2[c] not in (0, me) or b & 5: return -1
                n += b & 2 > 0
            return n

        def turn(c: int) -> bool:
            return not blk[c] and not occ[c] and res[c] in (0, me) and res2[c] in (0, me)

        def make(xc: int) -> list[tuple[int, int]]:
            out = [(sy * W + x, d0) for x in range(sx, xc + dx0, dx0)]
            if sy != gy:
                dv = 2 if gy > sy else 3
                out.append((sy * W + xc, dv))
                out += [(y * W + xc, dv) for y in range(sy + (1 if gy > sy else -1), gy, 1 if gy > sy else -1)]
                out += [(gy * W + xc, dv), (gy * W + xc, dg)]
            out += [(gy * W + x, dg) for x in range(xc + dxg, gx + dxg, dxg)]
            return out
        if sy == gy:
            if d0 == dg and (gx - sx) * dx0 >= 0 and (n := hrun(sy, sx, gx)) >= 0: return n, [(sy * W + x, d0) for x in range(sx, gx + dx0, dx0)]
            return None
        lo, hi = (sx, gx - 1) if dx0 == dxg == 1 else (gx + 1, sx) if dx0 == dxg == -1 else (max(sx, gx + 1), max(sx, gx + 1) + 12) if dx0 == 1 else (min(sx, gx - 1) - 12, min(sx, gx - 1))  # noqa: E501
        if lo > hi: return None
        mid = (lo + hi) // 2
        best: tuple[int, int] | None = None
        step = 1 if gy > sy else -1
        for xc in sorted(range(lo, hi + 1), key=lambda x: (abs(x - mid), x))[:60]:
            if not turn(sy * W + xc) or not turn(gy * W + xc): continue
            a, b = hrun(sy, sx, xc), hrun(gy, xc, gx)
            if a < 0 or b < 0: continue
            n = a + b
            for y in range(sy + step, gy, step):
                c = y * W + xc
                if blk[c] or res[c] not in (0, me) or occ[c] & 6: n = -1; break
                n += occ[c] & 1 > 0
            if n >= 0 and (best is None or n < best[0]):
                best = (n, xc)
                if n == 0: break
        return (best[0], make(best[1])) if best else None

    def adjacent(s, path: list[tuple[int, int]]) -> int:
        """Cells of the path next to a wire that runs parallel to it (5 mm apart): there is no room between the two for a label."""
        occ, W = s.occ, s.W
        return sum(bool((occ[c + W] | occ[c - W]) & 1 if d < 2 else (occ[c + 1] | occ[c - 1]) & 2) for c, d in path)

    def take(s, wid: str, path: list[tuple[int, int]]) -> None:
        s.paths[wid] = [c for c, _ in path]
        s.full[wid] = path
        for k, (c, d) in enumerate(path):
            end = k in (0, len(path) - 1) or path[k - 1][1] != d
            bits = 4 if end else (1 if d < 2 else 2)
            s.use.setdefault(c, {})[wid] = s.use.get(c, {}).get(wid, 0) | bits
            s.occ[c] |= bits

    def crossings(s, wid: str) -> int:
        """How many other wires this wire crosses."""
        n = 0
        for c in s.paths[wid]:
            u = s.use[c]
            mine, other = u[wid], 0
            for k, b in u.items():
                if k != wid: other |= b
            n += (mine == 1 and other & 2 > 0) or (mine == 2 and other & 1 > 0)
        return n

    def release(s, wid: str) -> None:
        """Takes a routed wire off the grid again (to route another one first)."""
        s.full.pop(wid, None)
        for c in set(s.paths.pop(wid)):
            u = s.use[c]
            u.pop(wid)
            s.occ[c] = 0
            for b in u.values(): s.occ[c] |= b

    def near(s, cells: list[int], r: int) -> list[str]:
        """The routed wires with a cell within r cells (a square) of one of `cells`."""
        out: set[str] = set()
        for c in cells:
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1): out.update(s.use.get(c + dy * s.W + dx, ()))
        return sorted(out)


def _reroute(grid: Grid, edges: list[Any], anchor_pt: dict[tuple[str, str], tuple[float, float, str]], d_out: dict[str, int], wp: dict[str, Any]) -> None:
    """Rip up and reroute: the parts and the page stay as they are; each wire that crosses others is taken off and searched again, now knowing every
    other wire and with a crossing priced high (REROUTE_X), most crossings first. A new route is kept only when it crosses fewer wires."""
    for _ in range(REROUTE_PASSES):
        better = 0
        for w, u, ku, v, kv in sorted(edges, key=lambda e: (-grid.crossings(e[0]["id"]), _natural(e[0]["id"]))):
            wid = w["id"]
            n0 = grid.crossings(wid)
            if n0 < REROUTE_MIN: continue
            (ax, ay, sa), (bx, by, sb) = anchor_pt[u, ku], anchor_pt[v, kv]
            ca, cb = grid.cell(ax + (GRID if sa == "R" else -GRID), ay), grid.cell(bx + (GRID if sb == "R" else -GRID), by)
            old = grid.full[wid]
            grid.release(wid)
            span = abs(ca % grid.W - cb % grid.W) + abs(ca // grid.W - cb // grid.W)
            new = grid.route(wid, ca, d_out[sa], cb, d_out[sb] ^ 1, 40, True, REROUTE_CAP * (span + 30), REROUTE_X)
            if new:
                grid.take(wid, new)
                if grid.crossings(wid) < n0:
                    wp[wid] = R.trace([(ax, ay)] + [grid.xy(c) for c, _ in new] + [(bx, by)]); better += 1; continue
                grid.release(wid)
            grid.take(wid, old)
        if not better: break


def _label_lines(w: Elem) -> list[str]:
    return [R.label_text(w)]


PAGES = (("power", "Power distribution"), ("can", "CAN network"), ("all", "All wires"))


def page_of(w: Elem) -> str:
    """The class of a conductor for the overview's pages: `can`, `signal`, else `power` (every voltage class and ground)."""
    c = w["cls"]
    return "can" if c.startswith("CAN") else "signal" if c == "signal" else "power"


def _info(sc: Any, title: str, meta: dict[str, str]) -> dict[str, str]:
    return dict(title=title, scope="overview", project=sc["project"], revision=meta.get("revision", ""), date=meta.get("date", ""),
                drawn_by=meta.get("drawn_by", ""), source=meta.get("source", ""))


def _blank(info: dict[str, str], pn: int, of: int, note: str) -> dict[str, Any]:
    """A page with nothing on it but its title block and a note that says why."""
    out: dict[str, Any] = dict(n=pn, of=of, size="330x200", w_mm=330.0, h_mm=200.0, grid_mm=5.0, symbols=[], wires=[], texts=[], flags=[], rules=[],
                               table=dict(sheet=pn, rows=[]), unlabeled=0)
    out.update(S.furniture(info, "330x200", pn, of, [], [note]))
    return out


def _page(sc: Any, kind: str, title: str, meta: dict[str, str], pn: int, of: int, scale0: float = 1.0) -> tuple[dict[str, Any], dict[str, str]]:
    """One page of the overview: the conductors of `kind` (power, can, all) as a sheet of the size the content needs, and its title block data."""
    sel = [w for w in sc["wires"] if kind == "all" or page_of(w) == kind]
    info = _info(sc, title, meta)
    touched = {w[e] for w in sel for e in "ab"}
    its: dict[str, Elem] = {}
    for i in sc["items"]:
        if i["symbol"] != "ground":
            t = _trim(i, touched)
            if t["blocks"]:
                for part in _split_relay(t): its[part["id"]] = part
    gnd = {i["id"] for i in sc["items"] if i["symbol"] == "ground"}
    owner = {p["anchor"]: iid for iid, i in its.items() for b in i["blocks"] for p in b["pins"]} | {p["anchor"]: g["id"] for g in sc["items"] if g["id"] in gnd for b in g["blocks"] for p in b["pins"]}  # noqa: E501
    wires = [dict(w, dash=w["cls"].startswith("CAN")) for w in sel if not (owner[w["a"]] in gnd and owner[w["b"]] in gnd)]
    if not wires: return _blank(info, pn, of, "The wire list has no conductors of this kind."), info
    cnt: dict[str, int] = defaultdict(int)
    for w in wires:
        for e in "ab": cnt[w[e]] += 1
    env = Env(cnt)
    nodes = {iid: Node(iid, it) for iid, it in its.items()}
    order = sorted(nodes)
    edges: list[Edge] = []
    stubs: list[tuple[Elem, str, str, str]] = []      # (wire, node, key, side wanted later) of a wire whose other end is ground
    ends_of: dict[str, list[tuple[str, str, str, str]]] = defaultdict(list)
    adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for w in wires:
        u, v = owner[w["a"]], owner[w["b"]]
        gu, gv = u in gnd, v in gnd
        ku = env.key_at(nodes[u], w["a"], w["id"]) if not gu else ""
        kv = env.key_at(nodes[v], w["b"], w["id"]) if not gv else ""
        if gu: stubs.append((w, v, kv, "b"))
        elif gv: stubs.append((w, u, ku, "a"))
        else: edges.append((w, u, ku, v, kv)); adj[u].append((v, w["a"])); adj[v].append((u, w["b"]))
        for nid, key, ref, g in ((u, ku, w["a"], gu), (v, kv, w["b"], gv)):
            if not g: ends_of[nid].append((key, "R", w["id"], ref))
    stub_of = {(w["id"], nid): k for w, nid, k, _ in stubs}
    # ---- levels (for the first picture only): distance from the batteries
    lvl: dict[str, int] = {}
    todo: deque[str] = deque(i for i in order if nodes[i].sym == "battery")
    for q in todo: lvl[q] = 0
    for start in [None, *order]:
        if start is not None:
            if start in lvl: continue
            lvl[start] = 0; todo.append(start)
        while todo:
            u = todo.popleft()
            for v, _ in sorted(adj[u]):
                if v not in lvl: lvl[v] = lvl[u] + 1; todo.append(v)

    def set_sides(pos: dict[str, tuple[float, float]], flips: bool) -> None:
        """The side every end faces: towards where its wire goes; in-line parts are mirrored as a whole; ground stubs go to the side with fewer wires."""
        for iid in order:
            n = nodes[iid]
            ends = []
            for key, _, wid, ref in ends_of[iid]:
                o = next((e for e in edges if e[0]["id"] == wid), None)
                other = None
                if o is not None: other = o[3] if o[1] == iid and o[2] == key else o[1]
                if other is None: side = "G"                         # a ground stub: decided below
                elif other == iid: side = "R"
                else: side = "R" if pos[other][0] > pos[iid][0] or (pos[other][0] == pos[iid][0] and pos[other][1] > pos[iid][1]) else "L"
                ends.append((key, side, wid, ref))
            nl, nr = sum(e[1] == "L" for e in ends), sum(e[1] == "R" for e in ends)
            gs = "L" if nr > nl else "R"
            ends = [(k, gs if s == "G" else s, wid, ref) for k, s, wid, ref in ends]
            n.ends = ends
            if n.sym in INLINE and flips:
                defs = env.defaults(n.item)
                grp = {p["anchor"]: int(defs.get(p["anchor"], "L") == "R") for b in n.item["blocks"] for p in b["pins"]}
                mean: dict[int, list[float]] = {0: [], 1: []}
                for k, s_, wid, ref in ends:
                    o = next((e for e in edges if e[0]["id"] == wid), None)
                    if o is not None and ref in grp: mean[grp[ref]].append(pos[o[3] if o[1] == iid else o[1]][0])
                m0 = sum(mean[0]) / len(mean[0]) if mean[0] else None
                m1 = sum(mean[1]) / len(mean[1]) if mean[1] else None
                cxn = pos[iid][0]
                env.flip[iid] = m0 is not None and ((m1 is not None and m0 > m1) or (m1 is None and m0 > cxn))
                f = env.flip[iid]
                n.ends = [(k, ("R" if f else "L") if grp.get(ref, 0) == 0 else ("L" if f else "R"), wid, ref) for k, s_, wid, ref in ends]

    def stub_len(w: Elem) -> float:
        return ceil_to(text_w(R.label_text(w), SIZE) + 6, GRID) + MARK

    def measure() -> None:
        for n in nodes.values():
            env.build(n, {})
            n.stub = {"L": 0.0, "R": 0.0}
        for w, nid, key, _ in stubs:
            n = nodes[nid]
            side = next(s for k, s, wid, _ in n.ends if k == key and wid == w["id"])
            side = n.act.get(key, side)
            n.stub[side] = max(n.stub[side], stub_len(w))
    def follow() -> None:
        """The taps of a bus and the pins of a part in the order of the heights their wires go to, so they do not cross in front of it (D144); no box changes its size."""  # noqa: E501
        far: dict[str, dict[str, float]] = defaultdict(dict)
        for _, u, ku, v, kv in edges:
            if u != v: far[u][ku], far[v][kv] = nodes[v].y + nodes[v].off[kv][1], nodes[u].y + nodes[u].off[ku][1]
        for iid in order:
            n, to = nodes[iid], far[iid]
            if len(to) < 2 or n.sym not in (*BARS, "block"): continue
            was = (n.item, n.w, n.h)
            if n.sym == "block":
                ys = {ref: [to[k] for k, _, _, r in n.ends if r == ref and k in to] for _, _, _, ref in n.ends}
                mid = lambda ps: (not (v := [y for p in ps for y in ys.get(p["anchor"], [])]), sum(v) / max(1, len(v)))  # noqa: E731, B023
                n.item = dict(n.item, blocks=sorted((dict(b, pins=sorted(b["pins"], key=lambda p: mid([p]))) for b in n.item["blocks"]), key=lambda b: mid(b["pins"])))  # noqa: E501
            env.build(n, to)
            if (n.w, n.h) != was[1:]: n.item = was[0]; env.build(n, {})
    pos0 = {i: (lvl[i] * 160.0, 0.0) for i in order}
    set_sides(pos0, False)
    measure()
    col_y: dict[int, float] = defaultdict(float)
    for i in order:
        n = nodes[i]
        n.x = lvl[i] * 160.0; n.y = col_y[lvl[i]]; col_y[lvl[i]] += n.h + 25
    for i in order:
        nodes[i].y -= col_y[lvl[i]] / 2
    idx = {i: k for k, i in enumerate(order)}
    ns = [nodes[i] for i in order]
    wmap: dict[tuple[int, int], float] = defaultdict(float)
    for w, u, ku, v, kv in edges:
        if u != v: wmap[tuple(sorted((idx[u], idx[v])))] += 1.0       # type: ignore[index]
    el = [(i, j, wt) for (i, j), wt in sorted(wmap.items())]
    place = sc.get("place")                            # a summary places its parts itself (summary.py)
    P = np.array(place(ns), dtype=float) if place else _place(ns, el, np.array([[n.x + n.w / 2, n.y + n.h / 2] for n in ns], dtype=float))
    pads = [sc["pad"] if place else 6.0 + 2.5 * min(len(ends_of[n.id]), 40) for n in ns]
    big = len(wires) > RETRY
    scale = scale0 * ROOMY if big else scale0
    sheet: dict[str, Any] = {}
    for attempt in range(4):
        Pa = (P - P.mean(0)) * scale + P.mean(0)
        pos = {i: (float(Pa[idx[i], 0]), float(Pa[idx[i], 1])) for i in order}
        set_sides(pos, True)
        measure()
        Q = Pa.copy()
        for k, n in enumerate(ns): Q[k] = (pos[n.id][0], pos[n.id][1])
        _spread(ns, pads, Q, 2.0, 300, False)
        Q[:] = np.round(Q / GRID) * GRID
        _spread(ns, pads, Q, 0.0, 300, True)
        for k, n in enumerate(ns): n.x, n.y = float(Q[k, 0] - n.w / 2) // GRID * GRID, float(Q[k, 1] - n.h / 2) // GRID * GRID
        if _overlap(ns):                       # the boxes did not come apart in the rounds given (a crowded column): more room and again
            scale *= 1.25
            continue
        x_lo = min(_box(n, 0)[0] for n in ns) - 150; y_lo = min(_box(n, 0)[1] for n in ns) - 150
        x_hi = max(_box(n, 0)[2] for n in ns) + 150; y_hi = max(_box(n, 0)[3] for n in ns) + 150
        x_lo, y_lo = math.floor(x_lo / GRID) * GRID, math.floor(y_lo / GRID) * GRID
        for _ in range(3 if place else 0): follow()      # the sub-system sheets only: at 500 wires the overview had more crossings with it
        grid = Grid(x_lo, y_lo, x_hi, y_hi)
        for n in ns:
            grid.block(n.x, n.y, n.x + n.w, n.y + n.h)
        anchor_pt: dict[tuple[str, str], tuple[float, float, str]] = {}
        for n in ns:
            for kk_, (ox, oy) in n.off.items(): anchor_pt[n.id, kk_] = (n.x + ox, n.y + oy, n.act[kk_])
        d_out = {"L": 1, "R": 0}
        stubw: dict[str, list[Any]] = {}
        for w, nid, key, _ in stubs:                         # ground stubs: straight out, a mark at the end
            ax, ay, side = anchor_pt[nid, key]
            ln = stub_len(w)
            ex = ax + ln - MARK if side == "R" else ax - ln + MARK
            c0, c1 = sorted((grid.cell(ax, ay), grid.cell(ex + (MARK if side == "R" else -MARK), ay)))
            for c in range(c0, c1 + 1): grid.blk[c] = 1
            stubw[w["id"]] = [(ax, ay), (ex, ay), side]
        for w, u, ku, v, kv in edges:
            for nid, key in ((u, ku), (v, kv)):
                ax, ay, side = anchor_pt[nid, key]
                free = 0                        # cells in front of the pin before a symbol: the facing pin gets the other half
                while free < 14 and not grid.blk[grid.cell(ax + (free + 1) * (GRID if side == "R" else -GRID), ay)]: free += 1
                for k in range(1, max(2, free // 2) + 1):
                    cc = grid.cell(ax + k * (GRID if side == "R" else -GRID), ay)
                    wn = grid.ids.setdefault(w["id"], len(grid.ids) + 1)
                    if k <= 2: grid.res[cc] = wn
                    else: grid.res2[cc] = wn
                    if k == 1: grid.res1[cc] = wn
        ok = True
        wp: dict[str, Any] = {}
        todo_w = sorted(edges, key=lambda e: (abs(anchor_pt[e[1], e[2]][0] - anchor_pt[e[3], e[4]][0]) + abs(anchor_pt[e[1], e[2]][1] - anchor_pt[e[3], e[4]][1]), _natural(e[0]["id"])))  # noqa: E501
        by_id = {e[0]["id"]: e for e in edges}
        queue = deque(todo_w)
        tries: dict[str, int] = defaultdict(int)
        while queue:
            item = queue.popleft()
            w, u, ku, v, kv = item
            ax, ay, sa = anchor_pt[u, ku]
            bx, by, sb = anchor_pt[v, kv]
            ca = grid.cell(ax + (GRID if sa == "R" else -GRID), ay)
            cb = grid.cell(bx + (GRID if sb == "R" else -GRID), by)
            da, db = d_out[sa], d_out[sb] ^ 1               # leave a in its side's direction; arrive at b moving towards its anchor
            path, pr = None, grid.probe(w["id"], ca, da, cb, db)
            if pr and pr[0] <= PROBE_X and grid.adjacent(pr[1]) <= 4: path = pr[1]
            for strict, margin, cap in () if path else WIDE if big else NARROW:
                path = grid.route(w["id"], ca, da, cb, db, margin, strict, cap * (1 + 6 * tries[w["id"]]) * (abs(ca % grid.W - cb % grid.W) + abs(ca // grid.W - cb // grid.W) + 30))  # noqa: E501
                if path: break
            if path is None and pr: path = pr[1]
            if path is None:                                # rip up what is near its ends, route this wire first, then the others again
                victims = grid.near([ca, cb], (3, 6, 10, 10)[tries[w["id"]]]) if tries[w["id"]] < 4 else []
                if not victims:                             # nothing to move out of the way: the searches above gave up early, look for as long as it takes
                    path = grid.route(w["id"], ca, da, cb, db, 10000, False, 4000000)
                    if path is None: ok = False; break
                    grid.take(w["id"], path)
                    wp[w["id"]] = R.trace([(ax, ay)] + [grid.xy(c) for c, _ in path] + [(bx, by)])
                    continue
                tries[w["id"]] += 1
                for vid in victims:
                    grid.release(vid); wp.pop(vid, None); queue.append(by_id[vid])
                queue.appendleft(item)
                continue
            grid.take(w["id"], path)
            wp[w["id"]] = R.trace([(ax, ay)] + [grid.xy(c) for c, _ in path] + [(bx, by)])
        if ok:
            _reroute(grid, edges, anchor_pt, d_out, wp)
            break
        scale *= 1.25
    else:
        raise NoRoute("overview: a wire has no route")
    # ---- geometry
    syms: list[Any] = []; texts: list[Any] = []; out: list[Any] = []
    for n in sorted(ns, key=lambda n: n.id):
        sy, tx = env.symfor(n, n.x, n.y)
        syms.append(sy); texts += tx
    for w, nid, key, _ in stubs:
        (ax, ay), (ex, _), side = stubw[w["id"]]
        pts = [[ax, ay], [ex, ay]]
        a_key = key
        mk = _ground_mark(ex, ay, w["id"], w["a"] if stub_of.get((w["id"], nid)) == key and owner[w["a"]] in gnd else w["b"], side)
        syms.append(mk)
        wp[w["id"]] = pts if side == "R" else pts
        stubw[w["id"]].append(a_key)
    for w in wires:
        pts = wp[w["id"]]
        gu, gv = owner[w["a"]] in gnd, owner[w["b"]] in gnd
        if w["id"] in stubw:
            (ax, ay), (ex, ey), side, key = stubw[w["id"]]
            mkey = f"{w['a'] if gu else w['b']}#{w['id']}"
            if gu: pts, a, b = [[ex, ay], [ax, ay]], mkey, key
            else: pts, a, b = [[ax, ay], [ex, ay]], key, mkey
        else:
            a, b = env.key_at(nodes[owner[w["a"]]], w["a"], w["id"]), env.key_at(nodes[owner[w["b"]]], w["b"], w["id"])
        out.append(dict(id=w["id"], model=w["model"], label=w["label"], gauge=w["gauge"], colour=w["colour"], hex=w["hex"], weight=w["weight"], points=[list(p) for p in pts],  # noqa: E501
                        a=a, b=b, pair=w["pair"], shield=w["shield"], fault=w["fault"], dash=w["dash"]))
    # ---- shift everything to the sheet's drawing area, then labels
    xs = [s["x"] for s in syms] + [s["x"] + s["w"] for s in syms] + [p[0] for w in out for p in w["points"]]
    ys = [s["y"] for s in syms] + [s["y"] + s["h"] for s in syms] + [p[1] for w in out for p in w["points"]]
    dx, dy = MARGIN + PAD - min(xs), MARGIN + PAD - min(ys)
    for s in syms:
        s["x"] += dx; s["y"] += dy
        for a in s["anchors"]: a["x"] += dx; a["y"] += dy
        for q in s["prims"]:
            for kx in ("x", "x1", "x2", "cx"):
                if kx in q: q[kx] += dx
            for ky in ("y", "y1", "y2", "cy"):
                if ky in q: q[ky] += dy
            if "points" in q: q["points"] = [[px + dx, py + dy] for px, py in q["points"]]
    for t in texts: t["x"] += dx; t["y"] += dy
    for w in out: w["points"] = [[p[0] + dx, p[1] + dy] for p in w["points"]]
    least = sc.get("least", (330.0, 0.0))
    W = max(least[0], ceil_to(max(xs) - min(xs) + 2 * (MARGIN + PAD)))
    H = max(least[1], ceil_to(max(ys) - min(ys) + 2 * (MARGIN + PAD) + STRIP_H))
    unlabeled = _labels(syms, out, texts, (MARGIN + 1, MARGIN + 1, W - MARGIN - 1, H - STRIP_H - 1))
    size = f"{W:g}x{H:g}"
    led = any("leader" in t for t in texts)
    notes = [f"{len(out)} wires, each drawn once with label, gauge (AWG) and colour code; dashed wires are CAN.",
             "A ground mark at the end of a short stub is that wire's end on the ground bus. Parts wired together are placed next to each other."]
    if led: notes.append("A label at a thin slanted line belongs to the wire the line ends on.")
    sheet = dict(n=pn, of=of, size=size, w_mm=W, h_mm=H, grid_mm=5.0, symbols=syms, wires=out, texts=texts, flags=[], rules=[], table=dict(sheet=pn, rows=[]))
    sheet.update(S.furniture(info, size, pn, of, list(dict.fromkeys(s["kind"] for s in syms)), notes))
    sheet["unlabeled"] = unlabeled                         # prototype counters
    return sheet, info


def draw(st: Any, meta: dict[str, str] | None = None, pages: tuple[str, ...] = ("power", "can", "all")) -> Geometry:
    """The overview: one sheet per page (power distribution, CAN network, all wires), each of the size its content needs. meta: revision, date, drawn_by, source."""
    sc: Any = scene(st, "system")
    meta = dict(meta or {})
    titles = dict(PAGES)
    sheets: list[Any] = []
    info: dict[str, str] = {}
    for k, kind in enumerate(pages, 1):
        try: sh, info = _page(sc, kind, titles[kind], meta, k, len(pages))
        except NoRoute:                # this page only: the others are still good, and the page says what happened to it (D134)
            info = _info(sc, titles[kind], meta)
            sheets.append(dict(_blank(info, k, len(pages), "THIS PAGE COULD NOT BE DRAWN: too many wires for one page. Use the sub-system drawings."), lost=titles[kind])); continue  # noqa: E501
        for scale in (1.3, 1.7, 2.2, 3.0):         # a wire with no room for its label: the same page with the parts farther apart (only where that is quick)
            if not sh["unlabeled"] or len(sh["wires"]) > RETRY: break
            sh2, info2 = _page(sc, kind, titles[kind], meta, k, len(pages), scale)
            if sh2["unlabeled"] < sh["unlabeled"]: sh, info = sh2, info2
        sheets.append(sh)
    return dict(version=1, drawing=dict(info, title=sc["title"] + " overview"), sheets=sheets)  # type: ignore[typeddict-item,return-value,list-item]


def _ground_mark(x: float, y: float, wid: str, ref: str, side: str) -> Elem:
    """A ground mark on its side at (x, y) (the end of a stub): three bars across the wire; its anchor takes the wire from `side`'s inside."""
    d = 1 if side == "R" else -1
    pr = [dict(kind="line", stroke="normal", x1=x + d * dx, y1=y - h, x2=x + d * dx, y2=y + h) for dx, h in ((1.5, 2.0), (3.0, 1.2), (4.5, 0.5))]
    pr.append(dict(kind="line", stroke="normal", x1=x, y1=y, x2=x + d * 1.5, y2=y))
    bx = x if side == "R" else x - MARK
    return dict(id=f"ground:{wid}", kind="ground", model=ref, x=bx, y=y - 2.5, w=MARK, h=5.0, anchors=[dict(id=f"{ref}#{wid}", model=ref, x=x, y=y, side="L" if side == "R" else "R")], prims=pr)  # noqa: E501


NEAR = 2.3                                   # a label keeps this far from every wire that is not its own, so it reads as belonging to one wire only
LEAD = 100                                   # a leader reaches at most this far, in x and in y
APART = 40.0                                 # two labels of one wire are at least this far apart


def _hits(c: np.ndarray, boxes: list[Any]) -> np.ndarray:
    """How many of the boxes (x0, y0, x1, y1; a wire stretch is a flat one) the slanted line of each candidate (length, x, y, px, py) touches."""
    n = np.zeros(len(c), dtype=int)
    dx, dy = c[:, 3] - c[:, 1], c[:, 4] - c[:, 2]
    for x0, y0, x1, y1 in boxes:
        ax, bx, ay, by = (x0 - c[:, 1]) / dx, (x1 - c[:, 1]) / dx, (y0 - c[:, 2]) / dy, (y1 - c[:, 2]) / dy
        n += np.maximum(np.maximum(np.minimum(ax, bx), np.minimum(ay, by)), 0) <= np.minimum(np.minimum(np.maximum(ax, bx), np.maximum(ay, by)), 1)
    return n


def _leaders(w: Elem, k: int, segs: list[Any], boxes: list[Any], lead: int = LEAD) -> Iterator[tuple[float, float, float, float]]:
    """Places for the label of a wire with no room beside it: (x, y) where a thin slanted leader leaves the label, (px, py) where it meets the wire.
    Those whose leader crosses the fewest other wires first, of these the nearest. A leader never touches a part or a text."""
    pts = w["points"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    near = lambda x0, y0, x1, y1: x0 < max(xs) + lead and x1 > min(xs) - lead and y0 < max(ys) + lead and y1 > min(ys) - lead  # noqa: E731
    other = [s[1:] for s in segs if s[0] != k and near(*s[1:])]
    at = []
    for a, b in zip(pts, pts[1:]):
        n = abs(a[0] - b[0]) + abs(a[1] - b[1])
        for m in [2.5 + 5 * i for i in range(int(n // 5))]:
            px, py = a[0] + (b[0] - a[0]) * m / n, a[1] + (b[1] - a[1]) * m / n
            if not any(x0 - 1 < px < x1 + 1 and y0 - 1 < py < y1 + 1 for x0, y0, x1, y1 in other): at.append((px, py))      # the leader ends on one wire only
    at = at[::max(1, len(at) // 8)]
    if not at: return
    off = [d for d in range(-lead, lead + 1, 5) if d]
    c = np.array([(abs(dx) + abs(dy), px + dx, py + dy, px, py) for px, py in at for dx in off for dy in off])
    c = c[_hits(c, [b for b in boxes if near(*b)]) == 0]
    for i in np.lexsort((*c.T[::-1], _hits(c, other))): yield tuple(c[i, 1:].tolist())


def _labels(syms: list[Any], wires: list[Any], texts: list[Any], bounds: tuple[float, float, float, float]) -> int:
    """Puts every wire's label (`L01 22 AWG RD`) next to its own wire: above (or below) a free horizontal stretch, else beside a vertical one; at both ends of a
    long wire and about every EVERY mm in between. A label that finds no place is stacked on two lines first; a wire with no room at all has its label in the
    nearest free place, with a leader. Never within NEAR mm of another wire.
    Appends the texts; returns the number of wires that had no room beside them."""
    segs: list[tuple[int, float, float, float, float]] = []      # (wire index, x0, y0, x1, y1) normalised
    for k, w in enumerate(wires):
        p = w["points"]
        segs += [(k, min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])) for a, b in zip(p, p[1:])]
    H = [s for s in segs if s[2] == s[4]]; V = [s for s in segs if s[1] == s[3]]
    cross: list[tuple[float, float]] = []
    for h in H:
        for v in V:
            if v[0] != h[0] and h[1] < v[1] < h[3] and v[2] < h[2] < v[4]: cross.append((v[1], h[2]))
    cell = 20.0
    boxes_at: dict[tuple[int, int], list[Any]] = defaultdict(list); segs_at: dict[tuple[int, int], list[Any]] = defaultdict(list); cross_at: dict[tuple[int, int], list[Any]] = defaultdict(list)  # noqa: E501

    def put(to: dict[tuple[int, int], list[Any]], item: Any, x0: float, y0: float, x1: float, y1: float) -> None:
        for i in range(int(x0 // cell), int(x1 // cell) + 1):
            for j in range(int(y0 // cell), int(y1 // cell) + 1): to[i, j].append(item)
    for sg in segs: put(segs_at, sg, *sg[1:])
    for q in [*syms, *texts]: b = (q["x"], q["y"], q["x"] + q["w"], q["y"] + q["h"]); put(boxes_at, b, *b)
    for c in cross: put(cross_at, c, *c, *c)

    def free(k: int, bx0: float, by0: float, bx1: float, by1: float, inline: bool = False) -> bool:
        m = 3.1
        at = [(i, j) for i in range(int((bx0 - m) // cell), int((bx1 + m) // cell) + 1) for j in range(int((by0 - m) // cell), int((by1 + m) // cell) + 1)]
        X1, Y1 = bx1 + 0.3, by1 + 0.3
        for ij in at:
            for x0, y0, x1, y1 in boxes_at.get(ij, ()):
                if x0 < bx1 + 0.3 and bx0 < x1 + 0.3 and y0 < by1 + 0.3 and by0 < y1 + 0.3: return False
        nx0, ny0, nx1, ny1 = bx0 - NEAR, by0 - NEAR, bx1 + NEAR, by1 + NEAR
        for ij in at:
            for w, x0, y0, x1, y1 in segs_at.get(ij, ()):
                if w != k:
                    if x0 < nx1 and nx0 < x1 and y0 < ny1 and ny0 < y1: return False
                # its own wire: not through the label (the wire it sits on, under it, is fine)
                elif x0 < X1 and bx0 < x1 + 0.3 and y0 < Y1 and by0 < y1 + 0.3 and not (y0 == y1 and (by1 - 0.3 <= y0 <= by1 + 2.0 or by0 - 2.0 <= y0 <= by0 + 0.3 or inline and by0 < y0 < by1)): return False  # noqa: E501
        for ij in at:
            for x, y in cross_at.get(ij, ()):
                if bx0 - 3 < x < bx1 + 3 and by0 - 3 < y < by1 + 3: return False
        return True
    unlabeled = 0
    bare: list[tuple[int, str]] = []
    new: list[Any] = []
    at: dict[int, list[tuple[float, float]]] = defaultdict(list)      # wire index -> centres of its labels so far

    def add(k: int, ts: list[Any], inline: bool = False) -> bool:
        bx0, by0 = min(t["x"] for t in ts), min(t["y"] for t in ts)
        bx1, by1 = max(t["x"] + t["w"] for t in ts), max(t["y"] + t["h"] for t in ts)
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        if bx0 < bounds[0] or by0 < bounds[1] or bx1 > bounds[2] or by1 > bounds[3]: return False
        if any(abs(cx - x) < APART and abs(cy - y) < APART for x, y in at[k]): return False
        if not free(k, bx0, by0, bx1, by1, inline): return False
        at[k].append((cx, cy))
        if inline:
            for t in ts: t["inline"] = True   # type: ignore[typeddict-unknown-key]
        for t in ts:
            new.append(t); b = (t["x"], t["y"], t["x"] + t["w"], t["y"] + t["h"]); put(boxes_at, b, *b)
        return True
    TH, UP = text_h(SIZE), baseline_dy(SIZE) - SIZE / 2       # the box of a text around its line, as symbols.text makes it

    def room(k: int, ws: list[float], xs: list[float], cys: list[float], inline: bool) -> bool:
        """Whether lines of the widths ws have their place at (left edge, centre line): the tests of add, before any text is made."""
        lx, ty = [round(x, 3) for x in xs], [round(y - UP, 3) for y in cys]
        bx0, by0, bx1, by1 = min(lx), min(ty), max(map(add_, lx, ws)), max(ty) + TH
        if bx0 < bounds[0] or by0 < bounds[1] or bx1 > bounds[2] or by1 > bounds[3]: return False
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        for x, y in at[k]:
            if abs(cx - x) < APART and abs(cy - y) < APART: return False
        return free(k, bx0, by0, bx1, by1, inline)
    for k, w in enumerate(wires):
        lab = R.label_text(w)
        words = lab.split(" ", 1)
        if (m := re.match(r"(\d+ wires) (.+)", lab)): words = [m.group(1), m.group(2)]        # a number alone says nothing
        two = [words[0], words[1]] if len(words) == 2 else [lab]
        three = [words[0], *words[1].rsplit(" ", 1)] if len(words) == 2 and " " in words[1] else two
        pts = w["points"]
        length = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(pts, pts[1:]))
        n_lab = 1 if length <= LONG else max(2, round(length / EVERY) + 1)
        targets = [length * i / (n_lab - 1) if n_lab > 1 else 0.0 for i in range(n_lab)]
        runs, vruns, run0 = [], [], 0.0                     # horizontal stretches: (arc start, x0, x1, y, increasing); vertical: (arc start, y0, y1, x, increasing)
        for a, b in zip(pts, pts[1:]):
            if a[1] == b[1] and a[0] != b[0]: runs.append((run0, min(a[0], b[0]), max(a[0], b[0]), a[1], b[0] > a[0]))
            if a[0] == b[0] and a[1] != b[1]: vruns.append((run0, min(a[1], b[1]), max(a[1], b[1]), a[0], b[1] > a[1]))
            run0 += abs(a[0] - b[0]) + abs(a[1] - b[1])
        got = 0
        for ti, t in enumerate(targets):
            done = False
            for lines, below, vert in (([lab], False, False), (two, False, False), ([lab], True, False), (two, True, False), ([lab], False, True), (two, False, True), (three, False, True),  # noqa: E501
                                      (three, False, False), (three, True, False), ([lab], False, None)):
                tw = max(text_w(ln, SIZE) for ln in lines)
                cand: list[tuple[float, str, float, float]] = []
                if vert is not True:
                    for arc0, x0, x1, y, inc in runs:
                        if x1 - x0 < (10 if vert is False else tw + 2): continue
                        need = min(0.5 * tw, x1 - x0)                # the label overlaps its stretch by this much, the rest may overhang the end
                        xx = x0 - tw + need if vert is False else x0 + 1.0
                        while xx <= (x1 - need if vert is False else x1 - tw - 1.0) + 1e-6:
                            mid = (xx + tw / 2 - x0) if inc else (x1 - xx - tw / 2)
                            cand.append((abs(arc0 + mid - t) + (0.0 if x0 <= xx and xx + tw <= x1 else 30.0), "h" if vert is False else "i", xx, y)); xx += 2.5
                else:
                    for arc0, y0, y1, x, inc in vruns:
                        if y1 - y0 < 5: continue
                        yy = y0 + 2.5
                        while yy <= y1 - 2.5 + 1e-6:
                            mid = (yy - y0) if inc else (y1 - yy)
                            for side in ("R", "L"):
                                cand.append((abs(arc0 + mid - t) + 10.0, side, x, yy))
                            yy += 2.5
                ws, nl = [text_w(ln, SIZE) for ln in lines], len(lines)
                for _, kd, ax, ay in sorted(cand, key=lambda c: c[0]):
                    if kd == "i": place = [ax], [ay]
                    elif kd == "h": place = [ax] * nl, [ay - 2.5 - 4.5 * (nl - 1 - r) if not below else ay + 2.5 + 4.5 * r for r in range(nl)]
                    else: place = [ax + 1.8 if kd == "R" else ax - 1.8 - wd for wd in ws], [ay + 4.5 * (r - (nl - 1) / 2) for r in range(nl)]
                    if not room(k, ws, *place, kd == "i"): continue
                    if kd == "i": ts = [S.text(lab, ax, ay, "left", "wire", model=w["model"])]
                    elif kd == "h":
                        ts = [S.text(ln, ax, ay - 2.5 - 4.5 * (len(lines) - 1 - r) if not below else ay + 2.5 + 4.5 * r, "left", "wire", model=w["model"]) for r, ln in enumerate(lines)]  # noqa: E501
                    else:
                        ts = [S.text(ln, ax + 1.8 if kd == "R" else ax - 1.8, ay + 4.5 * (r - (len(lines) - 1) / 2), "left" if kd == "R" else "right", "wire", model=w["model"])  # noqa: E501
                              for r, ln in enumerate(lines)]
                    if add(k, ts, kd == "i"): done = True; break
                if done: break
            got += done
            if not done and ti == 0: break
        if not got: unlabeled += 1; bare.append((k, lab))
    for k, lab in bare:      # last, when every other label has its place
        boxes = [(q["x"], q["y"], q["x"] + q["w"], q["y"] + q["h"]) for q in [*syms, *texts, *new]]
        for x, y, px, py in (q for far in (LEAD, 3 * LEAD) for q in _leaders(wires[k], k, segs, boxes, far)):      # farther only where nothing near is free
            t = S.text(lab, x + (0.8 if x > px else -0.8), y, "left" if x > px else "right", "wire", model=wires[k]["model"])
            t["leader"] = [x, y, px, py]   # type: ignore[typeddict-unknown-key]
            if add(k, [t]): break
    texts += new
    return unlabeled
