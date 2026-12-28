"""The zone pages of the wiring manual (1.3b goal 3): a zone map (the zones in plan view, nose left, with a numbered link for every pair
of zones a disconnect or a pass-through joins), the disconnect table (per harness connector: the zone of each half, pins used and spare,
the bundles on each side, the sub-systems through it; then the pass-throughs with the wires through each) and the zone crossings to
resolve (the zone-crossing and disconnect-zone-mismatch findings in words). Pages are sheets of a geometry, as toc.sheets."""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from ..app.workspace import _natural
from ..core.wdm import pass_throughs
from . import symbols as S
from .geometry import SHEETS
from .style import SIZE, areas, dims, fit, wrap_all

ROW = 4.5
Page = dict[str, Any]


# ---------------------------------------------------------------- data
def zones(st: Any) -> list[tuple[str, str]]:
    """(code, name) of every zone: `zones:` in its order, then codes only the model uses."""
    cfg = dict(st.cfg.zones or {})
    used = {c.zone for c in st.m.components if c.zone} | {h.zone for con in st.m.connectors for h in con.halves if h.zone}
    return [(str(k), str((v or {}).get("name", "")) if isinstance(v, dict) else "") for k, v in cfg.items()] + \
        [(z, "") for z in sorted(used - set(map(str, cfg)), key=_natural)]


def links(st: Any) -> list[dict[str, Any]]:
    """A link per pair of zones joined by a disconnect (a harness connector whose halves face the two) or a pass-through:
    {zones: (a, b), disconnects: [ids], passes: [(id, name, open)]}, in zone order."""
    order = {z: i for i, (z, _) in enumerate(zones(st))}
    key = lambda a, b: tuple(sorted((a, b), key=lambda z: order.get(z, len(order))))  # noqa: E731
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for con in sorted(st.m.connectors, key=lambda c: _natural(c.id)):
        hz = [h.zone for h in con.halves]
        if len(hz) == 2 and all(hz) and hz[0] != hz[1]:
            out.setdefault(key(*hz), dict(disconnects=[], passes=[]))["disconnects"].append(con.id)
    raw = st.cfg.raw.get("pass_throughs") or {}
    for zs, (pid, opened) in pass_throughs(st.cfg.raw).items():
        out.setdefault(key(*zs), dict(disconnects=[], passes=[]))["passes"].append((pid, str((raw.get(pid) or {}).get("name", "")), opened))
    return [dict(zones=k, **v) for k, v in sorted(out.items(), key=lambda kv: (order.get(kv[0][0], 99), order.get(kv[0][1], 99)))]


def disconnects(st: Any) -> list[dict[str, Any]]:
    """Per harness connector: id, name, halves [(name, zone, bundles)], pins used, spare (None when the pin count is not known), sub-systems."""
    out = []
    for con in sorted(st.m.connectors, key=lambda c: _natural(c.id)):
        used: set[str] = set()
        bundles: dict[str, set[str]] = defaultdict(set)
        subs: set[str] = set()
        for c in st.m.conductors:
            for t in (c.from_, c.to):
                if t.device != con.raw: continue
                used.add(t.pin or f"{t.connector}?")
                if c.bundle_id: bundles[t.connector].add(c.bundle_id)
                if c.owner: subs.add(c.owner)
        halves = [(h.name, h.zone, sorted(bundles[h.name], key=_natural)) for h in con.halves]
        out.append(dict(id=con.id, name=con.name, halves=halves, used=len(used), spare=(con.pin_count - len(used)) if con.pin_count else None,
                        subsystems=sorted(subs, key=_natural)))
    return out


def passes(st: Any) -> list[dict[str, Any]]:
    """Per pass-through: id, name, zones, open, the labels of the wires through it."""
    raw = st.cfg.raw.get("pass_throughs") or {}
    out = []
    for zs, (pid, opened) in sorted(pass_throughs(st.cfg.raw).items(), key=lambda kv: _natural(kv[1][0])):
        out.append(dict(id=pid, name=str((raw.get(pid) or {}).get("name", "")), zones=list((raw.get(pid) or {}).get("zones") or sorted(zs)),
                        open=opened, wires=sorted((c.label or c.id for c in st.m.conductors if c.bundle_id == pid), key=_natural)))
    return out


def crossings(st: Any) -> list[tuple[str, str]]:
    """(finding, what to do) for every zone-crossing and disconnect-zone-mismatch finding."""
    from ..core.rules import run_rules
    return [(i.message, i.fix) for i in run_rules(st.m, st.cfg) if i.rule in ("zone-crossing", "disconnect-zone-mismatch")]


