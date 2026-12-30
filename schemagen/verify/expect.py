"""What the wire list says, for the verifier: every conductor with its two ends, gauge and colour, the components and their connector names, and the
conductors a drawing of a scope must show. Reads the project only through schemagen.core (model, net, importer); nothing of the drawing engine."""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from ..core.config import load_config
from ..core.context import Ctx
from ..core.load import load
from ..core.wdm import derive
from .roles import HUBS, Role, can_side, roles

Term = tuple[str, str, str]   # component id, connector, pin


@dataclass
class Cond:
    i: int
    id: str
    label: str
    gauge: str
    colour: str
    a: Term
    b: Term
    wid: str = ""                             # the Wire ID printed on it: what the tables of the wiring manual list
    through: str = ""                         # the pass-through it crosses, when that is not open (D128)
    cls: str = ""                             # the function class the model gives it: 14 V, 24 V, 5 V, GND, signal, CAN


PAGES = {"Power distribution": "power", "CAN network": "can", "All wires": "all"}   # the overview's pages by the title of their title block


def on_page(cls: str, page: str) -> bool:
    """A conductor of function class `cls` belongs on the overview page `page`: CAN on `can`, signal on neither of the first two, the rest (voltages, ground) on `power`."""
    return page == "all" or (cls.startswith("CAN") if page == "can" else not cls.startswith("CAN") and cls != "signal")


