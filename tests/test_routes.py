"""The routes between two parts (D142): only what the parts really join. A relay's coil is not joined to its contacts, ground is no route."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_shared_terminals import project

from schemagen.app.routes import MOST, routes
from schemagen.app.server import State, create_app

ROOT = Path(__file__).resolve().parents[1]
BAT, GND = ("Main battery", "positive terminal"), ("Ground bus", "Stud")


@pytest.fixture(scope="module")
def aircraft(): return State(ROOT / "examples" / "aircraft")


def ask(tmp_path, rows, a, b):
    """The routes in a sheet of `rows` (from, pin, to, pin) between two parts, given by name."""
    st = project(tmp_path / "p", [("Power", *r) for r in rows])
    cid = {c.name: c.id for c in st.m.components}
    r = routes(st, cid[a], cid[b])
    name = {v: k for k, v in cid.items()}
    return r, [[name[x] for x in p["parts"]] for p in r["routes"]], name


def test_a_chain_with_the_pins_of_every_wire(aircraft):
    r = routes(aircraft, "MAIN-BATTERY", "TRANSPONDER")
    assert [x["parts"] for x in r["routes"]] == [["MAIN-BATTERY", "K-BATTERY-CONTACTOR", "CB-BATTERY", "BB-MAIN-BUS", "CB-ESS-FEED", "SW-AVIONICS-MASTER",
                                                 "BB-ESSENTIAL-BUS", "CB-XPDR", "TRANSPONDER"]]
    assert [(w["id"], w["from"], w["to"]) for h in r["routes"][0]["hops"][:2] for w in h["wires"]] == [("W008", "+", "30"), ("W009", "87", "LINE")]
    assert r["other"] and not r["more"]                    # through the EFIS there are more, and the answer says so


def test_the_same_wires_the_other_way_round(aircraft):
    there, back = (routes(aircraft, *x)["routes"][0] for x in (("MAIN-BATTERY", "TRANSPONDER"), ("TRANSPONDER", "MAIN-BATTERY")))
    assert back["parts"] == there["parts"][::-1]
    ends = lambda r: {(w["id"], *sorted((w["from"], w["to"]))) for h in r["hops"] for w in h["wires"]}  # noqa: E731
    assert ends(back) == ends(there)


def test_one_wire_and_a_ground_wire(aircraft):
    assert [x["parts"] for x in routes(aircraft, "BB-ESSENTIAL-BUS", "CB-XPDR")["routes"]] == [["BB-ESSENTIAL-BUS", "CB-XPDR"]]
    assert [w["id"] for w in routes(aircraft, "MAIN-BATTERY", "BB-GROUND-BUS")["routes"][0]["hops"][0]["wires"]] == ["W011"]


def test_only_a_shared_ground_is_no_route(aircraft):
    r = routes(aircraft, "AIRFRAME-GROUND-STUD", "MAIN-BATTERY")
    assert not r["routes"] and r["ground"] and not r["coils"]


RELAY = [("Control switch", "pin 1", "Relay", "terminal 86 (coil +)"), ("Relay", "terminal 85 (coil -)", *GND),
         (*BAT, "Relay", "terminal 30 (contact in)"), ("Relay", "terminal 87 (contact out)", "Pump", "+")]


def test_a_coil_is_not_joined_to_the_contacts(tmp_path):
    r, found, name = ask(tmp_path, RELAY, "Control switch", "Pump")
    assert not found and [name[x] for x in r["coils"]] == ["Relay"] and not r["ground"]


def test_a_route_may_end_at_a_coil_and_runs_through_a_contact(tmp_path):
    assert ask(tmp_path, RELAY, "Control switch", "Relay")[1] == [["Control switch", "Relay"]]
    assert ask(tmp_path, RELAY, "Main battery", "Pump")[1] == [["Main battery", "Relay", "Pump"]]


def test_two_poles_of_a_switch_are_two_lines(tmp_path):
    rows = [(*BAT, "Dual switch", "terminal 1 (pole 1)"), ("Dual switch", "terminal 2 (pole 1)", "Lamp", "+"),
            ("Dual switch", "terminal 3 (pole 2)", "Horn", "+"), ("Spare battery", "positive terminal", "Dual switch", "terminal 4 (pole 2)")]
    assert ask(tmp_path, rows, "Main battery", "Lamp")[1] == [["Main battery", "Dual switch", "Lamp"]]
    r, found, _ = ask(tmp_path, rows, "Main battery", "Horn")
    assert not found and not r["ground"]


def test_no_and_nc_are_never_joined(tmp_path):
    rows = [("Horn", "+", "Changeover relay", "terminal 87 (NO)"),
            ("Changeover relay", "terminal 87a (NC)", "Lamp", "+"), (*BAT, "Changeover relay", "terminal 30 (COM)")]
    r, found, _ = ask(tmp_path, rows, "Horn", "Lamp")
    assert not found and not r["coils"]
    assert ask(tmp_path, rows, "Main battery", "Lamp")[1] == [["Main battery", "Changeover relay", "Lamp"]]


def test_a_branch_that_ends_is_no_second_route(tmp_path):
    rows = [(*BAT, "Splice S1", ""), ("Splice S1", "", "Fuse 1", "in"), ("Splice S1", "", "Lamp", "+")]
    assert ask(tmp_path, rows, "Main battery", "Lamp")[1] == [["Main battery", "Lamp"]]


def test_a_route_may_come_back_through_another_pole(tmp_path):
    rows = [(*BAT, "Dual switch", "terminal 1 (pole 1)"), ("Dual switch", "terminal 2 (pole 1)", "Fuse 1", "in"),
            ("Fuse 1", "out", "Dual switch", "terminal 3 (pole 2)"), ("Dual switch", "terminal 4 (pole 2)", "Lamp", "+")]
    assert ask(tmp_path, rows, "Main battery", "Lamp")[1] == [["Main battery", "Dual switch", "Fuse 1", "Dual switch", "Lamp"]]


def test_an_enable_input_does_not_feed_a_fault_output(tmp_path):
    rows = [("Control switch", "pin 1", "DC-DC converter", "EN"), ("DC-DC converter", "FAULT", "Lamp", "+"),
            (*BAT, "DC-DC converter", "IN"), ("DC-DC converter", "OUT", "Horn", "+")]
    r, found, name = ask(tmp_path, rows, "Control switch", "Lamp")
    assert not found or [name[x] for x in r["routes"][0]["unsure"]] == ["DC-DC converter"]
    assert ask(tmp_path, rows, "Main battery", "Horn")[1] == [["Main battery", "DC-DC converter", "Horn"]]


def test_a_proven_way_leaves_out_the_wires_that_are_not_proven(tmp_path):
    rows = [(*BAT, "Odd switch", "terminal A"), ("Odd switch", "terminal A", "Lamp", "pin 1"),
            ("Odd switch", "terminal B", "Lamp", "pin 2"), ("Odd switch", "terminal C", "Horn", "+")]
    r, _, _ = ask(tmp_path, rows, "Main battery", "Lamp")
    assert not r["routes"][0]["unsure"] and len(r["routes"][0]["hops"][1]["wires"]) == 1


def test_only_a_part_with_a_coil_is_named_for_its_coil(tmp_path):
    rows = [("Pilot", "pin 1", "Dual switch", "terminal 1 (pole 1)"), ("Pilot", "pin 2", "Dual switch", "terminal 3 (pole 2)"),
            ("Dual switch", "terminal 2 (pole 1)", "Relay", "terminal 86 (coil +)"),
            ("Dual switch", "terminal 4 (pole 2)", "Relay", "terminal 86 (coil +)"), *RELAY[1:]]
    r, found, name = ask(tmp_path, rows, "Pilot", "Pump")
    assert not found and [name[x] for x in r["coils"]] == ["Relay"]


def test_a_search_that_gives_up_says_so(tmp_path, monkeypatch):
    rows = [(*BAT, "Lamp", "+"), (*BAT, "Display", "pin 1"), ("Display", "pin 2", "Heater", "pin 1"), ("Heater", "pin 2", "Lamp", "+")]
    assert ask(tmp_path, rows, "Main battery", "Lamp")[0]["other"]
    monkeypatch.setattr("schemagen.app.routes.STEPS", 1)
    r, found, _ = ask(tmp_path, rows, "Main battery", "Lamp")
    assert r["other"] or r["more"]


def test_terminals_the_sheet_does_not_explain_are_said(tmp_path):
    rows = [(*BAT, "Odd switch", "terminal A"), ("Odd switch", "terminal B", "Lamp", "+"), ("Odd switch", "terminal C", "Horn", "+")]
    r, found, name = ask(tmp_path, rows, "Main battery", "Lamp")
    assert found == [["Main battery", "Odd switch", "Lamp"]] and [name[x] for x in r["routes"][0]["unsure"]] == ["Odd switch"]


def test_several_routes_shortest_first_and_no_more_than_it_says(tmp_path):
    def feeds(n): return [x for i in range(n) for x in ((*BAT, f"Fuse {i}", "in"), (f"Fuse {i}", "out", "Lamp bus", "Stud"))]
    r, found, _ = ask(tmp_path, feeds(2) + [(*BAT, "Lamp bus", "Stud")], "Main battery", "Lamp bus")
    assert found == [["Main battery", "Lamp bus"], ["Main battery", "Fuse 0", "Lamp bus"], ["Main battery", "Fuse 1", "Lamp bus"]] and not r["more"]
    r, found, _ = ask(tmp_path, feeds(MOST + 1), "Main battery", "Lamp bus")
    assert len(found) == MOST and r["more"] and not r["other"]      # the ninth is a fuse, not other equipment


def test_parts_that_nothing_joins(tmp_path):
    r, found, _ = ask(tmp_path, [(*BAT, "Lamp", "+"), ("Microphone", "pin 1", "Headset", "pin 1")], "Lamp", "Headset")
    assert not found and not r["ground"] and not r["coils"]


def test_the_endpoint():
    c = TestClient(create_app(ROOT / "examples" / "aircraft"), raise_server_exceptions=False)
    assert c.get("/api/routes", params=dict(a="BB-ESSENTIAL-BUS", b="CB-XPDR")).json()["routes"][0]["hops"][0]["wires"][0]["id"] == "W057"
    assert c.get("/api/routes", params=dict(a="BB-ESSENTIAL-BUS", b="NOPE")).status_code == 404
