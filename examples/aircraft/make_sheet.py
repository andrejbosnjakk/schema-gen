"""Writes wires.xlsx for the Kestrel E2 demonstrator, a fictional two-seat electric aircraft (the 1.0 example project).

The sheet is in the readable layout (docs/readable.md): subsystem bars, component headers, one row per wire. It has
exactly three deliberate mistakes, listed in README.md; everything else should pass `schemagen check`. Run it again
after editing the rows below: the output is byte-for-byte the same for the same rows.

    python examples/aircraft/make_sheet.py
"""
from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

HEAD = ["Label", "Name", "From", "From connector / pin", "To", "To connector / pin", "Voltage", "Current (A)", "Gauge",
        "Length (m)", "Weight (g)"]
G_PER_M = {22: 3.0, 20: 4.5, 18: 6.5, 16: 9.0, 14: 13.5, 12: 21.0, 10: 33.0, 8: 52.0}  # tinned copper, approximate
FW, WR, TL = "Firewall connector X-FW", "Wing root connector X-WR", "Tail connector X-TL"
GB, MAIN, ESS, CABIN = "Ground bus", "Main bus", "Essential bus", "Cabin bus"
rows: list[list] = []


def sub(title: str) -> None: rows.append([title])


def head(title: str) -> None: rows.append([None, title])


def w(name: str, a: str, ap: str, b: str, bp: str, volt: str, amps: float, awg: int | str, ln: float, label: str = "") -> None:
    """A wire row; awg may be a named cable type or TBD (no weight then); label: written instead of the next W number."""
    n = sum(1 for r in rows if len(r) > 2) + 1
    cur = None if volt in ("signal", "RF", "5 V") else amps  # a current only on power wires (the simulation reads it as a load)
    rows.append([label or f"W{n:03d}", name, a, ap, b, bp, volt, cur, awg, ln, round(ln * G_PER_M[awg], 1) if awg in G_PER_M else None])


def fed(what: str, bus: str, cb: str, awg: int, amps: float) -> None:
    """Bus to a breaker's line side."""
    w(f"{what} breaker feed", bus, "stud", cb, "line side", "14 V", amps, awg, 0.3)


# ---------------------------------------------------------------- power
sub("High voltage (stub)")
head("HV battery pack")
w("DC-DC HV supply", "HV battery pack", "positive terminal", "DC-DC converter", "HV, pin 1", "400 V", 1.6, 14, 0.8)
w("DC-DC HV return", "DC-DC converter", "HV, pin 2", "HV battery pack", "negative terminal", "400 V", 1.6, 14, 0.8)

