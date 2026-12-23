"""Fixes from the product review of the 1.0 app (decisions D96-D104): a user's own sheet, import, export, cards, session."""
import os
import shutil
from pathlib import Path

import pytest
from conftest import run_export
from openpyxl import load_workbook

from schemagen.app import userdata
from test_api import AIRCRAFT, ac, empty, err, home  # noqa: F401  (fixtures)


def test_tests_use_a_temporary_user_folder(home):  # noqa: F811
    assert userdata.home() == Path(os.environ["SCHEMAGEN_HOME"])


def test_conftest_points_the_user_folder_at_a_temp_dir():
    assert "schemagen-home" in os.environ["SCHEMAGEN_HOME"] and userdata.home() == Path(os.environ["SCHEMAGEN_HOME"])


def test_imported_sheet_simulates_like_the_example(empty):  # noqa: F811
    """No cards, no schemagen.yml extras: switches, relays and contactors without part data count as closed."""
    w = empty.post("/api/import", files={"file": ("wires.xlsx", (AIRCRAFT / "wires.xlsx").read_bytes())}).json()
    kinds = {n["id"]: n["kind"] for n in w["components"]}
    assert kinds["MAIN-BATTERY"] == "battery" and kinds["BACKUP-BATTERY"] == "battery" and kinds["DC-DC-CONVERTER"] == "dcdc"
    assert kinds["BATTERY-MANAGEMENT-SYSTEM"] == "device" and kinds["CB-DCDC"] == "breaker"
    assert {n["id"]: n["rank"] for n in w["components"]}["MAIN-BATTERY"] == 0
    assert any(i["rule"] == "no-power-source" and i["title"] == "Cabin bus has no power source" and i["objects"] == ["component:BB-CABIN-BUS"]
               for i in w["issues"])
    o = empty.post("/api/simulate", json={}).json()   # no part data: no battery has a voltage of its own, so the app asks first
    assert o["need_source"]["title"] == "Nothing can power this system yet" and "items" not in o
    assert o["need_source"]["batteries"] == ["Backup battery", "HV battery pack", "Main battery"] and "MAIN-BATTERY" in o["need_source"]["suggest"]
    assert "DC-DC converter needs its input powered" in o["need_source"]["reason"]
    o = empty.post("/api/simulate", json={"batteries": True}).json()
    assert o["assumed"] and "voltage assumed from the sheet" in o["summary"]["text"]
    v = {b["id"]: b for b in o["buses"]}
    assert v["BB-MAIN-BUS"]["powered"] and v["BB-ESSENTIAL-BUS"]["powered"] and v["BB-MAIN-BUS"]["voltage_V"] > 13
    assert not v["BB-CABIN-BUS"]["powered"] and o["ok"] is False
    assert (o["summary"]["problems"], o["summary"]["trips"], o["summary"]["unpowered"]) == (2, 0, 1)
    assert any("Battery contactor" in a and "taken as closed" in a for a in o["assumptions"])
    assert any("Switch 'MASTER'" in a and "taken as closed" in a for a in o["assumptions"])


def test_import_not_a_wire_sheet(empty, home):  # noqa: F811
    r = empty.post("/api/import", files={"file": ("notes.csv", b"Name,Price,Colour\nbolt,3,red\nnut,1,blue\n")})
    err(r, "import-failed", 422)
    e = r.json()["error"]
    assert e["retry"] is False
    assert e["message"] == "notes.csv has no wires schemagen can read. A wire sheet needs at least the columns Label, From and To."
    assert not (home / "projects" / "notes").exists()
    s = empty.get("/api/session").json()
    assert s["recent"] == [] and s["project"] is None
    e = empty.post("/api/import", files={"file": ("x.xlsx", b"not a workbook")}).json()["error"]
    assert e["message"] == "x.xlsx could not be read. Save it as .xlsx or .csv and try again." and ".." not in e["message"]


def test_health_reports_graphviz(empty):  # noqa: F811
    h = empty.get("/api/health").json()
    assert h["graphviz"].keys() >= {"found", "version", "message"} and "drawings" not in h


def test_failed_drawings_export_leaves_no_files(ac, monkeypatch):  # noqa: F811
    c, d = ac
    def boom(*a, **k): raise RuntimeError("boom")
    monkeypatch.setattr("schemagen.app.diagrams.Book", boom)
    assert run_export(c, kind="drawings").status_code >= 400
    assert not (d / "out").exists() or not list((d / "out").iterdir())


