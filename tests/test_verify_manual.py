"""The verifier on the wiring manual: the chapters (`subsystem:` drawings), the power distribution sheets and both books. Fictional data only: the example aircraft
with a two-pole emergency stop, a changeover relay and their wires added. The faults are seeded in the engine's geometry and rendered; the verifier sees only the
PDF and the wire list. The first four kinds are what a manual once had wrong with every pin number right: a contact between two poles, a coil terminal on a
contact, two wires on one line, a CAN L wire in the CAN H colour."""
import copy
import shutil
from pathlib import Path

import pytest
from openpyxl import load_workbook
from pypdfium2 import PdfDocument

from schemagen.drawing import summary
from schemagen.app.diagrams import export_manual, export_review
from schemagen.app.server import State
from schemagen.core import contacts
from schemagen.core.contacts import Contacts
from schemagen.core.model import Contact
from schemagen.drawing import index as I
from schemagen.drawing.engine import draw, meta, stem
from schemagen.drawing.render_pdf import pdf
from schemagen.verify import HARD, check_drawings, check_pdf, expect

AIRCRAFT = Path(__file__).resolve().parent.parent / "examples" / "aircraft"
ROWS = [("Red stop", None),
        ("W901", "Stop chain in", "Main bus bar", "stud", "Red stop switch", "terminal 11 (pole 1, NC)", "14 V", 1, 20),
        ("W902", "Stop chain out", "Red stop switch", "terminal 12 (pole 1, NC)", "Heater relay", "terminal 86 (coil +)", "14 V", 1, 20),
        ("W903", "Stop sense in", "Main bus bar", "stud", "Red stop switch", "terminal 21 (pole 2, NC)", "14 V", 1, 20),
        ("W904", "Stop sense out", "Red stop switch", "terminal 22 (pole 2, NC)", "EFIS", "J2, pin 30", "14 V", 1, 20),
        ("W905", "Heater relay return", "Heater relay", "terminal 85 (coil -)", "Ground bus", "stud", "GND", 1, 20),
        ("W906", "Heater relay feed", "Main bus bar", "stud", "Heater relay", "terminal 30 (common)", "14 V", 5, 18),
        ("W907", "Heater on", "Heater relay", "terminal 87 (NO)", "Pitot heater", "pin 1", "14 V", 5, 18),
        ("W908", "Heater off lamp", "Heater relay", "terminal 87a (NC)", "Heater off lamp", "pin 1", "14 V", 1, 20),
        ("W909", "Pitot heater return", "Pitot heater", "pin 2", "Ground bus", "stud", "GND", 5, 18),
        ("W910", "Heater off lamp return", "Heater off lamp", "pin 2", "Ground bus", "stud", "GND", 1, 20)]
PARTS = [("Red stop switch", "EMG-HTR-CPT-S1-Red stop switch"), ("Heater relay", "EMG-HTR-CPT-K9-Heater relay"), ("Pitot heater", "EMG-HTR-CPT-H1-Pitot heater"),
         ("Heater off lamp", "EMG-HTR-CPT-L1-Heater off lamp")]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """(the wire list as the verifier reads it, {chapter: geometry}, a folder)"""
    d = tmp_path_factory.mktemp("manual") / "ac"
    shutil.copytree(AIRCRAFT, d)
    wb = load_workbook(d / "wires.xlsx")
    for r in ROWS: wb["Wires"].append(r)
    for r in PARTS: wb["Components"].append(r)
    wb.save(d / "wires.xlsx")
    card = d / "cards" / "switching.md"      # the panel switches' card is not this switch's: its poles come from the words in the sheet
    card.write_text(card.read_text(encoding="utf-8").replace("'^SW-'", "'^SW-(?!RED)'"), encoding="utf-8")
    y = d / "schemagen.yml"
    y.write_text(y.read_text(encoding="utf-8").replace("FIR: Fire detection}", "FIR: Fire detection, HTR: Heating}"), encoding="utf-8")
    st = State(d)
    where: dict = {}
    keys = ("EMG-HTR", "PRP-MCU", "EPS-BMS", "EPS-DST", "AVI-DSP")
    for k in keys: where.update(I.index_of(draw(st, f"subsystem:{k}", "A3", meta(st.cfg), I.guess)))
    look = lambda s, cid, ref: where.get((s, cid, ref)) or where.get((s, cid, ""), [])  # noqa: E731
    return expect.read(d), {k: draw(st, f"subsystem:{k}", "A3", meta(st.cfg), look) for k in keys}, d.parent


def kinds(world, g, name="x"):
    ex, _, tmp = world
    p = tmp / f"{stem(g['drawing']['scope'])}-{name}.pdf"
    pdf(g, p)
    return [(f["kind"], f["msg"]) for f in check_pdf(p, ex).findings if f["kind"] in HARD]


