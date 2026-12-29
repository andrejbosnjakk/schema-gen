"""The 1.0 app API (docs/api.md): start screen, session, workspace, cards, edits, simulate overlay, sources, export, errors."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import run_export
from fastapi.testclient import TestClient

from schemagen.app.server import create_app

ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT = ROOT / "examples" / "aircraft"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHEMAGEN_HOME", str(tmp_path / "home"))
    return tmp_path / "home"


@pytest.fixture
def empty(home):
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture
def ac(home, tmp_path):
    d = tmp_path / "aircraft"
    shutil.copytree(AIRCRAFT, d, ignore=shutil.ignore_patterns("out", "__pycache__"))
    return TestClient(create_app(d), raise_server_exceptions=False), d


def err(r, code, status=None):
    assert status is None or r.status_code == status, r.text
    assert r.status_code >= 400, r.text
    e = r.json()["error"]
    assert e["code"] == code and e["message"] and isinstance(e["retry"], bool) and "Traceback" not in r.text


# ---------------------------------------------------------------- session
def test_no_project_start(empty, home):
    assert empty.get("/api/health").json()["graphviz"].keys() >= {"found", "version", "message"}
    s = empty.get("/api/session").json()
    assert s["project"] is None and s["recent"] == [] and s["tour_done"] is False and s["theme"] == "light" and s["shift_hint"] is False
    err(empty.get("/api/workspace"), "no-project")
    assert empty.post("/api/settings", json={"tour_done": True, "theme": "dark", "shift_hint": True}).json() == {"ok": True}
    assert (home / "settings.json").is_file()
    s = empty.get("/api/session").json()
    assert s["tour_done"] is True and s["theme"] == "dark" and s["shift_hint"] is True   # the shift-click tip is shown once (1.3e)


def test_open_example_copies_once(empty, home, monkeypatch):
    monkeypatch.setenv("SCHEMAGEN_EXAMPLE", str(AIRCRAFT))
    w = empty.post("/api/open", json={"example": True}).json()
    copy = home / "projects" / "Example aircraft"
    assert (copy / "schemagen.yml").is_file() and w["project"]["root"] == str(copy)
    (copy / "marker.txt").write_text("x", encoding="utf-8")
    empty.post("/api/open", json={"example": True})
    assert (copy / "marker.txt").is_file()  # not copied over again
    s = empty.get("/api/session").json()
    assert s["project"]["name"] == "Example aircraft" and s["recent"][0]["path"] == str(copy)


def test_import_sheet_and_bad_files(empty):
    r = empty.post("/api/import", files={"file": ("My sheet.xlsx", (AIRCRAFT / "wires.xlsx").read_bytes())})
    assert r.status_code == 200 and r.json()["project"]["name"] == "My sheet" and len(r.json()["conductors"]) == 149
    err(empty.post("/api/import", files={"file": ("x.txt", b"hi")}), "bad-request")
    err(empty.post("/api/import", files={"file": ("x.xlsx", b"not a workbook")}), "import-failed")
    err(empty.post("/api/import", files={"file": ("x.xlsx", b"")}), "import-failed")


# ---------------------------------------------------------------- bad requests never crash
@pytest.mark.parametrize("path,body", [
    ("/api/open", {"path": "C:/definitely/not/here"}), ("/api/open", {}), ("/api/open", {"x": 1}),
    ("/api/settings", {"theme": "pink"}), ("/api/settings", {"nope": 1}), ("/api/settings", {"tour_done": "yes"}), ("/api/settings", {"shift_hint": 1}),
])
def test_bad_session_requests(empty, path, body):
    r = empty.post(path, json=body)
    assert 400 <= r.status_code < 500 and r.json()["error"]["message"]


def test_bad_bodies_and_ids(ac):
    c, _ = ac
    err(c.get("/api/card/component/NOPE"), "not-found")
    err(c.get("/api/card/wire/NOPE"), "not-found")
    err(c.post("/api/simulate", content=b"{not json", headers={"content-type": "application/json"}), "bad-request")
    err(c.post("/api/simulate", json={"bogus": 1}), "bad-request")
    err(c.post("/api/positions", json={"positions": [1]}), "bad-request")
    err(c.post("/api/positions", json={"positions": {"CB-XPDR": ["a", 1]}}), "bad-request")
    err(c.post("/api/sources", json={"attach": "NOPE", "nominal_V": 14}), "not-found")
    err(c.post("/api/sources", json={"attach": "BB-CABIN-BUS", "type": "fusion", "nominal_V": 14}), "bad-request")
    err(c.post("/api/sources", json={"attach": "BB-CABIN-BUS"}), "bad-request")
    err(c.delete("/api/sources/SRC-9"), "not-found")
    err(c.post("/api/export", json={"kind": "pdf"}), "bad-request")
    err(c.post("/api/reveal", json={"path": "C:/Windows"}), "bad-request")
    assert c.get("/api/workspace").status_code == 200  # still alive


def test_unexpected_error_is_internal_and_logged(ac, home, monkeypatch):
    c, _ = ac
    from schemagen.app import workspace

    def boom(*a, **k): raise RuntimeError("secret cause")
    monkeypatch.setattr(workspace, "workspace", boom)
    r = c.get("/api/workspace")
    err(r, "internal", 500)
    assert "secret cause" not in r.text
    assert "secret cause" in (home / "logs" / "schemagen.log").read_text(encoding="utf-8")


# ---------------------------------------------------------------- workspace, cards, edits
def test_workspace_shape(ac):
    c, d = ac
    w = c.get("/api/workspace").json()
    assert {"project", "components", "edges", "conductors", "issues", "zones", "positions", "sources", "palette"} <= w.keys()
    assert len(w["conductors"]) == 149 and all(n["id"] and n["rank"] in range(5) for n in w["components"])
    wire = next(x for x in w["conductors"] if x["id"] == "W045")
    assert wire["gauge"].startswith("22") and wire["from"] and wire["to"] and wire["hex"].startswith("#")
    assert any(e["label"] == f"{len(e['wires'])} wires" for e in w["edges"]) and all(e["wires"] for e in w["edges"])
    assert all(i["title"] for i in w["issues"])
    assert c.post("/api/positions", json={"positions": {"CB-XPDR": [10, 20.5]}}).json() == {"ok": True}
    assert (d / "layout.json").is_file() and c.get("/api/workspace").json()["positions"]["CB-XPDR"] == [10, 20.5]



def test_map_categories_and_view(ac, home):
    """1.3e A: each part's sub-system as the manual draws it (D126 buses and breakers, D130 adopted switches), the systems and zones
    to colour by, and the colour choice kept per project in the user's settings."""
    c, d = ac
    w = c.get("/api/workspace").json()
    sub = {n["id"]: n["sub"] for n in w["components"]}
    assert sub["EFIS"] == "AVI-DSP" and sub["BB-PANEL-BUS-STRIP"] == "EPS-DST" and sub["SW-MAP-LT"] == "LGT-INT" and sub["X-FW"] == ""
    cat = w["categories"]
    assert [s["code"] for s in cat["systems"]][:3] == ["EPS", "AVI", "LGT"]
    assert cat["systems"][0]["subs"][0] == {"key": "EPS-PWR", "name": "Power generation and storage"}
    assert [z["id"] for z in cat["zones"]] == ["CPT", "MOT", "WNG", "TAL"] and w["view"] == {"colour": "subsystem", "hint": False}
    assert c.post("/api/view", json={"colour": "zone"}).json() == {"colour": "zone", "hint": False}
    assert c.get("/api/workspace").json()["view"]["colour"] == "zone"   # the cached workspace carries the view too (a reload)
    err(c.post("/api/view", json={"colour": "rainbow"}), "bad-request", 400)
    assert TestClient(create_app(d)).get("/api/workspace").json()["view"]["colour"] == "zone"   # a new session of the same project
    import json
    assert json.loads((home / "settings.json").read_text(encoding="utf-8"))["projects"][str(d)] == {"colour": "zone"} and not (d / "layout.json").exists()