# ---------------------------------------------------------------- pages
def _sheet(info: dict[str, str], title: str, notes: list[str], n: int, of: int, texts: list[Any], rules: list[Any], size: str) -> Page:
    sh: Page = dict(n=n, of=of, size=size, w_mm=(dims(size) or SHEETS["A3"])[0], h_mm=(dims(size) or SHEETS["A3"])[1], grid_mm=5.0, symbols=[], wires=[], texts=texts, flags=[], rules=rules)  # noqa: E501
    sh.update(S.furniture(dict(info, title=title, scope="book"), size, n, of, [], notes))
    return sh


def table(info: dict[str, str], title: str, notes: list[str], cols: list[tuple[str, float]], rows: list[list[str]], size: str = "A3",
          top: float = 0.0, head: tuple[list[Any], list[Any]] | None = None) -> list[Page]:
    """Rows of text cells under a header row, cells wrapped to their column, on as many pages as needed. `top`: mm used on the first
    page above the table by `head` (texts, rules) that go on it."""
    ax, ay, aw, ah = areas(size)["area"]
    xs = [ax + sum(w for _, w in cols[:i]) for i in range(len(cols))]
    right = ax + sum(w for _, w in cols)
    pgs: list[tuple[list[Any], list[Any]]] = []

    def start(y0: float) -> float:
        t, r = (list(head[0]), list(head[1])) if head and not pgs else ([], [])
        for (h, _), x in zip(cols, xs): t.append(S.text(h, x, y0 + ROW / 2, "left", "caption", SIZE))
        r.append(dict(kind="line", stroke="thin", x1=ax, y1=y0 + ROW, x2=right, y2=y0 + ROW))
        pgs.append((t, r))
        return y0 + ROW
    y = start(ay + top)
    for row in rows:
        cells = [wrap_all(str(v), w - 3, SIZE) or [""] for v, (_, w) in zip(row, cols)]
        h = ROW * max(len(c) for c in cells)
        if y + h > ay + ah: y = start(ay)
        t, r = pgs[-1]
        for c, x in zip(cells, xs):
            t += [S.text(line, x, y + ROW * (i + 0.5), "left", "pin", SIZE) for i, line in enumerate(c) if line]
        y += h
        r.append(dict(kind="line", stroke="thin", x1=ax, y1=y, x2=right, y2=y))
    if not rows: pgs[-1][0].append(S.text("None.", ax, y + ROW / 2, "left", "pin", SIZE))
    return [_sheet(info, title, notes, n, len(pgs), t, r, size) for n, (t, r) in enumerate(pgs, 1)]


def _boxes(st: Any, zs: list[tuple[str, str]], ls: list[dict[str, Any]], size: str) -> dict[str, tuple[float, float, float, float]]:
    """Zone code -> (x, y, w, h) on the map: by `zones: xy` (metres: x along the fuselage, y to the right) when every zone has one; else
    a row in `zones:` order, nose left, with a zone named like a wing below the row (a right wing above), under the zone it joins."""
    ax, ay, aw, _ = areas(size)["area"]
    cfg = st.cfg.zones or {}
    xy = {z: (cfg.get(z) or {}).get("xy") for z, _ in zs}
    if zs and all(isinstance(v, (list, tuple)) and len(v) >= 2 for v in xy.values()):
        xs, ys = [float(v[0]) for v in xy.values()], [float(v[1]) for v in xy.values()]  # type: ignore[index]
        w, h = 36.0, 16.0
        sx = (aw - w) / ((max(xs) - min(xs)) or 1)
        sy = min(sx, 90.0 / ((max(ys) - min(ys)) or 1))
        return {z: (ax + (float(v[0]) - min(xs)) * sx, ay + 20 + (float(v[1]) - min(ys)) * sy, w, h) for z, v in xy.items()}  # type: ignore[index]
    wing = [z for z, n in zs if re.search(r"wing", n or z, re.I)]
    row = [z for z, _ in zs if z not in wing]
    n = max(len(row), 1)
    w = min(40.0, (aw - (n - 1) * 14.0) / n)
    gap = min(30.0, (aw - n * w) / (n - 1)) if n > 1 else 0.0
    far = sum(1 for lk in ls if all(z in row for z in lk["zones"]) and abs(row.index(lk["zones"][0]) - row.index(lk["zones"][1])) > 1)
    right = any(re.search(r"right", nm, re.I) for z, nm in zs if z in wing)
    h, y0 = 16.0, ay + 12.0 + 6.0 * far + (38.0 if right else 0.0)        # room above the row for the links over it, and a right wing
    out = {z: (ax + i * (w + gap), y0, w, h) for i, z in enumerate(row)}
    taken: set[tuple[str, int]] = set()
    for z in wing:
        nm = dict(zs).get(z, "")
        side = -1 if re.search(r"right", nm, re.I) else 1
        near = [b for lk in ls for a, b in (lk["zones"], lk["zones"][::-1]) if a == z and b in out and b in row]
        x = out[near[0]][0] if near else out[row[min(1, len(row) - 1)]][0] if row else ax
        k = 0
        while (z, k) in taken or any(abs(ox - (x + k * (w + 6))) < w and oy == y0 + side * 38 for ox, oy, _, _ in out.values()): k += 1
        out[z] = (x + k * (w + 6), y0 + side * 38, w, h)
        taken.add((z, k))
    return out


