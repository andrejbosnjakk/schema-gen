"""Sub-systems, zones, bundles and Wire IDs (docs/subsystems.md) on the example aircraft: every 1.3 rule fires on its planted
case (examples/aircraft/README.md) and nowhere else; owners, bundles and disconnect zones; the Components tab, the wire
sheet's Subsystem and Bundle columns, the fallback without a Components tab, printed Wire IDs."""
from __future__ import annotations

import shutil
from collections import defaultdict
from pathlib import Path

import pytest
from openpyxl import load_workbook

from schemagen.core import ledger, wdm
from schemagen.core.load import load
from schemagen.core.rules import run_rules

AIRCRAFT = Path(__file__).resolve().parents[1] / "examples" / "aircraft"
NEW = ("component-unassigned", "component-id-mismatch", "owner-ambiguous", "zone-crossing", "wire-id-provisional", "wire-id-duplicate",
       "printed-label-changed", "disconnect-zone-mismatch")


@pytest.fixture(scope="module")
def ac():
    return load(AIRCRAFT)


def found(L) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for i in run_rules(L.model, L.cfg):
        if i.rule in NEW: out[i.rule] |= {o for o in i.objects if not o.startswith("label:")}
    return out


def test_parse_ident_and_placeholders():
    assert wdm.parse_ident("AVI-DSP-CPT-EFIS-Flight display") == dict(system="AVI", subsystem="DSP", zone="CPT", ref="EFIS", name="Flight display")
    assert wdm.parse_ident("EMG-ELT-TAL-ELT:Locator beacon")["name"] == "Locator beacon"
    assert wdm.parse_ident("AVI-LiS-???-TLL-Taxi lights")["zone"] == ""
    assert wdm.parse_ident("HEX") is None and wdm.blank("???") == "" and wdm.blank(" n/a ") == ""


@pytest.mark.parametrize("g,code", [("20", "20"), ("20 AWG", "20"), ("AWG 8", "8"), ("70 mm²", "70MM"), ("2,5mm2", "2.5MM"), ("RG-400", "RG400"),
                                    ("TBD", ""), ("XEN-84", "")])
def test_gauge_code(g, code):
    assert wdm.gauge_code(g, {"RG-?400": "RG400"}) == code


def test_every_rule_fires_on_its_planted_case_only(ac):
    f = found(ac)
    assert f["component-unassigned"] == {"component:OAT-PROBE"}
    assert f["component-id-mismatch"] == {"component:COOLANT-TEMPERATURE-SENSOR"}
    assert f["owner-ambiguous"] == {"conductor:W149", "component:CABIN-LIGHT", "component:MAP-LIGHT"}  # W132/W133 settle by D129 (W148)
    assert f["zone-crossing"] == {"conductor:W094", "conductor:W095", "conductor:W134"}  # the coolant pump in the wrong zone, the fire detector
    assert f["disconnect-zone-mismatch"] == {"connector:X-FW"}
    assert f["wire-id-duplicate"] == {"conductor:W124", "conductor:w124"}
    assert f["printed-label-changed"] == {"conductor:W051"}
    assert f["wire-id-provisional"] == {f"conductor:{x}" for x in ("W094", "W095", "W128", "W134", "W149")}  # follows from the cases above


def test_components_tab_fills_from_the_id_and_reads_names_as_codes(ac):
    c = {x.id: x for x in ac.model.components}
    efis, pump, cts = c["EFIS"], c["COOLANT-PUMP"], c["COOLANT-TEMPERATURE-SENSOR"]
    assert (efis.system, efis.subsystem, efis.zone, efis.ref, efis.key) == ("AVI", "DSP", "CPT", "EFIS", "AVI-DSP")  # "Avionics" / "Flight display"
    assert (pump.zone, pump.ref) == ("CPT", "CP")
    assert cts.subsystem == "MCU"  # the explicit column wins over the ID (and is reported)
    assert {s.key: s.name for s in ac.model.subsystems}["FLT-TRM"] == "Trim"


