"""Sub-systems, zones, bundles and Wire IDs (docs/subsystems.md): which sub-system owns each wire, the zone each harness
half faces, the bundle each wire row lies in, and its printed Wire ID. `resolve` stores the results in the model when it
is built; `derive` (cached on a context) gives the rules the reasons behind them."""
from __future__ import annotations

import re
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from .context import Ctx
from .model import Bundle, Component, Model, Subsystem, Terminal
from .net import Net, NodeKey

PLACEHOLDER = re.compile(r"^(\?+|tbd|tbc|tba|n/?a|-+|none|unknown)$", re.I)
IDENT = re.compile(r"^([A-Za-z0-9]+)-([A-Za-z0-9]+)-([A-Za-z0-9?]+)-([A-Za-z0-9]+)(?:\s*[-:]\s*(.*))?$")
HUB_KINDS = {"bus", "breaker", "fuse", "splice", "harness", "switch", "relay", "terminator"}
SCHEME = "{bundle}-{subsystem}-{number}-{gauge}"
TBD = "TBD"


def blank(v: str) -> str:
    """A value with placeholders (???, TBD, n/a, -) read as blank."""
    v = (v or "").strip()
    return "" if PLACEHOLDER.match(v) else v


def parse_ident(s: str) -> dict[str, str] | None:
    """SYS-SUB-ZONE-CODE[-Name] (or :Name) -> {system, subsystem, zone, ref, name}; None when not of that form."""
    m = IDENT.match((s or "").strip())
    return dict(system=m[1], subsystem=m[2], zone=blank(m[3]), ref=m[4], name=(m[5] or "").strip()) if m else None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def systems(cfg: Any) -> dict[str, dict[str, Any]]:
    """systems: in schemagen.yml as {code: {name, subsystems: {code: name}}}."""
    out: dict[str, dict[str, Any]] = {}
    for k, v in ((getattr(cfg, "raw", None) or {}).get("systems") or {}).items():
        v = v if isinstance(v, dict) else {"name": v}
        out[str(k)] = {"name": str(v.get("name", "")), "subsystems": {str(a): str(b) for a, b in (v.get("subsystems") or {}).items()}}
    return out


def to_code(value: str, codes: dict[str, str]) -> str:
    """A configured name read as its code (case and punctuation ignored); a code or an unknown value stays as written."""
    if not value or value in codes: return value
    return next((c for c, n in codes.items() if n and _norm(n) == _norm(value)), value)


def fill_components(m: Model, cfg: Any) -> None:
    """Placeholders to blank, configured names to codes, blank system / sub-system / zone / ref from the component ID."""
    sysd = systems(cfg)
    for c in m.components:
        c.system, c.subsystem, c.ref = blank(c.system), blank(c.subsystem), blank(c.ref)
        c.zone = re.sub(r"^([A-Za-z0-9]+)\s+-\s+.*$", r"\1", blank(c.zone))  # "CPT - Cockpit" (a dropdown value) is CPT
        c.system = to_code(c.system, {k: v["name"] for k, v in sysd.items()})
        subs = sysd.get(c.system, {}).get("subsystems") or {k: n for v in sysd.values() for k, n in v["subsystems"].items()}
        c.subsystem = to_code(c.subsystem, subs)
        p = parse_ident(c.ident) if c.ident else None
        if p:
            for f in ("system", "subsystem", "zone", "ref"):
                if not getattr(c, f): setattr(c, f, p[f])


def mismatches(c: Component, cfg: Any) -> list[str]:
    """Where a component's columns disagree with its ID ("" list: they agree or there is no ID)."""
    if not c.ident: return []
    p = parse_ident(c.ident)
    if p is None: return [f"ID '{c.ident}' is not of the form SYSTEM-SUBSYSTEM-ZONE-CODE-Name"]
    return [f"{f} '{getattr(c, f)}' but the ID says '{p[f]}'" for f in ("system", "subsystem", "zone", "ref")
            if getattr(c, f) and p[f] and getattr(c, f) != p[f]]


