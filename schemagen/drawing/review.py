"""The review edition of the wiring manual (1.3d): the manual's sheets wrapped in front and back matter for a reviewer from outside the team.
In order: a cover, how to read, the zone pages, the power distribution, the other sub-systems (in the order of `systems:`), what is still to be
assigned, the zone crossings to resolve (only when there are some) and the open findings. Every page says its sheet of the chapter and its page of
the book in the title block; the PDF has a bookmark per part, per chapter and per sheet. The pages here are built like the zone pages
(zonemap.py): texts and rules on an A3 sheet."""
from __future__ import annotations

from typing import Any

from ..core import wdm
from . import symbols as S
from . import zonemap as Z
from .geometry import SHEETS
from .style import SIZE, areas, wrap_all

Page = dict[str, Any]
SCOPE = "Design intent, not as-built."      # the cover's scope line when schemagen.yml has no `manual: {scope: ...}`
REVIEW = ("gauge-protection", "gauge-tbd", "component-unassigned", "owner-ambiguous")   # the warnings a reviewer must know


def _page(info: dict[str, str], title: str, texts: list[Any], rules: list[Any], wires: list[Any] | None = None, notes: list[str] | None = None) -> Page:
    sh: Page = dict(n=1, of=1, size="A3", w_mm=SHEETS["A3"][0], h_mm=SHEETS["A3"][1], grid_mm=5.0, symbols=[], wires=wires or [], texts=texts, flags=[],
                    rules=rules)
    sh.update(S.furniture(dict(info, title=title, scope="book"), "A3", 1, 1, [], notes or []))
    return sh


def _para(B: Any, s: str, x: float, y: float, w: float, role: str = "pin") -> float:
    """A paragraph wrapped to w mm from y; returns the y under it."""
    for i, t in enumerate(wrap_all(s, w, SIZE)): B.text(t, x, y + 4.5 * i, "left", role)
    return y + 4.5 * max(1, len(wrap_all(s, w, SIZE))) + 2.5


def cover(st: Any, info: dict[str, str], parts: list[tuple[str, int]]) -> Page:
    """Project, revision, date, the wire list's file and its sha256, the scope line, then the parts of the book with the page each starts on."""
    from ..core.load import source_digest
    ax, ay, aw, _ = areas("A3")["area"]
    name, sha = source_digest(st.cfg)
    scope = str((st.cfg.raw.get("manual") or {}).get("scope") or SCOPE)
    B = S._B({"model": ""}, 0, 0)
    B.text(info.get("project", ""), ax, ay + 10, "left", "title", 7.0)
    B.text("Wiring manual, review edition", ax, ay + 22, "left", "title", S.SIZE_TITLE)
    y = ay + 34
    for k, v in (("Revision", info.get("revision", "")), ("Date", info.get("date", "")), ("Wire list", name), ("Its sha256", sha), ("Scope", scope)):
        B.text(k.upper(), ax, y, "left", "caption"); B.text(v, ax + 30, y, "left", "name" if k == "Scope" else "pin"); y += 6
    y += 6
    B.text("CONTENTS", ax, y, "left", "caption"); B.text("PAGE", ax + 160, y, "right", "caption"); y += 6
    for t, p in parts:
        B.text(t, ax, y, "left", "pin"); B.text(str(p), ax + 160, y, "right", "pin"); y += 5
    _para(B, "Every sheet is generated from the wire list named above and checked against it: the wires drawn and listed on a sheet are the wires the "
          "list gives for that sub-system. Whether the list matches the aircraft is checked at the aircraft, wire by wire.", ax + 200, ay + 34, aw - 200)
    return _page(info, "Wiring manual, review edition", B.texts, B.prims)


