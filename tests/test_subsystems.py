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
    assert f["owner-ambiguous"] == {"conductor:W132", "conductor:W133", "component:ELEVATOR-TRIM-SERVO", "component:ELT"}
    assert f["zone-crossing"] == {"conductor:W094", "conductor:W095", "conductor:W134"}  # the coolant pump in the wrong zone, the fire detector
    assert f["disconnect-zone-mismatch"] == {"connector:X-FW"}
    assert f["wire-id-duplicate"] == {"conductor:W124", "conductor:w124"}
    assert f["printed-label-changed"] == {"conductor:W051"}
    assert f["wire-id-provisional"] == {f"conductor:{x}" for x in ("W094", "W095", "W128", "W132", "W133", "W134")}  # follows from the cases above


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
    assert own["W003"] == "EPS-PWR"   # DC-DC output to the firewall: the source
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
    assert {x.id for x in m.bundles} == {"CPT1", "CPT2", "MOT1", "TAL1", "WNG1"}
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
        tabs[ident.startswith("AVI")].append([sy, sub, name, None if dev == "Cabin fan" else ident, None, "Plane"])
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
    assert diff and all(a[k][0] == "CAB-CMF" and b[k][0] in ("", "CAB-CMF") for k in diff)  # only the fan's wires lose or share an owner
    f = found(L)
    assert f["component-unassigned"] - found(ac)["component-unassigned"] == {f"component:{x}" for x in fan}
    msg = next(i.message for i in run_rules(L.model, L.cfg) if i.rule == "component-unassigned" and f"component:{next(iter(fan))}" in i.objects)
    assert "Cabin ventilation fan unit" in msg
    from openpyxl import Workbook
    mine = Workbook(); mine.active.append(["Device", "ID"]); mine.active.append(["Cabin fan", "CAB-CMF-CPT-FAN-Cabin fan"]); mine.save(d / "mine.xlsx")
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
