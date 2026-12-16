"""The app's Simulate pre-flight and its account of unpowered parts (1.3e, docs/api.md Simulate).

Before a run: which sources the simulation may use. A battery with part data (a voltage) or a source added in the app is usable;
a battery the sheet only names is offered to the user ("Use the batteries in the sheet", its voltage then assumed); a DC/DC
converter is usable only when a usable source powers its input, so one whose input is not in the wire sheet (a converter fed
from outside the low-voltage system) is never a source on its own. After a run: why each unpowered part has no supply, as
groups: the switches or relays left open on its way to a source, the source left out that would feed it, or the bus no source
reaches.
"""
from __future__ import annotations

import dataclasses
import re
from collections import defaultdict, deque
from typing import Any

from ..core import tables
from ..core.context import Ctx, infer_spec
from ..core.model import Component, Model
from ..core.net import NodeKey
from .api import OpPoint, run
from .build import SimModel, nominal_v

POWER = re.compile(r"\d\s*V\b|HV", re.I)   # a supply function class: "14 V", "400 V", "HV"


def _name(c: Component) -> str:
    return c.name or c.id


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _wire_volts(ctx: Ctx, c: Component) -> list[float]:
    return [v for i, _ in ctx.net.by_dev[c.raw] if ctx.m.conductors[i].kind != "GND" and (v := nominal_v(ctx.m.conductors[i].bus)) is not None]


def _inputs(ctx: Ctx, c: Component, spec: dict[str, Any]) -> list[NodeKey]:
    """A DC/DC converter's input nodes: its power_in pins (part data), else its power wires at another voltage than its output."""
    net, conds = ctx.net, ctx.m.conductors
    p = ctx.part_of(c.raw)
    if p and p.source:
        return [net.node(i, e) for i, e in net.by_dev[c.raw] if ctx.pin_type(conds[i].end(e)) == "power_in"]
    out = spec.get("v_out") or max(_wire_volts(ctx, c), default=None)
    return [net.node(i, e) for i, e in net.by_dev[c.raw] if conds[i].kind != "GND" and POWER.search(f"{conds[i].kind} {conds[i].bus}")
            and nominal_v(conds[i].bus) != out]


def plan(m: Model, cfg: Any, ctx: Ctx, app: list[dict[str, Any]], measured: dict[str, float] | None = None, batteries: bool = False) -> dict[str, Any]:
    """{use, usable, sheet, blocked, reason, suggest}: the components the simulation may use as sources (`use`), each usable source
    {id, name, volts, assumed}, the batteries the sheet only names {id, name, volts}, the sources left out {id, name, reason}, the sentence
    that says why nothing is usable (empty when something is), and the parts a source could be attached to (the sheet's batteries, the buses)."""
    scfg = dataclasses.replace(cfg, sim={**(cfg.sim or {}), "infer": True})
    d = tables.table("sim", scfg)
    usable: list[dict[str, Any]] = []
    sheet: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    dcdc: list[tuple[Component, dict[str, Any]]] = []
    for c in m.components:
        if not ctx.net.by_dev.get(c.raw) or not ctx.is_source(c): continue
        p, spec = ctx.part_of(c.raw), infer_spec(c, d) or {}
        kind = p.kind if p and p.source and p.kind in ("battery", "dcdc") else spec.get("kind") or ("dcdc" if c.kind == "dcdc" else "battery")
        if kind == "dcdc": dcdc.append((c, spec)); continue
        if p and p.source and p.source.v_oc is not None:
            usable.append(dict(id=c.id, name=_name(c), volts=p.source.v_oc, assumed=False)); continue
        v = spec.get("v_oc") or nominal_v(c.name) or max(_wire_volts(ctx, c), default=None)
        if v is None: blocked.append(dict(id=c.id, name=_name(c), reason="the sheet gives no voltage for it")); continue
        sheet.append(dict(id=c.id, name=_name(c), volts=float(v)))
        if batteries: usable.append(dict(id=c.id, name=_name(c), volts=float(v), assumed=True))
    todo = []
    for c, spec in dcdc:
        ins = _inputs(ctx, c, spec)
        if ins: todo.append((c, spec, ins))
        else: blocked.append(dict(id=c.id, name=_name(c), reason="its input is not in your wire sheet", input=False))
    while todo and (usable or app):   # a converter whose input a usable source powers is usable too (and may power the next one)
        op, sm = run(m, scfg, {"scenario": "preflight", "sources": app, "use": [u["id"] for u in usable]}, measured, ctx)
        fed = [x for x in todo if any(op.nodes.get(sm.circuit._n(sm.name(k)), 0.0) > 1.0 for k in x[2])]
        if not fed: break
        for c, spec, _ in fed:
            p = ctx.part_of(c.raw)
            v = p.source.v_out if p and p.source and p.source.v_out else spec.get("v_out") or max(_wire_volts(ctx, c), default=0.0)
            usable.append(dict(id=c.id, name=_name(c), volts=v, assumed=any(u["assumed"] for u in usable)))
        todo = [x for x in todo if x not in fed]
    for c, _, _ in todo: blocked.append(dict(id=c.id, name=_name(c), reason="nothing powers its input", input=True))
    return dict(use=[u["id"] for u in usable], usable=usable, sheet=sheet, blocked=blocked, reason="" if usable or app else why(sheet, blocked),
                suggest=[s["id"] for s in sheet] + [b.id for b in m.buses if b.function_class != "GND"])


