"""The simulate overlay counts root causes, not symptoms (docs/api.md, decisions D75)."""
from test_api import ac, home  # noqa: F401  (fixtures)


def test_overlay_counts_root_causes_not_symptoms(ac):  # noqa: F811
    c, _ = ac
    o = c.post("/api/simulate", json={}).json()
    s = o["summary"]
    assert (s["problems"], s["trips"], s["unpowered"], s["off"]) == (2, 0, 1, 4)
    assert s["text"] == "4 sources used (Backup battery, HV battery pack, Main battery, DC-DC converter). 2 problems, 0 trips, 4 parts unpowered."
    g = {frozenset(x["objects"]): x["status"] for x in s["groups"]}
    assert g == {frozenset({"conductor:W045", "component:CB-LANDING-LT"}): "error", frozenset({"conductor:W058", "component:CB-XPDR"}): "error",
                 frozenset({"component:BB-CABIN-BUS", "component:CABIN-FAN", "component:CABIN-LIGHT", "component:USB-CHARGER"}): "off"}
    titles = {x["title"] for x in s["groups"]}  # W045 is listed at 6 A, more than 22 AWG may carry (wire too thin); W058 at 1.5 A (breaker too big)
    assert {"W045 is too thin for the 10 A LANDING LT breaker", "The 15 A XPDR breaker is too big for wire W058 (20 AWG, max 7.5 A)",
            "4 parts unpowered: Cabin bus has no power source"} == titles
    assert o["items"]["component:CABIN-FAN"] == {"status": "off", "reason": "Cabin fan has no supply: Cabin bus has no power source"}
    assert [x["status"] for x in o["items"].values()].count("error") == 4 and not o["assumed"]  # red only for the real faults


def test_overlay_does_not_flag_wires_sized_for_their_breaker(ac):  # noqa: F811
    c, _ = ac
    it = c.post("/api/simulate", json={}).json()["items"]
    assert not [k for k in it if k.startswith("conductor:W0") and int(k[11:]) <= 22]
    assert not [k for k, v in it.items() if v["status"] == "warn"]


def test_overlay_group_goes_with_its_source(ac):  # noqa: F811
    c, _ = ac
    c.post("/api/sources", json={"attach": "BB-CABIN-BUS", "type": "battery", "nominal_V": 14})
    s = c.post("/api/simulate", json={}).json()["summary"]
    assert s["problems"] == 2 and not any("component:BB-CABIN-BUS" in x["objects"] for x in s["groups"]) and s["text"].endswith(". 2 problems, 0 trips.")
    assert s["text"].startswith("5 sources used (") and "Battery 14 V" in s["text"]


def test_no_guessed_heavy_wire_threshold():
    from schemagen.core import tables
    assert "heavy_margin" not in tables.table("sim")  # no standard behind it: wires without a protector are never "far heavier"


def test_overlay_and_rule_say_the_same_thing(ac):  # noqa: F811
    c, _ = ac
    o = c.post("/api/simulate", json={}).json()
    w = c.get("/api/workspace").json()
    issue = next(i for i in w["issues"] if "conductor:W045" in i["objects"])
    group = next(g for g in o["summary"]["groups"] if "conductor:W045" in g["objects"])
    assert issue["title"] == group["title"] == "W045 is too thin for the 10 A LANDING LT breaker"
    # the framing follows the sheet's current, not the simulated one: a listed 10 A on the 20 AWG transponder wire makes it too thin
    c.post("/api/edit", json={"edits": [{"id": "W058", "field": "amps", "value": 10}]})
    w = c.get("/api/workspace").json()
    assert next(i for i in w["issues"] if "conductor:W058" in i["objects"])["title"] == "W058 is too thin for the 15 A XPDR breaker"
    o = c.post("/api/simulate", json={}).json()
    assert next(g for g in o["summary"]["groups"] if "conductor:W058" in g["objects"])["title"] == "W058 is too thin for the 15 A XPDR breaker"


def test_switch_flip_greys_what_it_feeds_and_names_it(ac):  # noqa: F811
    """1.3e: unpowered parts are grey ("off"), grouped by cause; the switch positions are listed and can be flipped."""
    c, _ = ac
    o = c.post("/api/simulate", json={}).json()
    sw = {s["name"]: s for s in o["switches"]}
    nav = sw["Switch 'NAV LT'"]
    assert nav["closed"] and nav["why"] == "part data"
    o = c.post("/api/simulate", json={"set": {nav["id"]: "off"}}).json()
    assert {s["id"]: s for s in o["switches"]}[nav["id"]] == dict(nav, closed=False, why="set")
    g = next(x for x in o["summary"]["groups"] if "NAV LT" in x["title"])
    assert g["status"] == "off" and g["title"].endswith("unpowered: the Switch 'NAV LT' is open") and g["objects"]
    assert all(o["items"][k]["status"] == "off" for k in g["objects"]) and o["summary"]["problems"] == 2   # no new red
    assert c.post("/api/simulate", json={"set": {"NOPE": "off"}}).status_code == 400