def test_owners(ac):
    own = {c.id: c.owner for c in ac.model.conductors}
    assert own["W051"] == "AVI-DSP"   # EFIS supply: a controller hub owns its own supply when nothing else is served
    assert own["W058"] == "AVI-COM"   # transponder supply
    assert own["W003"] == own["W008"] == own["W014"] == "EPS-DST"   # feeds from a source to a bus and a contactor's coil feed: the bus's (D126)
    assert own["W001"] == own["W011"] == "EPS-PWR"   # the converter's HV input and the battery's own return stay the source's
    assert own["W024"] == "EPS-DST" and own["W025"] == "LGT-EXT"   # a breaker's line side is the bus's, its load side the load's
    assert own["W135"] == own["W136"] == own["W137"] == "EPS-DST" and own["W138"] == "LGT-INT"   # the panel strip: feed, links, load
    power = {c.id: c.power for c in ac.model.components if c.power}
    assert power["BB-PANEL-BUS-STRIP"] == power["CB-SPARE"] == ["EPS-DST"] and "BB-GROUND-BUS" not in power
    assert own["W125"] == "FLT-TRM" and own["W130"] == "EMG-ELT"  # legs to the shared tail ground splice: the device at the leg
    assert own["W079"] == "PRP-THR"   # throttle sensor supply from the motor controller (a controller by its card): the sensor
    can = {c.owner for c in ac.model.conductors if c.kind == "CAN"}
    assert can == {"AVI-DSP", "PRP-MCU", "EPS-BMS"}  # one CAN bus, three sub-systems
    assert own["W099"] == "AVI-DSP" and own["W101"] == "PRP-MCU" and own["W104"] == "EPS-BMS" and own["W105"] == "PRP-MCU"


def test_bundles_and_disconnect_zones(ac):
    m = ac.model
    halves = {(con.id, h.name): h.zone for con in m.connectors for h in con.halves}
    assert halves[("X-FW", "motor side")] == "MOT" and halves[("X-WR", "wing side")] == "WNG" and halves[("X-TL", "tail side")] == "TAL"
    b = {c.id: c.bundle_id for c in m.conductors}
    assert b["W051"] == "CPT2" and b["W045"] == "CPT1" and b["W124"] == "TAL1" and b["W094"] == ""  # instrument panel split from the cockpit
    assert {x.id for x in m.bundles} == {"CPT1", "CPT2", "MOT1", "TAL1", "WNG1", "WRT"}   # WRT: the wing root pass-through (D128)
    tal = next(x for x in m.bundles if x.id == "TAL1")
    assert tal.zone == "TAL" and "connector:X-TL/tail side" in tal.ends
    assert {c.id: c.wire_id for c in m.conductors}["W131"] == "TAL1-ELT-W131-RG400"  # a named cable type


def test_links_have_no_wire_id(ac):
    assert all(c.wire_id for c in ac.model.conductors if not c.link)


def _copy(tmp_path: Path) -> Path:
    d = tmp_path / "aircraft"
    shutil.copytree(AIRCRAFT, d, ignore=shutil.ignore_patterns("out", "__pycache__"))
    return d


def test_subsystem_and_bundle_columns_override(tmp_path):
    d = _copy(tmp_path)
    wb = load_workbook(d / "wires.xlsx")
    ws = wb["Wires"]
    ws.cell(1, 12, "Subsystem"); ws.cell(1, 13, "Bundle")
    row = next(r for r in range(2, ws.max_row + 1) if ws.cell(r, 1).value == "W132")
    ws.cell(row, 12, "TRM"); ws.cell(row, 13, "TAL2")
    wb.save(d / "wires.xlsx")
    c = {x.id: x for x in load(d).model.conductors}["W132"]
    assert (c.owner, c.bundle_id, c.wire_id) == ("FLT-TRM", "TAL2", "TAL2-TRM-W132-22")


def test_without_components_tab_section_titles_are_the_subsystems(tmp_path):
    d = _copy(tmp_path)
    wb = load_workbook(d / "wires.xlsx"); del wb["Components"]; wb.save(d / "wires.xlsx")
    L = load(d)
    assert any("no component list, 'Components' tab or components file" in w for w in L.warnings)
    own = {c.id: c.owner for c in L.model.conductors}
    assert own["W051"] == "Avionics" and all(not c.wire_id for c in L.model.conductors)
    assert not found(L).get("wire-id-provisional") and not found(L).get("component-unassigned")


def test_printed_wire_ids(tmp_path):
    d = _copy(tmp_path)
    (d / "label_ledger.json").unlink()
    L = load(d)
    led, msgs = ledger.printed(L.model, L.model.ledger, ["W045"])
    assert msgs == ["printed W045 as CPT1-EXT-W045-22"]
    ledger.save(led, d / "label_ledger.json")
    assert not found(load(d)).get("printed-label-changed")
    y = (d / "schemagen.yml").read_text(encoding="utf-8").replace("{id: CPT2, devices: 'EFIS|Com |Transponder|GPS|OAT'}, {id: CPT1}", "{id: CPT9}")
    (d / "schemagen.yml").write_text(y, encoding="utf-8")
    assert found(load(d))["printed-label-changed"] == {"conductor:W045"}