@dataclass
class Expected:
    conds: list[Cond]
    kind: dict[str, str]                      # component id -> model kind
    conns: dict[str, set[str]]                # component id -> connector names its conductors use
    ctx: Any
    source: dict[str, str] = field(default_factory=dict)   # name, sha256 of the source file(s)
    ground: set[str] = field(default_factory=set)                # component ids of ground buses
    display: dict[str, str] = field(default_factory=dict)         # component id -> the name a drawing is known by (the Name column, else the id)
    names: list[tuple[str, str]] = field(default_factory=list)   # (lower-case printed form, component id), longest first: id, display name, both, raw device string
    chapters: dict[str, set[str]] = field(default_factory=dict)  # sub-system -> the raw device strings its chapter of the wiring manual draws in full
    roles: dict[str, dict[tuple[str, str], Role]] = field(default_factory=dict)   # switch or relay id -> what its terminals are

    @cached_property
    def leads(self) -> dict[str, tuple[str | None, str]]: return {}

    @cached_property
    def labels(self) -> set[str]: return {c.label for c in self.conds}

    def lead(self, text: str) -> tuple[str | None, str]:
        """The component a text starts with (its id or display name, longest match; a leading `ground bus`, `bus` or `splice` is skipped) and the rest of the text."""
        raw = " ".join(text.split())
        for t in (raw, re.sub(r"^(ground bus|bus|splice)\s+", "", raw, flags=re.I)):   # `bus strip` can be a name; `bus BB1` is how the table says a bus
            r = self._lead(t)
            if r[0]: return r
        return self._lead(raw)

    def _lead(self, t: str) -> tuple[str | None, str]:
        """_lead_of, remembered: the same few thousand texts are asked for on every sheet."""
        r = self.leads.get(t)
        if r is None: r = self.leads[t] = self._lead_of(t)
        return r

    def _lead_of(self, t: str) -> tuple[str | None, str]:
        low = t.lower()
        for k, cid in self.names:
            if low == k: return cid, ""
            if low.startswith(k) and not low[len(k)].isalnum() and not (low[len(k)] == "-" and low[len(k) + 1:len(k) + 2].isalnum()): return cid, t[len(k):].strip(" ,")
        cut = low[:-2].rstrip() if low.endswith("..") else low   # a name cut short (`..`) or given without its bracket: the one component whose name starts so
        hit = {cid for k, cid in self.names if (len(cut) >= 12 or low.endswith("..")) and len(cut) >= 6 and k.startswith(cut)}
        return (hit.pop(), "") if len(hit) == 1 else (None, t)

    def _between(self, ids: list[str]) -> set[int] | None:
        """A drawing of several parts: the runs between any two of them (through splices and harness pins), then every wire at a point such a run touches."""
        ctx, net, conds = self.ctx, self.ctx.net, self.ctx.m.conductors
        if not all(i in ctx.comp_by_id for i in ids): return None
        picked = [ctx.comp_by_id[i].raw for i in ids]
        on: set[int] = set()
        for p in picked:
            todo = [[(i, e)] for i, e in net.by_dev[p]]         # paths of (conductor, the end it is entered by)
            while todo:
                path = todo.pop()
                j, k = path[-1]
                dev, used = conds[j].end(3 - k).device, {c for c, _ in path}
                more = [(c, e) for c, e in net.at[net.node(j, 3 - k)] if c not in used] if net.role(dev) in ("splice", "harness") else []
                todo += [[*path, q] for q in more]
                if any(conds[c].end(3 - e).device in picked and conds[c].end(3 - e).device != p for c, e in path) and not more: on |= used
        at = {net.node(i, e) for i in on for e in (1, 2)}
        for i in on:           # a breaker or fuse at the end of a wire is drawn with both sides (D126)
            for e in (1, 2):
                if net.role(d := conds[i].end(e).device) == "breaker": at |= {net.node(j, k) for j, k in net.by_dev[d]}
        return {i for i in range(len(conds)) if net.node(i, 1) in at or net.node(i, 2) in at}

    def scope(self, text: str) -> set[int] | None:
        """Indices of the conductors a drawing of `text` must show (a wire or an off-sheet flag); None for a scope kind the verifier does not know."""
        kind, _, rest = text.partition(":")
        if kind == "overview" and rest in ("power", "can", "all"): return {c.i for c in self.conds if on_page(c.cls, rest)}
        if kind == "subsystem": return self._chapter(rest)
        ids = [x for x in rest.replace("+", ",").split(",") if x]
        ctx, net, conds = self.ctx, self.ctx.net, self.ctx.m.conductors
        if text == "system": comps = list(ctx.m.components)
        elif kind == "selection" and len(ids) > 1: return self._between(ids)
        elif kind in ("component", "harness", "selection"):
            if not ids or not all(i in ctx.comp_by_id for i in ids): return None
            comps = [ctx.comp_by_id[i] for i in ids]
        else: return None
        start = {net.node(i, e) for c in comps for i, e in net.by_dev[c.raw]}
        nodes, todo, walked = set(start), deque(start), set(start)
        while todo:   # a run goes through splices and harness pins until it lands on anything else
            n = todo.popleft()
            for j, k in net.at[n]:
                far = net.node(j, 3 - k)
                if far not in nodes:
                    nodes.add(far)
                    if net.role(conds[j].end(3 - k).device) in ("splice", "harness"): todo.append(far); walked.add(far)
        for n in walked:   # a breaker or fuse a drawn wire reaches is drawn with both sides (D126)
            for j, k in net.at[n]:
                d = conds[j].end(3 - k).device
                if net.role(d) == "breaker": nodes.update(net.node(i, e) for i, e in net.by_dev[d])
        return {i for i in range(len(conds)) if net.node(i, 1) in nodes or net.node(i, 2) in nodes}

    def _chapter(self, key: str) -> set[int] | None:
        """The conductors of a chapter of the wiring manual (docs/subsystems.md, D108, D126): every one its sub-system owns, and every one on a terminal of its
        parts, on the runs from there through splices and harness pins, or on another terminal of a breaker, switch or relay those reach (a bare terminal would read as not wired). On a part that is there because it is in
        the sub-system's power distribution, a conductor of another sub-system is shown, its run is not followed."""
        if key not in self.chapters: return None
        ctx, net, conds = self.ctx, self.ctx.net, self.ctx.m.conductors
        drawn, nodes = self._runs(key)
        for j in drawn:
            for e in (1, 2):
                d = conds[j].end(e).device
                if net.role(d) == "breaker" or d in ctx.comp and ctx.comp[d].kind in ("switch", "relay"): nodes.update(net.node(k, f) for k, f in net.by_dev[d])
        return {i for i, c in enumerate(conds) if net.node(i, 1) in nodes or net.node(i, 2) in nodes}

    def wired(self, key: str) -> set[int]:
        """The conductors a sub-system's wire tables must hold: every one it owns, and every one on its parts and on the runs from there."""
        return self._runs(key)[0]

    def _runs(self, key: str) -> tuple[set[int], set[Any]]:
        ctx, net, conds = self.ctx, self.ctx.net, self.ctx.m.conductors
        nodes: set[Any] = set()
        drawn: set[int] = set()
        for raw in self.chapters[key]:
            fed = key in ctx.comp[raw].power
            for i, e in net.by_dev[raw]:
                nodes.add(net.node(i, e))
                if fed and conds[i].owner != key: continue
                todo, seen = [(i, 3 - e)], {i}
                while todo:
                    j, k = todo.pop()
                    drawn.add(j); nodes.add(net.node(j, k))
                    if net.role(conds[j].end(k).device) not in ("splice", "harness"): continue
                    for j2, k2 in net.at[net.node(j, k)]:
                        if j2 not in seen: seen.add(j2); todo.append((j2, 3 - k2))
        for i, c in enumerate(conds):
            if c.owner == key: drawn.add(i); nodes |= {net.node(i, 1), net.node(i, 2)}
        return drawn, nodes

    def reach(self, c: Cond, end: int) -> set[str]:
        """Component ids on the run that leaves end 1 or 2 of a conductor: the end itself, then through splices and harness pins until devices."""
        net, conds = self.ctx.net, self.ctx.m.conductors
        seen: set[Any] = set()
        out: set[str] = set()
        todo = deque([(c.i, end)])
        while todo:
            i, e = todo.popleft()
            t = conds[i].end(e)
            out.add(self.ctx.comp[t.device].id if t.device in self.ctx.comp else t.device)
            if net.role(t.device) in ("splice", "harness") and (i, e) not in seen:
                seen.add((i, e))
                for j, k in net.at[net.node(i, e)]:
                    if (j, k) != (i, e): todo.append((j, 3 - k))
        return out


