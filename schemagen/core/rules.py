"""Rules engine. Every rule has an id, a default severity, a message per finding, the objects it concerns and a fix
hint. Switch rules off or change their severity in schemagen.yml:

    rules:
      duplicate-ends: off
      contact-current: warning

`schemagen check <project> --format text|json|sarif` runs them and exits non-zero when there is an error.
Object references: conductor:<id>, component:<id>, connector:<id>, pin:<component>/<connector>/<pin>, net:<id>,
protective:<id>, open_item:<id>, label:<label>.
"""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from . import direction, tables, wdm
from .context import POWER_CLASSES_EXCLUDED, Ctx, dsub_size, harness_pins
from .fit import gauge_fit
from .model import Issue, Model, Severity
from .net import NodeKey


@dataclass
class Rule:
    id: str
    severity: Severity
    title: str
    fn: Callable[[Ctx], Iterator[tuple[Any, ...]]]  # yields (message, objects, fix[, title[, severity]])


RULES: dict[str, Rule] = {}


def rule(rid: str, severity: Severity, title: str) -> Callable[[Callable[[Ctx], Iterator[tuple[Any, ...]]]], Any]:
    def deco(fn: Callable[[Ctx], Iterator[tuple[Any, ...]]]) -> Any:
        RULES[rid] = Rule(rid, severity, title, fn)
        return fn
    return deco


def cref(ctx: Ctx, i: int) -> str:
    return f"conductor:{ctx.m.conductors[i].id}"