def test_readable_export_keeps_section_bars(tmp_path):
    from schemagen.importers.readable import export
    export(load(AIRCRAFT).model, tmp_path / "x.xlsx")
    ws = load_workbook(tmp_path / "x.xlsx")["Wires"]
    bars = [r[0] for r in ws.iter_rows(min_row=2, values_only=True) if r[0] and not any(r[1:])]
    assert bars[:3] == ["High voltage (stub)", "Power generation and storage", "Exterior lighting"] and "Tail" in bars


def _team_list(tmp_path):
    """The aircraft without its Components tab, and its rows as a team's equipment list: two tabs below title rows, a
    name column in the System column, a row to skip, the EFIS under its long name, the cabin fan only as a similar name."""
    d = tmp_path / "ac"; shutil.copytree(AIRCRAFT, d)
    wb = load_workbook(d / "wires.xlsx")
    rows = [r for r in wb["Components"].iter_rows(min_row=2, values_only=True)]
    del wb["Components"]; wb.save(d / "wires.xlsx")
    from openpyxl import Workbook
    team = Workbook(); tabs = [team.active, team.create_sheet("Avionics")]
    for ws in tabs:
        ws.append(["EQUIPMENT LIST"]); ws.append([None, "IDENTIFICATION"])
        ws.append(["System", "Sub-system", "Component Name", "Team ID (internal)", "Model ID", "Location"])
    for dev, ident, sy, sub, _ in rows:
        name = {"EFIS": "Electronic flight display", "Cabin fan": "Cabin ventilation fan unit"}.get(dev, dev)
        tabs[(ident or "").startswith("AVI")].append([sy, sub, name, None if dev == "Cabin fan" else ident, None, "Plane"])
    tabs[0].append(["FCS", "Stack", "Fuel cell stack", "FCS-STK-MOT-FC-Stack", None, "Plane"])
    team.save(d / "team.xlsx")
    cfg = (d / "schemagen.yml").read_text(encoding="utf-8")
    (d / "schemagen.yml").write_text(cfg + "\ncomponents: {list: team.xlsx, skip: 'Fuel cell'}\n", encoding="utf-8")
    return d


def test_team_component_list(ac, tmp_path):
    """The same owners, bundles and Wire IDs from a team's list as from the Components tab; a near match is only reported
    (with its candidates), and your own components file fills it."""
    from schemagen.importers import component_list
    d = _team_list(tmp_path)
    rows, skipped = component_list.read(d / "team.xlsx", "Fuel cell")
    assert skipped == 1 and not any(r["name"] == "Fuel cell stack" for r in rows) and {r["tab"] for r in rows} == {"Sheet", "Avionics"}
    L = load(d)
    fan = {c.id for c in L.model.components if c.name == "Cabin fan"}
    full = lambda M: {c.id: (c.owner, c.bundle_id, c.wire_id) for c in M.conductors}  # noqa: E731
    a, b = full(ac.model), full(L.model)
    diff = {k for k in a if a[k] != b[k]}
    fan_wires = {k for k in diff if a[k][0] == "CAB-CMF" and b[k][0] in ("", "CAB-CMF")}  # only the fan's wires lose or share an owner
    assert fan_wires and diff - fan_wires == {"W136", "W137"}  # and the panel strip's links lose their bundle: a team list gives a zone only by ID
    assert all(a[k][0] == b[k][0] and not b[k][1] for k in ("W136", "W137"))
    f = found(L)
    strip = {f"component:{x}" for x in ("BB-PANEL-BUS-STRIP", "CB-PANEL-LT", "CB-SPARE", "SW-MAP-LT")}  # zone-only rows: no ID for the team list to carry
    assert f["component-unassigned"] - found(ac)["component-unassigned"] == {f"component:{x}" for x in fan} | strip
    msg = next(i.message for i in run_rules(L.model, L.cfg) if i.rule == "component-unassigned" and f"component:{next(iter(fan))}" in i.objects)
    assert "Cabin ventilation fan unit" in msg
    from openpyxl import Workbook
    mine = Workbook(); mine.active.append(["Device", "ID", "Zone"]); mine.active.append(["Cabin fan", "CAB-CMF-CPT-FAN-Cabin fan", None])
    for dev in ("Panel bus strip", "Breaker 'PANEL LT' 3 A", "Breaker 'SPARE' 5 A", "Switch 'MAP LT'"): mine.active.append([dev, None, "CPT"])
    mine.save(d / "mine.xlsx")
    (d / "schemagen.yml").write_text((d / "schemagen.yml").read_text(encoding="utf-8").replace("skip: 'Fuel cell'", "skip: 'Fuel cell', mine: mine.xlsx"),
                                     encoding="utf-8")
    L2 = load(d)
    assert full(L2.model) == full(ac.model) and found(L2) == found(ac)