def why(sheet: list[dict[str, Any]], blocked: list[dict[str, Any]]) -> str:
    """One plain sentence: why no source can be used."""
    out = []
    for flag, what in ((False, "need{s} {its} input power, which is not in your wire sheet"), (True, "need{s} {its} input powered, and nothing usable powers it")):
        dc = [b["name"] for b in blocked if b.get("input") is flag]
        if dc: out.append(f"{_and(dc)} " + what.format(s="s" if len(dc) == 1 else "", its="its" if len(dc) == 1 else "their"))
    if sheet:
        n = [s["name"] for s in sheet]
        out.append(f"{_and(n)} {'has' if len(n) == 1 else 'have'} no part data, so {'its' if len(n) == 1 else 'their'} voltage would only be assumed from the sheet")
    out += [f"{b['name']}: {b['reason']}" for b in blocked if "input" not in b]
    s = "; ".join(out) if out else "no battery, DC/DC converter or other source is named in your wire sheet"
    return s[0].upper() + s[1:] + "."


# ---------------------------------------------------------------- after the run: why parts are unpowered
def account(sm: SimModel, op: OpPoint, pl: dict[str, Any], cname: Any) -> tuple[dict[str, dict[str, str]], list[dict[str, Any]], list[str]]:
    """(items, groups, bus notes) for the parts no source reaches: each part's reason; one group per cause (status "off") with a
    title such as "14 parts unpowered: the AVIONICS switch is open"; a note per bus left unpowered by a source the pre-flight left out."""
    c, ctx = sm.circuit, sm.ctx
    n_ = c._n
    adj: dict[str, list[tuple[str, str]]] = defaultdict(list)   # node -> (node, the switch or relay that must close, "" for none)

    def link(a: str, b: str, by: str) -> None:
        a, b = n_(a), n_(b); adj[a].append((b, by)); adj[b].append((a, by))
    for x in c.res:
        if x.kind in ("fault", "coil"): continue
        if x.name not in c.off: link(x.a, x.b, "")
        elif x.kind == "switch" and x.ref.startswith("component:"): link(x.a, x.b, x.ref.partition(":")[2])
    for cid, ns in sm.open_parts.items():
        for a, b in zip(ns, ns[1:]): link(a, b, cid)
    via = _reach([n_(s.p) for s in c.src if s.name not in c.off], adj)
    # the sources the pre-flight left out: what they would reach with every switch closed
    left = {b["id"]: b for b in pl["blocked"]} | {s["id"]: dict(s, reason="it is a battery the sheet only names") for s in pl["sheet"] if s["id"] not in pl["use"]}
    reach_of: dict[str, set[str]] = {}
    for sid in left:
        comp = ctx.comp_by_id.get(sid)
        if comp: reach_of[sid] = set(_reach([n_(sm.name(ctx.net.node(i, e))) for i, e in ctx.net.by_dev[comp.raw] if ctx.m.conductors[i].kind != "GND"], adj))
    bus_of = {b.id: b for b in ctx.m.buses}
    # a part is unpowered when none of its loads on a power wire is fed (a load assumed from a signal wire's current is not a supply)
    pw = {n_(sm.name(ctx.net.node(i, e))) for i, cd in enumerate(ctx.m.conductors) if POWER.search(cd.kind) for e in (1, 2)}
    per: dict[str, list[tuple[bool, str]]] = defaultdict(list)
    for li, ld in zip(sm.loads, op.loads):
        if not ld["off"] and n_(li.plus) in pw: per[li.comp].append((ld["powered"] or ld["voltage_V"] >= 0.5, n_(li.plus)))
    parts = [(f"component:{k}", [n for _, n in ls]) for k, ls in per.items() if not any(ok for ok, _ in ls)]
    parts += [(f"component:{bid}", [n_(sm.name((bus_of[bid].raw,)))]) for bid in op.unpowered]
    unfed = {bid: set(_reach([n_(sm.name((bus_of[bid].raw,)))], adj)) for bid in op.unpowered}   # what each unpowered bus would feed
    items: dict[str, dict[str, str]] = {}
    groups: dict[tuple[str, ...], dict[str, Any]] = {}
    notes: list[str] = []
    for key, nodes in parts:
        cid = key.partition(":")[2]
        node = next((n for n in nodes if via.get(n)), None) or next((n for n in nodes if any(n in r for r in reach_of.values())), None) \
            or next((n for n in nodes if any(n in r for r in unfed.values())), nodes[0])
        if node in via and via[node]:
            names = [f"the {cname(x)}" for x in via[node]]
            cause, title = ("open",) + via[node], f"{_and(names)} {'is' if len(names) == 1 else 'are'} open"
        elif (sid := next((s for s, r in reach_of.items() if node in r), None)):
            cause, title = ("left", sid), f"{left[sid]['name']} is not used: {left[sid]['reason']}"
            if cid in bus_of: notes.append(f"{cname(cid)} is unpowered because {left[sid]['name']} is not used ({left[sid]['reason']})")
        elif (bid := cid if cid in unfed else next((b for b, r in unfed.items() if node in r), None)):
            cause, title = ("bus", bid), f"{cname(bid)} has no power source"
        else: cause, title = ("none",), "no usable source is wired to them"
        items[key] = dict(status="off", reason=f"{cname(cid)} has no supply: {title}")
        g = groups.setdefault(cause, dict(title=title, objects=[], status="off"))
        g["objects"].append(key)
    for g in groups.values():
        n = len(g["objects"])
        g["title"] = f"{n} part{'s' * (n != 1)} unpowered: {g['title']}"
    return items, sorted(groups.values(), key=lambda g: -len(g["objects"])), notes


def _reach(starts: list[str], adj: dict[str, list[tuple[str, str]]]) -> dict[str, tuple[str, ...]]:
    """Every node reachable from `starts`, with the fewest switches or relays that must close on the way (0-1 breadth-first)."""
    best: dict[str, tuple[str, ...]] = {}
    q: deque[tuple[str, tuple[str, ...]]] = deque((s, ()) for s in starts)
    while q:
        n, via = q.popleft()
        if n in best and len(best[n]) <= len(via): continue
        best[n] = via
        for m, by in adj.get(n, []):
            if not by: q.appendleft((m, via))
            elif by not in via: q.append((m, via + (by,)))
    return best


def switches(sm: SimModel, cname: Any) -> list[dict[str, Any]]:
    """The switch and relay positions the run used: closed or open, and why (part data, set by the user, assumed)."""
    c = sm.circuit
    out = []
    for cid, (closed0, why) in sorted(sm.switches.items(), key=lambda x: cname(x[0])):
        els = [x for x in c.res if x.kind == "switch" and x.ref == f"component:{cid}"]
        closed = any(x.name not in c.off for x in els) if els else closed0
        out.append(dict(id=cid, name=cname(cid), closed=closed, why=why))
    return out


