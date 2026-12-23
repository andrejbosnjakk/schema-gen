"""What the wire list says about the inside of a switch or relay, and about the side of a CAN pair a wire is on: read here from the words of the sheet
(and the part data), not taken from core/contacts.py or the importer's wire class, so that a misreading there shows as a difference in the PDF."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

HUBS = ("breaker", "fuse", "switch", "relay", "terminator")      # kinds that may belong to no sub-system (D130)


@dataclass(frozen=True)
class Role:
    """A terminal of a switch or relay. what: coil, contact, or "" (the list does not say); pole: which contact ("" when no pole is named); way: com, no, nc or ""."""
    what: str
    pole: str = ""
    way: str = ""
    sign: str = ""


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+|[+-]", s.lower().replace("\u2212", "-").replace("\u2013", "-"))


def _role(cell: str, pin: str) -> Role:
    w = _words(cell)
    if "coil" in w:
        after = w[w.index("coil") + 1:][:1]
        return Role("coil", sign="-" if after in (["-"], ["a2"]) else "+" if after in (["+"], ["a1"]) else "")
    pole = next((b for a, b in zip(w, w[1:]) if a == "pole"), "")
    said = [x for x in [*w, *_words(pin)] if x not in ("terminal", "pin", "pole", pole)]
    pair = set(zip(said, said[1:]))
    way = "nc" if "nc" in said or ("normally", "closed") in pair else "no" if {"no", "on"} & set(said) or {("normally", "open"), ("contact", "out")} & pair else \
        "com" if {"com", "common"} & set(said) or ("contact", "in") in pair else ""
    return Role("contact" if pole or way else "", pole, way)


def roles(ctx: Any, comp: Any) -> dict[tuple[str, str], Role]:
    """Terminal (connector, pin) -> Role for a switch or relay: the part data when it lists contacts or a coil, else the words at its terminals."""
    cells: dict[tuple[str, str], str] = {}
    for i, e in ctx.net.by_dev.get(comp.raw, []):
        c = ctx.m.conductors[i]
        t = c.end(e)
        k = (t.connector, t.pin)
        cells[k] = f"{cells.get(k, '')} {(c.extra.get('readable') or {}).get('from' if e == 1 else 'to') or ''}"
    part = ctx.part_of(comp.raw)
    if part and (part.contacts or part.coil):
        key: dict[str, tuple[str, str]] = {f"{a}.{b}" if b else a: (a, b) for a, b in cells}
        out = {k: Role("") for k in cells}
        split = lambda s: key.get(s) or ((s.rpartition(".")[0], s.rpartition(".")[2]) if "." in s else (s, ""))  # noqa: E731
        for n, c in enumerate(part.contacts, 1):
            for way, s in (("com", c.com or c.a), ("no", c.no or c.b), ("nc", c.nc)):
                if s: out[split(s)] = Role("contact", f"part {n}", way)
        if part.coil:
            for sign, s in (("+", part.coil.a1), ("-", part.coil.a2)):
                if s: out[split(s)] = Role("coil", sign=sign)
        return out
    out = {k: _role(s, k[1] or k[0]) if comp.kind == "relay" or "coil" not in _words(s) else Role("") for k, s in cells.items()}
    if comp.kind == "relay":      # a terminal named `coil` whose cell does not repeat it
        for k in out:
            if k[0].strip().lower() == "coil" and out[k].what != "coil": out[k] = Role("coil", sign=k[1] if k[1] in "+-" else "")
    return out


def together(rs: dict[tuple[str, str], Role], a: tuple[str, str], b: tuple[str, str]) -> str:
    """"" when the list says terminals a and b are the two sides of one contact; else what speaks against it."""
    ra, rb = rs.get(a, Role("")), rs.get(b, Role(""))
    if "coil" in (ra.what, rb.what): return "one of them is a coil terminal"
    if ra.pole != rb.pole: return "they are of two poles" if ra.pole and rb.pole else "only one of them names a pole"
    if ra.pole:
        if len([1 for r in rs.values() if r.pole == ra.pole]) == 2 or "com" in (ra.way, rb.way): return ""
        return "neither is the pole's common"
    free = [r for r in rs.values() if r.what != "coil" and not r.pole]
    if len(free) == 2: return ""                      # the part has no other contact terminal
    if len(free) == 3 and {r.way for r in free} == {"com", "no", "nc"}: return "" if "com" in (ra.way, rb.way) else "neither is the common"
    return "the wire list does not say which terminals belong together"


CAN = re.compile(r"CAN[ _-]*\d*[ _-]*([HL])(?![A-Za-z0-9])", re.I)


def can_side(c: Any) -> str:
    """H or L when every CAN name in the row (the wire's name and function, both devices, both terminals) that gives a side gives the same one, else ""."""
    rd = c.extra.get("readable") or {}
    said = {m.upper() for s in (c.name, c.func, c.from_.device, c.to.device, c.from_.pin, c.to.pin, rd.get("from"), rd.get("to")) for m in CAN.findall(str(s or ""))}
    return said.pop() if len(said) == 1 else ""