sub("Power generation and storage")
head("DC-DC converter")
w("DC-DC output", "DC-DC converter", "LV, pin 1", FW, "motor side, pin 1", "14 V", 30.0, 10, 0.6)
w("DC-DC output", FW, "cockpit side, pin 1", "Breaker 'DCDC' 30 A", "line side", "14 V", 30.0, 10, 0.9)
w("DC-DC output to main bus", "Breaker 'DCDC' 30 A", "load side", MAIN, "stud", "14 V", 30.0, 10, 0.2)
w("DC-DC return", "DC-DC converter", "LV, pin 2", FW, "motor side, pin 2", "GND", 30.0, 10, 0.6)
w("DC-DC return", FW, "cockpit side, pin 2", GB, "stud", "GND", 30.0, 10, 0.9)
head("Main battery")
w("Main battery feed", "Main battery", "positive terminal (M8)", "Battery contactor", "terminal 30", "14 V", 30.0, 10, 0.4)
w("Main battery to breaker", "Battery contactor", "terminal 87 (NO)", "Breaker 'BATTERY' 30 A", "line side", "14 V", 30.0, 10, 0.6)
w("Main battery to main bus", "Breaker 'BATTERY' 30 A", "load side", MAIN, "stud", "14 V", 30.0, 10, 0.2)
w("Main battery return", "Main battery", "negative terminal (M8)", GB, "stud", "GND", 30.0, 10, 0.5)
w("Master fuse feed", "Main battery", "positive terminal (M8)", "Fuse 'MASTER' 3 A", "in", "14 V", 0.3, 22, 0.3)
w("Master switch feed", "Fuse 'MASTER' 3 A", "fuse output", "Switch 'MASTER'", "pin 1", "14 V", 0.3, 22, 1.2)
w("Battery contactor coil", "Switch 'MASTER'", "pin 2", "Battery contactor", "coil +", "14 V", 0.3, 22, 1.2)
w("Battery contactor coil return", "Battery contactor", "coil -", GB, "stud", "GND", 0.3, 22, 0.5)
head("Essential bus")
fed("Essential bus", MAIN, "Breaker 'ESS FEED' 20 A", 14, 12.0)
w("Avionics master feed", "Breaker 'ESS FEED' 20 A", "load side", "Switch 'AVIONICS MASTER'", "pin 1", "14 V", 12.0, 14, 0.4)
w("Essential bus feed", "Switch 'AVIONICS MASTER'", "pin 2", ESS, "stud", "14 V", 12.0, 14, 0.4)
head("Backup battery")
w("Backup battery feed", "Backup battery", "positive terminal", "Breaker 'BACKUP' 15 A", "line side", "14 V", 8.0, 16, 0.8)
w("Backup switch feed", "Breaker 'BACKUP' 15 A", "load side", "Switch 'BACKUP'", "pin 1", "14 V", 8.0, 16, 0.4)
w("Backup to essential bus", "Switch 'BACKUP'", "pin 2", ESS, "stud", "14 V", 8.0, 16, 0.4)
w("Backup battery return", "Backup battery", "negative terminal", GB, "stud", "GND", 8.0, 16, 0.8)
head("Ground bus")
w("Ground bus bond", GB, "stud", "Airframe ground stud", "stud", "GND", 30.0, 10, 0.3)

# ---------------------------------------------------------------- lights (wing harness through the wing root)
sub("Exterior lighting")
for lt, cb, amps, p in (("Nav light", "Breaker 'NAV LT' 5 A", 2.0, 1), ("Strobe light", "Breaker 'STROBE' 5 A", 3.0, 3)):
    sw, low = f"Switch '{cb.split(chr(39))[1]}'", lt.lower()
    head(f"{lt}s")
    fed(lt, MAIN, cb, 22, amps)
    w(f"{lt} switch feed", cb, "load side", sw, "pin 1", "14 V", amps, 22, 0.4)
    w(f"{lt} supply", sw, "pin 2", WR, f"cockpit side, pin {p}", "14 V", amps, 22, 1.6)
    w(f"{lt} supply", WR, f"wing side, pin {p}", f"{lt} supply splice", "splice", "14 V", amps, 22, 0.5)
    for side in ("left", "right"):
        w(f"{lt} {side} supply", f"{lt} supply splice", "splice", f"{lt} {side}", "pin 1", "14 V", amps / 2, 22, 4.6)
    for side in ("left", "right"):
        w(f"{lt} {side} return", f"{lt} {side}", "pin 2", f"{lt} return splice", "splice", "GND", amps / 2, 22, 4.6)
    w(f"{lt} return", f"{lt} return splice", "splice", WR, f"wing side, pin {p + 1}", "GND", amps, 22, 0.5)
    w(f"{lt} return", WR, f"cockpit side, pin {p + 1}", GB, "stud", "GND", amps, 22, 1.6)
head("Landing light")
fed("Landing light", MAIN, "Breaker 'LANDING LT' 10 A", 18, 6.0)
w("Landing light switch feed", "Breaker 'LANDING LT' 10 A", "load side", "Switch 'LANDING LT'", "pin 1", "14 V", 6.0, 22, 0.4)  # mistake 1
w("Landing light supply", "Switch 'LANDING LT'", "pin 2", WR, "cockpit side, pin 5", "14 V", 6.0, 18, 1.6)
w("Landing light supply", WR, "wing side, pin 5", "Landing light", "pin 1", "14 V", 6.0, 18, 2.4)
w("Landing light return", "Landing light", "pin 2", WR, "wing side, pin 6", "GND", 6.0, 18, 2.4)
w("Landing light return", WR, "cockpit side, pin 6", GB, "stud", "GND", 6.0, 18, 1.6)