def pass_throughs(raw: dict[str, Any]) -> dict[frozenset[str], tuple[str, bool]]:
    """pass_throughs: in schemagen.yml ({ID: {name, zones: [A, B], open}}) as {zones: (ID, open)} (D128)."""
    out: dict[frozenset[str], tuple[str, bool]] = {}
    for k, v in (raw.get("pass_throughs") or {}).items():
        zs = [str(z) for z in ((v or {}).get("zones") or [])]
        if len(set(zs)) == 2: out.setdefault(frozenset(zs), (str(k), bool((v or {}).get("open"))))
    return out


@dataclass
class Derived:
    mode: bool                                                 # subsystem mode (components carry systems)
    owner: list[str] = field(default_factory=list)            # per conductor
    candidates: list[list[str]] = field(default_factory=list) # per conductor: component ids left when ambiguous
    half_zone: dict[tuple[str, str], str] = field(default_factory=dict)
    half_problem: dict[tuple[str, str], str] = field(default_factory=dict)
    zones: list[tuple[str, str]] = field(default_factory=list)  # per conductor: the zone of each end
    bundle: list[str] = field(default_factory=list)
    crossing: list[bool] = field(default_factory=list)
    wire_id: list[str] = field(default_factory=list)
    missing: list[list[str]] = field(default_factory=list)    # per conductor: Wire ID parts that are TBD
    subsystems: list[Subsystem] = field(default_factory=list)
    power: dict[str, list[str]] = field(default_factory=dict) # hub raw -> the sub-systems whose power distribution it is in
    coil: dict[int, str] = field(default_factory=dict)        # conductor -> the relay on a feed whose coil circuit it is in
    through: dict[int, str] = field(default_factory=dict)     # conductor -> the pass-through (not open) it crosses between two zones


def derive(ctx: Ctx) -> Derived:
    """Owners, zones, bundles and Wire IDs of ctx's model, computed once per context."""
    got: Derived | None = ctx.__dict__.get("_wdm")
    if got is None: got = ctx.__dict__["_wdm"] = _derive(ctx)
    return got


def resolve(m: Model, cfg: Any) -> list[str]:
    """Fill the components from their IDs and store owner, bundle and Wire ID on every conductor, the zone on every
    harness half, and the model's sub-system and bundle lists. Returns load warnings."""
    fill_components(m, cfg)
    d = derive(Ctx(m, cfg))
    for c, o, b, w in zip(m.conductors, d.owner, d.bundle, d.wire_id): c.owner, c.bundle_id, c.wire_id = o, b, w
    for x in m.components: x.power = d.power.get(x.raw, [])
    for con in m.connectors:
        for h in con.halves: h.zone = d.half_zone.get((con.id, h.name), "")
    m.subsystems = d.subsystems
    m.bundles = bundles(m)
    return []


def bundles(m: Model) -> list[Bundle]:
    """The model's bundles from its conductors' bundle_id, with the disconnect halves and device connectors at their ends."""
    comp = {c.raw: c for c in m.components}
    out: dict[str, Bundle] = {}
    ends: dict[str, set[str]] = defaultdict(set)
    for c in m.conductors:
        if not c.bundle_id: continue
        out.setdefault(c.bundle_id, Bundle(id=c.bundle_id)).conductors.append(c.id)
        for t in (c.from_, c.to):
            x = comp.get(t.device)
            if x is None or x.kind == "splice": continue
            ends[c.bundle_id].add(f"connector:{x.id}/{t.connector}" if x.kind == "harness" else f"component:{x.id}")
    zone = {f"connector:{con.id}/{h.name}": h.zone for con in m.connectors for h in con.halves}
    zone.update({f"component:{c.id}": c.zone for c in m.components})
    for b in out.values():
        b.ends = sorted(ends[b.id])  # a disconnect half's zone first, else a device's
        b.zone = next((zone[e] for e in b.ends if e.startswith("connector:") and zone.get(e)), "") or next((zone[e] for e in b.ends if zone.get(e)), "")
    return sorted(out.values(), key=lambda b: b.id)