def test_list_matcher():
    from schemagen.importers.component_list import Matcher
    mt = Matcher([dict(name="Coolant pump", ident="PRP-CLG-MOT-CP-Coolant pump", model="DLA-12-20-A"),
                  dict(name="Vehicle computer", ident="AVI-CMP-CPT-VCM-Vehicle computer", model=""),
                  dict(name="Cabin light", ident="", model="")])
    assert mt.match("Pump DLA12 (at frame 4)")[:2] == ("exact", [0])      # model code in the name; the location note ignored
    assert mt.match("VCM")[:2] == ("exact", [1])                           # the ID's code
    assert mt.match("cabin  LIGHT")[:2] == ("exact", [2])
    assert mt.match("Cabin lights left")[0] == "near" and mt.match("Strobe")[0] == "none"


def test_distribution_sheets():
    """D126: the bus sheets of EPS-DST fit A3 and draw the panel strip's breakers, the spare one included; elsewhere a breaker's line
    side is a flag to its bus's sub-system."""
    from schemagen.app.server import State
    from schemagen.drawing import layout as L, power as P
    from schemagen.drawing.scope import scene
    from schemagen.drawing.style import areas
    st = State(AIRCRAFT)
    sc = scene(st, "subsystem:EPS-DST")
    assert P.applies(st, sc)
    _, _, aw, ah = areas("A3")["area"]
    pages = P.pages(st, sc)
    for pg in pages:
        r = L.place(pg, "A3")
        if pg.get("root"): assert r["w"] <= aw and r["h"] <= ah, pg["root"]
    strip = [pg for pg in pages if pg.get("root") == "component:BB-PANEL-BUS-STRIP"]
    ids = {it["id"] for pg in strip for it in pg["items"]}
    assert {"component:CB-PANEL-LT", "component:CB-SPARE"} <= ids
    assert any(f["id"].endswith("W138") and f["kind"] == "off_sheet" for pg in strip for f in pg["flags"])
    lt = scene(st, "subsystem:LGT-INT")
    line = [f for f in lt["flags"] if f["at"].startswith("pin:CB-PANEL-LT/") and "W136" in f["id"]]
    assert line and line[0]["drawing"] == "EPS-DST"   # the bus's sub-system drawing


def test_power_sheet_draws_a_loop_wire_once():
    """A second wire between the bus and a part already drawn (a loop) is cut once: two flags that name each other's end, no line back through the sheet."""
    import copy
    from collections import Counter
    from schemagen.app.server import State
    from schemagen.drawing import layout as L, power as P
    from schemagen.drawing.scope import scene
    st = State(AIRCRAFT)
    pg = copy.deepcopy(next(p for p in P.pages(st, scene(st, "subsystem:EPS-DST")) if p.get("root")))
    owner = {p["anchor"]: it["id"] for it in pg["items"] for b in it["blocks"] for p in b["pins"]}
    w = next(w for w in pg["wires"] if pg["root"] in (owner[w["a"]], owner[w["b"]]) and owner[w["a"]] != owner[w["b"]])
    pg["wires"].append(dict(w, id="WLOOP", model="conductor:WLOOP", label="WLOOP"))
    sh = L.place(pg, "A3")
    ids = Counter(x["id"] for x in sh["wires"])
    assert ids.pop("WLOOP") == 2 and max(ids.values()) == 1, ids
    assert {f["target"] for f in sh["flags"] if f["model"] == "conductor:WLOOP"} == {w["a"], w["b"]}


def test_no_wire_of_the_manual_is_drawn_wrong():
    """Every sheet of every sub-system: no two wires on top of each other, none through a part, nothing off the sheet (D132)."""
    from schemagen.app.diagrams import manual_scopes
    from schemagen.app.server import State
    from schemagen.drawing import checks
    from schemagen.drawing.engine import draw
    st = State(AIRCRAFT)
    assert [f for sc in manual_scopes(st) for f in checks.wrong(draw(st, sc))] == []