# ---------------------------------------------------------------- avionics (instrument panel, essential bus)
sub("Avionics")
head("EFIS")
fed("EFIS", ESS, "Breaker 'EFIS' 5 A", 20, 2.5)
w("EFIS supply", "Breaker 'EFIS' 5 A", "load side", "EFIS", "J1, pin 1", "14 V", 2.5, 20, 0.6)
w("EFIS return", "EFIS", "J1, pin 2", GB, "stud", "GND", 2.5, 20, 0.8)
head("Com radio")
fed("Com radio", ESS, "Breaker 'COM' 7.5 A", 20, 4.0)
w("Com radio supply", "Breaker 'COM' 7.5 A", "load side", "Com radio", "J1, pin 1", "14 V", 4.0, 20, 0.6)
w("Com radio return", "Com radio", "J1, pin 2", GB, "stud", "GND", 4.0, 20, 0.8)
w("Com antenna coax", "Com antenna", "BNC", "Com radio", "J2, RF", "RF", 0.1, 22, 2.8)
head("Transponder")
fed("Transponder", ESS, "Breaker 'XPDR' 15 A", 20, 1.5)
w("Transponder supply", "Breaker 'XPDR' 15 A", "load side", "Transponder", "J1, pin 1", "14 V", 1.5, 20, 0.6)  # mistake 2
w("Transponder return", "Transponder", "J1, pin 2", GB, "stud", "GND", 1.5, 20, 0.8)
w("Transponder antenna coax", "Transponder antenna", "BNC", "Transponder", "J2, RF", "RF", 0.1, 22, 1.9)
w("Altitude data", "EFIS", "J2, pin 3", "Transponder", "J1, pin 5", "signal", 0.1, 22, 0.5)
head("GPS")
fed("GPS", ESS, "Breaker 'GPS' 3 A", 22, 0.8)
w("GPS supply", "Breaker 'GPS' 3 A", "load side", "GPS receiver", "J1, pin 1", "14 V", 0.8, 22, 0.6)
w("GPS return", "GPS receiver", "J1, pin 2", GB, "stud", "GND", 0.8, 22, 0.8)
w("GPS antenna coax", "GPS antenna", "TNC", "GPS receiver", "J2, RF", "RF", 0.1, 22, 1.4)
w("GPS position data", "GPS receiver", "J1, pin 4", "EFIS", "J2, pin 4", "signal", 0.1, 22, 0.5)
head("Outside air temperature probe")
w("OAT signal", "OAT probe", "pin 1", WR, "wing side, pin 7", "signal", 0.1, 22, 1.2)
w("OAT signal", WR, "cockpit side, pin 7", "EFIS", "J2, pin 7", "signal", 0.1, 22, 1.4)
w("OAT reference", "OAT probe", "pin 2", WR, "wing side, pin 8", "signal", 0.1, 22, 1.2)
w("OAT reference", WR, "cockpit side, pin 8", "EFIS", "J2, pin 8", "signal", 0.1, 22, 1.4)

