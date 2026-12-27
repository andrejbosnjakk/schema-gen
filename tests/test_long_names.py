"""Strips whose far ends have very long names on both sides, and thick wires (mm²): found on the first real sheet of 500 wires, not on the fictional ones."""
import shutil
from pathlib import Path

import pytest

from schemagen.app.server import State
from schemagen.drawing import checks, engine
from schemagen.verify.overview import _stack
from schemagen.verify.pdfread import Run

ROOT = Path(__file__).resolve().parents[1]


def test_a_strip_with_long_names_on_both_sides_stays_on_the_sheet(tmp_path):
    st = State(shutil.copytree(ROOT / "examples" / "aircraft", tmp_path / "p"))
    for c in st.m.components:
        if c.kind not in ("splice", "bus", "ground"): c.name = f"{c.name or c.id} of the auxiliary equipment supply (forward side panel, row two)"
    four = 0
    for c in st.m.components:
        g = engine.draw(st, f"component:{c.id}", "A3", engine.meta(st.cfg))
        assert not checks.wrong(g), (c.id, checks.wrong(g)[:3])
        for sh in g["sheets"]:
            assert all(10 <= f["x"] and f["x"] + f["w"] <= 410 for f in sh["flags"]), c.id
            four += any(f.get("narrow", 0) >= 4 for f in sh["flags"])
            fs = [(f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]) for f in sh["flags"]]
            assert not any(p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3] for i, p in enumerate(fs) for q in fs[:i]), c.id
    assert four


@pytest.mark.parametrize("second", ["25 mm² BK", "22 AWG RD"])
def test_a_label_on_two_lines_is_one_label_and_a_name_above_a_label_is_not_part_of_it(second):
    run = lambda s, top: Run(s, 10.0, 10.0 + 2 * len(s), top, top + 4, 2.5, False)  # noqa: E731
    assert [r.s for r in _stack([run("Q78", 10), run(second, 14.5)], set(), {"Q78", "Q79"})] == [f"Q78 {second}"]
    assert [r.s for r in _stack([run("SW-LIGHT", 10), run(f"Q78 {second}", 14.5)], set(), {"Q78"})] == ["SW-LIGHT", f"Q78 {second}"]
