"""Terminals many wires share (D134): never drawn as joined to the terminal below, never so many flags that a sheet overflows; zone lines keep clear of what is
written; and the verifier reads all of it back without a false alarm."""
import shutil
from pathlib import Path

import pytest
from openpyxl import Workbook

from schemagen.app import checked
from schemagen.app import diagrams as D
from schemagen.app.server import State
from schemagen.drawing import checks, overview
from schemagen.drawing.engine import draw, export, meta
from schemagen.verify import check_drawings

ROOT = Path(__file__).resolve().parents[1]
H = ["Label", "Name", "From", "From connector / pin", "To", "To connector / pin", "Voltage", "Current (A)", "Gauge", "Length (m)", "Weight (g)"]


def project(d, rows):
    """rows: (sub-system, from, pin, to, pin)."""
    wb = Workbook(); ws = wb.active
    ws.append(H)
    last = ""
    for n, (sub, a, pa, b, pb) in enumerate(rows, 1):
        if sub != last: ws.append([sub]); last = sub
        ws.append([f"L{n}", f"wire {n}", a, pa, b, pb, "14 V", 0.2, 22, 1, None])
    d.mkdir(exist_ok=True); wb.save(d / "w.xlsx")
    (d / "schemagen.yml").write_text("source: {path: w.xlsx, format: readable}\nrevision: A\n", encoding="utf-8")
    return State(d)


def switch(coils):
    """A switch with every terminal in use, `coils` relay coils on terminal 3 (the names hold 'mm', which is not a gauge)."""
    return [("Power", "Main battery", "positive terminal", "Master switch", "pin 1"), ("Power", "Main battery", "positive terminal", "Master switch", "pin 2"),
            ("Power", "Main battery", "positive terminal", "Master switch", "pin 4"), ("Power", "Master switch", "pin 5", "Lamp", "pin 1"),
            *(("Loads" if i > 2 else "Power", "Master switch", "pin 3", f"Gamma relay {i}", "coil +") for i in range(1, coils + 1))]


def test_a_shared_terminal_is_not_drawn_onto_the_next(tmp_path):
    st = project(tmp_path / "p", switch(3))
    for g in (overview.draw(st, meta(st.cfg)), draw(st, "component:SW-MASTER-SWITCH"), draw(st, "subsystem:Power")):
        assert not checks.wrong(g)
        for sh in g["sheets"]:
            for s in sh["symbols"]:
                at = [(a["x"], a["y"]) for a in s["anchors"]]
                assert len(set(at)) == len(at), f"{s['id']}: two terminals at one place"


@pytest.mark.parametrize("coils", [3, 40])
def test_the_manual_and_overview_of_a_shared_terminal_pass_the_check(tmp_path, coils):
    st = project(tmp_path / "p", switch(coils))
    _, failed, v = checked.run(st, tmp_path / "out", lambda to: D.export_manual(st, to))
    assert not failed and v["ok"] is True, v


def test_no_sheet_overflows_with_the_wires_of_a_shared_terminal(tmp_path):
    st = project(tmp_path / "p", switch(40))
    drawn = set()
    for sc in D.manual_scopes(st):
        g = draw(st, sc)
        assert not checks.wrong(g)
        drawn |= {w["id"] for sh in g["sheets"] for w in sh["wires"]}
    assert {c.id for c in st.m.conductors} <= drawn       # what a summary flag stands for on one sheet is drawn on another


def test_zone_lines_keep_clear_of_names_parts_and_flags(tmp_path):
    p = tmp_path / "ac"; shutil.copytree(ROOT / "examples" / "aircraft", p)
    st = State(p); out = tmp_path / "o"; (out / "drawings").mkdir(parents=True)
    n = 0
    for sc in ("subsystem:AVI-DSP", "subsystem:EPS-BMS"):
        g = draw(st, sc, "A3", meta(st.cfg))
        n += sum(bool(r.get("dash")) for sh in g["sheets"] for r in sh["rules"])
        export(g, out / "drawings" / f"{sc.replace(':', '-')}.pdf")
    kinds = {f["kind"] for f in check_drawings(p, out)["findings"]}
    assert n > 10 and not kinds & {"text_on_line", "text_overlaps_text"}


def test_a_page_has_no_part_without_a_wire_and_reads_splices_with_named_pins(tmp_path):
    st = project(tmp_path / "p", [("Data", "Display", "pin 1", "CAN1 H splice", "3, in"), ("Data", "CAN1 H splice", "2, drop", "Radio", "pin 1"),
                                  ("Data", "CAN1 H splice", "3, out", "Terminator", "pin 1"), ("Power", "Main battery", "positive terminal", "Wing connector X-WR", "cabin side, pin 1"),  # noqa: E501
                                  ("Power", "Wing connector X-WR", "wing side, pin 1", "Lamp", "pin 1")])
    g = overview.draw(st, meta(st.cfg))
    can = next(sh for sh in g["sheets"] if any(s["kind"] == "splice" for s in sh["symbols"]))
    assert all(s["anchors"] for sh in g["sheets"] for s in sh["symbols"]) and not any(s["kind"] == "harness" for s in can["symbols"])
    _, _, v = checked.run(st, tmp_path / "out", lambda to: D.export_overview(st, to))
    assert v["ok"] is True, v


def test_two_wires_on_a_contact_of_a_part_with_a_coil_are_read_as_that_part(tmp_path):
    """The contactor's name stands under its coil, far from the terminal the wires share: the check took the terminal for a node of nothing (D139)."""
    k = "Main battery contactor"
    st = project(tmp_path / "p", [("Power", "Battery breaker", "load stud", k, "LINE"), ("Power", k, "LINE", "Inline fuse 5 A (contactor coil feed)", "LINE"),
                                  ("Power", "Inline fuse 5 A (contactor coil feed)", "LOAD", "Master switch", "pin 2"), ("Power", k, "LOAD", "Main bus bar", "Stud"),
                                  ("Power", "Master switch", "pin 1", k, "coil +"), ("Power", k, "coil -", "Ground bus", "Stud")])
    _, failed, v = checked.run(st, tmp_path / "out", lambda to: D.export_all(st, to))
    assert not failed and v["ok"] is True, v["problems"][:4]