# ---------------------------------------------------------------- identity
@rule("duplicate-id", "error", "Two conductors share an id")
def r_dup_id(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    seen: dict[str, list[str]] = defaultdict(list)
    for c in ctx.m.conductors: seen[c.id].append(c.label)
    for k, labs in seen.items():
        if len(labs) > 1: yield f"conductor id {k} is used {len(labs)} times (labels {', '.join(labs)})", [f"conductor:{k}"], "give each conductor its own id"


@rule("duplicate-ends", "warning", "Two conductors join the same two terminals")
def r_dup_ends(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    seen: dict[frozenset[tuple[str, str, str]], list[int]] = defaultdict(list)
    for i, c in enumerate(ctx.m.conductors):
        if c.extra.get("parallel"): continue
        seen[frozenset((c.from_.key(), c.to.key()))].append(i)
    for idx in seen.values():
        if len(idx) > 1:
            labs = [ctx.m.conductors[i].label for i in idx]
            yield f"{' and '.join(labs)} join the same two terminals", [cref(ctx, i) for i in idx], \
                "remove the duplicate, or mark intended parallel conductors with parallel: true"


@rule("label-duplicate", "error", "Two conductors share a printed label")
def r_dup_label(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    seen: dict[str, list[str]] = defaultdict(list)
    for c in ctx.m.conductors: seen[c.label].append(c.id)
    for lab, ids in seen.items():
        if len(ids) > 1: yield f"label {lab} is printed on {', '.join(ids)}", [f"conductor:{i}" for i in ids], "give each conductor its own label"


@rule("label-reused", "error", "A retired label is printed again")
def r_label_reused(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    retired = {e.label: e for e in ctx.m.ledger.entries if e.status == "retired"}
    for c in ctx.m.conductors:
        e = retired.get(c.label)
        if e: yield f"{c.id} uses label {c.label}, retired ({e.reason or 'no reason given'})", [f"conductor:{c.id}", f"label:{c.label}"], \
            "printed labels are never reused: assign a new label"


@rule("readable-cell", "warning", "A readable-sheet cell could not be read")
def r_readable_cell(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for c in ctx.m.conductors:
        for u in (c.extra.get("readable") or {}).get("unparsed", []):
            yield (f"{u['sheet']}, row {u['row']}, column '{u['column']}': cannot read '{u['text']}' as a connector / pin",
                   [f"conductor:{c.id}"], "write it as in docs/readable.md, e.g. 'pin 3', 'X1.A', 'J2, pin 5', 'line side'")


def _imported(ctx: Ctx, rid: str) -> Iterator[tuple[str, list[str], str, str]]:
    for f in ctx.m._import:
        if f["rule"] == rid: yield f["message"], [], f["fix"], f["title"]


@rule("row-incomplete", "error", "A row of the sheet has no second end")
def r_row_incomplete(ctx: Ctx) -> Iterator[tuple[str, list[str], str, str]]:
    yield from _imported(ctx, "row-incomplete")


@rule("column-missing", "error", "A column of the sheet is missing")
def r_column_missing(ctx: Ctx) -> Iterator[tuple[str, list[str], str, str]]:
    yield from _imported(ctx, "column-missing")


NOTES = (("look like one device", "Two names look like one device", "write the name the same way everywhere"),
         ("is not a number", "A number in the sheet could not be read", "write the number alone, or leave the cell empty"),
         ("no component list", "The sheet has no Components tab", "add the tab to group parts by system and sub-system (docs/subsystems.md)"))


_TBD = re.compile(r"row (\d+), column '[^']*': '(?:TBD|TBC|TBA|\?+|n/?a|-|—)' is not a number", re.I)


@rule("import-note", "warning", "Something in the sheet needs a look")
def r_import_note(ctx: Ctx) -> Iterator[tuple[str, list[str], str, str, str]]:
    """What reading the sheet warned about."""
    tbd: list[str] = []
    for f in ctx.m._import:
        if f["rule"] != "import-note": continue
        if m := _TBD.search(f["message"]): tbd.append(m[1]); continue
        _, title, fix = next((n for n in NOTES if n[0] in f["message"]), ("", "Something in the sheet needs a look", "check this place in the sheet"))
        yield f["message"], [], fix, title, "info" if "no component list" in f["message"] else "warning"
    if tbd:     # one finding for all of them: they are known to be open
        rows = list(dict.fromkeys(tbd))
        yield (f"{len(tbd)} current or length cells still say TBD: rows {', '.join(rows[:12])}" + (f" and {len(rows) - 12} more" if len(rows) > 12 else "") + ".", [],  # noqa: E501
               "fill them in when they are known", f"{len(tbd)} numbers are still to be decided", "info")


@rule("pin-missing", "warning", "Wire end without a pin")
def r_pin_missing(ctx: Ctx) -> Iterator[tuple[str, list[str], str, str]]:
    """An empty connector / pin cell, per part. Splices, buses and grounds have none to give."""
    by: dict[str, list[int]] = defaultdict(list)
    for i, c in enumerate(ctx.m.conductors):
        for t in (c.from_, c.to):
            if not t.connector and not t.pin and ctx.net.role(t.device) not in ("splice", "bus"): by[t.device].append(i)
    for dev, idx in by.items():
        comp = ctx.comp.get(dev)
        name = (comp.name or comp.id) if comp else dev
        labs = list(dict.fromkeys(ctx.m.conductors[i].label or ctx.m.conductors[i].id for i in idx))
        yield (f"{name}: the sheet gives no connector or pin for {', '.join(labs[:8])}" + (f" and {len(labs) - 8} more" if len(labs) > 8 else "") + ".",
               [*([f"component:{comp.id}"] if comp else []), *(cref(ctx, i) for i in dict.fromkeys(idx))], "fill in the connector / pin cell, or write TBD",
               f"{name}: {len(labs)} {'wire has' if len(labs) == 1 else 'wires have'} no pin")


_VOLTS = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*V(?:\s*DC)?\b", re.I)
APART = 1.3      # 12 to 14.4 V or 24 to 28 V is one system written two ways; more than this apart is two


@rule("voltage-clash", "error", "Wires joined together have different voltages")
def r_voltage_clash(ctx: Ctx) -> Iterator[tuple[str, list[str], str, str]]:
    """Two voltages on one net, followed through fuses and breakers, or on the two terminals of one battery. Ground nets are left out: returns of several voltages meet there."""  # noqa: E501
    conds, net = ctx.m.conductors, ctx.net
    volt = {i: float(m[1].replace(",", ".")) for i, c in enumerate(conds) if (m := _VOLTS.match(c.bus or ""))}
    ground = {b.raw for b in ctx.m.buses if b.function_class == "GND"}
    root = {n.id: n.id for n in net.nets()}

    def find(x: str) -> str:
        while root[x] != x: x = root[x]
        return x
    for c in ctx.m.components:
        if net.role(c.raw) != "breaker": continue
        sides = [net.net_of(i).id for i, _ in net.by_dev.get(c.raw, [])]
        for x in sides[1:]: root[find(x)] = find(sides[0])
    groups: dict[str, list[int]] = defaultdict(list)
    for n in net.nets():
        if n.kind != "GND" and not any(len(k) == 1 and k[0] in ground for k in n.nodes): groups[find(n.id)] += n.conductors
    said: set[int] = set()

    def clash(idx: list[int], where: str) -> Iterator[tuple[str, list[str], str, str]]:
        vs = [(volt[i], i) for i in dict.fromkeys(idx) if i in volt and volt[i] > 0]
        if not vs or max(vs)[0] <= min(vs)[0] * APART: return
        count: dict[float, list[int]] = defaultdict(list)
        for v, i in vs: count[v].append(i)
        parts = sorted(count.items(), key=lambda x: (len(x[1]), -x[0]))       # the odd one out first
        if said.issuperset(i for _, i in vs): return
        said.update(i for _, i in vs)
        yield ("; ".join(f"{v:g} V: {', '.join(conds[i].label for i in ix[:6])}" + (f" and {len(ix) - 6} more" if len(ix) > 6 else "") for v, ix in parts) + f". {where}",  # noqa: E501
               [cref(ctx, i) for _, ix in parts for i in ix], "correct the voltage in the sheet, or the wire that joins them", f"{conds[parts[0][1][0]].label} joins {parts[0][0]:g} V and {parts[-1][0]:g} V")  # noqa: E501
    for idx in groups.values(): yield from clash(idx, "These wires are joined (directly, at a splice or bus, or through a fuse or breaker).")
    for c in ctx.m.components:
        if c.kind == "battery" or re.search(r"\bbattery\b", c.name or "", re.I) and len({(conds[i].end(e).connector, conds[i].end(e).pin) for i, e in net.by_dev.get(c.raw, [])}) == 2:  # noqa: E501
            yield from clash([i for i, _ in net.by_dev.get(c.raw, [])], f"They are on the two terminals of {c.name or c.id}.")


# ---------------------------------------------------------------- direction
@rule("direction", "warning", "Conductor runs against the direction convention")
def r_direction(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for f in direction.analyse(ctx):
        yield f"{f.label} ({f.id}) runs against the convention: {f.reason}", [f"conductor:{f.id}"], \
            "run `schemagen fix direction` to swap its ends (the label stays)"


@rule("direction-unknown", "info", "Signal wires with no clear direction")
def r_direction_unknown(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    idx = direction.unknown(ctx)
    if idx: yield f"{len(idx)} signal wire(s): the sheet does not say which end sends, so their from/to order is not checked", [cref(ctx, i) for i in idx], \
        "add pin types (signal_in / signal_out) to the part data, or direction.senders / receivers patterns"


# ---------------------------------------------------------------- protection and contacts
@rule("gauge-protection", "error", "Wire gauge does not fit its protective device")
def r_gauge_prot(ctx: Ctx) -> Iterator[tuple[str, list[str], str, str]]:
    pds = {p.id: p for p in ctx.m.protective_devices}
    for pid, idx in ctx.protected_by.items():
        pd = pds.get(pid)
        if not pd or pd.rating_a is None: continue
        for i in idx:
            f = gauge_fit(ctx.m.conductors[i], pd, ctx.comp_by_id[pid].name if pid in ctx.comp_by_id else "", ctx.cfg)
            if f:
                yield (f"{f.detail}. Limit per {f.source}{' (' + f.note + ')' if f.note else ''}.",
                       [cref(ctx, i), f"protective:{pid}"], f.fix, f.title)


def _ends(ctx: Ctx) -> Iterator[tuple[int, int]]:
    for i, c in enumerate(ctx.m.conductors):
        yield i, 1
        yield i, 2


@rule("contact-gauge", "error", "Wire gauge outside the contact's AWG range")
def r_contact_awg(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for i, e in _ends(ctx):
        c = ctx.m.conductors[i]; t = c.end(e)
        d = ctx.pin(t)
        if not d or c.awg is None or (d.awg_min is None and d.awg_max is None): continue
        lo, hi = d.awg_min if d.awg_min is not None else 0, d.awg_max if d.awg_max is not None else 99
        if not lo <= c.awg <= hi:
            yield (f"{c.label}: {c.awg} AWG at {ctx.ref(t)[4:]}, the contact takes {lo}-{hi} AWG", [cref(ctx, i), ctx.ref(t)],
                   "change the gauge or the contact")


@rule("contact-current", "error", "Current above the contact rating")
def r_contact_i(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for i, e in _ends(ctx):
        c = ctx.m.conductors[i]; t = c.end(e)
        d = ctx.pin(t)
        if d and d.i_max is not None and c.current_a is not None and c.current_a > d.i_max:
            yield (f"{c.label}: {c.current_a:g} A through {ctx.ref(t)[4:]}, rated {d.i_max:g} A", [cref(ctx, i), ctx.ref(t)],
                   "spread the current over more contacts or use a larger contact")


@rule("dsub-gauge", "error", "Wire heavier than a D-sub crimp contact")
def r_dsub(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for i, e in _ends(ctx):
        c = ctx.m.conductors[i]; t = c.end(e)
        comp = ctx.comp.get(t.device)
        if comp and comp.kind == "harness" and dsub_size(t.device) and c.awg is not None and c.awg < 20:
            yield (f"{c.label}: {c.awg} AWG on {comp.id} pin {t.pin} is heavier than a standard D-sub crimp contact (20-24 AWG)",
                   [cref(ctx, i), f"pin:{comp.id}//{t.pin}"], "use 20 AWG or lighter, split over two contacts, or a power contact")


# ---------------------------------------------------------------- pin types on a net
def _net_pins(ctx: Ctx) -> Iterator[tuple[str, list[tuple[str, str]], bool]]:
    """(net id, [(pin type, pin ref)], has a GND bus) per net."""
    for n in ctx.net.nets():
        pins: list[tuple[str, str]] = []
        gnd_bus = False
        for node in n.nodes:
            if len(node) == 1:
                b = next((x for x in ctx.m.buses if x.raw == node[0]), None)
                gnd_bus = gnd_bus or bool(b and b.function_class == "GND")
            elif node[0] in ctx.comp and ctx.comp[node[0]].kind != "harness":
                from .model import Terminal
                t = Terminal(device=node[0], connector=node[1], pin=node[2])
                ty = ctx.pin_type(t) if ctx.pin(t) else None
                if ty: pins.append((ty, ctx.ref(t)))
        yield n.id, pins, gnd_bus


@rule("output-conflict", "error", "Two outputs drive one net")
def r_out_out(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for nid, pins, _ in _net_pins(ctx):
        for ty in ("signal_out", "power_out"):
            outs = [r for t, r in pins if t == ty]
            if len(outs) > 1:
                yield f"{len(outs)} {ty} pins on one net: {', '.join(o[4:] for o in outs)}", [nid] + outs, "one output per net; check the pin assignment"


@rule("power-ground", "error", "Power pin and ground on one net (short)")
def r_pwr_gnd(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for nid, pins, gnd_bus in _net_pins(ctx):
        pw = [r for t, r in pins if t in ("power_in", "power_out")]
        gd = [r for t, r in pins if t == "ground"]
        if pw and (gd or gnd_bus):
            yield (f"power pins {', '.join(p[4:] for p in pw)} share a net with ground ({', '.join(g[4:] for g in gd) or 'ground bus'})",
                   [nid] + pw + gd, "a power pin must not be wired to ground: check both ends")


@rule("pin-not-in-part", "error", "Wire on a pin the datasheet does not list")
def r_pin_unknown(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for i, c in enumerate(ctx.m.conductors):
        for e in (1, 2):
            t, p = c.end(e), ctx.part_of(c.end(e).device)
            con = next((x for x in p.connectors if x.complete and (x.id == t.connector or (x.match and re.search(x.match, t.connector)))), None) if p else None
            if con and p and not any(q.n == t.pin for q in con.pins):
                comp = ctx.comp.get(t.device)
                yield (f"{c.label} lands on {comp.id if comp else t.device} {t.connector} pin {t.pin or '(none)'}, which {con.id} in {p.card or p.id} does not have",
                       [cref(ctx, i), ctx.ref(t)], "check the pin number against the datasheet (or the card)")


@rule("pin-type-clash", "error", "CAN pins swapped or wired to power or ground")
def r_can_clash(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for nid, pins, gnd_bus in _net_pins(ctx):
        can = [r for t, r in pins if t in ("can_h", "can_l")]
        if {t for t, _ in pins} >= {"can_h", "can_l"}:
            yield f"CAN high and CAN low on one net: {', '.join(r[4:] for r in can)}", [nid] + can, "CAN H goes to CAN H, CAN L to CAN L: check both ends"
        pw = [r for t, r in pins if t in ("power_in", "power_out", "ground")]
        if can and (pw or gnd_bus):
            yield (f"CAN pins {', '.join(r[4:] for r in can)} share a net with power or ground ({', '.join(r[4:] for r in pw) or 'ground bus'})",
                   [nid] + can + pw, "a CAN line carries data only: check both ends")


@rule("required-pin", "warning", "Required pin not connected")
def r_required(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    used: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for k in ctx.by_terminal: used[k[0]].add((k[1], k[2]))
    for comp in ctx.m.components:
        p = ctx.parts.get(comp.part) if comp.part else None
        if not p or comp.raw not in used: continue
        for con in p.connectors:
            conns = {c for c, _ in used[comp.raw] if c == con.id or (con.match and re.search(con.match, c))}
            for pin in con.pins:
                if pin.required and not any((c, pin.n) in used[comp.raw] for c in conns):
                    yield (f"{comp.id} {con.id} pin {pin.n} ({pin.name or pin.type}) is required but not connected",
                           [f"component:{comp.id}", f"pin:{comp.id}/{con.id}/{pin.n}"], "wire the pin or mark it not required in the part data")


# ---------------------------------------------------------------- CAN
@rule("can-terminators", "error", "A CAN bus needs exactly two terminations")
def r_can_term(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    need = int(tables.table("can", ctx.cfg)["terminators"])
    for b in ctx.can_buses:
        if b.unknown and not b.terminators: continue  # nothing known: an unknown node may be terminated inside (can-part-data)
        if len(b.terminators) != need:
            inside = " (or give an internally terminated node a card with term: true)" if b.unknown else ""
            yield (f"CAN_{b.polarity} bus {b.net_id[4:]} has {len(b.terminators)} termination(s), expected {need}",
                   [b.net_id] + [f"component:{ctx.comp[t[0]].id}" for t in b.terminators], "terminate the two ends of the bus, nothing in between" + inside)


@rule("can-part-data", "info", "CAN bus checked from the wire list only")
def r_can_unknown(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for b in ctx.can_buses:
        if b.unknown or b.inferred_terms:
            terms = f", and the terminators were recognised by name ({', '.join(b.inferred_terms)})" if b.inferred_terms else ""
            yield (f"CAN {b.polarity} line {b.net_id[4:]}: the pins of {', '.join(b.unknown) or 'its terminators'} are not described, "
                   f"so the devices on the bus were worked out from the wires{terms}. The termination and node-count checks are less certain",
                   [b.net_id] + [f"component:{u}" for u in b.unknown + b.inferred_terms], "add a card with can_h/can_l pins (and term: true where terminated)")


@rule("can-nodes", "warning", "CAN node count out of range")
def r_can_nodes(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    t = tables.table("can", ctx.cfg)
    for b in ctx.can_buses:
        n = len(b.nodes) + len(b.unknown)
        if not int(t["min_nodes"]) <= n <= int(t["max_nodes"]):
            yield f"CAN_{b.polarity} bus {b.net_id[4:]} has {n} nodes, allowed {t['min_nodes']}-{t['max_nodes']} ({t['source']})", [b.net_id], \
                "split the bus or add the missing nodes"


def max_stub(t: dict[str, Any]) -> float:
    """max_stub_m when the project sets it, else from the bit rate (the entry for the highest rate not above it)."""
    if t.get("max_stub_m") is not None: return float(t["max_stub_m"])
    br, by = float(t["bitrate_kbit"]), {float(k): float(v) for k, v in t["max_stub_m_by_bitrate"].items()}
    return by[max([k for k in by if k <= br], default=min(by))]


@rule("can-stub", "warning", "CAN stub too long")
def r_can_stub(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    from collections import deque
    t = tables.table("can", ctx.cfg)
    lim = max_stub(t)
    measured = getattr(ctx, "measured", None) or {}
    net = ctx.net
    for b in ctx.can_buses:
        if len(b.terminators) != 2: continue
        adj: dict[Any, list[tuple[Any, int]]] = defaultdict(list)
        for i in b.conductors:
            a, c = net.node(i, 1), net.node(i, 2)
            adj[a].append((c, i)); adj[c].append((a, i))
        s, goal = b.terminators
        prev: dict[Any, tuple[Any, int] | None] = {s: None}
        q = deque([s])
        while q:
            x = q.popleft()
            for y, i in adj[x]:
                if y not in prev: prev[y] = (x, i); q.append(y)
        if goal not in prev: continue
        main, x = {goal}, goal
        while prev[x] is not None: x = prev[x][0]; main.add(x)  # type: ignore[index]
        for node in adj:  # stub length: from each device pin off the main path back to the path
            if node in main or len(node) != 3 or node[0] not in ctx.comp or ctx.comp[node[0]].kind == "harness": continue
            seen, q2, tot = {node: 0.0}, deque([node]), None
            while q2 and tot is None:
                x = q2.popleft()
                for y, i in adj[x]:
                    if y in seen: continue
                    ln = ctx.length(i, measured)
                    if ln is None: tot = -1.0; break
                    seen[y] = seen[x] + ln
                    if y in main: tot = seen[y]; break
                    q2.append(y)
            if tot is not None and tot > lim:
                comp = ctx.comp[node[0]].id
                yield f"CAN_{b.polarity} stub to {comp} is {tot:.2f} m, at most {lim:g} m at {t['bitrate_kbit']:g} kbit/s ({t['stub_source']})", \
                    [b.net_id, f"component:{comp}"], \
                    "move the splice closer to the node or run the bus through the node"


# ---------------------------------------------------------------- harness connectors (ported from 0.2)
@rule("open-end", "error", "Harness pin wired on one side only")
def r_open_end(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for h, pins in harness_pins(ctx.m, ctx).items():
        for p, sd in pins.items():
            ws = sd["near"] + sd["far"]
            if ws and (not sd["near"] or not sd["far"]):
                side = "near" if sd["near"] else "far"
                yield f"{h} pin {p}: only the {side} side is wired ({ctx.m.conductors[ws[0]].label})", [f"pin:{h}//{p}"] + [cref(ctx, i) for i in ws], \
                    "wire the mating half, or move the conductor to a pin that is wired through"


@rule("pin-clash", "error", "Two conductors on one harness pin and side")
def r_pin_clash(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for h, pins in harness_pins(ctx.m, ctx).items():
        for p, sd in pins.items():
            for s in ("near", "far"):
                if len(sd[s]) > 1:
                    yield f"{h} pin {p} {s} side: {', '.join(ctx.m.conductors[i].label for i in sd[s])}", [f"pin:{h}//{p}"] + [cref(ctx, i) for i in sd[s]], \
                        "one conductor per contact: move one to a spare pin, or splice before the connector"


@rule("half-naming", "warning", "One side of a harness connector has several half names")
def r_half_naming(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for con in ctx.m.connectors:
        for s in ("near", "far"):
            names = sorted(h.name for h in con.halves if h.side == s)
            if len(names) > 1:
                yield f"{con.id} {s} side uses several names: {' / '.join(names)}", [f"connector:{con.id}"], \
                    "use one name per half (or fix the sides in schemagen.yml)"


@rule("side-guessed", "warning", "Not sure which half of a connector this is")
def r_side_guessed(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for con in ctx.m.connectors:
        for h in con.halves:
            if h.guessed:
                yield f"{con.id}: '{h.name}' was taken as the {h.side} half. If that is wrong, the two halves are swapped in the pin tables", \
                    [f"connector:{con.id}"], \
                    f"add sides: {{{con.id}: {{'{h.name}': near|far}}}} to schemagen.yml"


@rule("gauge-change", "warning", "Gauge changes across a harness pin")
def r_gauge_change(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for h, pins in harness_pins(ctx.m, ctx).items():
        for p, sd in pins.items():
            if sd["near"] and sd["far"]:
                ws = sd["near"] + sd["far"]
                if len({ctx.m.conductors[i].gauge for i in ws}) > 1:
                    yield f"{h} pin {p}: " + ", ".join(f"{ctx.m.conductors[i].label} {ctx.m.conductors[i].gauge}" for i in ws), \
                        [f"pin:{h}//{p}"] + [cref(ctx, i) for i in ws], "use one gauge through the contact"


@rule("class-change", "warning", "Function class changes across a harness pin")
def r_class_change(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for h, pins in harness_pins(ctx.m, ctx).items():
        for p, sd in pins.items():
            if sd["near"] and sd["far"]:
                ws = sd["near"] + sd["far"]
                if len({ctx.m.conductors[i].kind for i in ws}) > 1:
                    yield f"{h} pin {p}: " + ", ".join(f"{ctx.m.conductors[i].label} {ctx.m.conductors[i].kind}" for i in ws), \
                        [f"pin:{h}//{p}"] + [cref(ctx, i) for i in ws], "both halves must carry the same function"


# ---------------------------------------------------------------- open items and TBD
@rule("open-status", "info", "Conductor status is open")
def r_open_status(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for c in ctx.m.conductors:
        if c.status.lower().startswith("open"): yield f"{c.label} ({c.id}) status: {c.status}", [f"conductor:{c.id}"], "close the item and set the status"


@rule("open-item", "info", "Open item")
def r_open_item(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for o in ctx.m.open_items:
        if o.status.lower() not in ("closed", "done", "resolved"):
            yield f"{o.id}: {o.text}" + (f" ({', '.join(o.objects)})" if o.objects else ""), [f"open_item:{o.id}"] + [f"component:{x}" for x in o.objects], \
                f"owner {o.owner}" if o.owner else "assign an owner"


@rule("pin-tbd", "warning", "Connector or pin to be decided")
def r_pin_tbd(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for i, e in _ends(ctx):
        t = ctx.m.conductors[i].end(e)
        if "TBD" in f"{t.connector} {t.pin}":
            comp = ctx.comp.get(t.device)
            yield f"{ctx.m.conductors[i].label} at {comp.id if comp else t.device}: {t.connector} {t.pin}".strip(), [cref(ctx, i)], "decide the pin"


@rule("gauge-tbd", "warning", "Gauge to be decided")
def r_gauge_tbd(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    codes = ((getattr(ctx.cfg, "raw", None) or {}).get("labels") or {}).get("gauge_codes") or {} if ctx.cfg else {}
    for i, c in enumerate(ctx.m.conductors):  # a size in mm² or a named cable type (labels.gauge_codes) is decided
        if c.awg is None and not c.link and not wdm.gauge_code(c.gauge, {str(k): str(v) for k, v in codes.items()}):
            yield f"{c.label}: gauge '{c.gauge or 'empty'}'", [cref(ctx, i)], "set the gauge (AWG, mm², or a cable type listed in labels.gauge_codes)"


# ---------------------------------------------------------------- power feed
def _fed(ctx: Ctx, app_sources: list[dict[str, Any]]) -> tuple[set[NodeKey], bool]:
    """(nodes a source can reach with every breaker, fuse, switch and relay closed, whether any source exists). Sources:
    batteries and DC/DC converters by kind, part data or name (sim.sources), regulated outputs, and sources added in the app."""
    from .model import Terminal
    net, conds = ctx.net, ctx.m.conductors
    by_dev: dict[str, list[Terminal]] = defaultdict(list)
    for dev, con, pin in ctx.by_terminal: by_dev[dev].append(Terminal(device=dev, connector=con, pin=pin))
    def power(i: int) -> bool: return conds[i].kind not in POWER_CLASSES_EXCLUDED
    def live(t: Terminal) -> bool:
        return ctx.pin_type(t) != "ground" and not ctx.is_coil(t) and any(power(i) for i, _ in ctx.by_terminal[t.key()])
    adj: dict[NodeKey, set[NodeKey]] = defaultdict(set)
    for i, c in enumerate(conds):
        if power(i): a, b = net.node(i, 1), net.node(i, 2); adj[a].add(b); adj[b].add(a)
    start: list[NodeKey] = []
    for comp in ctx.m.components:
        ts = [t for t in by_dev.get(comp.raw, []) if live(t)]
        p = ctx.part_of(comp.raw)
        if comp.kind in ("breaker", "fuse") or (comp.kind in ("switch", "relay") and not ctx.contacts(comp).contacts):  # closed: all live terminals joined
            ns = [net.node_of(t) for t in ts]
            for n in ns: adj[n].update(ns)
        elif comp.kind in ("switch", "relay"):
            for t in ts:
                for q in ctx.contact_peers(t): adj[net.node_of(t)].add(net.node_of(q)); adj[net.node_of(q)].add(net.node_of(t))
        elif ctx.is_source(comp) or (p and p.supply_out): start += [net.node_of(t) for t in ts]
    for s in app_sources:
        att = ctx.comp_by_id.get(str(s.get("attach", "")))
        if att: start += [(att.raw,)] if att.kind in ("bus", "splice") else [net.node_of(t) for t in by_dev.get(att.raw, []) if live(t)]
    seen, todo = set(start), list(start)
    while todo:
        for y in adj[todo.pop()]:
            if y not in seen: seen.add(y); todo.append(y)
    return seen, bool(start)


def _loads_on(ctx: Ctx, bus: str) -> list[str]:
    """Display names of the loads fed through a bus (through splices, harness pins, breakers line to load, switches, relays)."""
    net, conds = ctx.net, ctx.m.conductors
    out: dict[str, str] = {}
    todo, seen = [(i, 3 - e) for i, e in net.at[(bus,)]], set()
    while todo:
        i, far = todo.pop()
        if (i, far) in seen or conds[i].kind in POWER_CLASSES_EXCLUDED: continue
        seen.add((i, far))
        t = conds[i].end(far)
        comp = ctx.comp.get(t.device)
        role = net.role(t.device)
        if role == "bus": continue
        if role == "breaker":
            if ctx.pin_type(t) == "power_out": continue  # the load side is upstream of the bus
            todo += net.next_hop(i, far)
        elif role == "device" and comp and comp.kind in ("switch", "relay"):
            for j, k in net.by_dev[t.device]:
                if (j, k) != (i, far) and ctx.pin_type(conds[j].end(k)) != "ground" and conds[j].end(k).connector.strip().lower() != "coil": todo.append((j, 3 - k))
        elif role == "device" and comp and not ctx.is_source(comp): out.setdefault(comp.id, comp.name or comp.id)
        elif role != "device": todo += net.next_hop(i, far)
    return sorted(out.values())


@rule("no-power-source", "error", "A bus has loads but no power source reaches it")
def r_no_source(ctx: Ctx) -> Iterator[tuple[str, list[str], str, str, str]]:
    fed, any_source = _fed(ctx, getattr(ctx, "app_sources", []))
    loaded = [(b, ld) for b in ctx.m.buses if b.function_class not in POWER_CLASSES_EXCLUDED and (ld := _loads_on(ctx, b.raw))]
    if not loaded: return
    if not any_source:
        yield ("schemagen could not tell which component is the battery or supply. Add one with + Source, or name it in the sheet (for example 'Main battery').",
               [], "add a source in the app (+ Source), or name the battery or supply in the sheet", "No power source found", "warning")
        return
    for b, ld in loaded:
        if (b.raw,) in fed: continue
        name = ctx.comp_by_id[b.id].name if b.id in ctx.comp_by_id and ctx.comp_by_id[b.id].name else b.id
        shown = ", ".join(ld[:6]) + (f" and {len(ld) - 6} more" if len(ld) > 6 else "")
        yield (f"No source reaches {name}, with every breaker, fuse, switch and relay closed. Loads on it: {shown}.", [f"component:{b.id}"],
               "check the feed into the bus (a missing wire or breaker), or add a source with + Source", f"{name} has no power source", "error")


# ---------------------------------------------------------------- sub-systems, zones, bundles, Wire IDs (docs/subsystems.md)
@rule("component-unassigned", "warning", "Component without system, sub-system or zone")
def r_unassigned(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    if not wdm.derive(ctx).mode: return
    zones = set((getattr(ctx.cfg, "zones", None) or {}) if ctx.cfg else {})
    for c in ctx.m.components:
        if c.kind in ("splice", "harness"): continue
        need = ("zone",) if c.kind in wdm.HUB_KINDS else ("system", "subsystem", "zone")  # a hub never owns a wire: only its zone counts
        miss = [f for f in need if not getattr(c, f)]
        bad = c.zone and zones and c.zone not in zones
        if miss or bad:
            what = (f"no {', '.join('sub-system' if f == 'subsystem' else f for f in miss)}" if miss else "") + \
                   (("; " if miss else "") + f"zone '{c.zone}' is not in zones: of schemagen.yml" if bad else "")
            near = (c.extra.get("component_list") or {}).get("candidates") or []
            if near: what += "; the component list has similar rows: " + "; ".join(near)
            yield f"{c.name or c.id}: {what}", [f"component:{c.id}"], \
                "a question for the component list's owners; meanwhile your own components file can give the ID or System, Sub-system and Zone"


@rule("component-id-mismatch", "warning", "Component columns disagree with its ID")
def r_id_mismatch(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for c in ctx.m.components:
        for msg in wdm.mismatches(c, ctx.cfg):
            yield f"{c.name or c.id}: {msg}", [f"component:{c.id}"], "a question for the list's owners: the column is used until it or the ID is corrected"


@rule("owner-ambiguous", "warning", "Not clear which sub-system a wire belongs to")
def r_owner_ambiguous(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    d = wdm.derive(ctx)
    if not d.mode: return
    for c, o, left in zip(ctx.m.conductors, d.owner, d.candidates):
        if o or c.link: continue
        if left:
            subs = sorted({ctx.comp_by_id[x].key for x in left if ctx.comp_by_id[x].key})
            yield (f"{c.label} serves {', '.join(left)} in sub-systems {', '.join(subs)}", [f"conductor:{c.id}", *(f"component:{x}" for x in left)],
                   "say which sub-system owns it in the wire sheet's Subsystem column")
        else:
            yield f"{c.label}: no device it serves has a sub-system", [f"conductor:{c.id}"], \
                "give the devices at its ends a sub-system, or fill the wire sheet's Subsystem column"


@rule("zone-crossing", "warning", "Wire runs between zones without a disconnect")
def r_zone_crossing(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    d = wdm.derive(ctx)
    for c, x, (za, zb) in zip(ctx.m.conductors, d.crossing, d.zones):
        if x: yield f"{c.label} runs from zone {za} to zone {zb} with no disconnect between them", [f"conductor:{c.id}"], \
            "route it through a disconnect (a harness connector between the zones), declare a pass-through (pass_throughs:), or correct a zone"


@rule("wire-id-provisional", "info", "Wire ID not complete yet")
def r_wire_id_provisional(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    d = wdm.derive(ctx)
    for c, w, miss in zip(ctx.m.conductors, d.wire_id, d.missing):
        if miss: yield f"{c.label}: Wire ID {w} has no {', '.join(miss)} yet", [f"conductor:{c.id}"], \
            "fill what is missing (gauge, the owner's sub-system, the zones at its ends, or labels.gauge_codes)"


@rule("wire-id-duplicate", "error", "Two wires share a Wire ID")
def r_wire_id_duplicate(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    d = wdm.derive(ctx)
    seen: dict[str, list[str]] = defaultdict(list)
    for c, w, miss in zip(ctx.m.conductors, d.wire_id, d.missing):
        if w and not miss: seen[w].append(c.id)
    for w, ids in seen.items():
        if len(ids) > 1: yield f"Wire ID {w} is printed on {', '.join(ids)}", [f"conductor:{i}" for i in ids], "give each wire its own label number"


@rule("printed-label-changed", "error", "A printed Wire ID changed")
def r_printed_changed(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    by = {c.id: c for c in ctx.m.conductors}
    for e in ctx.m.ledger.entries:
        c = by.get(e.conductor)
        if e.printed and e.wire_id and e.status == "active" and c is not None and c.wire_id != e.wire_id:
            yield f"{c.label} was printed as {e.wire_id} but is now {c.wire_id or 'without a Wire ID'}", [f"conductor:{c.id}", f"label:{c.label}"], \
                "undo the change, or reprint the label (schemagen labels <project> --printed " + c.label + ")"


@rule("disconnect-zone-mismatch", "warning", "Not clear which zone a disconnect half faces")
def r_disconnect_zone(ctx: Ctx) -> Iterator[tuple[str, list[str], str]]:
    for (con, half), msg in sorted(wdm.derive(ctx).half_problem.items()):
        yield f"{con}, {half}: {msg}", [f"connector:{con}"], f"set it in schemagen.yml (disconnects: {{{con}: {{'{half}': <zone>}}}})"


# ---------------------------------------------------------------- engine
def run_rules(model: Model, cfg: Any = None, only: list[str] | None = None, measured: dict[str, float] | None = None,
              ctx: Ctx | None = None, sources: list[dict[str, Any]] | None = None) -> list[Issue]:
    """All enabled rules; severity overrides and `off` come from schemagen.yml `rules:`. `sources`: the sources added in the app."""
    ctx = ctx or Ctx(model, cfg)
    ctx.measured = measured or {}  # type: ignore[attr-defined]
    ctx.app_sources = sources or []  # type: ignore[attr-defined]
    conf: dict[str, Any] = (getattr(cfg, "rules", None) or {}) if cfg else {}
    out: list[Issue] = []
    for rid, r in RULES.items():
        if only and rid not in only: continue
        if conf.get(rid) in ("off", False): continue
        for msg, objs, fix, *more in r.fn(ctx):  # more: [title, severity of this finding]
            sev = conf.get(rid) or (more[1] if len(more) > 1 else r.severity)
            out.append(Issue(rule=rid, severity=sev, message=msg, objects=objs, fix=fix, title=more[0] if more else ""))
    order = {"error": 0, "warning": 1, "info": 2}
    return sorted(out, key=lambda x: (order[x.severity], x.rule, x.message))