def test_contacts_come_from_the_sheet_never_from_the_order_of_terminals():
    from types import SimpleNamespace as NS
    from schemagen.core import contacts

    def of(kind, *cells):
        from schemagen.importers.readable import parse_cp
        ends = [NS(extra=dict(readable={"from": c}), end=lambda e, c=c: NS(connector=parse_cp(c)[0], pin=parse_cp(c)[1])) for c in cells]
        ctx = NS(m=NS(conductors=ends), net=NS(by_dev={"X": [(i, 1) for i in range(len(ends))]}), part_of=lambda raw: None)
        c = contacts.of(ctx, NS(raw="X", kind=kind))
        return [{k: v for k, v in x.model_dump().items() if v} for x in c.contacts], c.coil, c.unknown
    estop = ("terminal 11 (pole 1, NC)", "terminal 21 (pole 2, NC)", "terminal 22 (pole 2, NC)", "terminal 12 (pole 1, NC)")
    assert of("switch", *estop) == ([dict(com=".11", nc=".12"), dict(com=".21", nc=".22")], None, [])
    relay = ("terminal 85 (coil -)", "terminal 30 (common)", "terminal 86 (coil +)", "terminal 87 (NO)")
    assert of("relay", *relay) == ([dict(a=".30", b=".87")], (".86", ".85"), [])
    assert of("switch", "supply", "ground", "out up", "out down") == ([], None, ["supply", "ground", "out up", "out down"])
    assert of("switch", "in", "out")[0] == [dict(a="in", b="out")]


def test_pass_throughs(ac, tmp_path):
    """D128: a wire between the two zones of a pass-through is no zone crossing and lies in the pass-through's bundle; an open one
    (no wall) is not marked on the drawing; the half of a disconnect whose wires lead into zones a pass-through joins is no mismatch."""
    from schemagen.core.context import Ctx
    w = next(c for c in ac.model.conductors if c.id == "W140")
    assert w.bundle_id == "WRT" and w.wire_id.startswith("WRT-") and "conductor:W140" not in found(ac)["zone-crossing"]
    assert wdm.derive(Ctx(ac.model, ac.cfg)).through == {[c.id for c in ac.model.conductors].index("W140"): "WRT"}
    d = tmp_path / "ac"; shutil.copytree(AIRCRAFT, d)
    y = d / "schemagen.yml"
    y.write_text(y.read_text(encoding="utf-8").replace("pass_throughs:", "pass_throughs:\n  FW: {name: Firewall, zones: [MOT, CPT], open: true}"),
                 encoding="utf-8")
    L = load(d)
    f = found(L)
    assert not f["zone-crossing"] and not f["disconnect-zone-mismatch"]
    assert {c.bundle_id for c in L.model.conductors if c.id in ("W094", "W095", "W134")} == {"FW"}
    assert set(wdm.derive(Ctx(L.model, L.cfg)).through.values()) == {"WRT"}    # open: nothing to mark on a wire


def test_zone_pages():
    """1.3b goal 3: the zone map links every pair of zones a disconnect or pass-through joins; the disconnect table has a row per
    harness connector and the pass-through its wire; the crossings page lists the zone findings that are left."""
    from schemagen.app.server import State
    from schemagen.drawing import zonemap as Z
    st = State(AIRCRAFT)
    assert [(lk["zones"], lk["disconnects"], [p for p, _, _ in lk["passes"]]) for lk in Z.links(st)] == \
        [(("CPT", "MOT"), ["X-FW"], []), (("CPT", "WNG"), ["X-WR"], ["WRT"]), (("CPT", "TAL"), ["X-TL"], [])]
    assert {d["id"]: d["halves"][1][1] for d in Z.disconnects(st)} == {"X-FW": "MOT", "X-TL": "TAL", "X-WR": "WNG"}
    assert [(p["id"], p["wires"]) for p in Z.passes(st)] == [("WRT", ["W140"])]
    assert len(Z.crossings(st)) == 4                         # W094, W095, W134 and the X-FW motor side
    info = dict(title="", scope="book", revision="", date="", drawn_by="", source="")
    pages = Z.zone_map(st, info) + Z.disconnect_pages(st, info) + Z.crossing_pages(st, info)
    assert len(pages) == 4