def zone_map(st: Any, info: dict[str, str], size: str = "A3") -> list[Page]:
    """The zone map page (and the rest of its link table on further pages when long)."""
    ax, ay, aw, _ = areas(size)["area"]
    zs, ls = zones(st), links(st)
    box = _boxes(st, zs, ls, size)
    texts: list[Any] = []
    rules: list[Any] = []
    for z, nm in zs:
        x, y, w, h = box[z]
        rules.append(dict(kind="rect", stroke="normal", x=x, y=y, w=w, h=h))
        texts.append(S.text(z, x + w / 2, y + h / 2 - (2.2 if nm else 0), "centre", "name", SIZE))
        if nm: texts.append(S.text(fit(nm, SIZE, w - 2), x + w / 2, y + h / 2 + 2.6, "centre", "part", SIZE))
    over = 0
    for n, lk in enumerate(ls, 1):
        a, b = (box[z] for z in lk["zones"])
        style = dict(stroke="normal") if lk["disconnects"] else dict(stroke="thin", dash=True) if all(o for _, _, o in lk["passes"]) else dict(stroke="thin")
        (xa, ya, wa, ha), (xb, yb, wb, hb) = sorted((a, b))
        if ya == yb and not any(xa + wa < x < xb and y == ya for x, y, _, _ in box.values()):  # side by side
            pts = [(xa + wa, ya + ha / 2), (xb, yb + hb / 2)]
        elif ya == yb:                                                          # same row, apart: over the top
            over += 1
            lift = ya - 6.0 * over
            pts = [(xa + wa / 2 + over, ya), (xa + wa / 2 + over, lift), (xb + wb / 2 - over, lift), (xb + wb / 2 - over, yb)]
        else:                                                                    # above or below
            (tx, ty, tw, th), (bx, by, bw, _) = sorted(((xa, ya, wa, ha), (xb, yb, wb, hb)), key=lambda r: r[1])
            lo, hi = max(tx, bx), min(tx + tw, bx + bw)                         # a straight drop where the boxes overlap, else centre to centre
            pts = [((lo + hi) / 2, ty + th), ((lo + hi) / 2, by)] if hi > lo else [(tx + tw / 2, ty + th), (bx + bw / 2, by)]
        rules.append(dict(kind="polyline", points=[list(p) for p in pts], fill="none", **style))
        (x1, y1), (x2, y2) = max(zip(pts, pts[1:]), key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        rules.append(dict(kind="circle", stroke="thin", fill="#fff", cx=mx, cy=my, r=2.6))
        texts.append(S.text(str(n), mx, my, "centre", "pin", 2.0 if n > 9 else SIZE))
    bottom = max(y + h for _, y, _, h in box.values()) if box else ay
    rows = [[str(n), f"{lk['zones'][0]} – {lk['zones'][1]}", ", ".join(lk["disconnects"]),
             "; ".join(f"{p} {nm}{' (open: no wall)' if o else ''}".strip() for p, nm, o in lk["passes"])] for n, lk in enumerate(ls, 1)]
    notes = ["Plan view, nose left. A numbered line joins two zones: solid, a disconnect (harness connector) on the boundary; thin, a pass-through "
             "(a feed-through with no connector); dashed, an open pass-through (no wall). The table under the map names them."]
    return table(info, "Zone map", notes, [("#", 10.0), ("ZONES", 40.0), ("DISCONNECTS", 120.0), ("PASS-THROUGHS", aw - 170.0)], rows, size,
                 top=bottom - ay + 12.0, head=(texts, rules))


def disconnect_pages(st: Any, info: dict[str, str], size: str = "A3") -> list[Page]:
    """The disconnect table, then the pass-throughs."""
    _, _, aw, _ = areas(size)["area"]
    rows = []
    for d in disconnects(st):
        hs = d["halves"] + [("", "", [])] * (2 - len(d["halves"]))
        side = lambda h: f"{h[0]}: {h[1] or 'no zone'}" if h[0] else ""  # noqa: E731
        rows.append([d["name"] or d["id"], side(hs[0]), side(hs[1]),
                     f"{d['used']} / {d['spare'] if d['spare'] is not None else '?'}", ", ".join(hs[0][2]) or "-", ", ".join(hs[1][2]) or "-",
                     ", ".join(d["subsystems"])])
    cols = [("DISCONNECT", 65.0), ("HALF 1: ZONE", 45.0), ("HALF 2: ZONE", 45.0), ("PINS USED / SPARE", 38.0), ("BUNDLES 1", 35.0), ("BUNDLES 2", 35.0),
            ("SUB-SYSTEMS THROUGH IT", aw - 263.0)]
    out = table(info, "Disconnects", ["Every harness connector: the zone each half faces, its pins (spare: ? when the pin count is not known), "
                                      "the bundles on each side and the sub-systems whose wires pass through it."], cols, rows, size)
    prow = [[p["id"], p["name"], " – ".join(p["zones"]), "open (no wall)" if p["open"] else "feed-through", ", ".join(p["wires"]) or "-"] for p in passes(st)]
    if prow:
        out += table(info, "Pass-throughs", ["Named feed-throughs between two zones with no connector (pass_throughs: in schemagen.yml). Their wires "
                                             "lie in the bundle of the same name; a closed one is named on the wire in the drawings."],
                     [("ID", 20.0), ("NAME", 70.0), ("ZONES", 30.0), ("KIND", 30.0), ("WIRES THROUGH IT", aw - 150.0)], prow, size)
    return out


def crossing_pages(st: Any, info: dict[str, str], size: str = "A3") -> list[Page]:
    """The zone crossings to resolve."""
    _, _, aw, _ = areas(size)["area"]
    return table(info, "Zone crossings to resolve", ["Wires between two zones with no disconnect or pass-through, and disconnect halves whose "
                                                     "wires lead into other zones than the one it faces."],
                 [("FINDING", 200.0), ("WHAT TO DO", aw - 200.0)], [list(r) for r in crossings(st)], size)


def _down(e: Any, dy: float) -> Any:
    """A text or a rule, dy lower."""
    return {**e, **{k: e[k] + dy for k in ("y", "y1", "y2", "cy") if k in e}, **({"points": [[x, y + dy] for x, y in e["points"]]} if "points" in e else {})}


def zone_pages(st: Any, info: dict[str, str], cross: bool = True) -> list[Page]:
    """The zone map, the disconnects, the pass-throughs and (`cross`) the zone crossings to resolve, one under the other: a table that has room under what is before
    it takes no page of its own. On A3, or on the largest sheet of the book (printed on A3 as well) when that saves a page."""
    return min((_zone_pages(st, info, cross, z) for z in ("A3", "500x355")), key=len)


def _zone_pages(st: Any, info: dict[str, str], cross: bool, size: str) -> list[Page]:
    ax, ay, _, ah = areas(size)["area"]
    low = lambda ts, rs: max([ay, *(r[k] for r in rs for k in ("y1", "y2") if k in r), *(t["y"] + t["h"] for t in ts)])  # noqa: E731
    out: list[tuple[list[str], str, list[Any], list[Any]]] = []            # (what is on the page, the note of the first, texts, rules)
    for p in [*zone_map(st, info, size), *disconnect_pages(st, info, size), *(crossing_pages(st, info, size) if cross else [])]:
        name, whole = p["title_block"]["title"], p["title_block"]["sheet"] == "1 of 1"
        note = " ".join(t["s"] for t in p["notes"] if t["s"] != "NOTES")
        top = low(*out[-1][2:]) + 2 * ROW if out else 0.0
        if out and whole and top + ROW + low(p["texts"], p["rules"]) <= 2 * ay + ah:
            names, _, texts, rules = out[-1]
            names.append(name)
            texts += [S.text(name, ax, top + ROW / 2, "left", "head", SIZE), *(_down(t, top + ROW - ay) for t in p["texts"])]
            rules += [_down(r, top + ROW - ay) for r in p["rules"]]
        else: out.append(([name], note, list(p["texts"]), list(p["rules"])))
    return [_sheet(info, names[0] if len(names) == 1 else "Zones", [first], n, len(out), texts, rules, size) for n, (names, first, texts, rules) in enumerate(out, 1)]  # noqa: E501