def test_cards(ac):
    c, _ = ac
    k = c.get("/api/card/component/CB-XPDR").json()
    assert k["id"] == "CB-XPDR" and k["rating_A"] == 15 and k["connectors"]
    w = c.get("/api/card/wire/W045").json()
    assert w["id"] == "W045" and w["issues"] and w["from"] and w["to"]


def test_cards_are_read_only(ac):
    """D131: the cards show; the wire sheet is where a change is made. The card-edit endpoints are gone."""
    c, d = ac
    for path, body in (("/api/component/CB-XPDR", {"rating_A": 5}), ("/api/wire/W045", {"gauge": "18"})):
        assert c.post(path, json=body).status_code in (404, 405)
    assert not (d / "changes").exists()


# ---------------------------------------------------------------- simulate and sources
def test_overlay_tells_the_three_mistakes_apart(ac):
    c, _ = ac
    o = c.post("/api/simulate", json={}).json()
    it = o["items"]
    assert it["conductor:W045"]["status"] == "error" and "W045" in it["conductor:W045"]["reason"] and "10 A LANDING LT breaker" in it["conductor:W045"]["reason"]
    assert it["component:CB-XPDR"]["status"] == "error" and "15 A XPDR breaker is above" in it["component:CB-XPDR"]["reason"]
    assert it["component:BB-CABIN-BUS"]["status"] == "off" and "no power source" in it["component:BB-CABIN-BUS"]["reason"].lower()  # grey, not red
    assert o["ok"] is False and o["summary"]["unpowered"] >= 1 and o["summary"]["text"]
    cabin = next(b for b in o["buses"] if b["id"] == "BB-CABIN-BUS")
    assert cabin["powered"] is False and cabin["voltage_V"] < 0.5


