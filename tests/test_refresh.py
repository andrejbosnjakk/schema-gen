"""Refresh from the sheet (D136), what the importer reports instead of passing over (D137), and the verdict every export of drawings carries (D135)."""
import io
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from schemagen.app import checked
from schemagen.app.server import State, create_app

H = ["Label", "Name", "From", "From connector / pin", "To", "To connector / pin", "Voltage", "Current (A)", "Gauge", "Length (m)", "Weight (g)"]
ROWS = [["L1", "feed", "Main battery", "positive terminal", "Breaker 'LAMP' 5 A", "line side", "14 V", 1, 20, 1, None],
        ["L2", "lamp supply", "Breaker 'LAMP' 5 A", "load side", "Cabin lamp", "pin 1", "14 V", 1, 20, 1, None],
        ["L3", "lamp return", "Cabin lamp", "pin 2", "Main battery", "negative terminal", "14 V", 1, 20, 1, None]]


def sheet(rows, head=H) -> bytes:
    wb = Workbook(); ws = wb.active
    ws.append(head); ws.append(["Lighting"])
    for r in rows: ws.append(r)
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


def project(tmp_path, rows, head=H) -> Path:
    d = tmp_path / "p"; d.mkdir(exist_ok=True)
    (d / "w.xlsx").write_bytes(sheet(rows, head))
    (d / "schemagen.yml").write_text("source: {path: w.xlsx, format: readable}\nrevision: A\n", encoding="utf-8")
    return d


def edit(row, col, value):
    rows = [list(r) for r in ROWS]; rows[row][col] = value
    return rows


def found(tmp_path, rows, rule):
    return [i for i in State(project(tmp_path, rows)).issues if i.rule == rule]


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHEMAGEN_HOME", str(tmp_path / "home"))
    d = project(tmp_path, ROWS)
    return TestClient(create_app(d)), d


# ---------------------------------------------------------------- the importer reports
def test_a_row_without_a_second_end_is_reported_and_the_rest_is_read(tmp_path):
    st = State(project(tmp_path, edit(1, 4, None)))
    assert [c.label for c in st.m.conductors] == ["L1", "L3"]
    i, = [i for i in st.issues if i.rule == "row-incomplete"]
    assert i.severity == "error" and "row 4" in i.message and "L2" in i.message


@pytest.mark.parametrize("cell", ["the red one near left", "same as other", "somewhere near the bus"])
def test_a_cell_that_describes_a_place_is_not_a_terminal(tmp_path, cell):
    assert found(tmp_path, edit(1, 3, cell), "readable-cell")


@pytest.mark.parametrize("cell", ["line stud", "red lead", "tip + ring", "J2, pin 5", "fuse output", "Connector, V_in 5 V"])
def test_named_terminals_still_read(tmp_path, cell):
    assert not found(tmp_path, edit(1, 3, cell), "readable-cell")


def test_an_empty_pin_cell_is_reported_per_part(tmp_path):
    i, = found(tmp_path, edit(1, 5, None), "pin-missing")
    assert "Cabin lamp" in i.message and "L2" in i.message


def test_voltages_that_disagree(tmp_path):
    assert not found(tmp_path, ROWS, "voltage-clash")
    assert found(tmp_path, edit(1, 6, "28 V"), "voltage-clash")          # through the breaker
    assert found(tmp_path, edit(2, 6, "400 V"), "voltage-clash")         # the two terminals of the battery
    assert not found(tmp_path, edit(1, 6, "13.8 V"), "voltage-clash")    # the same system written another way


def test_number_cells_that_do_not_read(tmp_path):
    assert found(tmp_path, edit(0, 7, "#REF!"), "import-note")[0].severity == "warning"
    i, = [i for i in found(tmp_path, edit(0, 7, "TBD"), "import-note") if "TBD" in i.message]
    assert i.severity == "info"


def test_a_missing_column(tmp_path):
    head = [h if h != "Voltage" else "V" for h in H]
    assert [i.rule for i in State(project(tmp_path, ROWS, head)).issues if i.rule == "column-missing"]
    for gone in ("To connector / pin", "From connector / pin"):
        with pytest.raises(SystemExit, match=gone): State(project(tmp_path, ROWS, [h if h != gone else "x" for h in H]))


# ---------------------------------------------------------------- refresh
def test_refresh_reads_the_sheet_again_and_says_what_changed(app):
    c, d = app
    assert c.get("/api/sheet").json()["changed"] is False
    assert c.post("/api/refresh").json()["changes"] is None
    c.post("/api/positions", json={"positions": {"CABIN-LAMP": [1, 2]}})
    rows = edit(1, 8, 18); rows[2][0] = "L9"; rows.append(["L4", "spare", "Main battery", "positive terminal", "Fan", "pin 1", "14 V", 1, 20, 1, None])
    (d / "w.xlsx").write_bytes(sheet(rows))
    assert c.get("/api/sheet").json()["changed"] is True
    r = c.post("/api/refresh").json()
    ch = r["changes"]
    assert [w["label"] for w in ch["added"]] == ["L4"] and ch["removed"] == [] and ch["parts"]["added"] == ["Fan"]
    assert {w["label"]: [f["field"] for f in w["fields"]] for w in ch["changed"]} == {"L2": ["Gauge"], "L9": ["Label"]}      # a new label is not a new wire
    assert r["workspace"]["positions"] == {"CABIN-LAMP": [1, 2]} and c.get("/api/sheet").json()["changed"] is False


