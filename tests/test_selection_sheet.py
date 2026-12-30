"""Shift-click drawings (D145): a few picked parts are on one sheet, and the independent check compares them with the wire list."""
import copy
from pathlib import Path

import pytest

from schemagen.app.server import State
from schemagen.drawing import checks, engine
from schemagen.drawing.scope import scene
from schemagen.drawing.verify import roundtrip
from schemagen.verify import check_pdf, expect

AIR = Path(__file__).resolve().parents[1] / "examples" / "aircraft"
PICKS = ["CB-NAV-LT,CB-MAP-LT,BB-MAIN-BUS", "SW-AVIONICS-MASTER,BB-ESSENTIAL-BUS,CB-ESS-FEED", "STROBE-LIGHT-LEFT,X-WR", "CB-BMS,CB-EFIS,BB-MAIN-BUS",
         "CAN-TERMINATOR-MOTOR-BAY,X-FW"]        # the last ones are longer than a sheet: they go on in a second row
REAL = {"ends", "missing", "table", "label", "junction", "gauge", "colour", "extra", "scope_unknown", "title_truncated", "text_overlaps_text"}


@pytest.fixture(scope="module")
def air(): return State(AIR), expect.read(AIR)


def found(g, ex, tmp_path):
    engine.export(g, tmp_path / "d.pdf")
    return [(f["kind"], f["msg"]) for f in check_pdf(tmp_path / "d.pdf", ex).findings if f["kind"] in REAL]


@pytest.mark.parametrize("ids", PICKS)
def test_one_sheet(air, ids, tmp_path):
    st, ex = air
    g = engine.draw(st, f"selection:{ids}", "A3", engine.meta(st.cfg))
    assert len(g["sheets"]) == 1 and not checks.wrong(g) and not roundtrip(st, scene(st, f"selection:{ids}"), g)
    assert not found(g, ex, tmp_path)


def test_many_parts_are_named_in_the_notes(air, tmp_path):
    st, ex = air
    ids = [c.id for c in st.m.components if c.kind == "breaker"][:9] + ["BB-MAIN-BUS"]
    g = engine.draw(st, "selection:" + ",".join(ids), "A3", engine.meta(st.cfg))
    assert g["drawing"]["scope"] == "selection of 10 parts, see the notes"
    assert not found(g, ex, tmp_path)


def test_a_wrong_wire_is_found(air, tmp_path):
    """Until D145 a drawing of several parts was not compared at all."""
    st, ex = air
    g = engine.draw(st, "selection:" + PICKS[0], "A3", engine.meta(st.cfg))
    bad = copy.deepcopy(g)
    for t in bad["sheets"][0]["texts"]: t["s"] = t["s"].replace("22 AWG", "18 AWG")
    assert found(bad, ex, tmp_path)
    gone = copy.deepcopy(g)
    w = next(w for w in gone["sheets"][0]["wires"] if w["label"])
    gone["sheets"][0]["wires"].remove(w)
    gone["sheets"][0]["texts"] = [t for t in gone["sheets"][0]["texts"] if t["model"] != w["model"]]
    assert found(gone, ex, tmp_path)
