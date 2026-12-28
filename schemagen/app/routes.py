"""The wiring routes between two parts (docs/api.md, Routes; D142): the chains of parts that join them, followed terminal by terminal.

A route goes on through a part only where the part joins the two terminals: a breaker or fuse from one side to the other, a switch or relay
through a contact (core/contacts.py), never from a coil to a contact. Ground is no route: it joins everything. What the search leaves
out is said in the answer: more routes than it lists, routes through other equipment, a shared ground, a relay's coil in the way."""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any, NamedTuple

from ..core.model import Terminal

MOST = 8          # routes listed, shortest first
STEPS = 20_000    # chains looked at before the search gives up (and says there may be more)
PASS = {"breaker", "fuse", "switch", "relay", "bus", "battery", "dcdc"}   # a route runs through these; through other equipment only when it must


class Run(NamedTuple):
    """The wires from a terminal of one part to a terminal of the next, through splices and connector pins."""
    out: Terminal
    into: Terminal
    segs: tuple[tuple[int, int], ...]


class Search:
    """The runs between the parts of a project, and what joins the terminals of each part."""

    def __init__(self, st: Any, a: str, b: str):
        self.ctx, self.net, self.c = st.ctx, st.ctx.net, st.m.conductors
        self.a, self.b = a, b                                          # raw names
        self.kind = {c.raw: st.ctx.net.kind.get(c.raw, "device") for c in st.m.components}
        self._runs: dict[str, dict[str, list[Run]]] = {}

    def runs(self, raw: str) -> dict[str, list[Run]]:
        """Part -> the runs to it from `raw`. A connector is passed pin by pin, unless it is one of the two parts asked for."""
        if raw not in self._runs:
            out: dict[str, list[Run]] = defaultdict(list)
            for i, e in self.net.by_dev.get(raw, []):
                for r in self.net.runs(i, e):
                    n = next((k for k, (j, f) in enumerate(r) if self.c[j].end(3 - f).device in (self.a, self.b)), len(r) - 1)
                    j, f = r[n]
                    into, run = self.c[j].end(3 - f), Run(self.c[i].end(e), self.c[j].end(3 - f), tuple(r[:n + 1]))
                    if into.device != raw and self.kind.get(into.device) not in ("splice", "harness" if into.device not in (self.a, self.b) else "") \
                            and run not in out[into.device]: out[into.device].append(run)
            self._runs[raw] = dict(out)
        return self._runs[raw]

    def is_ground(self, r: Run) -> bool: return all(self.c[i].kind == "GND" for i, _ in r.segs)

    def joined(self, t: Terminal, u: Terminal, coils: bool = False) -> bool | None:
        """Whether part `t.device` joins its terminals t and u; None: the sheet does not say. `coils`: as if a coil were joined to its contacts."""
        if self.net.node_of(t) == self.net.node_of(u): return True
        k = self.kind.get(t.device, "device")
        if k in ("breaker", "fuse"): return t.connector != u.connector or t.pin != u.pin
        if k == "battery": return False                                # + and - are not one line
        if k not in ("switch", "relay"): return True
        if self.ctx.is_coil(t) or self.ctx.is_coil(u): return coils
        if any(self.net.node_of(p) == self.net.node_of(u) for p in self.ctx.contact_peers(t)): return True
        unknown = self.ctx.contacts(self.ctx.comp[t.device]).unknown
        return None if any((f"{x.connector}.{x.pin}" if x.pin else x.connector) in unknown for x in (t, u)) else False

    def hops(self, raw: str, into: list[Terminal] | None, equipment: bool, coils: bool, ground: bool) -> dict[str, list[Run]]:
        """The runs that go on from `raw` when a route arrives at its terminals `into` (None: the route starts here)."""
        if into is not None and raw != self.a:
            if self.kind.get(raw) not in PASS and not equipment and not (ground and self.kind.get(raw) == "ground"): return {}
            if self.kind.get(raw) == "ground" and not ground: return {}
        out: dict[str, list[Run]] = {}
        for far, rs in self.runs(raw).items():
            direct = {raw, far} == {self.a, self.b}                    # one wire between the two is an answer, also a ground wire
            ok = [r for r in rs if (ground or direct or not self.is_ground(r)) and (into is None or any(self.joined(t, r.out, coils) is not False for t in into))]
            if ok: out[far] = ok
        return out

    def find(self, equipment: bool, coils: bool = False, ground: bool = False, most: int = MOST) -> tuple[list[list[list[Run]]], bool]:
        """Routes from a to b, shortest first, as the runs of each hop; and whether there may be more."""
        near, todo = {self.b: 0}, deque([self.b])                      # steps to b, terminals aside: what cannot reach b is not tried
        while todo:
            x = todo.popleft()
            for y in self.runs(x):
                if y not in near: near[y] = near[x] + 1; todo.append(y)
        if self.a not in near: return [], False
        found: list[list[list[Run]]] = []
        level: list[tuple[tuple[str, ...], list[list[Run]]]] = [((self.a,), [])]
        steps = 0
        while level:
            nxt = []
            for path, hops in level:
                into = [r.into for r in hops[-1]] if hops else None
                for far, rs in sorted(self.hops(path[-1], into, equipment, coils, ground).items()):
                    if far in path or far not in near: continue
                    steps += 1
                    if steps > STEPS: return found, True
                    if far == self.b:
                        if len(found) == most: return found, True
                        found.append(self.pruned([*hops, rs], coils))
                    else: nxt.append(((*path, far), [*hops, rs]))
            level = nxt
        return found, False

    def pruned(self, hops: list[list[Run]], coils: bool) -> list[list[Run]]:
        """Only the runs that lead on to the end: the other pole of a switch on the way is not part of the route."""
        out = [hops[-1]]
        for rs in reversed(hops[:-1]): out.insert(0, [r for r in rs if any(self.joined(r.into, n.out, coils) is not False for n in out[0])])
        return out


