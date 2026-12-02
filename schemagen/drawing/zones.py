"""Zone boundaries on a sheet of the wiring manual (D125): a dashed vertical line through every disconnect whose two halves
face different zones (ConnectorHalf.zone), split between the halves, with the zone codes on either side at the top. The
layout is not banded by zone: a part whose zone is the other side's is counted (`wrong`) and named in the notes."""
from __future__ import annotations

from typing import Any

from . import symbols as S
from .style import SIZE, areas

MERGE = 8.0       # mm: lines of disconnects closer than this are drawn once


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
    for x, zl, zr, (top, bot) in lines:
        for y1, y2 in ((ay, top), (bot, bottom)):
            if y2 - y1 > 1: sh["rules"].append(dict(kind="line", stroke="thin", dash=True, x1=x, y1=y1, x2=x, y2=y2))
        sh["texts"].append(S.text(zl, x - 2.0, ay + 2.5, "right", "caption", SIZE))
        sh["texts"].append(S.text(zr, x + 2.0, ay + 2.5, "left", "caption", SIZE))
        for s in sh["symbols"]:
            z = zone.get(s["model"].partition(":")[2], "") if s["model"].startswith("component:") else ""
            if (z == zl and s["x"] + s["w"] > x) or (z == zr and s["x"] < x): wrong.append(s["model"].partition(":")[2])  # across the line or beyond
    if not lines: return ""
    bad = sorted(set(wrong))
    return "Dashed: zone boundary at a disconnect." + (f" On the other side of it in the aircraft: {', '.join(bad)}." if bad else "")
