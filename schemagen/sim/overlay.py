"""The app's Simulate overlay (docs/api.md, Overlay): one DC operating point with loads inferred where part data is missing and the
sources the pre-flight allows (sim/preflight.py), then a status and a one-line reason per object. Red (error) is only for a real
fault; a part no source reaches is "off", grouped by why.

Wire and breaker sizes are judged against the protection table (FAA AC 43.13-1B Table 11-3, core/data/protection.yml):
the largest protector rating for a gauge is also taken as the most current that gauge may carry.
"""
from __future__ import annotations

import dataclasses
from typing import Any

from ..core import tables
from ..core.context import Ctx
from ..core.fit import device_name, gauge_fit
from ..core.model import Model
from . import preflight as pf
from .api import run

RANKS = {"ok": 0, "warn": 1, "error": 2}


def _table(kind: str, cfg: Any) -> list[tuple[int, float]]:
    """(gauge, max A) from the lightest gauge to the heaviest."""
    t = tables.table("protection", cfg).get("fuse" if kind == "fuse" else "breaker", {})
    return sorted(((int(k), float(v)) for k, v in t.items()), key=lambda x: -x[0])


def overlay(m: Model, cfg: Any, sources: list[dict[str, Any]] | None = None, measured: dict[str, float] | None = None,
            ctx: Ctx | None = None, batteries: bool = False, sets: dict[str, str] | None = None) -> dict[str, Any]:
    """The overlay, or {"need_source": {title, reason, batteries, suggest}} when the pre-flight finds no source it may use (the app asks
    first). `batteries`: use the batteries the sheet only names, at its voltage (assumed); `sets`: switch and relay positions (on / off)."""
    ctx = ctx or Ctx(m, cfg)
    scfg = dataclasses.replace(cfg, sim={**(cfg.sim or {}), "infer": True}) if cfg is not None else None
    d = tables.table("sim", scfg)
    pl = pf.plan(m, cfg, ctx, sources or [], measured, batteries)
    if pl["reason"]:
        return dict(need_source=dict(title="Nothing can power this system yet", reason=pl["reason"], batteries=[s["name"] for s in pl["sheet"]],
                                     suggest=pl["suggest"]))
    op, sm = run(m, scfg, {"scenario": "app", "sources": sources or [], "use": pl["use"], "set": dict(sets or {})}, measured, ctx)
    items: dict[str, dict[str, str]] = {}
    groups: dict[str, dict[str, Any]] = {}  # one per root cause: the summary counts these

    def put(key: str, status: str, reason: str, group: str | None = None, title: str = "") -> None:
        if key not in items or RANKS[status] > RANKS[items[key]["status"]]: items[key] = dict(status=status, reason=reason)
        g = groups.setdefault(group or key, dict(title=title or reason, objects=[], status=status))
        if key not in g["objects"]: g["objects"].append(key)
        if RANKS[status] > RANKS[g["status"]]: g["status"] = status
    conds = m.conductors
    pds = {p.id: p for p in m.protective_devices}
    cur = {c["id"]: c["current_A"] for c in op.conductors}
    feeder: dict[int, Any] = {}
    def cname(cid: str) -> str:
        c = ctx.comp_by_id.get(cid)
        return (c.name if c and c.name else cid)
    for pid, idx in ctx.protected_by.items():
        pd = pds.get(pid)
        for i in idx:
            feeder[i] = pd
            c = conds[i]
            f = gauge_fit(c, pd, cname(pid), cfg) if pd else None
            if f:  # the same sentence as the check rule gauge-protection
                put(f"conductor:{c.id}", "error", f.detail, f"component:{pid}", f.title)
                put(f"component:{pid}", "error", f.detail, f"component:{pid}", f.title)
    for i, c in enumerate(conds):
        a, awg = cur.get(c.id, 0.0), c.awg
        if awg is None: continue
        lim = tables.max_rating(awg, "breaker", cfg)
        pd = feeder.get(i)
        if lim and a > lim:
            why = f"{c.label} carries {a:.1f} A, more than {awg} AWG may carry ({lim:g} A)"
            put(f"conductor:{c.id}", "error", why, f"component:{pd.id}" if pd else None, why if pd else "")
            continue
        if not (pd and pd.rating_a): continue
        gauges = _table(pd.kind, cfg)
        order = [g for g, _ in gauges]
        if awg not in order: continue
        have = order.index(awg)
        # a wire is far heavier than needed when the gauge two steps thinner is still allowed for its protector
        if have >= 2 and gauges[have - 2][1] >= pd.rating_a:
            k = next(j for j, (_, mx) in enumerate(gauges) if mx >= pd.rating_a)
            put(f"conductor:{c.id}", "warn", f"{c.label} is {awg} AWG and carries {a:.2f} A behind the {device_name(pd, cname(pd.id))}; {gauges[k][0]} AWG would do")
    warn = float(d.get("breaker_warn_loading", 0.8))
    for p in op.protective:
        key, ld, r = f"component:{p['id']}", p["loading"], p["rating_A"]
        if p["trips"]:
            put(key, "error", f"{cname(p['id'])} trips: {p['current_A']:.1f} A through its {r:g} A rating" + (f" (in {p['trip_s']:.2g} s)" if p["trip_s"] else ""),
                f"trip:{p['id']}", f"{cname(p['id'])} trips")
        elif ld is not None and ld > 1: put(key, "error", f"{cname(p['id'])} is undersized: {p['current_A']:.1f} A is above its {r:g} A rating", key,
                                             f"{cname(p['id'])} is undersized")
        elif ld is not None and ld >= warn: put(key, "warn", f"{cname(p['id'])} carries {p['current_A']:.1f} A, {100 * ld:.0f} % of its {r:g} A rating", key,
                                                f"{cname(p['id'])} is nearly full")
    unfed = set(op.unpowered)
    for ld in op.loads:   # powered, but below its minimum: a real fault
        if not ld["off"] and ld["powered"] is False and ld["voltage_V"] >= 0.5:
            put(f"component:{ld['component']}", "error", f"{cname(ld['component'])} gets {ld['voltage_V']:.2f} V, below its minimum {ld['v_min']:g} V")
    off, offg, notes = pf.account(sm, op, pl, cname)
    for key_, it_ in off.items(): items.setdefault(key_, it_)
    errors = sum(x["status"] == "error" for x in items.values())
    trips = sum(p["trips"] for p in op.protective)
    problems = len(groups)
    used = [u["name"] for u in pl["usable"]] + [str(x.get("name") or x["id"]) for x in sources or []]
    assumed = any(u["assumed"] for u in pl["usable"])
    dark = sum(len(g["objects"]) for g in offg)
    text = f"{len(used)} source{'s' * (len(used) != 1)} used ({', '.join(used)}){', voltage assumed from the sheet' if assumed else ''}" \
        + "".join(f"; {n}" for n in notes) + f". {problems} problem{'s' * (problems != 1)}, {trips} trip{'s' * (trips != 1)}" \
        + (f", {dark} part{'s' * (dark != 1)} unpowered" if dark else "") + "."
    if op.missing: text = "Cannot simulate: " + "; ".join(op.missing)
    elif not op.converged: text = f"The simulation did not converge: {op.message}"
    return dict(ok=op.converged and not op.missing and not errors,
                summary=dict(problems=problems, trips=trips, unpowered=len(unfed), off=dark, text=text, groups=list(groups.values()) + offg),
                buses=[dict(id=b["id"], voltage_V=round(b["voltage_V"], 4), nominal_V=b["nominal_V"], powered=b["powered"]) for b in op.buses],
                breakers=[dict(id=p["id"], current_A=round(p["current_A"], 4), rating_A=p["rating_A"], loading=p["loading"], trips=p["trips"])
                          for p in op.protective],
                items=items, assumptions=[f"{a.what}: {a.note} ({a.provenance})" for a in op.assumptions],
                sources=pl["usable"], assumed=assumed, switches=pf.switches(sm, cname))