def routes(st: Any, a: str, b: str) -> dict[str, Any] | None:
    """The answer to "what wiring is between a and b" (component ids)."""
    ca, cb = st.ctx.comp_by_id.get(a), st.ctx.comp_by_id.get(b)
    if ca is None or cb is None or a == b: return None
    s = Search(st, ca.raw, cb.raw)
    found, more = s.find(False)
    other = bool(s.find(True, most=len(found) + 1)[0][len(found):]) if found else False
    through = not found
    if not found: found, more = s.find(True)
    coils = [] if found else sorted({st.cid(r.into.device) for hops in s.find(True, coils=True, most=1)[0] for h, n in zip(hops, hops[1:])
                                    for r in h if any(s.joined(r.into, x.out) is False for x in n)})
    ground = not found and not coils and bool(s.find(True, ground=True, most=1)[0])
    return dict(a=a, b=b, routes=[_route(st, s, h) for h in found], more=more, other=other, equipment=bool(found) and through, coils=coils, ground=ground)


def _pin(t: Terminal) -> str: return " ".join(x for x in (t.connector, t.pin) if x)


def _route(st: Any, s: Search, hops: list[list[Run]]) -> dict[str, Any]:
    """One route: its parts, and per hop every wire with what stands at each of its ends, in the direction of the route."""
    out, unsure = [], []
    for k, rs in enumerate(hops):
        x, y = rs[0].out.device, rs[0].into.device
        wires: dict[int, dict[str, str]] = {}
        via: list[str] = []
        for r in rs:
            for i, e in r.segs:
                t, u = s.c[i].end(e), s.c[i].end(3 - e)
                wires.setdefault(i, {"id": s.c[i].id, "from": _at(st, t, x), "to": _at(st, u, y)})
                for q in (t, u):
                    if q.device not in (x, y) and s.kind.get(q.device) == "harness" and st.cid(q.device) not in via: via.append(st.cid(q.device))
        out.append(dict(a=st.cid(x), b=st.cid(y), wires=list(wires.values()), via=via))
        if k + 1 < len(hops) and not any(s.joined(r.into, n.out) for r in rs for n in hops[k + 1]): unsure.append(st.cid(y))
    return dict(parts=[out[0]["a"], *(h["b"] for h in out)], hops=out, unsure=unsure)


def _at(st: Any, t: Terminal, end: str) -> str:
    """A terminal in a hop: the pin alone on the parts of the hop itself, with the ID on a splice or connector in between."""
    return _pin(t) if t.device == end else f"{st.cid(t.device)} {_pin(t)}".strip()