# ---------------------------------------------------------------- derivation
def _derive(ctx: Ctx) -> Derived:
    m, cfg, net = ctx.m, ctx.cfg, ctx.net
    conds = m.conductors
    raw = (getattr(cfg, "raw", None) or {}) if cfg is not None else {}
    d = Derived(mode=any(c.system or c.subsystem for c in m.components))
    hub_pats = [re.compile(str(p), re.I) for p in ((raw.get("ownership") or {}).get("hubs") or [])]

    def controller(c: Component) -> bool:
        p = ctx.part_of(c.raw)
        return bool((p and p.controller) or any(x.search(c.id) or x.search(c.name or "") for x in hub_pats))
    hub = {c.raw: c.kind in HUB_KINDS or controller(c) for c in m.components}
    ctrl = {c.raw for c in m.components if controller(c)}
    key = {c.raw: c.key for c in m.components}
    known = {c.key for c in m.components if c.key}

    # ---- sub-systems
    sysd = systems(cfg)
    subs: dict[str, Subsystem] = {}
    for c in m.components:
        if c.key and c.key not in subs:
            subs[c.key] = Subsystem(key=c.key, system=c.system, code=c.subsystem, name=sysd.get(c.system, {}).get("subsystems", {}).get(c.subsystem, ""),
                                    system_name=sysd.get(c.system, {}).get("name", ""))

    def override(v: str) -> str:
        v = blank(v)
        if not v or v in known or not d.mode: return v
        hits = [k for k in known if subs[k].code == v]
        return hits[0] if len(hits) == 1 else v

    # ---- owners
    def through(t: Terminal) -> list[NodeKey]:
        c = ctx.comp.get(t.device)
        if c is None or c.kind not in ("breaker", "fuse", "switch", "relay"): return []
        if c.kind in ("switch", "relay"):
            if t.connector.strip().lower() == "coil": return []
            p = ctx.part_of(t.device)
            if p and p.contacts: return [net.node_of(x) for x in ctx.contact_peers(t)]
        return list(dict.fromkeys(net.node(j, k) for j, k in net.by_dev[t.device]
                                  if conds[j].end(k).key() != t.key() and conds[j].end(k).connector.strip().lower() != "coil"))

    def landings(i: int, e: int) -> list[tuple[int, str]]:
        """(conductors on the way, component raw) where the runs from end e of conductor i land."""
        out: list[tuple[int, str]] = []
        for r in net.runs(i, e, through):
            j, k = r[-1]
            out.append((len(r), conds[j].end(3 - k).device))
        return out

    starts: dict[str, NodeKey | None] = {}
    if d.mode:
        from .direction import can_start
        for n in net.nets():
            if ctx.net_kind(n.conductors) == "CAN": starts[n.id] = can_start(ctx, n)

    feed, d.power, d.coil = _distribution(ctx, key) if d.mode else ({}, {}, {})
    for i, cd in enumerate(conds):
        o, left = override(cd.subsystem), list[str]()
        if not o and d.mode:
            o, left = (feed[i], []) if i in feed else _owner(ctx, i, landings, hub, ctrl, key, starts)
        d.owner.append(o); d.candidates.append(left)
        if o and o not in subs:
            sy, _, sc = o.partition("-") if d.mode and o.split("-")[0] in sysd else ("", "", o)
            subs[o] = Subsystem(key=o, system=sy, code=sc, name=sysd.get(sy, {}).get("subsystems", {}).get(sc, ""), system_name=sysd.get(sy, {}).get("name", ""))
    d.subsystems = sorted(subs.values(), key=lambda s: s.key)

    # ---- zones of harness halves and splices
    disc = {str(k): {str(a): str(b) for a, b in (v or {}).items()} for k, v in (raw.get("disconnects") or {}).items()}
    passes = pass_throughs(raw)

    def joined(a: str, b: str) -> bool:  # one zone, or two a pass-through joins
        return a == b or frozenset((a, b)) in passes
    zone = {c.raw: c.zone for c in m.components}
    kind = {c.raw: c.kind for c in m.components}
    for con in m.connectors:
        for h in con.halves:
            votes: Counter[str] = Counter()
            for i, e in net.by_dev[con.raw]:
                if conds[i].end(e).connector != h.name: continue
                for t, _ in net.reach(i, 3 - e):
                    if kind.get(t.device) not in ("harness", "splice") and zone.get(t.device): votes[zone[t.device]] += 1
            given = disc.get(con.id, {}).get(h.name) or disc.get(con.id, {}).get(h.side) or ""
            got = sorted(votes, key=lambda z: (-votes[z], z))
            hz = given or (got[0] if got else "")
            d.half_zone[(con.id, h.name)] = hz
            if given and got and not all(joined(z, given) for z in got):
                d.half_problem[(con.id, h.name)] = f"set to {given} but its wires lead to {', '.join(got)}"
            elif len(got) > 1 and not all(joined(z, hz) for z in got):
                d.half_problem[(con.id, h.name)] = f"its wires lead to several zones ({', '.join(f'{z} {votes[z]}' for z in got)}); {hz} taken"
            elif not hz and d.mode: d.half_problem[(con.id, h.name)] = "no zone: none of its wires leads to a component with a zone"
    hcode = {c.raw: c.id for c in m.components if c.kind == "harness"}
    szone: dict[str, str] = {}
    for c in m.components:
        if c.kind != "splice": continue
        if c.zone: szone[c.raw] = c.zone; continue
        votes = Counter[str]()
        for i, e in net.at[(c.raw,)]:
            for t, _ in net.reach(i, 3 - e):
                z = d.half_zone.get((hcode[t.device], t.connector), "") if t.device in hcode else zone.get(t.device, "") if kind.get(t.device) != "splice" else ""
                if z: votes[z] += 1
        top = votes.most_common(2)
        szone[c.raw] = top[0][0] if top and (len(top) == 1 or top[0][1] > top[1][1]) else ""

    def zone_of(t: Terminal) -> str:
        if t.device in hcode: return d.half_zone.get((hcode[t.device], t.connector), "")
        return szone.get(t.device, "") if kind.get(t.device) == "splice" else zone.get(t.device, "")

    # ---- bundles
    splits = {str(k): list(v or []) for k, v in (raw.get("bundles") or {}).items()}
    name = {c.raw: f"{c.id} {c.name}" for c in m.components}
    for i, cd in enumerate(conds):
        za, zb = zone_of(cd.from_), zone_of(cd.to)
        d.zones.append((za, zb))
        zs = sorted({za, zb} - {""})
        b, cross = cd.bundle, False
        if not b and len(zs) == 1:
            devs = [name.get(t.device, t.device) for e in (1, 2) for t, _ in net.reach(i, e)]
            b = next((str(x["id"]) for x in splits.get(zs[0], []) if not x.get("devices") or any(re.search(str(x["devices"]), s, re.I) for s in devs)),
                     f"{zs[0]}1")
        elif not b and len(zs) == 2 and frozenset(zs) in passes:  # through a pass-through: its bundle, open or not (D128)
            b, (k, opened) = passes[frozenset(zs)][0], passes[frozenset(zs)]
            if not opened: d.through[i] = k
        elif not b and len(zs) == 2: cross = True
        d.bundle.append(b); d.crossing.append(cross)

    # ---- Wire IDs
    labels = raw.get("labels") or {}
    scheme, codes = str(labels.get("scheme", SCHEME)), {str(k): str(v) for k, v in (labels.get("gauge_codes") or {}).items()}
    for i, cd in enumerate(conds):
        if not d.mode or cd.link: d.wire_id.append(""); d.missing.append([]); continue
        s = subs.get(d.owner[i])
        bz = next((z for z in d.zones[i] if z), "")
        parts = {"number": "" if (cd.extra.get("readable") or {}).get("nolabel") else cd.label, "subsystem": (s.code or s.system) if s else "",
                 "bundle": d.bundle[i], "gauge": gauge_code(cd.gauge, codes), "system": s.system if s else "", "zone": bz}
        miss = [k for k, v in parts.items() if not v and "{" + k + "}" in scheme]
        d.wire_id.append(scheme.format(**{k: v or TBD for k, v in parts.items()}).upper())  # labels differing in case print alike
        d.missing.append(miss)
    return d


