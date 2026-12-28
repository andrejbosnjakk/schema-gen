"""The chapters of the wiring manual (D140): every wire is behind a line and in the tables, a line stands for wires that do join its two parts, the sheets have the
proportions of A3, and the verifier finds what is made wrong on them."""
import copy
import os
import re
import subprocess
import sys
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
        top = min((t["y"] for t in sh["texts"] if t["s"] == "LABEL"), default=1e9)          # the table under the drawing starts here
        for t in sh["texts"]:
            if (t["y"] >= top) != table: continue
            if re.search(old, t["s"]): t["s"] = re.sub(old, new, t["s"]); n += 1
        for w in sh["wires"] if not table else []:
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
    "the table says another sheet": ("EPS-DST", lambda g: say(g, "^Sheet 1", "Sheet 2", True), "table"),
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


def test_a_jumper_and_two_long_buses(tmp_path):
    """What the first real sheet had and the examples do not: a jumper between two pins of a part, a ground wire beside it, a part on two CAN buses, many parts on one bus."""  # noqa: E501
    from test_shared_terminals import project

    from schemagen.app import checked
    from schemagen.app import diagrams as D
    ecu = [("Fuel", "Fuel computer", "J1 / 8", "Ground bus", "Stud"), ("Fuel", "Fuel computer", "J1 / 1", "Fuel computer", "J1 / 17")]
    bus = [("Data", f"Remote sensor unit number {i} with a long name", f"J1 / {p}", f"CAN{b} {s} splice", "") for b in (1, 2) for i in range(1, 12) for p, s in ((2 * b, "H"), (2 * b + 1, "L"))]  # noqa: E501
    st = project(tmp_path / "p", ecu + bus)
    _, failed, v = checked.run(st, tmp_path / "out", lambda to: D.export_manual(st, to))
    assert not failed and v["ok"] is True, v["problems"][:4]
    _, cons, _ = summary.connections(st, "Fuel")
    assert len(cons) == 2 and "open:another pin of the same part" in {x["b"] for x in cons}



@pytest.mark.parametrize("cls,want", [({"GND"}, "#000000"), ({"signal", "GND"}, "#000000"), ({"signal", "14 V"}, "#000000"), ({"14 V", "GND"}, "#c00000"), ({"24 V"}, "#c00000"), ({"CAN"}, "#0060c0")])  # noqa: E501
def test_the_colour_of_a_line(cls, want):
    """Ground is not drawn as power."""
    assert summary.ink(cls) == want


def test_the_same_list_gives_the_same_sheets():
    """Also in another process, where Python puts the elements of a set in another order."""
    code = ("import hashlib, json, sys; from schemagen.app.server import State; from schemagen.app.diagrams import manual_scopes; from schemagen.drawing import summary\n"  # noqa: E501
            "st = State(sys.argv[1]); print(hashlib.sha1(json.dumps([summary.draw(st, s.partition(':')[2])['sheets'] for s in manual_scopes(st)], sort_keys=True).encode()).hexdigest())")  # noqa: E501
    said = {subprocess.run([sys.executable, "-c", code, str(ROOT / "examples" / "aircraft")], env={**os.environ, "PYTHONHASHSEED": str(n), "PYTHONPATH": str(ROOT)},
                           capture_output=True, text=True, check=True).stdout for n in range(4)}
    assert len(said) == 1


@pytest.mark.parametrize("name", ["aircraft", "demo"])
def test_the_wires_stand_under_their_drawing(name):
    """No list sheet while there is room under a drawing, and a drawing whose list goes on elsewhere says where (D141)."""
    st = State(ROOT / "examples" / name)
    for sc in manual_scopes(st):
        ch = summary.Chapter(st, sc.partition(":")[2], {})
        pages = ch.pages()
        out = ch.book(pages)
        on = {id(x): n for n, (pg, _) in enumerate(pages, 1) for x in pg}
        assert len(on) == sum(len(pg) for pg, _ in pages)
        for n, sh in enumerate(out, 1):
            low, (_, y, _, h) = summary._bottom(dict(pages[n - 1][1])) if n <= len(pages) else 0.0, summary.areas(sh["size"])["area"]
            heads = [t["s"] for t in sh["texts"] if re.match(r"Sheet \d+", t["s"])]
            if n <= len(pages) and y + h - low > summary.LEAST + 10: assert heads and heads[0].startswith(f"Sheet {n}"), (sc, n, heads)
            assert max(t["y"] + t["h"] for t in sh["texts"]) <= y + h + 0.5, (sc, n)
            if any(re.match(rf"Sheet {n}\b", t["s"]) for m, o in enumerate(out, 1) if m != n for t in o["texts"]) and n <= len(pages): assert "listed on sheet" in sh["elsewhere"], (sc, n)  # noqa: E501