def test_a_newer_copy_replaces_the_sheet_and_the_old_one_is_kept(app):
    c, d = app
    old = (d / "w.xlsx").read_bytes()
    r = c.post("/api/update", files={"file": ("export (3).xlsx", sheet(ROWS[:2]))})
    assert r.status_code == 200 and [w["label"] for w in r.json()["changes"]["removed"]] == ["L3"]
    kept, = (d / "previous").glob("w *.xlsx")
    assert kept.read_bytes() == old and len(load_workbook(d / "w.xlsx").active["A"]) == 4
    assert r.json()["workspace"]["project"]["root"] == str(d)


@pytest.mark.parametrize("name,data", [("w.xlsx", b"not a workbook"), ("w.xlsx", sheet([])), ("w.csv", b"a,b\n"), ("w.xlsx", sheet(ROWS, ["x"] * 11))])
def test_a_sheet_that_cannot_be_read_changes_nothing(app, name, data):
    c, d = app
    old = (d / "w.xlsx").read_bytes()
    r = c.post("/api/update", files={"file": (name, data)})
    assert r.status_code >= 400 and r.json()["error"]["message"]
    assert (d / "w.xlsx").read_bytes() == old and not list((d / "previous").glob("*") if (d / "previous").exists() else [])
    assert len(c.get("/api/workspace").json()["conductors"]) == 3 and c.get("/api/sheet").json()["changed"] is False


def test_a_broken_sheet_on_disk_keeps_the_project_open(app):
    c, d = app
    (d / "w.xlsx").write_bytes(b"half a file")
    assert c.post("/api/refresh").status_code >= 400
    assert len(c.get("/api/workspace").json()["conductors"]) == 3
    (d / "w.xlsx").unlink()
    assert c.get("/api/sheet").json()["missing"] is True and c.post("/api/refresh").status_code == 404


# ---------------------------------------------------------------- checked exports
def export(c, **body):
    j = c.post("/api/export", json=body).json()
    for _ in range(600):
        if j["state"] != "running": return j
        time.sleep(0.1); j = c.get(f"/api/export/{j['job']}").json()
    raise AssertionError("the export did not end")


@pytest.mark.parametrize("body", [dict(kind="manual"), dict(kind="review"), dict(kind="overview"), dict(kind="drawings"), dict(kind="diagram", scope="component:CABIN-LAMP")])  # noqa: E501
def test_every_export_of_drawings_is_checked(app, body):
    c, d = app
    j = export(c, **body)
    assert j["state"] == "done" and j["check"]["ok"] is True and j["check"]["text"].startswith("Checked"), j
    assert "match your sheet" in (d / "out" / checked.REPORT).read_text(encoding="utf-8")


def test_a_wrong_drawing_is_not_passed(app, monkeypatch):
    from schemagen.app import diagrams
    real = diagrams.draw

    def swapped(st, scope, *a, **k):        # an engine that draws the wrong label on a wire
        g = real(st, scope, *a, **k)
        for sh in g["sheets"]:
            for t in sh["texts"]: t["s"] = t["s"].replace("L2 20 AWG", "L3 20 AWG")
        return g
    monkeypatch.setattr(diagrams, "draw", swapped)
    c, d = app
    j = export(c, kind="manual")
    assert j["check"]["ok"] is False and "Do not use" in j["check"]["text"] and j["check"]["problems"]


def test_a_sheet_that_changed_since_it_was_opened(app):
    c, d = app
    (d / "w.xlsx").write_bytes(sheet(edit(1, 8, 18)))
    j = export(c, kind="manual")
    assert j["check"]["ok"] is False and "Refresh" in j["check"]["text"]


def test_a_lost_page_or_chapter_does_not_lose_the_book(app, monkeypatch):
    from schemagen.app import diagrams
    from schemagen.drawing import overview

    def no(*a, **k): raise overview.NoRoute("no way")
    monkeypatch.setattr(overview, "_page", no)
    c, d = app
    j = export(c, kind="manual")
    assert j["state"] == "done" and "wiring-manual.pdf" in j["files"] and any("all wires" in f for f in j["failed"]) and j["check"]["ok"] is False
    monkeypatch.setattr(diagrams, "draw", no)
    j = export(c, kind="review")
    assert j["state"] == "done" and j["failed"] == ["Lighting"] and j["check"]["ok"] is False and "Could not be drawn: Lighting" in j["check"]["text"]


def test_an_unfinished_row_is_said_with_the_drawings(app):
    c, d = app
    (d / "w.xlsx").write_bytes(sheet(edit(1, 4, None))); c.post("/api/refresh")
    assert "1 unfinished row of the sheet is not drawn" in export(c, kind="manual")["check"]["text"]