def _chapters(m: Any, by_dev: Any) -> dict[str, set[str]]:
    """The chapters of the wiring manual and the parts each draws in full: a part's own sub-system, the ones whose power distribution it is in, for a hub of
    neither the one that owns most of its wires (D130), and `unassigned` for equipment without one. No sub-system in the project at all (a sheet without a
    component list): a part is in the sub-system most of its wires carry."""
    out: dict[str, set[str]] = defaultdict(set)
    cs = [c for c in m.components if c.raw in by_dev and c.kind not in ("splice", "harness")]
    for c in cs:
        own = [m.conductors[i] for i, _ in by_dev[c.raw]]
        if not any(x.key for x in m.components):
            n = Counter(x.subsystem for x in own if x.subsystem)
            if n: out[min(n, key=lambda k: (-n[k], k))].add(c.raw)
            continue
        keys = {c.key, *c.power} - {""}
        n = Counter(x.owner for x in own if x.owner)
        if not keys and c.kind in HUBS and n: keys = {min(n, key=lambda k: (-n[k], k))}
        if not c.key and c.kind not in (*HUBS, "bus"): keys.add("unassigned")
        for k in keys: out[k].add(c.raw)
    return dict(out)


def gauge(g: str) -> str:
    """A gauge as a drawing prints it, without the unit word."""
    return re.sub(r"\s*awg\s*", "", str(g or ""), flags=re.I).strip()


def source_digest_of(path: Path) -> dict[str, str]:
    """Name and sha256 of a given source file."""
    return dict(name=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def source_digest(cfg: Any) -> dict[str, str]:
    """Name and sha256 of the file the wire list comes from (the spreadsheet), else of the wirelist folder's files together."""
    src = getattr(cfg, "source", None) or {}
    if src.get("path"):
        f = Path(cfg.root) / src["path"]
        return dict(name=f.name, sha256=hashlib.sha256(f.read_bytes()).hexdigest())
    h = hashlib.sha256()
    files = sorted(p for p in Path(cfg.wirelist).rglob("*") if p.is_file() and p.suffix in (".py", ".json", ".yml", ".csv", ".xlsx"))
    for p in files: h.update(p.name.encode()); h.update(p.read_bytes())
    return dict(name=Path(cfg.wirelist).name, sha256=h.hexdigest())


def read(project: str | Path) -> Expected:
    """Loads the project (as `schemagen check` does) and lists its conductors."""
    cfg = load_config(project)
    L = load(cfg)
    ctx = Ctx(L.model, cfg)
    cid = lambda t: (ctx.comp[t.device].id if t.device in ctx.comp else t.device, t.connector, t.pin)  # noqa: E731
    thru = derive(ctx).through
    pair = lambda c: f"CAN_{can_side(c)}" if can_side(c) and (c.can or c.kind == "signal") else ""  # noqa: E731
    paint = lambda c: c.colour or (cfg.colours.get(pair(c), "") if pair(c) else c.colour_code)  # noqa: E731  # the sheet's colour, else its class's; a CAN side as the row names it
    conds = [Cond(i, c.id, c.label, gauge(c.gauge), paint(c), cid(c.from_), cid(c.to), c.wire_id, thru.get(i, ""), pair(c) or c.can or c.kind) for i, c in enumerate(L.model.conductors)]
    conns: dict[str, set[str]] = {}
    for c in conds:
        for t in (c.a, c.b): conns.setdefault(t[0], set()).add(t[1])
    names: dict[str, str] = {}
    for m in L.model.components:
        for k in (m.id, m.name, f"{m.id} {m.name}", m.raw): names.setdefault(" ".join(k.lower().split()), m.id)
    bare = defaultdict(set)
    for m in L.model.components: bare[" ".join(re.sub(r"\s*\([^)]*\)", "", m.name).lower().split())].add(m.id)
    for k, ids in bare.items():      # a name without its bracket names a part only when one part has it
        if len(ids) == 1: names.setdefault(k, min(ids))
    names.pop("", None)
    gnd = {c.id for c in L.model.components if any(b.raw == c.raw and b.function_class == "GND" for b in L.model.buses)}
    return Expected(conds, {c.id: c.kind for c in L.model.components}, conns, ctx, source_digest(cfg), gnd,
                    {c.id: c.name or c.id for c in L.model.components}, sorted(names.items(), key=lambda kv: -len(kv[0])),
                    _chapters(L.model, ctx.net.by_dev), {c.id: roles(ctx, c) for c in L.model.components if c.kind in ("switch", "relay")})
