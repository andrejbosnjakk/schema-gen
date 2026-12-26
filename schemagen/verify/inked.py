"""What the ink of a sheet says beyond which pin a wire ends on: which terminals a drawn contact joins and whether it is closed, which are on a coil, and
whether two wires share a line or a wire runs through a part. A technician reads these from the picture, not from the pin numbers or the table, and a
sheet can have every pin number right and still show a false circuit. Read from the PDF's lines, circles and boxes; nothing of the engine."""
from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from .parse import TOL, SheetObs, WireObs, _eq, _on_seg
from .pdfread import Index, Outline, Pt, Sheet, _span
from .roles import Role, together

if TYPE_CHECKING: from .check import Drawing

Key = tuple[str, str]
SHARE = 0.5       # mm: a stretch two wires share that is longer than this reads as one line


def _circles(pg: Sheet) -> list[Pt]:
    """The open circles of contacts: small white closed paths as wide as they are high."""
    return [((o.x0 + o.x1) / 2, (o.y0 + o.y1) / 2) for o in pg.outlines if 1.2 <= o.x1 - o.x0 <= 2.4 and abs((o.x1 - o.x0) - (o.y1 - o.y0)) < 0.1]


def _landing(pg: Sheet, p: Pt, circles: list[Pt]) -> tuple[Pt | None, Outline | None]:
    """Where the lead from point p goes: along straight lines that meet end to end or at a dot, up to the first contact circle or the edge of a box."""
    segs = [(a, b) for a, b, _, st in pg.segs if st and (abs(a[0] - b[0]) <= TOL or abs(a[1] - b[1]) <= TOL)]
    boxes = [o for o in pg.outlines if o.x1 - o.x0 >= 6]
    todo, seen = [p], [p]
    while todo:
        q = todo.pop()
        c = next((c for c in circles if _eq(c, q)), None)
        if c: return c, None
        box = next((o for o in boxes if q != p and min(abs(q[0] - o.x0), abs(q[0] - o.x1)) <= TOL and o.y0 - TOL <= q[1] <= o.y1 + TOL), None)
        if box: return None, box
        for a, b in segs:
            far = [b] if _eq(a, q) else [a] if _eq(b, q) else [a, b, *(d for d in pg.dots if _on_seg(d, a, b))] if any(_eq(d, q) for d in pg.dots) and _on_seg(q, a, b) else []
            far += [d for d in pg.dots if far and _on_seg(d, a, b)]
            for f in far:
                if not any(_eq(f, s) for s in seen): seen.append(f); todo.append(f)
    return None, None


def _terminal(d: Drawing, comp: str, w: WireObs, toks: list[str]) -> Key | None:
    """The terminal of `comp` the wire list puts this wire on (by its label; a wire with both ends on the part: the one whose pin is printed)."""
    c = d.by_label.get(w.labels[0]) if w.labels else None
    ks = [t[1:] for t in (c.a, c.b) if t[0] == comp] if c else []
    if len(set(ks)) > 1: ks = [k for k in ks if (k[1] or k[0]) in toks]
    return ks[0] if ks else None


def _printed(pg: Sheet, lead_end: Pt, rs: dict[Key, Role]) -> Key | None:
    """The terminal whose name is printed at the outer end of a lead that carries no wire."""
    near = [r.s for r in pg.runs if -0.5 <= lead_end[1] - r.bot <= 3.5 and (abs(r.x0 - lead_end[0]) <= 2.2 or abs(r.x1 - lead_end[0]) <= 2.2)]
    return next((k for k in rs for s in near if s in (k[1] or k[0], " ".join(x for x in k if x))), None)


def _word(k: Key) -> str: return " ".join(x for x in k if x)


