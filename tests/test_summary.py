"""The chapters of the wiring manual (D140): every wire is behind a line and in the tables, a line stands for wires that do join its two parts, the sheets have the
proportions of A3, and the verifier finds what is made wrong on them."""
import copy
import re
from pathlib import Path

import pytest

from schemagen.app.diagrams import manual_scopes, subsystem
from schemagen.app.server import State
from schemagen.drawing import checks, summary
from schemagen.drawing.engine import export
from schemagen.drawing.scope import scene
from schemagen.verify import expect
from schemagen.verify.brief import Brief, check_brief, joined
from schemagen.verify.pdfread import read

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["aircraft", "demo"])
def test_every_wire_is_in_the_tables_and_behind_a_line(name):
    st = State(ROOT / "examples" / name)
    net = st.ctx.net
    for sc in manual_scopes(st):
        key = sc.partition(":")[2]
        g = summary.draw(st, key)
        assert not checks.wrong(g), (key, checks.wrong(g)[:2])
        rows = [r["id"] for sh in g["sheets"] for r in sh["table"]["rows"]]
        assert sorted(rows) == sorted(w["id"] for w in scene(st, sc)["wires"]), key
        assert all(sh["w_mm"] <= summary.BIG[0] and sh["h_mm"] <= summary.BIG[1] for sh in g["sheets"]), key
        parts, cons, behind = summary.connections(st, key)
        assert all(behind.values()), key
        for x in cons:
            if x["b"] not in parts: continue
            for w in x["wires"].values():
                i = st.m.conductors.index(w)
                on = set().union(*(summary.joined(net, j) for j, _ in net.net_ends(i))) if w.can else summary.joined(net, i)
                assert {x["a"], x["b"]} <= {t.device for j in on for t in (st.m.conductors[j].from_, st.m.conductors[j].to)}, (key, w.id)


@pytest.fixture(scope="module")
def world():
    st = State(ROOT / "examples" / "aircraft")
    ex = expect.read(ROOT / "examples" / "aircraft")
    return st, ex, joined(ex)


def kinds(world, g, tmp_path):
    export(g, tmp_path / "x.pdf")
    d = Brief(tmp_path / "x.pdf", world[1], read(tmp_path / "x.pdf"), "x")
    check_brief(d, world[1].source, world[2])
    return {f["kind"] for f in d.findings}, d.findings


def say(g, old, new, table=False):
    """The text `old` (a pattern) becomes `new` on the sheets, or in the tables; at least once."""
    n = 0
    for sh in g["sheets"]:
        if bool(sh["symbols"]) == table: continue
        for t in sh["texts"]:
            if re.search(old, t["s"]): t["s"] = re.sub(old, new, t["s"]); n += 1
        for w in sh["wires"]:
            if re.search(old, w["label"]): w["label"] = re.sub(old, new, w["label"])
    assert n, old


def without(g, pick):
    """The line whose label matches goes, with its words."""
    for sh in g["sheets"]:
        gone = [w for w in sh["wires"] if re.search(pick, w["label"])]
        if not gone: continue
        sh["wires"] = [w for w in sh["wires"] if w not in gone]
        sh["texts"] = [t for t in sh["texts"] if not (t["role"] == "wire" and re.search(pick, t["s"]))]
        return
    raise AssertionError(pick)


SEEDS = {
    "a line names another wire": ("AVI-DSP", lambda g: say(g, "W140", "W141"), "label"),
    "a line says another kind": ("AVI-DSP", lambda g: say(g, r"W051 \(14 V\)", "W051 (28 V)"), "label"),
    "a line says another connector": ("AVI-DSP", lambda g: say(g, "via X-TL", "via X-WR"), "label"),
    "a line has lost one of its wires": ("AVI-DSP", lambda g: say(g, "W146, W147", "W146"), "missing"),
    "a CAN line has lost one of its wires": ("AVI-DSP", lambda g: say(g, "W100, W107", "W100"), "missing"),
    "a part has the name of another": ("AVI-DSP", lambda g: say(g, "^Stall warning switch$", "Transponder"), "missing"),
    "a connection is not drawn": ("AVI-DSP", lambda g: without(g, "W140"), "missing"),
    "a ground wire is not drawn": ("AVI-COM", lambda g: without(g, "W055"), "missing"),
    "a line has no words": ("AVI-COM", lambda g: say(g, r"^W065 \(signal\)$", ""), "label"),
    "the table has another gauge": ("AVI-COM", lambda g: say(g, "^20 AWG red$", "18 AWG red", True), "table"),
    "the table has another colour": ("AVI-COM", lambda g: say(g, "^20 AWG red$", "20 AWG blue", True), "colour"),
    "the table has another pin": ("AVI-DSP", lambda g: say(g, "^Stall warning switch, pin 1", "Stall warning switch, pin 2", True), "table"),
    "a wire is not in the table": ("AVI-DSP", lambda g: say(g, r"^\S*W140\S*$", "", True), "missing"),
}


@pytest.mark.parametrize("what", SEEDS)
def test_what_is_made_wrong_is_found(world, tmp_path, what):
    key, seed, kind = SEEDS[what]
    g = subsystem(world[0], f"subsystem:{key}")
    clean, fs = kinds(world, copy.deepcopy(g), tmp_path)
    assert not clean, fs[:3]
    seed(g)
    got, fs = kinds(world, g, tmp_path)
    assert kind in got, (got, fs[:3])