def reading(st: Any, info: dict[str, str], title: str = "How to read this manual") -> Page:
    """One page: every symbol in a sentence (left), then the conventions of the manual (right): line weights and colours, the Wire ID, flags,
    zones and their boundaries, disconnects and pass-throughs, the title block."""
    from ..exporters.palette import entries, words
    ax, ay, aw, _ = areas("A3")["area"]
    B = S._B({"model": ""}, 0, 0)
    B.text(title, ax, ay + 2.5, "left", "title", S.SIZE_TITLE)
    y = ay + 12
    for k, t in [("block", "A part of the sub-system, one row per connection with the connector or pin it is at."),
                 ("partial", "Broken edge: a part of another sub-system; the text says which."),
                 ("bus", "A bus bar or a CAN bus, one tap per part on it."), ("ground", "Ground: the wire goes to the ground bus."),
                 ("text", "The words on a line. The wire table spells every wire out.")]:
        C = S._B({"model": ""}, ax, y - 2.5)
        if k == "partial": C.poly([(1, 0.5), (9, 0.5), (9, 1.5), (8, 2), (9, 2.5), (8, 3), (9, 3.5), (9, 4.5), (1, 4.5)], True)
        elif k == "fault": C.line(0, 2.5, 10, 2.5, S.N, True)
        elif k == "stub": C.line(0, 2.5, 10, 2.5, S.N, True); C.circle(10, 2.5, 0.9, S.N, "black")
        elif k == "text": C.text("W052", 0, 2.5, "left", "wire")
        else: S._mini(k, C)
        B.prims += C.prims; B.texts += C.texts
        y = _para(B, t, ax + 18, y, 160) + 0.5
    x, w = ax + 200, aw - 200
    scheme = str(((st.cfg.raw.get("labels") or {}).get("scheme")) or wdm.SCHEME)
    ex = next((c for c in st.m.conductors if c.wire_id and "TBD" not in c.wire_id), None)
    shut = next((p["id"] for p in Z.passes(st) if not p["open"]), "")
    zs = ", ".join(f"{k} {v}" for k, v in Z.zones(st)) or "none declared"
    y = ay + 12
    B.text("Wires", x, y, "left", "name"); y += 5
    wires = []
    for i, (wt, what) in enumerate((("heavy", "10 AWG and heavier"), ("medium", "12 to 16 AWG"), ("light", "18 to 22 AWG, or not known"), ("fine", "24 AWG and finer"))):  # noqa: E501
        wires.append(dict(id=f"w{i}", model="", label="", gauge="", colour="", hex="#000000", weight=wt, points=[[x, y], [x + 15, y]], a="", b="", pair="", shield="",  # noqa: E501
                          fault=None))
        B.text(what, x + 20, y, "left", "pin"); y += 5
    y += 1
    for k, code, hx, _ in entries(st.cfg):
        wires.append(dict(id=f"c{k}", model="", label="", gauge="", colour="", hex=hx or "#000000", weight="medium", points=[[x, y], [x + 15, y]], a="", b="",
                          pair="", shield="", fault=None))
        B.text(f"{k}: {code} ({words(code)})", x + 20, y, "left", "pin"); y += 5
    y += 3
    for head, body in (
            ("Wire ID", f"The label printed on the wire: {scheme}" + (f", for example {ex.wire_id} ({ex.label})." if ex else ".")
             + " TBD in it marks what the wire list does not say yet. The wire tables list the Wire ID with both ends."),
            ("Sub-system sheets", "A box is a part; one with a broken edge belongs to the sub-system it names. A line is one connection: it names its wires, or says "  # noqa: E501
             "how many there are, then what they are, then the connectors they go through. Red is power, black signals and ground, blue dashed CAN. A bar is a bus. Splices are "  # noqa: E501
             "left out: where one joins several parts, the lines start at the part that feeds them. A ground mark carries the part's ground wires."),
            ("Wire tables", "Under a drawing: every wire of it, with its gauge, its colour and the connector and pin at both ends, splices included. This is what to wire "  # noqa: E501
             "from. BETWEEN says which parts a wire connects when its ends are splices or connectors. What has no room under its drawing goes on on the sheet that is "  # noqa: E501
             "named there. A wire between two sub-systems is in the tables of both."),
            ("Zones", f"A part of the sub-system carries its zone code: {zs}."),
            ("Disconnects and pass-throughs", "A disconnect is a harness connector: two halves, each in its own zone, the same pin number on both. "
             "A pass-through is a named feed-through between two zones with no connector; a wire through a closed one carries its name"
             + (f" ('through {shut}')" if shut else "") + ", an open one (no wall) is not marked. The zone map and its tables name them all."),
            ("Title block", "SHEET is the sheet of this chapter, PAGE the page of this book. REV, DATE and SOURCE say which wire list the sheet was "
             "generated from.")):
        B.text(head, x, y, "left", "name"); y = _para(B, body, x, y + 5, w)
    return _page(info, title, B.texts, B.prims, wires)


def _labels(st: Any, objects: list[str]) -> str:
    lab = {f"conductor:{c.id}": c.wire_id or c.label for c in st.m.conductors}
    return ", ".join(lab[o] for o in objects if o in lab)


def assign_pages(st: Any, info: dict[str, str]) -> list[Page]:
    """Only the components and wires that have no owner, one line each saying why."""
    from ..core.rules import run_rules
    _, _, aw, _ = areas("A3")["area"]
    rows = [["component", i.message.partition(":")[0], i.message.partition(":")[2].strip()] for i in run_rules(st.m, st.cfg) if i.rule == "component-unassigned"]
    rows += [["wire", _labels(st, i.objects) or i.message.split()[0], i.message] for i in run_rules(st.m, st.cfg) if i.rule == "owner-ambiguous"]
    return Z.table(info, "To be assigned", ["Components with no sub-system or zone, and wires no sub-system owns: each needs a decision of the team "
                                            "that owns the component list or the wire list. The chapter 'unassigned' after this list draws them."],
                   [("WHAT", 25.0), ("WHICH", 80.0), ("WHY", aw - 105.0)], rows)


def findings(st: Any) -> list[Any]:
    """The open findings of the book: every error, and the warnings a reviewer must know (REVIEW); a gauge to be decided only when it is not a named
    cable type."""
    from ..core.rules import run_rules
    gauge = {f"conductor:{c.id}": c.gauge for c in st.m.conductors}
    tbd = lambda i: all(not wdm.blank(gauge.get(o, "")) or gauge.get(o, "").strip().upper() == "TBD" for o in i.objects if o in gauge)  # noqa: E731
    return [i for i in run_rules(st.m, st.cfg) if i.severity == "error" or (i.rule in REVIEW and (i.rule != "gauge-tbd" or tbd(i)))]


def finding_pages(st: Any, info: dict[str, str]) -> list[Page]:
    _, _, aw, _ = areas("A3")["area"]
    rows = [[i.severity, i.rule, i.message, _labels(st, i.objects)] for i in findings(st)]
    return Z.table(info, "Open findings", ["The check's errors and the warnings a reviewer must know, one line each, with the Wire IDs of the wires "
                                           "they concern. `schemagen check` lists every finding."],
                   [("SEVERITY", 22.0), ("RULE", 45.0), ("FINDING", aw - 127.0), ("WIRES", 60.0)], rows)


def restamp(sh: Page, page: int, pages: int) -> None:
    """The title block of a sheet with its page of the book next to its sheet of the chapter."""
    tb = sh["title_block"]
    tb["texts"] = S.title_block(tb, dict(n=sh["n"], of=sh["of"], size=sh["size"], book=(page, pages)))[1]