def _listed(d: Drawing, pg: Sheet, box: Outline, comp: str) -> bool:
    """The box is the part as a list of its terminals: the part's name stands inside it (or inside the box around it), above the rows. It says nothing about contacts, so
    nothing wrong; a switch symbol has its name below."""
    around = [o for o in pg.outlines if o.x0 <= box.x0 + 0.1 and o.x1 >= box.x1 - 0.1 and o.y0 <= box.y0 + 0.1 and o.y1 >= box.y1 - 0.1 and o.x1 - o.x0 < 200]
    for o in around:
        inside = sorted((r for r in pg.runs if o.x0 <= r.x0 and r.x1 <= o.x1 + 0.2 and o.y0 <= r.top and r.bot <= o.y1), key=lambda r: r.top)
        for i, r in enumerate(inside):
            if r.top > o.y0 + 12: break
            if d.ex.lead(r.s)[0] == comp: return True
            text, last = r.s, r                              # a long name goes on over the lines below it, from the same edge
            for q in inside[i + 1:]:
                if q.top - last.top > 6: break
                if abs(q.x0 - r.x0) > 0.5 or q.top - last.top < 1: continue
                text, last = f"{text} {q.s}", q
                if d.ex.lead(text)[0] == comp: return True
    return False


def contacts(d: Drawing, sh: SheetObs) -> None:
    """Every contact and coil drawn on a sheet against what the wire list says of the terminals on it (kind `contact`)."""
    pg, all_roles = sh.page, d.ex.roles
    circles = _circles(pg)
    at: dict[Pt, tuple[str, Key]] = {}                       # contact circle -> the terminal whose wire arrives there
    comps: dict[Pt, str] = {}
    for w in sh.wires:
        for e in w.ends:
            if e.kind not in ("pin", "node") or e.comp not in all_roles: continue
            k = _terminal(d, e.comp, w, e.toks)
            if k is None: continue                           # the ends check reports a wire that is not of this part
            rs = all_roles[e.comp]
            role = rs.get(k, Role(""))
            q, box = _landing(pg, e.p, circles)
            name = f"{d.ex.display.get(e.comp, e.comp)} {_word(k)} (wire {w.labels[0]})"
            if q is not None:
                if role.what == "coil": d.add("contact", f"{name} is a coil terminal, drawn on a contact", sh.n)
                if at.get(q, (e.comp, k)) != (e.comp, k): d.add("contact", f"{name} and {_word(at[q][1])} are drawn on one side of a contact", sh.n)
                at[q] = (e.comp, k)
                comps[q] = e.comp
            elif box is not None:
                coil = abs(box.y1 - box.y0 - 5) < 0.3        # the coil's box is flat; the box of terminals nobody described is higher
                if coil and role.what != "coil": d.add("contact", f"{name} is not a coil terminal, drawn on the coil", sh.n)
                if not coil and role.what == "coil":
                    if _listed(d, pg, box, e.comp): d.add("contact_not_shown", f"{name} is a coil terminal; the box it is drawn on shows the terminals only", sh.n)
                    else: d.add("contact", f"{name} is a coil terminal, not drawn on a coil", sh.n)
                if role.what != "coil" and any(j != k and not together(rs, k, j) for j in rs):
                    if _listed(d, pg, box, e.comp): d.add("contact_not_shown", f"{name} belongs to a contact; the box it is drawn on shows the terminals only", sh.n)
                    else: d.add("contact", f"{name} belongs to a contact, drawn without one", sh.n)
    done: set[Pt] = set()
    for q, comp in comps.items():
        left = next((c for c in circles if abs(c[1] - q[1]) <= 5.3 and 11 <= q[0] - c[0] <= 13 and _blade(pg, c)), q)
        if left in done: continue
        done.add(left)
        right = [c for c in circles if abs(c[1] - left[1]) <= 5.3 and 11 <= c[0] - left[0] <= 13]
        tip = _blade(pg, left)
        rs = all_roles[comp]
        what = d.ex.display.get(comp, comp)
        if tip is None or not right: d.add("contact", f"{what}: a contact is drawn without its blade or its other side", sh.n); continue
        side: dict[Pt, Key] = {}
        for c in (left, *right):
            if c in at: side[c] = at[c][1]
            else:
                k = _printed(pg, _outer(pg, c, -1 if c == left else 1), rs)
                if k: side[c] = k
        if left not in side: continue
        a = side[left]
        shut = [c for c in right if abs(c[0] - tip[0]) <= 0.5 and abs(c[1] - tip[1]) <= 0.5]
        for c in right:
            if c not in side: continue
            b = side[c]
            why = together(rs, a, b)
            if why: d.add("contact", f"{what}: a contact is drawn between {_word(a)} and {_word(b)}, but {why}", sh.n); continue
            nc = "nc" in (rs.get(a, Role("")).way, rs.get(b, Role("")).way)
            relay = d.ex.kind.get(comp) == "relay"
            if len(right) == 1 or relay:
                if nc and c not in shut: d.add("contact", f"{what}: the contact {_word(a)} to {_word(b)} is normally closed, drawn open", sh.n)
                if not nc and c in shut: d.add("contact", f"{what}: the contact {_word(a)} to {_word(b)} is open at rest, drawn closed", sh.n)
    for q in {q for q in at if q in done}: at.pop(q)


