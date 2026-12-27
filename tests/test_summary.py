"""The summary of a sub-system (sample): every wire of the chapter is behind a line, and a line stands for wires that do join its two parts."""
from pathlib import Path

import pytest

from schemagen.app.diagrams import manual_scopes
from schemagen.app.server import State
from schemagen.drawing import checks, summary
from schemagen.drawing.scope import scene

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["aircraft", "demo"])
def test_every_wire_is_behind_a_line_and_every_line_is_wired(name):
    st = State(ROOT / "examples" / name)
    net = st.ctx.net
    for sc in manual_scopes(st):
        key = sc.partition(":")[2]
        g, said = summary.draw(st, key)
        assert {w["id"] for w in scene(st, sc)["wires"]} <= said, key
        assert not checks.wrong(g), (key, checks.wrong(g)[:2])
        parts, cons, _ = summary.connections(st, key)
        shown = [x for pg in summary.sheets(cons) for x in pg]
        assert len(shown) == len(cons) and {id(x) for x in shown} == {id(x) for x in cons}, key       # each line once
        for x in cons:
            if x["b"] not in parts: continue
            for w in x["wires"].values():
                i = st.m.conductors.index(w)
                at = {t.device for j in (summary.joined(net, i) if not w.can else {j for j, _ in net.net_ends(i)}) for t in (st.m.conductors[j].from_, st.m.conductors[j].to)}  # noqa: E501
                assert {x["a"], x["b"]} <= at, (key, w.id)