def test_checklist_export(ac):  # noqa: F811
    c, d = ac
    r = run_export(c, kind="pinout").json()
    assert sorted(r["files"]) == ["checklist.html", "checklist.xlsx"]
    h = (d / "out" / "checklist.html").read_text(encoding="utf-8")
    assert "<title>Wiring checklist</title>" in h and "<h1>Wiring checklist</h1>" in h and "aircraft" in h
    assert "@page{size:A4 portrait" in h and "table-header-group" in h and "break-after:avoid" in h
    assert h.count('<th class="tick">Connected</th>') == h.count("<table>") and h.count('<th class="tick">Continuity</th>') == h.count("<table>")
    assert "http://" not in h and "https://" not in h and "<link" not in h and "<script" not in h
    ws = load_workbook(d / "out" / "checklist.xlsx").worksheets[0]
    heads = [x for x in ws.iter_rows(values_only=True) if x[0] == "connector / half"]
    assert heads and all("Connected" in x and "Continuity" in x for x in heads)


def test_card_rows_have_display_text(ac):  # noqa: F811
    c, _ = ac
    k = c.get("/api/card/component/CB-DCDC").json()
    rows = [p for con in k["connectors"] for p in con["pins"]]
    assert rows and all({"pin", "pin_name", "wire", "wire_label", "wire_name", "other", "gauge"} <= p.keys() for p in rows)
    assert all("(" not in p["other"] for p in rows)
    line = next(p for p in rows if p["pin"] == "LINE")  # a text terminal: its text is the pin
    assert line["wire_name"] and line["pin_name"] == ""
    kb = [p for con in c.get("/api/card/component/K-BATTERY-CONTACTOR").json()["connectors"] for p in con["pins"]]
    assert any(p["other"] == "Breaker 'BATTERY' 30 A LINE" for p in kb)  # no code in brackets


def test_close_session_and_recent(empty, home, tmp_path):  # noqa: F811
    empty.post("/api/import", files={"file": ("a.xlsx", (AIRCRAFT / "wires.xlsx").read_bytes())})
    assert empty.get("/api/session").json()["project"]["name"] == "a"
    assert empty.post("/api/close").json() == {"ok": True}
    s = empty.get("/api/session").json()
    assert s["project"] is None and [r["name"] for r in s["recent"]] == ["a"]
    err(empty.get("/api/workspace"), "no-project")
    folder = Path(s["recent"][0]["path"])
    shutil.copytree(folder, tmp_path / "gone")
    empty.post("/api/open", json={"path": str(tmp_path / "gone")})
    shutil.rmtree(tmp_path / "gone")
    assert [r["name"] for r in empty.get("/api/session").json()["recent"]] == ["a"]  # the vanished folder is not listed
    assert empty.post("/api/recent/remove", json={"path": str(folder)}).json() == {"ok": True}
    assert empty.get("/api/session").json()["recent"] == [] and folder.is_dir()
    err(empty.post("/api/recent/remove", json={}), "bad-request")


@pytest.mark.slow
def test_manual_of_an_imported_sheet(empty, tmp_path):  # noqa: F811
    """A sheet without a Components tab gives no component a sub-system (its wires take theirs from the section titles): the manual then has a
    chapter per sub-system of the wires, as the drawings place them, not one 'unassigned' chapter that draws nothing; a title with a slash
    is one drawing file."""
    from schemagen.app.diagrams import manual_scopes
    from schemagen.app.server import State
    from schemagen.drawing.engine import stem
    wb = load_workbook(AIRCRAFT / "wires.xlsx")
    del wb["Components"]
    wb["Wires"]["A6"] = "Power generation / storage"
    wb.save(tmp_path / "wires.xlsx")
    empty.post("/api/import", files={"file": ("wires.xlsx", (tmp_path / "wires.xlsx").read_bytes())})
    st = State(Path(empty.get("/api/session").json()["recent"][0]["path"]))
    assert not any(c.key for c in st.m.components) and all(cd.subsystem for cd in st.m.conductors)
    scopes = manual_scopes(st)
    assert "subsystem:Power generation / storage" in scopes and "subsystem:unassigned" not in scopes
    r = run_export(empty, wait=600, kind="manual")
    assert r.status_code == 200 and "wiring-manual.pdf" in r.json()["files"], r.text
    assert {f"drawings/{stem(sc)}.pdf" for sc in scopes} <= set(r.json()["files"])  # every chapter drawn
    assert "drawings/subsystem-Power generation - storage.pdf" in r.json()["files"]