def test_the_new_parts_are_read_as_meant(world):
    ex = world[0]
    assert {k[0] or k[1]: (r.what, r.way) for k, r in ex.roles["SW-RED-STOP-SWITCH"].items()} == {n: ("contact", "nc") for n in ("11", "12", "21", "22")}


@pytest.mark.parametrize("key", ["EMG-HTR", "PRP-MCU", "EPS-BMS", "EPS-DST", "AVI-DSP"])
def test_clean_chapters(world, key): assert kinds(world, world[1][key]) == []


# ---------------------------------------------------------------- seeded faults
def _wire(sh, lab): return next((w for w in sh["wires"] if w["label"] == lab), None)


def _sym(sh, end): return next((s for s in sh["symbols"] if s["id"].endswith(end)), None)


# the engine is told a wrong pairing, as when it guessed one from the order of the terminals: every pin number and table row stays right
C = lambda *cs, coil=None: Contacts([Contact(**{k: "." + v for k, v in c.items()}) for c in cs], tuple("." + x for x in coil) if coil else None)  # noqa: E731
CONTACTS = [("between two poles", "SW-RED-STOP-SWITCH", C(dict(com="11", nc="22"), dict(com="21", nc="12")), "two poles"),
            ("coil terminal on a contact", "K-HEATER-RELAY", C(dict(com="86", no="87", nc="87a"), coil=("30", "85")), "is a coil terminal, drawn on a contact"),
            ("contact terminal on the coil", "K-HEATER-RELAY", C(dict(com="86", no="87", nc="87a"), coil=("30", "85")), "is not a coil terminal, drawn on the coil"),
            ("no and nc exchanged", "K-HEATER-RELAY", C(dict(com="30", no="87a", nc="87"), coil=("86", "85")), "is normally closed, drawn open"),
            ("closed drawn open", "SW-RED-STOP-SWITCH", C(dict(a="11", b="12"), dict(a="21", b="22")), "is normally closed, drawn open"),
            ("open drawn closed", "K-HEATER-RELAY", C(dict(com="30", nc="87"), dict(com="30", nc="87a"), coil=("86", "85")), "is open at rest, drawn closed")]


@pytest.mark.parametrize("what,part,wrong,msg", CONTACTS, ids=[c[0].replace(" ", "-") for c in CONTACTS])
def test_a_false_contact_is_found(world, monkeypatch, what, part, wrong, msg):
    real = contacts.of
    monkeypatch.setattr(contacts, "of", lambda ctx, comp: wrong if comp.id == part else real(ctx, comp))
    st = State(world[2] / "ac")
    got = kinds(world, draw(st, "subsystem:EMG-HTR", "A3", meta(st.cfg)), what.replace(" ", "-"))
    assert any(k == "contact" and msg in m for k, m in got), got


def one_line(g):
    """A wire that joins the line of the next one: its end is moved onto it, then along it to its own pin."""
    for sh in g["sheets"]:
        for w in sh["wires"]:
            for v in sh["wires"]:
                (x0, y0), (x1, y1) = v["points"][:2]
                if v is w or y0 != y1 or abs(x1 - x0) < 20 or w["points"][0][0] != x0: continue
                dx = 10 if x1 > x0 else -10
                p = w["points"]
                w["points"] = [p[0], [x0 + dx / 5, p[0][1]], [x0 + dx / 5, y0], [x0 + dx, y0], [x0 + dx, p[1][1]], *p[1:]]
                return "overlap", w["label"]


def can_colour(g):
    """A CAN L wire with the colour code of CAN H."""
    n = 0
    for sh in g["sheets"]:
        for t in sh["texts"]:
            if t["role"] == "wire" and "GNWH" in t["s"]: t["s"] = t["s"].replace("GNWH", "GN"); n += 1
    return ("colour", "GN") if n else None


def through(g):
    """A wire drawn across the coil it ends on, to its far side."""
    for sh in g["sheets"]:
        s = _sym(sh, "K-HEATER-RELAY:coil")
        w = _wire(sh, "W905")
        if s and w:
            i = 0 if w["points"][0][0] in (s["x"], s["x"] + s["w"]) else -1
            w["points"][i] = [2 * s["x"] + s["w"] - w["points"][i][0], w["points"][i][1]]
            return "through", "W905"


def table_row(g):
    """The wire table says another pin than the drawing."""
    for sh in g["sheets"]:
        for t in sh["texts"]:
            if t["s"].startswith("Heater off lamp, pin 1"): t["s"] = t["s"].replace("pin 1", "pin 2"); return "table", "W908"


def table_wire_id(g):
    for sh in g["sheets"]:
        for t in sh["texts"]:
            if t["s"].startswith("CPT1-HTR-W907"): t["s"] = t["s"].replace("W907", "W908"); return "table", ""


def lost_wire(g):
    n = 0
    for sh in g["sheets"]:
        n += len([w for w in sh["wires"] if w["label"] == "W908"])
        sh["wires"] = [w for w in sh["wires"] if w["label"] != "W908"]
        sh["texts"] = [t for t in sh["texts"] if not (t["role"] == "wire" and t["s"].startswith("W908"))]
    return ("table", "not drawn") if n else None


