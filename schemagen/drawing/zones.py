"""Zone boundaries on a sheet of the wiring manual (D125): a dashed vertical line through every disconnect whose two halves
face different zones (ConnectorHalf.zone), split between the halves, with the zone codes on either side at the top. The
layout is not banded by zone: a part whose zone is the other side's is counted (`wrong`) and named in the notes."""
from __future__ import annotations

from typing import Any

from . import symbols as S
from .style import SIZE, areas

MERGE = 8.0       # mm: lines of disconnects closer than this are drawn once
CLEAR = 1.0       # mm: a line stops this far from a part, a flag or a text and goes on behind it
SHORT = 4.0       # mm: a piece of line shorter than this between two of them is left out

Box = tuple[float, float, float, float]


def _boxes(sh: dict[str, Any]) -> list[Box]:
    """(x0, y0, x1, y1) of everything on the sheet that a zone line or code may not touch: parts, flags and texts."""
    return [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for k in ("symbols", "flags", "texts") for b in sh.get(k, [])]


def _pieces(x: float, y1: float, y2: float, boxes: list[Box]) -> list[tuple[float, float]]:
    """The stretches of the vertical line at x from y1 to y2 that touch none of the boxes."""
    out, y = [], y1
    for a, b in sorted((t - CLEAR, d + CLEAR) for l, t, r, d in boxes if l - CLEAR < x < r + CLEAR):
        if a > y: out.append((y, min(a, y2)))
        y = max(y, b)
        if y >= y2: break
    if y < y2: out.append((y, y2))
    return [p for p in out if p[1] - p[0] >= SHORT]


def _codes(sh: dict[str, Any], x: float, zl: str, zr: str, y0: float, y1: float, boxes: list[Box]) -> list[Any]:
    """The two zone codes beside the line at x, at the first height from the top where neither touches a part, a flag, a text or a wire."""
    segs = [(min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])) for w in sh.get("wires", []) for p, q in zip(w["points"], w["points"][1:])]
    near = [*boxes, *segs]
    hit = lambda t: any(t["x"] < b[2] + 0.5 and b[0] - 0.5 < t["x"] + t["w"] and t["y"] < b[3] + 0.5 and b[1] - 0.5 < t["y"] + t["h"] for b in near)  # noqa: E731
    at = lambda y: [S.text(zl, x - 2.0, y, "right", "caption", SIZE), S.text(zr, x + 2.0, y, "left", "caption", SIZE)]  # noqa: E731
    y = y0
    while y < y1:
        ts = at(y)
        if not any(map(hit, ts)): return ts
        y += 2.5
    return at(y0)


def boundaries(st: Any, sh: dict[str, Any]) -> list[tuple[float, str, str, tuple[float, float]]]:
    """(x, left zone, right zone, (box top, box bottom)) of every disconnect on the sheet between two different zones."""
    half = {(con.id, h.name): h.zone for con in st.m.connectors for h in con.halves}
    out: list[tuple[float, str, str, tuple[float, float]]] = []
    for s in sh["symbols"]:
        if s["kind"] != "harness": continue
        cid = s["model"].removeprefix("connector:")
        sides: dict[str, str] = {}
        for a in s["anchors"]:
            parts = a["model"].removeprefix("pin:").split("/")
            if len(parts) == 3: sides.setdefault(a["side"], half.get((cid, parts[1]), ""))
        zl, zr = sides.get("L", ""), sides.get("R", "")
        if zl and zr and zl != zr: out.append((s["x"] + s["w"] / 2, zl, zr, (s["y"], s["y"] + s["h"])))
    return sorted(out)


def overlay(st: Any, sh: dict[str, Any], size: str) -> str:
    """Adds the zone lines and codes to the sheet (rules, texts); returns its note ("" without lines), naming the parts
    drawn on the wrong side of a line."""
    ax, ay, _, ah = areas(size)["area"]
    wide = [r["y1"] for r in sh.get("rules", []) if r.get("kind") == "line" and r["y1"] == r["y2"] and r["x2"] - r["x1"] > 200]
    bottom = (min(wide) - 3.0) if wide else ay + ah
    lines: list[tuple[float, str, str, tuple[float, float]]] = []
    for b in boundaries(st, sh):
        if lines and b[0] - lines[-1][0] < MERGE: continue
        lines.append(b)
    zone = {c.id: c.zone for c in st.m.components}
    wrong: list[str] = []
    for x, zl, zr, _ in lines:
        codes = _codes(sh, x, zl, zr, ay + 2.5, bottom, _boxes(sh))
        sh["texts"] += codes
        sh["rules"] += [dict(kind="line", stroke="thin", dash=True, x1=x, y1=a, x2=x, y2=b) for a, b in _pieces(x, ay, bottom, _boxes(sh))]
        for s in sh["symbols"]:
            z = zone.get(s["model"].partition(":")[2], "") if s["model"].startswith("component:") else ""
            if (z == zl and s["x"] + s["w"] > x) or (z == zr and s["x"] < x): wrong.append(s["model"].partition(":")[2])  # across the line or beyond
    if not lines: return ""
    bad = sorted(set(wrong))
    return "Dashed: zone boundary at a disconnect." + (f" On the other side of it in the aircraft: {', '.join(bad)}." if bad else "")