def _blade(pg: Sheet, c: Pt) -> Pt | None:
    """The far end of the line that leaves the circle c to the right and ends at or near the other side of the contact."""
    for a, b, _, _ in pg.segs:
        for p, q in ((a, b), (b, a)):
            if _eq(p, c) and 9 <= q[0] - c[0] <= 13 and abs(q[1] - c[1]) <= 5.3: return q
    return None


def _outer(pg: Sheet, c: Pt, way: int) -> Pt:
    """The outer end of the lead that arrives at circle c from the left (-1) or the right (1)."""
    for a, b, _, _ in pg.segs:
        for p, q in ((a, b), (b, a)):
            if _eq(p, c) and abs(q[1] - c[1]) <= TOL and (q[0] - c[0]) * way > 0.5: return q
    return c


def lines(d: Drawing, sh: SheetObs) -> None:
    """Two different wires on one line (kind `overlap`), and a wire that runs through a part or a flag (kind `through`)."""
    rows: dict[tuple[bool, int], list[tuple[float, float, float, WireObs]]] = defaultdict(list)
    for w in sh.wires:
        for a, b in zip(w.pts, w.pts[1:]):
            flat = abs(a[1] - b[1]) <= TOL
            if not flat and abs(a[0] - b[0]) > TOL: continue
            at, lo, hi = (a[1], *sorted((a[0], b[0]))) if flat else (a[0], *sorted((a[1], b[1])))
            for k in (round(at), round(at) + 1): rows[(flat, k)].append((at, lo, hi, w))
    seen: set[tuple[int, int]] = set()
    for segs in rows.values():
        for i, (at, lo, hi, w) in enumerate(segs):
            for at2, lo2, hi2, v in segs[i + 1:]:
                if v is w or abs(at - at2) > 0.4 or min(hi, hi2) - max(lo, lo2) <= SHARE or w.labels[:1] == v.labels[:1] != []: continue
                pair = (min(w.j, v.j), max(w.j, v.j))
                if pair in seen: continue
                seen.add(pair)
                d.add("overlap", f"wires {'/'.join(w.labels) or '?'} and {'/'.join(v.labels) or '?'} are drawn on one line for {min(hi, hi2) - max(lo, lo2):.0f} mm", sh.n)
    circles = _circles(sh.page)
    parts: list[tuple[float, float, float, float]] = [(o.x0, o.y0, o.x1, o.y1) for o in sh.page.outlines if o.x1 - o.x0 >= 6 and o.y1 - o.y0 >= 3 and o.y1 <= sh.strip[1] + TOL]
    parts += [(c[0], c[1] - 1.0, c[0] + 12, c[1] + 1.0) for c in circles if any(11 <= q[0] - c[0] <= 13 and abs(q[1] - c[1]) <= 5.3 for q in circles)]        # between the two sides of a contact
    part_at = Index(parts, lambda r: r)
    for w in sh.wires:
        if any(_enters(a, b, r) for a, b in zip(w.pts, w.pts[1:]) for r in part_at.near(*_span(a, b))): d.add("through", f"wire {'/'.join(w.labels) or '?'} runs through a part or a flag", sh.n)


def _enters(a: Pt, b: Pt, r: tuple[float, float, float, float]) -> bool:
    """The segment a-b has a stretch inside the box r (an end on its edge is outside)."""
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    return x0 < r[2] - 0.4 and x1 > r[0] + 0.4 and y0 < r[3] - 0.4 and y1 > r[1] + 0.4