def test_source_powers_the_cabin_bus(ac):
    c, d = ac
    w = c.post("/api/sources", json={"attach": "BB-CABIN-BUS", "type": "battery", "nominal_V": 14, "name": "Test battery"}).json()
    assert len(w["sources"]) == 1 and w["sources"][0]["attach"] == "BB-CABIN-BUS" and w["sources"][0]["nominal_V"] == 14
    sid = w["sources"][0]["id"]
    assert any(n["id"] == sid and n["rank"] == 0 for n in w["components"])
    o = c.post("/api/simulate", json={}).json()
    assert "component:BB-CABIN-BUS" not in o["items"] and o["summary"]["unpowered"] == 0
    assert next(b for b in o["buses"] if b["id"] == "BB-CABIN-BUS")["powered"] is True
    assert len(TestClient(create_app(d)).get("/api/workspace").json()["sources"]) == 1  # it lives in the project
    w = c.delete(f"/api/sources/{sid}").json()
    assert w["sources"] == [] and c.post("/api/simulate", json={}).json()["summary"]["unpowered"] >= 1


# ---------------------------------------------------------------- export
def test_export_files(ac):
    c, d = ac
    for kind, name in (("pinout", "checklist.xlsx"), ("pinout", "checklist.html"), ("wirelist", "wirelist.xlsx")):
        r = run_export(c, kind=kind).json()
        assert name in r["files"] and (d / "out" / name).is_file() and r["folder"] == str(d / "out")
    r = run_export(c, kind="faults").json()
    assert r["files"] and all((d / "out" / f).is_file() for f in r["files"])


@pytest.mark.slow
def test_export_drawings(ac):
    c, d = ac
    r = run_export(c, kind="drawings")
    assert r.status_code == 200, r.text
    files = r.json()["files"]
    assert "wiring-diagrams.pdf" in files and all((d / "out" / f).is_file() for f in files)


@pytest.mark.slow
def test_export_manual_and_review(ac):
    """1.3e: the Export menu's first two items, the wiring manual and its review edition."""
    c, d = ac
    for kind, name in (("manual", "subsystem-wiring-diagrams.pdf"), ("review", "wiring-manual-review.pdf")):
        r = run_export(c, kind=kind)
        assert r.status_code == 200, r.text
        assert name in r.json()["files"] and (d / "out" / name).stat().st_size > 10_000


def test_chapter_of_a_component(ac):
    """The card's "Open its chapter in the manual (sheet n)": the sub-system drawing that shows it, opened in the viewer."""
    c, _ = ac
    ch = c.get("/api/chapter/CB-XPDR").json()
    assert ch["scope"].startswith("subsystem:") and 1 <= ch["sheet"] <= ch["sheets"] and ch["title"]
    v = c.get("/api/diagram", params={"scope": ch["scope"]}).json()
    assert len(v["sheets"]) == ch["sheets"] and "XPDR" in v["sheets"][ch["sheet"] - 1]
    err(c.get("/api/chapter/NOPE"), "not-found")


# ---------------------------------------------------------------- speed
def test_500_wire_readable_import_is_fast(empty, tmp_path):
    out = tmp_path / "syn"
    subprocess.run([sys.executable, "-m", "schemagen", "synth", "--readable", "--wires", "500", "--seed", "3", "-o", str(out)],
                   check=True, capture_output=True, env={**os.environ, "PYTHONPATH": str(ROOT)})
    sheet = next(out.rglob("*.xlsx"))
    t = time.perf_counter()
    r = empty.post("/api/import", files={"file": ("big.xlsx", sheet.read_bytes())})
    dt = time.perf_counter() - t
    assert r.status_code == 200 and len(r.json()["conductors"]) >= 450 and dt < 3, (dt, r.text[:200])