def wrong_sheet(g):
    """A continued wire that names a sheet it is not on."""
    for sh in g["sheets"]:
        for f in sh["flags"]:
            if f["kind"] != "continuation" or not f["sheet"]: continue
            f["sheet"] = next(n for n in range(1, len(g["sheets"]) + 1) if n not in (f["sheet"], sh["n"]))
            return "flag", ""


def moved_dot(g):
    """A tap of a bus without its dot."""
    for sh in g["sheets"]:
        for s in sh["symbols"]:
            dots = [p for p in s["prims"] if p["kind"] == "circle" and p.get("fill") == "black"]
            if len(dots) > 2: s["prims"].remove(dots[1]); return "", ""


FAULTS = [("EMG-HTR", table_row), ("EMG-HTR", table_wire_id), ("EMG-HTR", lost_wire),
          ("PRP-MCU", one_line), ("PRP-MCU", can_colour), ("EPS-BMS", can_colour), ("PRP-MCU", wrong_sheet),
          ("EPS-DST", through), ("EPS-DST", one_line), ("EPS-DST", wrong_sheet), ("EPS-DST", moved_dot)]      # EPS-DST: the power distribution sheets


@pytest.mark.parametrize("key,fault", FAULTS, ids=[f"{k}-{f.__name__}" for k, f in FAULTS])
def test_seeded_fault_is_found(world, key, fault):
    g = copy.deepcopy(world[1][key])
    want = fault(g)
    assert want, "no place for this fault"
    got = kinds(world, g, fault.__name__)
    assert any((not want[0] or k == want[0]) and want[1] in m for k, m in got), got


def test_the_pass_through_on_a_label_is_checked(world):
    """A wire's label names the pass-through it goes through (D128); a label that names another one is a finding."""
    g = copy.deepcopy(world[1]["AVI-DSP"])
    ts = [t for sh in g["sheets"] for t in sh["texts"] if t["s"].endswith("through WRT")]
    assert ts
    for t in ts: t["s"] = t["s"].replace("WRT", "XYZ")
    assert any(k == "label" and "through XYZ" in m.replace("['XYZ']", "XYZ") for k, m in kinds(world, g, "thru"))


# ---------------------------------------------------------------- the books
@pytest.fixture(scope="module")
def books(world, tmp_path_factory):
    out = tmp_path_factory.mktemp("books")
    st = State(world[2] / "ac")
    export_manual(st, out)
    export_review(st, out)
    return out


def _cut(src, dst, pages):
    """The PDF with only these pages (0-based), in this order."""
    a, b = PdfDocument(str(src)), PdfDocument.new()
    b.import_pages(a, pages)
    b.save(str(dst))


@pytest.mark.slow
def test_the_manual_and_both_books_are_clean_and_complete(world, books):
    rep = check_drawings(world[2] / "ac", books)
    assert [f for f in rep["findings"] if f["kind"] in HARD] == []
    assert rep["totals"]["conductors_checked"] == rep["totals"]["conductors"] == len(world[0].conds)
    assert "scope_unknown" not in rep["totals"]["by_kind"]


@pytest.mark.slow
def test_a_book_with_wrong_pages_is_found(world, books, tmp_path):
    """A page left out, two pages exchanged, the last chapters left out: each is found from the book alone."""
    for name in ("subsystem-wiring-diagrams.pdf", "wiring-manual-review.pdf"):
        p = list(range(len(PdfDocument(str(books / name)))))
        for how, order in (("dropped", p[:12] + p[13:]), ("exchanged", [*p[:12], p[13], p[12], *p[14:]]), ("cut", p[:18]), ("same", p)):
            d = tmp_path / f"{how}-{name[:-4]}"
            d.mkdir()
            _cut(books / name, d / name, order)
            hard = [f for f in check_drawings(world[2] / "ac", d)["findings"] if f["kind"] in HARD]
            assert (hard == []) == (how == "same"), (name, how, hard)


@pytest.mark.slow
def test_a_wrong_line_is_found_in_the_book_itself(world, books, tmp_path, monkeypatch):
    """The review edition is judged by its own pages: the manual beside it is right."""
    (tmp_path / "o").mkdir()
    shutil.copy(books / "subsystem-wiring-diagrams.pdf", tmp_path / "o" / "subsystem-wiring-diagrams.pdf")
    real = summary.words
    monkeypatch.setattr(summary, "words", lambda x: real(x).replace("W140", "W141"))
    export_review(State(world[2] / "ac"), tmp_path / "o")
    bad = {(f["kind"], f["drawing"].partition("/")[0]) for f in check_drawings(world[2] / "ac", tmp_path / "o")["findings"] if f["kind"] in HARD}
    assert ("label", "wiring-manual-review") in bad and {b for _, b in bad} == {"wiring-manual-review"}