def gauge_code(g: str, codes: dict[str, str]) -> str:
    """The gauge part of a Wire ID: AWG number, a cross-section as 70MM, a named cable type from labels.gauge_codes; "" when unknown."""
    s = (g or "").strip()
    x = re.fullmatch(r"(\d+)\s*(?:awg)?|awg\s*(\d+)", s, re.I)
    if x: return x[1] or x[2]
    x = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*mm(?:²|2|\^2)?", s, re.I)
    if x: return x[1].replace(",", ".") + "MM"
    return next((v for k, v in codes.items() if re.search(k, s, re.I)), "")


def _owner(ctx: Ctx, i: int, landings: Callable[[int, int], list[tuple[int, str]]], hub: dict[str, bool], ctrl: set[str], key: dict[str, str],
           starts: dict[str, NodeKey | None]) -> tuple[str, list[str]]:
    """(owner key, the candidates' ids when ambiguous) of conductor i (docs/subsystems.md, Owner)."""
    m, net = ctx.m, ctx.net
    c = m.conductors[i]
    sides = [landings(i, 2), landings(i, 1)]  # side of end 1 (walked from end 2), side of end 2

    def ids(raws: Iterable[str]) -> list[str]:
        return sorted({ctx.comp[r].id for r in raws if r in ctx.comp})
    if c.kind == "CAN":
        n = net.net_of(i)
        st = starts.get(n.id)
        if st is not None:
            hops = _bfs(st, ctx, n.conductors)
            down = 2 if hops.get(net.node(i, 2), -1) >= hops.get(net.node(i, 1), -1) else 1
            order = [sides[down - 1], sides[2 - down]]  # away from the start first
        else: order = [sides[0] + sides[1]]
        for side in order:
            got = sorted((ln, net_row(net, i, r), r) for ln, r in side if r in ctx.comp and ctx.comp[r].kind not in HUB_KINDS)  # a controller is a CAN node too
            if not got: continue
            if st is None:
                best = [r for ln, _, r in got if ln == got[0][0]]
                ks = {key.get(r, "") for r in best} - {""}
                return (ks.pop(), []) if len(ks) == 1 else ("", ids(best)) if ks else ("", [])
            return key.get(got[0][2], ""), []
        return "", []
    dist: dict[str, int] = {}  # candidate -> fewest conductors from this one
    for side in sides:
        for ln, r in side:
            if not hub.get(r, True): dist[r] = min(dist.get(r, ln), ln)
    if not dist: dist = {r: ln for side in sides for ln, r in side if r in ctrl}
    if not dist: dist = {r: 0 for r in _sources_upstream(ctx, i, hub)}
    if c.kind != "signal":  # power and returns: the load or the returning device, not the source
        loads = {r: v for r, v in dist.items() if not ctx.is_source(ctx.comp[r])}
        if loads: dist = loads
    near = {r for r, v in dist.items() if v == min(dist.values(), default=0)}  # a leg straight to a device is that device's
    keys = {key.get(r, "") for r in near} - {""}
    if len(keys) == 1: return keys.pop(), []
    if c.kind != "signal" and len(keys) > 1 and min(dist.values()) > 1 and sum(any(r in near for _, r in sd) for sd in sides) == 1:
        legs: dict[str, list[int]] = {}  # the trunk to a shared splice (D129): sub-system -> first wire-list row of each leg
        for j, k in (r[-1] for e in (1, 2) for r in net.runs(i, e)):
            dv = m.conductors[j].end(3 - k).device
            if dv in near and key.get(dv): legs.setdefault(key[dv], []).append(j)
        if legs: return min(legs, key=lambda s: (-len(set(legs[s])), min(legs[s]))), []
    return "", ids(near) if keys else []