# ---------------------------------------------------------------- propulsion, low-voltage side (behind the firewall)
sub("Propulsion control")
head("Motor controller")
fed("Motor controller", MAIN, "Breaker 'MCU' 5 A", 20, 2.0)
w("Motor controller supply", "Breaker 'MCU' 5 A", "load side", FW, "cockpit side, pin 3", "14 V", 2.0, 20, 1.1)
w("Motor controller supply", FW, "motor side, pin 3", "Motor controller", "J1, pin 1", "14 V", 2.0, 20, 0.7)
w("Motor controller return", "Motor controller", "J1, pin 2", FW, "motor side, pin 4", "GND", 2.0, 20, 0.7)
w("Motor controller return", FW, "cockpit side, pin 4", GB, "stud", "GND", 2.0, 20, 1.1)
w("Motor enable switch feed", "Breaker 'MCU' 5 A", "load side", "Switch 'MOTOR ENABLE'", "pin 1", "14 V", 0.1, 22, 0.4)
w("Motor enable", "Switch 'MOTOR ENABLE'", "pin 2", FW, "cockpit side, pin 5", "14 V", 0.1, 22, 1.1)
w("Motor enable", FW, "motor side, pin 5", "Motor controller", "J1, pin 3", "14 V", 0.1, 22, 0.7)
head("Throttle position sensor")
w("Throttle sensor supply", "Motor controller", "J2, pin 1", FW, "motor side, pin 6", "5 V", 0.02, 22, 0.7)
w("Throttle sensor supply", FW, "cockpit side, pin 6", "Throttle position sensor", "pin 1", "5 V", 0.02, 22, 1.0)
w("Throttle position", "Throttle position sensor", "pin 2", FW, "cockpit side, pin 7", "signal", 0.01, 22, 1.0)
w("Throttle position", FW, "motor side, pin 7", "Motor controller", "J2, pin 2", "signal", 0.01, 22, 0.7)
w("Throttle sensor reference", "Throttle position sensor", "pin 3", FW, "cockpit side, pin 8", "signal", 0.02, 22, 1.0)
w("Throttle sensor reference", FW, "motor side, pin 8", "Motor controller", "J2, pin 3", "signal", 0.02, 22, 0.7)
head("Motor temperature sensor")
w("Motor temperature", "Motor temperature sensor", "lead 1", "Motor controller", "J2, pin 4", "signal", 0.01, 22, 0.9)
w("Motor temperature reference", "Motor temperature sensor", "lead 2", "Motor controller", "J2, pin 5", "signal", 0.01, 22, 0.9)
head("Battery management system")
fed("BMS", MAIN, "Breaker 'BMS' 3 A", 22, 0.5)
w("BMS supply", "Breaker 'BMS' 3 A", "load side", FW, "cockpit side, pin 9", "14 V", 0.5, 22, 1.1)
w("BMS supply", FW, "motor side, pin 9", "Battery management system", "J1, pin 1", "14 V", 0.5, 22, 0.8)
w("BMS return", "Battery management system", "J1, pin 2", FW, "motor side, pin 10", "GND", 0.5, 22, 0.8)
w("BMS return", FW, "cockpit side, pin 10", GB, "stud", "GND", 0.5, 22, 1.1)
head("Coolant pump")
fed("Coolant pump", MAIN, "Breaker 'COOLANT PUMP' 7.5 A", 20, 4.0)
w("Coolant pump supply", "Breaker 'COOLANT PUMP' 7.5 A", "load side", FW, "cockpit side, pin 13", "14 V", 4.0, 20, 1.1)
w("Coolant pump supply", FW, "motor side, pin 13", "Coolant pump", "pin 1", "14 V", 4.0, 20, 0.9)
w("Coolant pump return", "Coolant pump", "pin 2", FW, "motor side, pin 14", "GND", 4.0, 20, 0.9)
w("Coolant pump return", FW, "cockpit side, pin 14", GB, "stud", "GND", 4.0, 20, 1.1)
head("Coolant temperature sensor")
w("Coolant temperature", "Coolant temperature sensor", "lead 1", "Motor controller", "J2, pin 6", "signal", 0.01, 22, 0.6)
w("Coolant temperature reference", "Coolant temperature sensor", "lead 2", "Motor controller", "J2, pin 7", "signal", 0.01, 22, 0.6)

