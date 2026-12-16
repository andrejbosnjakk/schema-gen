"""1.3d: the wiring manual of the example aircraft says what the model says, sheet by sheet: the scene and the drawn netlist match the model, no
terminal is drawn with nothing on it, and every off-sheet flag names a drawing of the manual and a sheet of it that draws the wire (README.md,
the 1.3d planted cases)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from schemagen.app.diagrams import manual_scopes
from schemagen.app.server import State
from schemagen.drawing import checks
from schemagen.drawing import index as I
from schemagen.drawing.engine import draw, meta
from schemagen.drawing.scope import members, parse, scene
from schemagen.drawing.verify import expected, roundtrip, scene_netlist

AIRCRAFT = Path(__file__).resolve().parents[1] / "examples" / "aircraft"
SUFFIX = re.compile(r"\(drawing ([^,()]+?)(?:, sheet (\d+))?\)")


@pytest.fixture(scope="module")
def manual():
    """The manual's drawings as the export draws them: a first pass for where every wire is, then with the real sheet numbers."""
    st = State(AIRCRAFT)
    M, where = meta(st.cfg), {}
    for sc in manual_scopes(st): where.update(I.index_of(draw(st, sc, "A3", M, I.guess)))
    sheets_of = lambda d, c, r: where.get((d, c, r)) or where.get((d, c, ""), [])  # noqa: E731
    return st, {sc: draw(st, sc, "A3", M, sheets_of) for sc in manual_scopes(st)}


def test_manual_says_what_the_model_says(manual):
    """A distribution sheet stops a feeder it does not own at a flag (D126): the model's side of the check stops there too."""
    st, gs = manual
    for sc, g in gs.items():
        s = scene(st, sc)
        assert scene_netlist(s) == expected(st, s), sc
        assert roundtrip(st, s, g) == [], sc


def test_no_terminal_without_a_wire_or_a_flag(manual):
    """The battery contactor's coil is wired on another sheet of the distribution than its contacts: a continuation flag, not a bare terminal.
    The spare breaker's load side has no wire in the list (drawn without an anchor); X-TL pin 5 is wired on the cockpit side only (the tail half is spare)."""
    st, gs = manual
    assert {sc: checks.dangling(g) for sc, g in gs.items() if checks.dangling(g)} == {}
    dst = gs["subsystem:EPS-DST"]["sheets"]
    coil = [sh for sh in dst for s in sh["symbols"] for a in s["anchors"] if a["model"] == "pin:K-BATTERY-CONTACTOR/coil/-"]
    assert len(coil) > 1        # drawn on more than one sheet, each time with its wire or a flag (the check above)
    pins = {(p["anchor"], p["spare"]) for it in scene(st, "subsystem:LGT-INT")["items"] if it["code"] == "X-TL" for b in it["blocks"] for p in b["pins"]}
    assert ("pin:X-TL/cockpit side/5", False) in pins and ("pin:X-TL/tail side/5", True) in pins


def test_every_flag_names_a_sheet_that_draws_its_wire(manual):
    """Including a flag whose far end is a harness pin or a splice (the drawing the wire goes on in) and a loop drawn as two flags (this drawing)."""
    st, gs = manual
    have = {sc.partition(":")[2]: g for sc, g in gs.items()}
    for sc, g in gs.items():
        for sh in g["sheets"]:
            for f in sh["flags"]:
                if f["kind"] == "continuation": assert 1 <= f["sheet"] <= sh["of"], (sc, f["text"]); continue
                if f.get("covers"): continue     # `+ 8 more wires on the ground bus`: each of them is drawn in its own sub-system
                m = SUFFIX.search(f["text"])
                assert m and m.group(1) in have and m.group(2), (sc, sh["n"], f["text"])
                other = have[m.group(1)]["sheets"][int(m.group(2)) - 1]
                cid = f["model"]
                assert any(w["model"] == cid for w in other["wires"]) or any(x["model"] == cid for x in other["flags"]), (sc, f["text"])


def test_a_switch_of_no_sub_system_is_drawn_with_its_wires(manual):
    """D130: the map light switch has a zone only; both its wires belong to LGT-INT, so it is drawn there, its feed from the breaker too."""
    st, gs = manual
    assert "SW-MAP-LT" in {c.id for c in members(st, parse("subsystem:LGT-INT"))[0]}
    ids = {w["model"] for sh in gs["subsystem:LGT-INT"]["sheets"] for w in sh["wires"]}
    assert {"conductor:W142", "conductor:W143"} <= ids


def test_a_part_no_bus_reaches_is_on_a_distribution_sheet(manual):
    """The battery temperature sensor (EPS-DST) is wired to the EFIS only, so no bus reaches it: on a distribution whose last sheet (the ground
    bus's) holds it and a few returns, its wires go on a sheet of their own instead of being dropped by the rows that grow from the ground bus."""
    from schemagen.drawing import layout as L
    from schemagen.drawing import power as P
    st, _ = manual
    sc = scene(st, "subsystem:EPS-DST")
    small = dict(sc, wires=[w for w in sc["wires"] if w["id"] in ("W146", "W147", "W144", "W007")], flags=[])
    drawn = {w["model"] for pg in P.pages(st, small) for w in L.place(pg, "A3")["wires"]}
    assert {"conductor:W146", "conductor:W147", "conductor:W144", "conductor:W007"} <= drawn


def test_review_edition(manual, tmp_path):
    """`draw --manual --edition review`: the parts in order, bookmarked (part, chapter, sheet), every page with its page of the book."""
    import pdfplumber
    from schemagen.app.diagrams import export_review
    from schemagen.drawing import review as R
    st, _ = manual
    path, pages = export_review(st, tmp_path)
    with pdfplumber.open(path) as pdf:
        assert len(pdf.pages) == pages
        top = [t for lvl, t, *_ in pdf.doc.get_outlines() if lvl == 1]
        mid = [t for lvl, t, *_ in pdf.doc.get_outlines() if lvl == 2]
        assert any(lvl == 3 for lvl, *_ in pdf.doc.get_outlines())          # the sheets of a chapter
        for n in (1, pages): assert f"of {pages}" in pdf.pages[n - 1].extract_text()
    assert top == ["Cover", "How to read", "Zones", "Power distribution", "Sub-systems", "To be assigned", "Zone crossings to resolve", "Open findings"]
    assert mid[2].startswith("Sub-system EPS-DST") and mid[3].startswith("Sub-system EPS-BMS")   # power first, then `systems:` order
    rules = {i.rule for i in R.findings(st)}
    assert {"gauge-protection", "open-end", "owner-ambiguous", "gauge-tbd"} <= rules and "zone-crossing" not in rules
