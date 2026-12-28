"""The wiring routes between two parts (docs/api.md, Routes; D142): the chains of parts that join them, followed terminal by terminal.

A route goes on through a part only where the part joins the two terminals: a breaker or fuse from one side to the other, a switch or relay
through a contact (core/contacts.py), never from a coil to a contact or from NO to NC. No route uses a terminal, splice or connector pin twice.
Ground is no route: it joins everything. What the search leaves out is said in the answer: more routes than it lists, routes through other
equipment, a shared ground, a relay's coil in the way."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, NamedTuple

from ..core.model import Terminal
from ..core.net import NodeKey
from .workspace import kind_of

MOST = 8          # routes listed, shortest first
STEPS = 20_000    # chains looked at before the search gives up (and says there may be more)
PASS = {"breaker", "fuse", "switch", "relay", "bus", "battery", "dcdc"}   # a route runs through these; through other equipment only when it must
POLES = {"breaker", "switch", "relay"}   # a route may come back to these, by another pole


class Leg(NamedTuple):
    """The wires from one terminal of a part to one terminal of the next, through splices and connector pins; wires side by side are one leg."""
    out: Terminal
    into: Terminal
    runs: tuple[tuple[tuple[int, int], ...], ...]
    nodes: frozenset[NodeKey]      # what they pass on the way, both ends left out


class Way(NamedTuple):
    """One way along a chain of parts: its legs, the nodes it has used, and the parts it crosses on terminals the sheet does not explain."""
    legs: tuple[Leg, ...]
    used: frozenset[NodeKey]
    unsure: frozenset[str]


Found = tuple[tuple[str, ...], list[Way]]


class Search:
    """The legs between the parts of a project, and what joins the terminals of each part."""

    def __init__(self, st: Any, a: str, b: str):
        self.ctx, self.net, self.c = st.ctx, st.ctx.net, st.m.conductors
        self.a, self.b = a, b                                          # raw names
        self.kind = {c.raw: kind_of(st, c) for c in st.m.components}  # as the screen shows it: also batteries known by name
        self._legs: dict[str, dict[str, list[Leg]]] = {}

    def legs(self, raw: str) -> dict[str, list[Leg]]:
        """Part -> the legs to it from `raw`. A connector is passed pin by pin, unless it is one of the two parts asked for."""
        if raw not in self._legs:
            ends = (self.a, self.b)
            by: dict[str, dict[tuple[NodeKey, NodeKey], tuple[Terminal, Terminal, list[Any], set[NodeKey]]]] = defaultdict(dict)
            for i, e in self.net.by_dev.get(raw, []):
                for r in self.net.runs(i, e):
                    n = next((k for k, (j, f) in enumerate(r) if self.c[j].end(3 - f).device in ends), len(r) - 1)
                    run, out, into = tuple(r[:n + 1]), self.c[i].end(e), self.c[r[n][0]].end(3 - r[n][1])
                    if into.device == raw or (self.kind.get(into.device) in ("splice", "harness") and into.device not in ends): continue
                    _, _, runs, nodes = by[into.device].setdefault((self.net.node_of(out), self.net.node_of(into)), (out, into, [], set()))
                    if run not in runs: runs.append(run)
                    nodes.update(self.net.node(j, 3 - f) for j, f in run[:-1])
            self._legs[raw] = {far: [Leg(o, t, tuple(rs), frozenset(ns)) for o, t, rs, ns in d.values()] for far, d in by.items()}
        return self._legs[raw]

    def is_ground(self, leg: Leg) -> bool: return all(self.c[i].kind == "GND" for r in leg.runs for i, _ in r)

    def joined(self, t: Terminal, u: Terminal) -> bool | None:
        """Whether part `t.device` joins its terminals t and u; None: the sheet does not say."""
        if self.net.node_of(t) == self.net.node_of(u): return True
        k = self.kind.get(t.device, "device")
        if k == "battery": return False                                # + and - are not one line
        if k in ("breaker", "fuse", "dcdc"):
            types = {self.ctx.pin_type(t), self.ctx.pin_type(u)}
            if types == {"power_in", "power_out"}: return True
            if k != "dcdc" and len({self.net.node(i, e) for i, e in self.net.by_dev[t.device]}) == 2: return True
            return None if None in types else False
        if k not in ("switch", "relay"): return True                   # a bus; other equipment, which the answer names as such
        if self.ctx.is_coil(t) or self.ctx.is_coil(u): return False
        me = {_key(t), _key(u)}
        cs = self.ctx.contacts(self.ctx.comp[t.device])
        if any(me in ({c.a, c.b}, {c.com, c.no}, {c.com, c.nc}) for c in cs.contacts): return True   # NO and NC are never joined
        return None if me & set(cs.unknown) else False

    def over_coil(self, t: Terminal, u: Terminal) -> bool:
        return self.kind.get(t.device) == "relay" and self.joined(t, u) is False and self.ctx.is_coil(t) != self.ctx.is_coil(u)

    def onward(self, raw: str, way: Way | None, equipment: bool, coils: bool, ground: bool) -> dict[str, list[Way]]:
        """Part -> the ways that go on to it from `raw` (`way` None: the route starts here). No way uses a node twice."""
        k = self.kind.get(raw)
        if way and (k == "ground" and not ground or k != "ground" and k not in PASS and not equipment): return {}
        out: dict[str, list[Way]] = {}
        for far, legs in self.legs(raw).items():
            direct = {raw, far} == {self.a, self.b}                    # one wire between the two is an answer, also a ground wire
            for leg in legs:
                if not (ground or direct) and self.is_ground(leg): continue
                start, end = self.net.node_of(leg.out), self.net.node_of(leg.into)
                used, unsure = way.used if way else frozenset(), way.unsure if way else frozenset()
                if way:
                    at = way.legs[-1].into
                    ok = self.joined(at, leg.out) if not (coils and self.over_coil(at, leg.out)) else True
                    if ok is False or (start in used and start != self.net.node_of(at)): continue
                    if ok is None: unsure |= {raw}
                if end in used or leg.nodes & used: continue
                out.setdefault(far, []).append(Way((*(way.legs if way else ()), leg), used | leg.nodes | {start, end}, unsure))
        return out

    def find(self, equipment: bool, coils: bool = False, ground: bool = False, most: int = MOST, through: bool = False) -> tuple[list[Found], bool]:
        """Routes from a to b, shortest first, and whether there may be more; `through`: only those that run through other equipment."""
        near, todo = {self.b}, deque([self.b])                         # what cannot reach b, terminals aside, is not tried
        while todo:
            for y in self.legs(todo.popleft()):
                if y not in near: near.add(y); todo.append(y)
        if self.a not in near: return [], False
        found: list[Found] = []
        level: list[tuple[tuple[str, ...], list[Way | None]]] = [((self.a,), [None])]
        steps = 0
        while level:
            nxt: list[tuple[tuple[str, ...], list[Way | None]]] = []
            for path, ways in level:
                on: dict[str, list[Way | None]] = defaultdict(list)
                for w in ways:
                    for far, more in self.onward(path[-1], w, equipment, coils, ground).items():
                        if far not in near or (far in path and (far == self.a or self.kind.get(far) not in POLES)): continue
                        on[far] += more
                        steps += len(more)
                        if steps > STEPS: return found, True
                for far, ws in sorted(on.items()):
                    if far != self.b: nxt.append(((*path, far), ws)); continue
                    if through and all(self.kind.get(x) in PASS for x in path[1:]): continue
                    if len(found) == most: return found, True
                    done = [w for w in ws if w]
                    sure = [w for w in done if not w.unsure]
                    found.append(((*path, far), sure or done))
            level = nxt
        return found, False


def routes(st: Any, a: str, b: str) -> dict[str, Any] | None:
    """The answer to "what wiring is between a and b" (component ids)."""
    ca, cb = st.ctx.comp_by_id.get(a), st.ctx.comp_by_id.get(b)
    if ca is None or cb is None or a == b: return None
    s = Search(st, ca.raw, cb.raw)
    found, more = s.find(False)
    other = bool(found) and any(s.find(True, most=1, through=True))    # one is there, or the search gave up before it could tell
    equipment = False
    if not found:
        found, cut = s.find(True)
        more, equipment = more or cut, bool(found)
    coils: set[str] = set()
    ground = False
    if not found:
        over, _ = s.find(True, coils=True, most=1)
        coils = {st.cid(x.into.device) for _, ways in over for w in ways for x, y in zip(w.legs, w.legs[1:]) if s.over_coil(x.into, y.out)}
        ground = not coils and bool(s.find(True, ground=True, most=1)[0])
    return dict(a=a, b=b, routes=[_route(st, s, *f) for f in found], more=more, other=other, equipment=equipment, coils=sorted(coils), ground=ground)


def _key(t: Terminal) -> str: return f"{t.connector}.{t.pin}" if t.pin else t.connector


def _route(st: Any, s: Search, path: tuple[str, ...], ways: list[Way]) -> dict[str, Any]:
    """One route: its parts, and per hop every wire with what stands at each of its ends, in the direction of the route."""
    out = []
    for k, (x, y) in enumerate(zip(path, path[1:])):
        wires: dict[int, dict[str, str]] = {}
        via: list[str] = []
        for i, e in (seg for w in ways for r in w.legs[k].runs for seg in r):
            t, u = s.c[i].end(e), s.c[i].end(3 - e)
            wires.setdefault(i, {"id": s.c[i].id, "from": _at(st, t, x), "to": _at(st, u, y)})
            for q in (t, u):
                if q.device not in (x, y) and s.kind.get(q.device) == "harness" and st.cid(q.device) not in via: via.append(st.cid(q.device))
        out.append(dict(a=st.cid(x), b=st.cid(y), wires=list(wires.values()), via=via))
    return dict(parts=[st.cid(x) for x in path], hops=out, unsure=sorted({st.cid(x) for w in ways for x in w.unsure}))


def _pin(t: Terminal) -> str: return " ".join(x for x in (t.connector, t.pin) if x)


def _at(st: Any, t: Terminal, end: str) -> str:
    """A terminal in a hop: the pin alone on the parts of the hop itself, with the ID on a splice or connector in between."""
    return _pin(t) if t.device == end else f"{st.cid(t.device)} {_pin(t)}".strip()