# ---------------------------------------------------------------- CAN (panel to motor bay, terminated at both ends)
sub("CAN bus")
head("CAN1")
for pol, p, ep, mp, bp in (("H", 1, 7, 7, 3), ("L", 2, 8, 8, 4)):
    sp, sm = f"CAN1 {pol} splice panel", f"CAN1 {pol} splice motor bay"
    w(f"CAN1 {pol} start", "CAN terminator panel", f"pin {p}", sp, "splice", "signal", 0.01, 22, 0.1)
    w(f"CAN1 {pol} EFIS stub", sp, "splice", "EFIS", f"J1, pin {ep}", "signal", 0.01, 22, 0.3)
    w(f"CAN1 {pol} trunk", sp, "splice", FW, f"cockpit side, pin {10 + p}", "signal", 0.01, 22, 1.2)
    w(f"CAN1 {pol} trunk", FW, f"motor side, pin {10 + p}", sm, "splice", "signal", 0.01, 22, 0.5)
    w(f"CAN1 {pol} motor controller stub", sm, "splice", "Motor controller", f"J1, pin {mp}", "signal", 0.01, 22, 0.3)
    w(f"CAN1 {pol} BMS stub", sm, "splice", "Battery management system", f"J1, pin {bp}", "signal", 0.01, 22, 0.4)
    w(f"CAN1 {pol} end", "CAN terminator motor bay", f"pin {p}", sm, "splice", "signal", 0.01, 22, 0.1)

# ---------------------------------------------------------------- cabin (mistake 3: nothing feeds the cabin bus)
sub("Cabin")
for ld, cb, amps in (("Cabin light", "Breaker 'CABIN LT' 3 A", 1.0), ("USB charger", "Breaker 'USB' 5 A", 3.0),
                     ("Cabin fan", "Breaker 'CABIN FAN' 5 A", 2.5)):
    head(ld)
    fed(ld, CABIN, cb, 22, amps)
    w(f"{ld} supply", cb, "load side", ld, "pin 1", "14 V", amps, 22, 1.5)
    w(f"{ld} return", ld, "pin 2", GB, "stud", "GND", amps, 22, 1.7)

# ---------------------------------------------------------------- tail (1.3: a third disconnect, X-TL, and the planted cases of README.md)
sub("Tail")
head("Elevator trim servo")
fed("Trim", MAIN, "Breaker 'TRIM' 3 A", 22, 1.0)
w("Trim servo supply", "Breaker 'TRIM' 3 A", "load side", TL, "cockpit side, pin 1", "14 V", 1.0, 22, 3.5)
w("Trim servo supply", TL, "tail side, pin 1", "Elevator trim servo", "pin 1", "14 V", 1.0, 22, 0.6)
w("Trim servo return", "Elevator trim servo", "pin 2", "Tail ground splice", "splice", "GND", 1.0, 22, 0.3)
w("Trim position", "Elevator trim servo", "pin 3", TL, "tail side, pin 3", "signal", 0.01, 22, 0.6, label="w124")  # planted: prints like W124
w("Trim position", TL, "cockpit side, pin 3", "EFIS", "J2, pin 9", "signal", 0.01, 22, 3.6)
head("Emergency locator transmitter")
w("ELT remote", "ELT remote switch", "pin 1", TL, "cockpit side, pin 4", "signal", 0.01, "TBD", 3.6)  # planted: gauge not chosen yet
w("ELT remote", TL, "tail side, pin 4", "ELT", "pin 1", "signal", 0.01, 22, 0.5)
w("ELT return", "ELT", "pin 2", "Tail ground splice", "splice", "GND", 0.1, 22, 0.3)
w("ELT antenna coax", "ELT", "BNC", "ELT antenna", "BNC", "RF", 0.1, "RG-400", 0.8)  # a named cable type (labels.gauge_codes)
head("Tail ground")
w("Tail ground", "Tail ground splice", "splice", TL, "tail side, pin 2", "GND", 1.1, 22, 0.3)  # planted: serves trim and ELT
w("Tail ground", TL, "cockpit side, pin 2", GB, "stud", "GND", 1.1, 22, 3.5)

sub("Fire detection")
head("Fire detector")
w("Fire detector loop", "Fire detector", "pin 1", "EFIS", "J2, pin 10", "signal", 0.01, 22, 1.8)  # planted: through the firewall, no connector