def net_row(net: Net, i: int, raw: str) -> int:
    """Tie-break along a CAN bus: the first wire-list row of a conductor at that component."""
    return min((j for j, _ in net.by_dev.get(raw, [])), default=i)


def _bfs(start: NodeKey, ctx: Ctx, idx: list[int]) -> dict[NodeKey, int]:
    from .direction import _bfs as bfs, adjacency
    return bfs([start], adjacency(ctx, idx))


INLINE = ("breaker", "fuse", "relay", "switch")


def _distribution(ctx: Ctx, key: dict[str, str]) -> tuple[dict[int, str], dict[str, list[str]], dict[int, str]]:
    """The power distribution (docs/subsystems.md, Distribution): (conductor -> the sub-system of the bus it feeds,
    hub raw -> the sub-systems whose distribution it is in, conductor -> the relay whose coil circuit it is in). Feeds from
    a source to a bus and between buses, line sides of the breakers on a bus, and the coil circuits of the relays on those feeds."""
    m, net, conds = ctx.m, ctx.net, ctx.m.conductors
    ground = {b.raw for b in m.buses if b.function_class == "GND"}
    hids = set(net.hcode.values())

    def comp(n: NodeKey) -> Component | None:
        return None if len(n) == 3 and n[1] == "pin" and n[0] in hids else ctx.comp.get(n[0])

    def terms(raw: str) -> list[NodeKey]:
        return list(dict.fromkeys(net.node(j, k) for j, k in net.by_dev[raw]))

    def coil(n: NodeKey) -> bool:
        return len(n) == 3 and ctx.is_coil(Terminal(device=n[0], connector=n[1], pin=n[2]))

    def peers(n: NodeKey, mode: str) -> list[NodeKey]:
        """The terminals an in-line part joins terminal n to: walking a feed towards its source ('up') or a coil circuit ('coil')."""
        c = comp(n) if len(n) == 3 else None
        if c is None or c.kind not in INLINE: return []
        t = Terminal(device=n[0], connector=n[1], pin=n[2])
        others = [x for x in terms(c.raw) if x != n]
        if c.kind in ("breaker", "fuse"): return [] if mode == "up" and ctx.pin_type(t) == "power_in" else others  # up: LOAD to LINE only
        if c.kind == "relay" and mode == "coil": return []
        if ctx.contacts(c).contacts: return [net.node_of(x) for x in ctx.contact_peers(t)]
        if c.kind == "relay": return [] if coil(n) else [x for x in others if not coil(x)]
        return others if mode == "coil" or len(others) == 1 else []  # a switch without contact data: only when it has two terminals

    def walk(start: NodeKey, mode: str, stop: Callable[[NodeKey], bool]) -> tuple[dict[NodeKey, int], dict[NodeKey, tuple[NodeKey, int]]]:
        """Fewest conductors from `start` (passing a part costs none): distance and back pointer (previous node, conductor or -1)."""
        dist, back, q = {start: 0}, dict[NodeKey, tuple[NodeKey, int]](), deque([start])
        while q:
            n = q.popleft()
            if n != start and stop(n): continue
            for x, j, w in [(x, -1, 0) for x in peers(n, mode)] + [(net.node(j, 3 - k), j, 1) for j, k in net.at.get(n, [])]:
                if x not in dist or dist[n] + w < dist[x]:
                    dist[x], back[x] = dist[n] + w, (n, j)
                    q.appendleft(x) if not w else q.append(x)
        return dist, back

    def path(back: dict[NodeKey, tuple[NodeKey, int]], n: NodeKey) -> list[int]:
        out = []
        while n in back: n, j = back[n]; out += [j] if j >= 0 else []
        return out

    def end(n: NodeKey) -> bool:  # a feed ends at a device, a bus or a ground
        c = comp(n)
        return c is not None and (c.kind == "bus" or c.raw in ground or (c.kind not in INLINE and c.kind not in ("splice", "harness")))
    buses = sorted(c.raw for c in m.components if c.kind == "bus" and c.raw not in ground and net.at.get((c.raw,)))
    src: dict[str, dict[str, list[int]]] = {}
    nb: dict[str, dict[str, list[int]]] = {}
    for b in buses:
        dist, back = walk((b,), "up", end)
        src[b], nb[b] = {}, {}
        for n in sorted(dist, key=lambda n: dist[n]):
            c = comp(n)
            if c is None or c.raw == b: continue
            if len(n) == 1 and c.raw in buses: nb[b].setdefault(c.raw, path(back, n))
            elif c.kind not in INLINE and c.kind not in ("bus", "splice", "harness") and ctx.is_source(c): src[b].setdefault(c.raw, path(back, n))
    feeds = Counter(s for b in buses for s in src[b])
    bkey: dict[str, str] = {}
    for b in buses:  # the bus's own sub-system; else its sources'; several: the sources that feed no other bus decide
        if key.get(b): bkey[b] = key[b]; continue
        ks = {key[s] for s in src[b] if key.get(s)}
        if len(ks) > 1: ks = {key[s] for s in src[b] if key.get(s) and feeds[s] == 1} or ks
        if len(ks) == 1: bkey[b] = ks.pop()
    adj: dict[str, set[str]] = defaultdict(set)
    for b in buses:
        for x in nb[b]: adj[b].add(x); adj[x].add(b)
    level, front, depth = dict.fromkeys(bkey, 0), sorted(bkey), 0
    while front:  # a bus fed only from other buses: the sub-system of the nearest bus that has one
        nxt: dict[str, set[str]] = defaultdict(set)
        for b in front:
            for x in sorted(adj[b]):
                if x not in level: nxt[x].add(bkey.get(b, ""))
        depth += 1
        for x, ks in nxt.items():
            level[x] = depth
            if len(ks) == 1 and "" not in ks: bkey[x] = ks.pop()
        front = sorted(nxt)
    claim: dict[int, str] = {}
    for b in sorted(bkey):
        for p in src[b].values():
            for j in p: claim.setdefault(j, bkey[b])
        for x, p in nb[b].items():
            down = b if level.get(b, 0) >= level.get(x, 0) else x
            if level.get(b, 0) == level.get(x, 0) and bkey.get(x) != bkey[b] or not bkey.get(down): continue
            for j in p: claim.setdefault(j, bkey[down])
        for j, f in net.at[(b,)]:  # a breaker's line side on the bus
            o = ctx.comp.get(conds[j].end(3 - f).device)
            if o is not None and o.kind in ("breaker", "fuse"): claim.setdefault(j, bkey[b])
    on: dict[NodeKey, str] = {(b,): k for b, k in bkey.items()}
    for j, k in claim.items(): on.setdefault(net.node(j, 1), k); on.setdefault(net.node(j, 2), k)
    relays = sorted({conds[j].end(e).device for j in claim for e in (1, 2) if ctx.comp.get(conds[j].end(e).device, Component(id="", raw="")).kind == "relay"})
    coils: dict[int, str] = {}
    for r in relays:  # the coil circuit of a relay on a feed: to the nearest point of that feed's sub-system, and to ground
        k = Counter(claim[j] for j, _ in net.by_dev[r] if j in claim).most_common(1)[0][0]
        for n in terms(r):
            if n in on: continue
            dist, back = walk(n, "coil", lambda x: x in on or x[0] in ground or end(x))
            hit = [x for x in dist if x != n and (on.get(x) == k or (len(x) == 1 and x[0] in ground))]
            if hit:
                for j in path(back, min(hit, key=lambda x: dist[x])): claim.setdefault(j, k); coils.setdefault(j, r)
    power: dict[str, set[str]] = defaultdict(set)
    for b, k in bkey.items(): power[b].add(k)
    for j, k in claim.items():
        for e in (1, 2):
            c = ctx.comp.get(conds[j].end(e).device)
            if c is not None and c.kind in (*INLINE, "bus") and c.raw not in ground: power[c.raw].add(k)
    return claim, {r: sorted(v) for r, v in power.items()}, coils


def _sources_upstream(ctx: Ctx, i: int, hub: dict[str, bool]) -> set[str]:
    """Sources reached from conductor i through hubs (buses, breakers, splices, harness pins, switches): who feeds a feeder or a link."""
    net = ctx.net
    seen: set[NodeKey] = set()
    out: set[str] = set()
    todo: deque[NodeKey] = deque([net.node(i, 1), net.node(i, 2)])
    by: dict[str, list[NodeKey]] = defaultdict(list)
    while todo:
        n = todo.popleft()
        if n in seen: continue
        seen.add(n)
        raw = n[0]
        comp = ctx.comp.get(raw) or (ctx.comp_by_id.get(raw) if len(n) == 3 and n[1] == "pin" else None)
        if comp is not None and not hub.get(comp.raw, True):
            if ctx.is_source(comp): out.add(comp.raw)
            continue
        if comp is not None and comp.kind in ("breaker", "fuse", "switch", "relay"):
            if not by[comp.raw]: by[comp.raw] = [net.node(j, k) for j, k in net.by_dev[comp.raw]]
            todo.extend(by[comp.raw])
        for j, k in net.at.get(n, []):
            todo.append(net.node(j, 3 - k))
    return out
