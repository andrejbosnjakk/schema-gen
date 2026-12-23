"""The contacts and coil of a switch or relay (D132): from its part data, else from what the wire sheet writes at its terminals
("terminal 21 (pole 2, NC)", "terminal 86 (coil +)", "terminal 87 (contact out)"). What neither says stays unknown: two terminals are never
paired because they happen to be next to each other in the list."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from .model import Component, Contact

COIL = re.compile(r"\bcoil\b\s*([+-]|A1|A2)?", re.I)
POLE = re.compile(r"\bpole\s*(\w+)", re.I)
ROLES = (("com", re.compile(r"\b(com|common|contact in)\b", re.I)), ("nc", re.compile(r"\b(nc|normally closed)\b", re.I)),
         ("no", re.compile(r"\b(no|on|normally open|contact out)\b", re.I)))


@dataclass
class Contacts:
    """Contacts and coil terminals as "CONNECTOR.PIN"; `unknown`: the wired terminals whose place in the part nothing tells."""
    contacts: list[Contact] = field(default_factory=list)
    coil: tuple[str, str] | None = None
    unknown: list[str] = field(default_factory=list)


def _cells(ctx: Any, comp: Component) -> dict[str, str]:
    """Wired terminal -> the text of its cell in the sheet (the texts of all its wires), in wire order."""
    out: dict[str, str] = {}
    for i, e in ctx.net.by_dev.get(comp.raw, []):
        c = ctx.m.conductors[i]
        t = c.end(e)
        cell = (c.extra.get("readable") or {}).get("from" if e == 1 else "to") or ""
        k = f"{t.connector}.{t.pin}" if t.pin else t.connector
        out[k] = f"{out.get(k, '')} {cell}".strip().replace("\u2212", "-").replace("\u2013", "-")
    return out


def _coil(cells: dict[str, str]) -> tuple[str, str] | None:
    """The two coil terminals, + first; one wired terminal has "" for the other."""
    m = {k: COIL.search(f"{k.replace('.', ' ')} {s}") for k, s in cells.items()}
    ks = [k for k, x in m.items() if x]
    if not ks or len(ks) > 2: return None
    minus = [k for k in ks if (m[k][1] or "").upper() in ("-", "A2")]  # type: ignore[index]
    if len(ks) == 1: return ("", ks[0]) if minus else (ks[0], "")
    return (ks[1], ks[0]) if ks[0] in minus else (ks[0], ks[1])


def _contact(ks: list[str], cells: dict[str, str], alone: bool) -> Contact | None:
    """One pole's contact from its terminals: by the roles written at them, else (`alone`: the part has no other contact terminal) the two ends."""
    role: dict[str, list[str]] = defaultdict(list)
    for k in ks:
        s = f"{cells[k]} {k.rpartition('.')[2]}"
        role[next((r for r, p in ROLES if p.search(s)), "")].append(k)
    if len(ks) == 2:
        if len(role["nc"]) == 2 or (len(role["nc"]) == 1 and not role["no"]):     # a normally closed pair (11-12): both ends say NC, or one does
            nc = role["nc"][-1]
            return Contact(com=next(k for k in ks if k != nc), nc=nc)
        if role["com"] and not role[""] and len(role["com"]) == 1: return Contact(a=role["com"][0], b=next(k for k in ks if k != role["com"][0]))
        return Contact(a=ks[0], b=ks[1]) if alone or not role[""] else None
    if len(ks) == 3 and all(len(role[r]) == 1 for r in ("com", "no", "nc")): return Contact(com=role["com"][0], no=role["no"][0], nc=role["nc"][0])
    return None


def of(ctx: Any, comp: Component) -> Contacts:
    """The contacts of a switch or relay (see the module); part data wins."""
    cells = _cells(ctx, comp)
    p = ctx.part_of(comp.raw)
    out = Contacts()
    if p and (p.contacts or p.coil):
        out.contacts, out.coil = list(p.contacts), (p.coil.a1, p.coil.a2) if p.coil else None
        used = {x for c in out.contacts for x in (c.a, c.b, c.com, c.no, c.nc)} | set(out.coil or ())
        out.unknown = [k for k in cells if k not in used]
        return out
    out.coil = _coil(cells) if comp.kind == "relay" else None
    rest = [k for k in cells if k not in (out.coil or ())]
    poles: dict[str, list[str]] = defaultdict(list)
    for k in rest:
        m = POLE.search(cells[k])
        poles[m[1] if m else ""].append(k)
    for n, ks in poles.items():
        c = _contact(ks, cells, alone=bool(n) or len(poles) == 1)
        if c: out.contacts.append(c)
        else: out.unknown += ks
    return out