# ---------------------------------------------------------------- 1.3b: a bus strip on the panel (breakers clipped on with bus-strip links)
sub("Panel lighting")
head("Panel bus strip")
w("Panel strip feed", MAIN, "stud", "Panel bus strip", "feed stud", "14 V", 1.5, 18, 0.4)  # the strip has no sub-system of its own: the main bus's
w("Panel light breaker link", "Panel bus strip", "feed stud", "Breaker 'PANEL LT' 3 A", "line side", "14 V", 1.0, "bus strip", 0.05)
w("Spare breaker link", "Panel bus strip", "feed stud", "Breaker 'SPARE' 5 A", "line side", "14 V", 0, "bus strip", 0.05)  # a spare: no load
head("Panel light")
w("Panel light supply", "Breaker 'PANEL LT' 3 A", "load side", "Panel light", "pin 1", "14 V", 1.0, 22, 0.5)
w("Panel light return", "Panel light", "pin 2", GB, "stud", "GND", 1.0, 22, 0.6)

# ---------------------------------------------------------------- 1.3b: a pass-through (D128): no connector, a declared feed-through between two zones
sub("Stall warning")
head("Stall warning switch")
w("Stall warning", "Stall warning switch", "pin 1", "EFIS", "J2, pin 11", "signal", 0.01, 22, 2.2)  # through the wing root pass-through WRT

# ---------------------------------------------------------------- 1.3d: the review edition's planted cases (README.md)
sub("Map light")
head("Map light")
fed("Map light", MAIN, "Breaker 'MAP LT' 3 A", 22, 0.5)
w("Map light switch feed", "Breaker 'MAP LT' 3 A", "load side", "Switch 'MAP LT'", "pin 1", "14 V", 0.5, 22, 0.4)  # the switch has no sub-system
w("Map light supply", "Switch 'MAP LT'", "pin 2", "Map light", "pin 1", "14 V", 0.5, 22, 0.8)
w("Map light return", "Map light", "pin 2", GB, "stud", "GND", 0.5, 22, 0.8)
w("Map light dimmer provision", "Map light", "pin 3", TL, "cockpit side, pin 5", "signal", 0.01, 22, 3.6)  # nothing on the tail side yet
sub("Battery monitoring")
head("Battery temperature sensor")
w("Battery temperature", "Battery temperature sensor", "lead 1", "EFIS", "J2, pin 12", "signal", 0.01, 22, 0.9)  # no bus feeds it
w("Battery temperature reference", "Battery temperature sensor", "lead 2", "EFIS", "J2, pin 13", "signal", 0.01, 22, 0.9)
sub("Shared return (D129)")
head("ELT")
w("ELT chassis return", "ELT", "pin 3", "Tail ground splice", "splice", "GND", 0.05, 22, 0.3)  # two ELT legs on the splice: the trunk is the ELT's
head("Cabin light")
w("Cabin light dimmer link", "Cabin light", "pin 3", "Map light", "pin 4", "signal", 0.01, 22, 0.6)  # planted: two devices, two sub-systems

# ---------------------------------------------------------------- Components tab (docs/subsystems.md): system, sub-system, zone per device
# (device, component ID, explicit System, Sub-system, Zone columns); most rows give only the ID, which fills the rest
DST = "EPS-DST-CPT"
COMPONENTS: list[tuple[str, str, str, str, str]] = [
    ("HV battery pack", "EPS-PWR-MOT-HVB-HV battery pack", "", "", ""),
    ("DC-DC converter", "EPS-PWR-MOT-DCDC-DC-DC converter", "", "", ""),
    ("Main battery", "EPS-PWR-CPT-BAT1-Main battery", "Electrical power", "", ""),
    ("Backup battery", "EPS-PWR-CPT-BAT2-Backup battery", "", "", ""),
    ("Battery contactor", f"{DST}-K1-Battery contactor", "", "", ""),
    ("Fuse 'MASTER' 3 A", f"{DST}-F1-Master fuse", "", "", ""),
    ("Switch 'MASTER'", f"{DST}-S1-Master switch", "", "", ""),
    ("Switch 'AVIONICS MASTER'", f"{DST}-S2-Avionics master", "", "", ""),
    ("Switch 'BACKUP'", f"{DST}-S3-Backup switch", "", "", ""),
    ("Switch 'NAV LT'", f"{DST}-S4-Nav light switch", "", "", ""),
    ("Switch 'STROBE'", f"{DST}-S5-Strobe switch", "", "", ""),
    ("Switch 'LANDING LT'", f"{DST}-S6-Landing light switch", "", "", ""),
    ("Switch 'MOTOR ENABLE'", f"{DST}-S7-Motor enable switch", "", "", ""),
    ("Main bus", f"{DST}-BB1-Main bus", "", "", ""),
    ("Essential bus", f"{DST}-BB2-Essential bus", "", "", ""),
    ("Cabin bus", f"{DST}-BB3-Cabin bus", "", "", ""),
    ("Ground bus", f"{DST}-GB1-Ground bus", "", "", ""),
    ("Airframe ground stud", f"{DST}-GS1-Airframe ground stud", "", "", ""),
    *((f"Breaker '{b}' {a}", f"{DST}-CB{n:02d}-{b.title()} breaker", "", "", "") for n, (b, a) in enumerate(
        (("DCDC", "30 A"), ("BATTERY", "30 A"), ("ESS FEED", "20 A"), ("BACKUP", "15 A"), ("NAV LT", "5 A"), ("STROBE", "5 A"),
         ("LANDING LT", "10 A"), ("EFIS", "5 A"), ("COM", "7.5 A"), ("XPDR", "15 A"), ("GPS", "3 A"), ("MCU", "5 A"), ("BMS", "3 A"),
         ("COOLANT PUMP", "7.5 A"), ("CABIN LT", "3 A"), ("USB", "5 A"), ("CABIN FAN", "5 A"), ("TRIM", "3 A")), 1)),
    *((f"{lt} {sd}", f"LGT-EXT-WNG-{lt[0]}{sd[0].upper()}-{lt} {sd}", "", "", "") for lt in ("Nav light", "Strobe light") for sd in ("left", "right")),
    ("Landing light", "LGT-EXT-WNG-LL-Landing light", "", "", ""),
    ("EFIS", "AVI-DSP-CPT-EFIS-Electronic flight display", "Avionics", "Flight display", "CPT"),  # names in the columns, read as codes
    ("OAT probe", "AVI-DSP-???-OAT-Outside air temperature probe", "", "", ""),  # planted: zone not known yet
    ("CAN terminator panel", "AVI-DSP-CPT-T1-CAN termination panel", "", "", ""),
    ("Com radio", "AVI-COM-CPT-COM-Com radio", "", "", ""),
    ("Com antenna", "AVI-COM-CPT-COMA-Com antenna", "", "", ""),
    ("Transponder", "AVI-COM-CPT-XPDR-Transponder", "", "", ""),
    ("Transponder antenna", "AVI-COM-CPT-XPDRA-Transponder antenna", "", "", ""),
    ("GPS receiver", "AVI-COM-CPT-GPS-GPS receiver", "", "", ""),
    ("GPS antenna", "AVI-COM-CPT-GPSA-GPS antenna", "", "", ""),
    ("Motor controller", "PRP-MCU-MOT-MCU-Motor controller", "", "", ""),
    ("Motor temperature sensor", "PRP-MCU-MOT-MTS-Motor temperature sensor", "", "", ""),
    ("CAN terminator motor bay", "PRP-MCU-MOT-T2-CAN termination motor bay", "", "", ""),
    ("Throttle position sensor", "PRP-THR-CPT-TPS-Throttle position sensor", "", "", ""),
    ("Coolant pump", "PRP-CLG-CPT-CP-Coolant pump", "", "", ""),  # planted: the ID puts the pump in the cockpit
    ("Coolant temperature sensor", "PRP-CLG-MOT-CTS-Coolant temperature sensor", "", "MCU", ""),  # planted: column disagrees with the ID
    ("Battery management system", "EPS-BMS-MOT-BMS-Battery management system", "", "", ""),
    ("Cabin light", "CAB-CMF-CPT-CL-Cabin light", "", "", ""),
    ("USB charger", "CAB-CMF-CPT-USB-USB charger", "", "", ""),
    ("Cabin fan", "CAB-CMF-CPT-FAN-Cabin fan", "", "", ""),
    ("Elevator trim servo", "FLT-TRM-TAL-TS-Elevator trim servo", "", "", ""),
    ("ELT", "EMG-ELT-TAL-ELT-Emergency locator transmitter", "", "", ""),
    ("ELT antenna", "EMG-ELT-TAL-ELTA-ELT antenna", "", "", ""),
    ("ELT remote switch", "EMG-ELT-CPT-ELTS-ELT remote switch", "", "", ""),
    ("Fire detector", "EMG-FIR-MOT-FD-Fire detector", "", "", ""),
    ("Panel bus strip", "", "", "", "CPT"),  # hubs with a zone only: their sub-system is derived (the power distribution they are in)
    ("Breaker 'PANEL LT' 3 A", "", "", "", "CPT"),
    ("Breaker 'SPARE' 5 A", "", "", "", "CPT"),
    ("Panel light", "LGT-INT-CPT-PL-Panel light", "", "", ""),
    ("Stall warning switch", "AVI-DSP-WNG-SWS-Stall warning switch", "", "", ""),
    ("Breaker 'MAP LT' 3 A", f"{DST}-CB19-Map light breaker", "", "", ""),
    ("Map light", "LGT-INT-CPT-ML-Map light", "", "", ""),
    ("Switch 'MAP LT'", "", "", "", "CPT"),     # a zone only: drawn in the sub-system that owns its wires (D130)
    ("Battery temperature sensor", f"{DST}-BTS-Battery temperature sensor", "", "", ""),
]


def write(out: Path) -> None:
    wb = Workbook(); ws = wb.active; ws.title = "Wires"
    ws.append(HEAD)
    for c in ws[1]: c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
        n = ws.max_row
        if len(r) == 1:
            ws.merge_cells(start_row=n, start_column=1, end_row=n, end_column=len(HEAD))
            ws.cell(n, 1).fill, ws.cell(n, 1).font = PatternFill("solid", fgColor="D9E2F3"), Font(bold=True)
        elif len(r) == 2: ws.cell(n, 2).font = Font(bold=True, italic=True)
    for j, wd in enumerate((8, 30, 30, 22, 30, 22, 9, 11, 7, 10, 10), 1):
        ws.column_dimensions[ws.cell(1, j).column_letter].width = wd
    cs = wb.create_sheet("Components")
    cs.append(["Device", "Component ID", "System", "Sub-system", "Zone"])
    for c in cs[1]: c.font = Font(bold=True)
    for r in COMPONENTS: cs.append([x or None for x in r])
    for j, wd in enumerate((30, 48, 16, 16, 8), 1): cs.column_dimensions[cs.cell(1, j).column_letter].width = wd
    wb.properties.creator = "schemagen examples/aircraft/make_sheet.py"
    wb.properties.created = wb.properties.modified = datetime(2026, 1, 1)
    buf = io.BytesIO(); wb.save(buf)
    src = zipfile.ZipFile(buf)  # fixed zip timestamps: the same rows give the same bytes
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "docProps/core.xml":  # openpyxl stamps the save time here
                data = re.sub(rb"(<dcterms:modified[^>]*>)[^<]*", rb"\g<1>2026-01-01T00:00:00Z", data)
            z.writestr(zipfile.ZipInfo(info.filename, (2026, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


if __name__ == "__main__":
    out = Path(__file__).with_name("wires.xlsx")
    write(out)
    print(f"{sum(1 for r in rows if len(r) > 2)} wires -> {out}")
